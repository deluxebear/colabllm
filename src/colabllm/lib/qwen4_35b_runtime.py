"""Hardware-adaptive 1M-context planning, GGUF + MTP sidecar staging, and llama.cpp runtime helpers for Qwen4-35B-A3B.

Targets `Qwen/Qwen4-35B-A3B` (`qwen4_moe`, Apache 2.0: 35B MoE with 3B activated across 40 hybrid layers
= 30 Gated DeltaNet linear-attention + 10 Qwen Sparse Attention (QSA) full-attention layers, plus 20B
per-layer n-gram PLE embeddings at layer 2, 2B 1-layer QSA MTP speculative head, BF16 vision encoder, and
native 1,048,576 1M context window) via `ggml-org/llama.cpp` (`b12973`, PR #33626 `model: qwen4`).

Default Colab target is `G4` (`RTX PRO 6000 Blackwell`, `sm_120`, `95.6 GiB` VRAM, `176 GiB` DDR5 RAM):
  - Near-lossless `ggml-org-Q8_0` (`35,858 MiB` GPU trunk) + BF16 vision (`861 MiB`) + MTP `Q8_0`
    (`1,926 MiB`) + full 1M (`1,048,576`) `q8_0` KV/QSA/MTP/SSM cache (`15,056 MiB`) = `53,701 MiB` VRAM
    (`0` CPU MoE layers, `~43.2 GiB` VRAM headroom), while `per_layer_token_embd.weight` (`20.3 GiB`)
    resides in host DDR5 RAM (`--override-tensor per_layer_token_embd.weight=CPU --load-mode none --lazy-mode off --no-host`).

Imported both locally (`src/colabllm/services/qwen4-35b.py` CLI `plan` / validation / unit tests, stdlib only)
and inside the generated Colab notebook (`src/colabllm/services/qwen4-35b.ipynb`).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import errno
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from typing import Any, Callable

_ENV_SPAWN_LOCK = threading.Lock()

GGML_ORG_REPO = "ggml-org/Qwen4-35B-A3B-GGUF"
GGML_ORG_REVISION = "139730111990ae9f6dee8c4660d15a3b7a127c95"
UNSLOTH_REPO = "unsloth/Qwen4-35B-A3B-GGUF"
UNSLOTH_REVISION = "3ef64303abd0e81681d257437fc35d1ab0d49519"
ORCAROUTER_REPO = "orcarouter/Qwen4-35B-A3B-abliterated-GGUF"
ORCAROUTER_REVISION = "b2a21ecd9c38ee6ce71a56015c21cadd74d0a40a"

DEFAULT_REPO = GGML_ORG_REPO
DEFAULT_REVISION = GGML_ORG_REVISION

DEFAULT_QUANT = "auto"
HIGH_VRAM_DEFAULT_QUANT = "ggml-org-Q8_0"
A100_40G_DEFAULT_QUANT = "ggml-org-Q4_K_M"
L4_DEFAULT_QUANT = "unsloth-UD-IQ4_XS"
T4_DEFAULT_QUANT = "unsloth-UD-Q3_K_XL"

MTP_MODES = ("auto", "on", "off")
DEFAULT_MTP_MODE = "auto"
DEFAULT_MTP_DRAFT_MAX = 3
MIN_MTP_AUTO_VRAM_MIB = 38_000
MIN_MTP_AUTO_KV_BUDGET_MIB = 4_096

DEFAULT_ALIAS = "qwen4-35b-a3b"
DEFAULT_LLAMA_REPO = "https://github.com/ggml-org/llama.cpp.git"
DEFAULT_LLAMA_VERSION = "b12973"
# ggml-org/llama.cpp tag b12973 (includes merged PR #33626 `model: qwen4` for 40-layer Qwen4-35B-A3B + Qwen4.jinja + draft-mtp)
DEFAULT_LLAMA_COMMIT = "59b716523f1ba73be12a9f0f51eb4c072b7fa523"

NATIVE_ORIG_CONTEXT = 1_048_576
DEFAULT_CONTEXT = 1_048_576
MODEL_MAX_CONTEXT = 1_048_576
L4_AUTO_CONTEXT = 262_144
T4_AUTO_CONTEXT = 32_768
CPU_AUTO_CONTEXT = 32_768
MIN_CONTEXT = 16_384
CONTEXT_ALIGN = 16_384

# Architecture from Qwen/Qwen4-35B-A3B/config.json & ggml-org/llama.cpp src/models/qwen4exp.cpp:
#   - 40 layers: 10 x (3 Gated DeltaNet SSM + 1 Qwen Sparse Attention (QSA) full-attention)
#   - QSA full-attention layer: num_key_value_heads=2, head_dim=256 (K+V=512 -> 1,024 elems/tok/layer)
#     plus QSA k-pool indexer (compress_ratio=4, kpool_row=2, head_dim=128 -> +256 elems/tok/layer) = 1,280 elems/tok/layer
#   - MTP block: 1 full-attention QSA layer (+1,280 elems/tok when enabled)
MODEL_NUM_LAYERS = 40
FULL_ATTN_LAYERS = 10
MTP_ATTN_LAYERS = 1

SSM_RECURRENT_STATE_MIB = 96       # 30 Gated DeltaNet layers, O(1) w.r.t. context length
FIXED_GPU_RUNTIME_RESERVE_MIB = 5_632  # CUDA context + FlashAttn/QSA graph workspace + Qwen4 ViT activations
MTP_CONTEXT_RESERVE_MIB = 1_536        # Second MTP draft llama_context + h_nextn + cublas handles
PLE_RAM_HEADROOM_MIB = 12_288
SYSTEM_RAM_RESERVE_MIB = 8_192
LOW_RAM_MMAP_RESERVE_MIB = 4_096

SUPPORTED_CACHE_TYPES = ("q8_0", "f16", "q4_0")
REASONING_MODES = ("on", "off", "auto")


def _file(name: str, size: int, sha256: str) -> dict[str, Any]:
    return {"name": name, "size": size, "sha256": sha256}


def _spec(
    *,
    repo: str,
    revision: str,
    family: str,
    mtp_key: str,
    trunk_mib: int,
    ple_mib: int,
    moe_layer_mib: int,
    files: list[dict[str, Any]],
    embedded_mtp: bool = False,
    vision_supported: bool = True,
    gated: bool = False,
) -> dict[str, Any]:
    total_size = sum(int(f["size"]) for f in files)
    return {
        "repo": repo,
        "revision": revision,
        "family": family,
        "mtp_key": mtp_key,
        "trunk_mib": trunk_mib,
        "ple_mib": ple_mib,
        "moe_layer_mib": moe_layer_mib,
        "files": files,
        "size": total_size,
        "weights_mib": int(math.ceil(total_size / (1024 * 1024))),
        "embedded_mtp": bool(embedded_mtp),
        "vision_supported": bool(vision_supported),
        "gated": bool(gated),
    }


PINNED_QUANT_SPECS: dict[str, dict[str, Any]] = {
    "ggml-org-BF16": _spec(
        repo=GGML_ORG_REPO,
        revision=GGML_ORG_REVISION,
        family="ggml-org",
        mtp_key="ggml-org-BF16",
        trunk_mib=66_850,
        ple_mib=39_100,
        moe_layer_mib=1_536,
        files=[
            _file(
                "Qwen4-35B-A3B-BF16.gguf",
                111_092_612_832,
                "6d6bad5e4c8287cef7d90342aa75720cd4eb25ea7c6c3e8a5d906d3cec9ddcbc",
            )
        ],
    ),
    "ggml-org-Q8_0": _spec(
        repo=GGML_ORG_REPO,
        revision=GGML_ORG_REVISION,
        family="ggml-org",
        mtp_key="ggml-org-Q8_0",
        trunk_mib=35_858,
        ple_mib=20_790,
        moe_layer_mib=816,
        files=[
            _file(
                "Qwen4-35B-A3B-Q8_0.gguf",
                59_402_710_432,
                "346e63634df663c8356105ced2f1df51d477f6327b7e5591fb293fca817d23b0",
            )
        ],
    ),
    "ggml-org-Q6_K": _spec(
        repo=GGML_ORG_REPO,
        revision=GGML_ORG_REVISION,
        family="ggml-org",
        mtp_key="ggml-org-Q8_0",
        trunk_mib=27_848,
        ple_mib=20_790,
        moe_layer_mib=630,
        files=[
            _file(
                "Qwen4-35B-A3B-Q6_K.gguf",
                51_009_596_832,
                "6c23a97a50f2b56600118e494c5c9737aeb34f60212c33c5cc85ce2b52b63888",
            )
        ],
    ),
    "ggml-org-Q4_K_M": _spec(
        repo=GGML_ORG_REPO,
        revision=GGML_ORG_REVISION,
        family="ggml-org",
        mtp_key="ggml-org-Q4_K_M",
        trunk_mib=20_885,
        ple_mib=13_448,
        moe_layer_mib=432,
        files=[
            _file(
                "Qwen4-35B-A3B-Q4_K_M.gguf",
                36_007_915_136,
                "064e8f1ca0dd253ca8e6ee0120824aec43c005163654e69f7f770bf640197dea",
            )
        ],
    ),
    "unsloth-UD-Q8_K_XL": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=38_653,
        ple_mib=20_752,
        moe_layer_mib=880,
        files=[
            _file(
                "UD-Q8_K_XL/Qwen4-35B-A3B-UD-Q8_K_XL-00001-of-00002.gguf",
                40_530_169_952,
                "fd55f4db710a8b485d1cbc9fdf251e3e66291c23b97c7215cd97f327687fa9c7",
            ),
            _file(
                "UD-Q8_K_XL/Qwen4-35B-A3B-UD-Q8_K_XL-00002-of-00002.gguf",
                21_760_487_616,
                "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e",
            ),
        ],
    ),
    "unsloth-UD-Q6_K_XL": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=29_040,
        ple_mib=20_752,
        moe_layer_mib=660,
        files=[
            _file(
                "UD-Q6_K_XL/Qwen4-35B-A3B-UD-Q6_K_XL-00001-of-00002.gguf",
                30_450_999_392,
                "078773c03d4bbedf5461189204de507bb064c3b6e4cfab6b5b3a24a6d53e7b8d",
            ),
            _file(
                "UD-Q6_K_XL/Qwen4-35B-A3B-UD-Q6_K_XL-00002-of-00002.gguf",
                21_760_487_616,
                "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e",
            ),
        ],
    ),
    "unsloth-UD-Q5_K_XL": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=26_549,
        ple_mib=14_649,
        moe_layer_mib=600,
        files=[
            _file(
                "UD-Q5_K_XL/Qwen4-35B-A3B-UD-Q5_K_XL-00001-of-00002.gguf",
                27_838_636_640,
                "763bd7a23d043d632ed6b98554fd29d9dfd9d2e89634c6bb805ddf1a3a4c954a",
            ),
            _file(
                "UD-Q5_K_XL/Qwen4-35B-A3B-UD-Q5_K_XL-00002-of-00002.gguf",
                15_360_344_256,
                "936673997e4764f046df6db5b59875c26b2b7cd0dfeb4e369458b02bb9c2f25e",
            ),
        ],
    ),
    "unsloth-UD-Q4_K_XL": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=23_574,
        ple_mib=10_987,
        moe_layer_mib=525,
        files=[
            _file(
                "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf",
                24_719_106_144,
                "c70ce391c1a6bb464837e52c5c5648292cb48b7ab38fb01b2238ed0676b97cb8",
            ),
            _file(
                "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf",
                11_520_258_240,
                "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4",
            ),
        ],
    ),
    "unsloth-UD-IQ4_XS": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=19_566,
        ple_mib=10_987,
        moe_layer_mib=407,
        files=[
            _file(
                "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf",
                20_516_282_464,
                "513d029c8c267ee07c9d6742dd9958629bb73d4046604524ce3a6734b813120c",
            ),
            _file(
                "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf",
                11_520_258_240,
                "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4",
            ),
        ],
    ),
    "unsloth-UD-Q3_K_XL": _spec(
        repo=UNSLOTH_REPO,
        revision=UNSLOTH_REVISION,
        family="unsloth",
        mtp_key="unsloth-Q8_0",
        trunk_mib=18_464,
        ple_mib=10_987,
        moe_layer_mib=360,
        files=[
            _file(
                "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf",
                19_360_743_520,
                "3ecae346a732f093669d01389afa4f2c3a2cf5cc0642a4fc58e4cc2733050967",
            ),
            _file(
                "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00002-of-00002.gguf",
                11_520_258_240,
                "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4",
            ),
        ],
    ),
    "orcarouter-Mix-33G": _spec(
        repo=ORCAROUTER_REPO,
        revision=ORCAROUTER_REVISION,
        family="orcarouter",
        mtp_key="",
        trunk_mib=20_728,
        ple_mib=10_987,
        moe_layer_mib=420,
        embedded_mtp=True,
        vision_supported=False,
        gated=True,
        files=[
            _file(
                "Qwen4-35B-A3B-abliterated-Mix-33G.gguf",
                33_102_024_960,
                "",
            )
        ],
    ),
    "orcarouter-Mix-31G": _spec(
        repo=ORCAROUTER_REPO,
        revision=ORCAROUTER_REVISION,
        family="orcarouter",
        mtp_key="",
        trunk_mib=18_463,
        ple_mib=10_987,
        moe_layer_mib=365,
        embedded_mtp=True,
        vision_supported=False,
        gated=True,
        files=[
            _file(
                "Qwen4-35B-A3B-abliterated-Mix-31G.gguf",
                30_881_001_728,
                "",
            )
        ],
    ),
}

QUANT_ALIASES: dict[str, str] = {
    "bf16": "ggml-org-BF16",
    "q8_0": "ggml-org-Q8_0",
    "q6_k": "ggml-org-Q6_K",
    "q4_k_m": "ggml-org-Q4_K_M",
    "ud-q8_k_xl": "unsloth-UD-Q8_K_XL",
    "ud-q6_k_xl": "unsloth-UD-Q6_K_XL",
    "ud-q5_k_xl": "unsloth-UD-Q5_K_XL",
    "ud-q4_k_xl": "unsloth-UD-Q4_K_XL",
    "ud-iq4_xs": "unsloth-UD-IQ4_XS",
    "ud-q3_k_xl": "unsloth-UD-Q3_K_XL",
    "mix-33g": "orcarouter-Mix-33G",
    "abliterated-33g": "orcarouter-Mix-33G",
    "mix-31g": "orcarouter-Mix-31G",
    "abliterated-31g": "orcarouter-Mix-31G",
}

VISION_PROJECTOR_SPECS: dict[str, dict[str, Any]] = {
    "ggml-org": {
        "repo": GGML_ORG_REPO,
        "revision": GGML_ORG_REVISION,
        "name": "mmproj-Qwen4-35B-A3B-BF16.gguf",
        "size": 902_822_368,
        "sha256": "1beaf1fe78ba5a6adfbcf3dd58e40997562f015bb1c126253d55fd11f4d186ab",
        "weights_mib": 861,
    },
    "unsloth": {
        "repo": UNSLOTH_REPO,
        "revision": UNSLOTH_REVISION,
        "name": "mmproj-BF16.gguf",
        "size": 902_822_144,
        "sha256": "db3ccef727493272bd338ca87a3e186caaf5fe442118de1c561f7e07ac15a70e",
        "weights_mib": 861,
    },
}

MTP_SPECS: dict[str, dict[str, Any]] = {
    "ggml-org-BF16": {
        "repo": GGML_ORG_REPO,
        "revision": GGML_ORG_REVISION,
        "name": "mtp-Qwen4-35B-A3B-BF16.gguf",
        "size": 3_763_560_448,
        "sha256": "e013d03a0ec749096d3aeed08579f925072908c0090c459681d6f3b9b4f53910",
        "weights_mib": 3_590,
    },
    "ggml-org-Q8_0": {
        "repo": GGML_ORG_REPO,
        "revision": GGML_ORG_REVISION,
        "name": "mtp-Qwen4-35B-A3B-Q8_0.gguf",
        "size": 2_018_664_448,
        "sha256": "2e991bee633773a690a43043c212d24e92baff78075b1c76254e04e7b45c4f9c",
        "weights_mib": 1_926,
    },
    "ggml-org-Q4_K_M": {
        "repo": GGML_ORG_REPO,
        "revision": GGML_ORG_REVISION,
        "name": "mtp-Qwen4-35B-A3B-Q4_K_M.gguf",
        "size": 1_288_913_120,
        "sha256": "f77f351497d0f9143b8164a20170468715b77265370f75b5bc06e08c78e54330",
        "weights_mib": 1_230,
    },
    "unsloth-Q8_0": {
        "repo": UNSLOTH_REPO,
        "revision": UNSLOTH_REVISION,
        "name": "MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf",
        "size": 2_006_805_984,
        "sha256": "397b01d27efe1fc0f3f53bafb33f9d4f065cb1c22d7e4b5d042823e03b571f89",
        "weights_mib": 1_914,
    },
}

_OOM_PATTERNS = (
    "out of memory",
    "cuda_malloc failed",
    "cudamalloc failed",
    "failed to allocate",
    "ggml_gallocr_reserve_n: failed to allocate",
    "unable to allocate cuda",
    "insufficient memory",
    "the resource allocation failed",
    "cublascreate",
    "h_nextn_dev_alloc: failed",
)


def _ggml_bytes_per_elem(cache_type: str) -> float:
    ct = (cache_type or "q8_0").strip().lower()
    if ct in ("f16", "bf16"):
        return 2.0
    if ct == "q8_0":
        return 34.0 / 32.0  # 1.0625 B/elem (32 int8 + fp16 scale)
    if ct in ("q4_0", "q4_1", "iq4_nl"):
        return 18.0 / 32.0  # 0.5625 B/elem
    raise ValueError(f"Unsupported KV cache type {cache_type!r}; choose from {SUPPORTED_CACHE_TYPES}")


def qwen4_kv_bytes_per_token(
    cache_type: str = "q8_0",
    parallel: int = 1,
    *,
    enable_mtp: bool = True,
) -> float:
    """Exact per-token GPU KV + QSA k-pool indexer cache bytes across 10 full-attn (+1 MTP) layers."""
    bpe = _ggml_bytes_per_elem(cache_type)
    attn_layers = FULL_ATTN_LAYERS + (MTP_ATTN_LAYERS if enable_mtp else 0)
    elems_per_token = attn_layers * (2 * (256 + 256) + 256)
    return float(elems_per_token) * bpe * max(1, int(parallel))


def estimate_kv_cache_mib(
    context: int,
    cache_type: str = "q8_0",
    parallel: int = 1,
    *,
    enable_mtp: bool = True,
) -> float:
    kv_mib = (int(context) * qwen4_kv_bytes_per_token(cache_type, parallel, enable_mtp=enable_mtp)) / (1024.0 * 1024.0)
    return round(kv_mib + SSM_RECURRENT_STATE_MIB * max(1, int(parallel)), 1)


def parse_context_spec(raw: str | int | None) -> int | None:
    """Parse context token spec ('auto', '1m', '1048576', '512k', '256k'); None means 'auto'."""
    if raw is None:
        return None
    s = str(raw).strip().lower().replace("_", "").replace(",", "")
    if not s or s == "auto":
        return None
    if s in ("1m", "1024k"):
        val = 1_048_576
    elif s.endswith("k") and s[:-1].replace(".", "", 1).isdigit():
        val = int(round(float(s[:-1]) * 1024))
    elif s.isdigit():
        val = int(s)
    else:
        raise ValueError(f"Invalid context value {raw!r}; expected integer, '<N>k', '1m', or 'auto'")
    if val < MIN_CONTEXT or val > MODEL_MAX_CONTEXT:
        raise ValueError(f"Context {val} out of supported range [{MIN_CONTEXT}, {MODEL_MAX_CONTEXT}]")
    return val


def parse_cpu_moe_spec(raw: str | int | None) -> int | None:
    """Parse `--cpu-moe` ('auto' -> None, or integer in 0..40)."""
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if not s or s == "auto":
        return None
    if not s.isdigit():
        raise ValueError(f"Invalid --cpu-moe value {raw!r}; expected 'auto' or integer 0..{MODEL_NUM_LAYERS}")
    val = int(s)
    if val < 0 or val > MODEL_NUM_LAYERS:
        raise ValueError(f"--cpu-moe must be between 0 and {MODEL_NUM_LAYERS}, got {val}")
    return val


def normalize_mtp_mode(raw: str | bool | None) -> str:
    if isinstance(raw, bool):
        return "on" if raw else "off"
    s = (str(raw) if raw is not None else DEFAULT_MTP_MODE).strip().lower()
    if s in ("", "auto"):
        return "auto"
    if s in ("1", "true", "yes", "on", "enable", "enabled"):
        return "on"
    if s in ("0", "false", "no", "off", "disable", "disabled"):
        return "off"
    raise ValueError(f"Invalid mtp mode {raw!r}; choose from {MTP_MODES}")


def resolve_quant_choice(quant: str | None, vram_mib: int) -> str:
    raw = (quant or "").strip()
    low = raw.lower()
    if not low or low == "auto":
        vram = int(vram_mib or 0)
        if vram <= 0 or vram >= 76_000:
            return HIGH_VRAM_DEFAULT_QUANT
        if vram >= 38_000:
            return A100_40G_DEFAULT_QUANT
        if vram >= 20_000:
            return L4_DEFAULT_QUANT
        return T4_DEFAULT_QUANT
    if raw in PINNED_QUANT_SPECS:
        return raw
    for canonical in PINNED_QUANT_SPECS:
        if canonical.lower() == low:
            return canonical
    if low in QUANT_ALIASES:
        return QUANT_ALIASES[low]
    return raw


def sidecars_for_quant(resolved_quant: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Return matching (vision_projector_spec, mtp_spec) for ``resolved_quant`` (None when unsupported/embedded)."""
    spec = PINNED_QUANT_SPECS.get(resolved_quant, {})
    family = spec.get("family", "ggml-org")
    mtp_key = spec.get("mtp_key", "ggml-org-Q8_0")
    mmproj = None if not spec.get("vision_supported", True) else VISION_PROJECTOR_SPECS.get(family, VISION_PROJECTOR_SPECS["ggml-org"])
    mtp = None if spec.get("embedded_mtp", False) else MTP_SPECS.get(mtp_key, MTP_SPECS["ggml-org-Q8_0"])
    return mmproj, mtp


def _aligned_max_context(vram_for_kv: float, cache_type: str, parallel: int, *, enable_mtp: bool) -> int:
    raw_tokens = int((max(0.0, vram_for_kv) * 1024.0 * 1024.0) / qwen4_kv_bytes_per_token(cache_type, parallel, enable_mtp=enable_mtp))
    aligned = (raw_tokens // CONTEXT_ALIGN) * CONTEXT_ALIGN
    return max(MIN_CONTEXT, min(MODEL_MAX_CONTEXT, aligned))


def plan_hardware_config(
    *,
    vram_mib: int,
    ram_mib: int,
    quant: str = DEFAULT_QUANT,
    requested_context: str | int | None = "auto",
    cache_type: str = "q8_0",
    requested_cpu_moe: str | int | None = "auto",
    enable_vision: bool = True,
    mtp: str | bool = DEFAULT_MTP_MODE,
    mtp_draft_max: int = DEFAULT_MTP_DRAFT_MAX,
    parallel: int = 1,
    batch: int = 512,
    ubatch: int = 128,
) -> dict[str, Any]:
    """Compute VRAM/RAM-safe quantization, 1M context, PLE residency, MTP draft, and `--n-cpu-moe` split."""
    ct = (cache_type or "q8_0").strip().lower()
    if ct not in SUPPORTED_CACHE_TYPES:
        raise ValueError(f"Unsupported cache_type {cache_type!r}; choose from {SUPPORTED_CACHE_TYPES}")
    mtp_mode = normalize_mtp_mode(mtp)
    if int(mtp_draft_max) < 1:
        raise ValueError("mtp_draft_max must be >= 1")

    explicit_ctx = parse_context_spec(requested_context)
    explicit_cpu_moe = parse_cpu_moe_spec(requested_cpu_moe)
    resolved_quant = resolve_quant_choice(quant, vram_mib)
    quant_auto = (quant or "auto").strip().lower() in ("", "auto")

    spec = PINNED_QUANT_SPECS.get(resolved_quant)
    trunk_mib = int(spec["trunk_mib"]) if spec else 35_858
    ple_mib = int(spec["ple_mib"]) if spec else 20_790
    moe_layer_mib = int(spec["moe_layer_mib"]) if spec else 816
    dense_floor_mib = max(0, trunk_mib - MODEL_NUM_LAYERS * moe_layer_mib)
    resolved_repo = str(spec["repo"]) if spec else DEFAULT_REPO
    embedded_mtp = bool(spec.get("embedded_mtp", False)) if spec else False
    vision_supported = bool(spec.get("vision_supported", True)) if spec else True
    effective_vision = bool(enable_vision and vision_supported)

    mmproj_spec, mtp_spec = sidecars_for_quant(resolved_quant)
    mmproj_mib = int(mmproj_spec["weights_mib"]) if (effective_vision and mmproj_spec is not None) else 0
    mtp_weights_mib = 0 if embedded_mtp else (int(mtp_spec["weights_mib"]) if mtp_spec is not None else 0)
    ple_in_ram = int(ram_mib) >= (ple_mib + SYSTEM_RAM_RESERVE_MIB + PLE_RAM_HEADROOM_MIB)

    if int(vram_mib) <= 0:
        mtp_enabled = mtp_mode == "on"
        target_ctx = explicit_ctx if explicit_ctx is not None else CPU_AUTO_CONTEXT
        kv_mib = estimate_kv_cache_mib(target_ctx, ct, parallel, enable_mtp=mtp_enabled)
        return {
            "mode": "cpu-only",
            "quant": resolved_quant,
            "quant_auto": quant_auto,
            "resolved_repo": resolved_repo,
            "gpu_layers": "0",
            "n_cpu_moe": 0,
            "ple_in_ram": bool(ple_in_ram),
            "context": int(target_ctx),
            "context_auto": explicit_ctx is None,
            "cache_type": ct,
            "parallel": int(parallel),
            "batch": int(batch),
            "ubatch": int(ubatch),
            "enable_vision": bool(effective_vision),
            "enable_mtp": bool(mtp_enabled),
            "embedded_mtp": bool(embedded_mtp),
            "mtp_mode": mtp_mode,
            "mtp_draft_max": int(mtp_draft_max),
            "vram_mib": 0,
            "ram_mib": int(ram_mib),
            "estimated_gpu_weights_mib": 0,
            "estimated_cpu_moe_mib": int(trunk_mib + mmproj_mib + (mtp_weights_mib if mtp_enabled else 0)),
            "estimated_ple_ram_mib": ple_mib,
            "kv_cache_mib": kv_mib,
            "estimated_vram_headroom_mib": 0.0,
        }

    if mtp_mode == "off":
        mtp_enabled = False
    elif mtp_mode == "on":
        mtp_enabled = True
    else:
        mtp_kv_room = (
            float(vram_mib)
            - (trunk_mib + mmproj_mib + mtp_weights_mib)
            - (FIXED_GPU_RUNTIME_RESERVE_MIB + MTP_CONTEXT_RESERVE_MIB)
            - SSM_RECURRENT_STATE_MIB * max(1, int(parallel))
        )
        mtp_enabled = int(vram_mib) >= MIN_MTP_AUTO_VRAM_MIB and mtp_kv_room >= MIN_MTP_AUTO_KV_BUDGET_MIB

    active_mtp_mib = mtp_weights_mib if mtp_enabled else 0
    base_gpu_mib = trunk_mib + mmproj_mib + active_mtp_mib
    runtime_reserve_mib = FIXED_GPU_RUNTIME_RESERVE_MIB + (MTP_CONTEXT_RESERVE_MIB if mtp_enabled else 0)

    if ple_in_ram:
        usable_ram_for_cpu_moe = max(0, int(ram_mib) - SYSTEM_RAM_RESERVE_MIB - ple_mib - PLE_RAM_HEADROOM_MIB)
    else:
        usable_ram_for_cpu_moe = max(0, int(ram_mib) - LOW_RAM_MMAP_RESERVE_MIB)
    max_cpu_moe_by_ram = min(MODEL_NUM_LAYERS, usable_ram_for_cpu_moe // max(1, moe_layer_mib))

    if explicit_ctx is not None:
        target_ctx = explicit_ctx
    elif int(vram_mib) >= 76_000:
        target_ctx = DEFAULT_CONTEXT
    elif int(vram_mib) >= 38_000:
        if explicit_cpu_moe is None:
            vram_for_kv = float(vram_mib) - base_gpu_mib - runtime_reserve_mib - SSM_RECURRENT_STATE_MIB * parallel
            target_ctx = _aligned_max_context(vram_for_kv, ct, parallel, enable_mtp=mtp_enabled)
        else:
            target_ctx = DEFAULT_CONTEXT
    elif int(vram_mib) >= 20_000:
        target_ctx = L4_AUTO_CONTEXT
    else:
        target_ctx = T4_AUTO_CONTEXT

    kv_mib = estimate_kv_cache_mib(target_ctx, ct, parallel, enable_mtp=mtp_enabled)

    if explicit_cpu_moe is not None:
        n_cpu_moe = explicit_cpu_moe
    else:
        required_vram = base_gpu_mib + kv_mib + runtime_reserve_mib
        deficit_mib = max(0.0, required_vram - float(vram_mib))
        needed_layers = int(math.ceil(deficit_mib / float(moe_layer_mib))) if deficit_mib > 0 else 0
        n_cpu_moe = min(MODEL_NUM_LAYERS, needed_layers)
        if n_cpu_moe > max_cpu_moe_by_ram and explicit_ctx is None:
            n_cpu_moe = max_cpu_moe_by_ram
            gpu_weights = max(dense_floor_mib, trunk_mib - n_cpu_moe * moe_layer_mib) + mmproj_mib + active_mtp_mib
            vram_for_kv = float(vram_mib) - gpu_weights - runtime_reserve_mib - SSM_RECURRENT_STATE_MIB * parallel
            target_ctx = _aligned_max_context(vram_for_kv, ct, parallel, enable_mtp=mtp_enabled)
            kv_mib = estimate_kv_cache_mib(target_ctx, ct, parallel, enable_mtp=mtp_enabled)

    cpu_moe_mib = n_cpu_moe * moe_layer_mib
    gpu_weights_mib = max(dense_floor_mib, trunk_mib - cpu_moe_mib) + mmproj_mib + active_mtp_mib
    free_vram_margin_mib = round(float(vram_mib) - gpu_weights_mib - kv_mib, 1)

    return {
        "mode": "full-gpu" if n_cpu_moe == 0 else f"hybrid-cpu-moe-{n_cpu_moe}",
        "quant": resolved_quant,
        "quant_auto": quant_auto,
        "resolved_repo": resolved_repo,
        "gpu_layers": "all",
        "n_cpu_moe": int(n_cpu_moe),
        "ple_in_ram": bool(ple_in_ram),
        "context": int(target_ctx),
        "context_auto": explicit_ctx is None,
        "cache_type": ct,
        "parallel": int(parallel),
        "batch": int(batch),
        "ubatch": int(ubatch),
        "enable_vision": bool(effective_vision),
        "enable_mtp": bool(mtp_enabled),
        "embedded_mtp": bool(embedded_mtp),
        "mtp_mode": mtp_mode,
        "mtp_draft_max": int(mtp_draft_max),
        "vram_mib": int(vram_mib),
        "ram_mib": int(ram_mib),
        "estimated_gpu_weights_mib": int(gpu_weights_mib),
        "estimated_cpu_moe_mib": int(cpu_moe_mib),
        "estimated_ple_ram_mib": ple_mib,
        "kv_cache_mib": kv_mib,
        "estimated_vram_headroom_mib": free_vram_margin_mib,
    }


def detect_host_ram_mib() -> int:
    """Read total system RAM (or cgroup memory.max cap when lower) in MiB."""
    total_bytes = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    total_bytes = int(parts[1]) * 1024
                break
    if total_bytes <= 0:
        try:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            if isinstance(pages, int) and isinstance(page_size, int) and pages > 0 and page_size > 0:
                total_bytes = pages * page_size
        except (AttributeError, ValueError, OSError):
            total_bytes = 0
    for cg_path in (Path("/sys/fs/cgroup/memory.max"), Path("/sys/fs/cgroup/memory/memory.limit_in_bytes")):
        if cg_path.is_file():
            raw = cg_path.read_text(encoding="utf-8", errors="replace").strip()
            if raw.isdigit():
                cg_val = int(raw)
                if 0 < cg_val < (1 << 50):
                    total_bytes = min(total_bytes, cg_val) if total_bytes > 0 else cg_val
    return total_bytes // (1024 * 1024)


def detect_gpu_info() -> dict[str, Any]:
    """Query primary NVIDIA GPU name, compute capability, CUDA arch token, and total VRAM in MiB."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,compute_cap,memory.total", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=15,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return {"present": False, "name": "cpu", "compute_cap": "", "cuda_arch": "", "vram_mib": 0}
    first = out.splitlines()[0] if out else ""
    parts = [p.strip() for p in first.split(",")]
    if len(parts) < 3:
        return {"present": False, "name": "cpu", "compute_cap": "", "cuda_arch": "", "vram_mib": 0}
    name, cap, mem_str = parts[0], parts[1], parts[2]
    cuda_arch = re.sub(r"[^0-9]", "", cap)
    try:
        vram_mib = int(float(mem_str))
    except ValueError:
        vram_mib = 0
    return {
        "present": vram_mib > 0 and bool(cuda_arch),
        "name": name,
        "compute_cap": cap,
        "cuda_arch": cuda_arch,
        "vram_mib": vram_mib,
    }


def default_cpu_threads() -> tuple[int, int]:
    cpus = os.cpu_count() or 8
    phys = max(4, cpus // 2)
    return (min(12, phys), min(16, max(8, cpus - 2)))


def build_server_args(
    *,
    server_bin: Path | str,
    model_path: Path | str,
    alias: str,
    port: int,
    key_file: Path | str,
    plan: dict[str, Any],
    projector_path: Path | str | None = None,
    mtp_path: Path | str | None = None,
    reasoning: str = "on",
    threads: int | None = None,
    threads_batch: int | None = None,
) -> list[str]:
    """Construct exact loopback `llama-server` CLI arguments for Qwen4-35B-A3B."""
    ple_in_ram = bool(plan.get("ple_in_ram", True))
    load_mode = "none" if ple_in_ram else "mmap"
    lazy_mode = "off" if ple_in_ram else "on"
    t_dec_default, t_bat_default = default_cpu_threads()
    t_dec = int(threads) if threads is not None else t_dec_default
    t_bat = int(threads_batch) if threads_batch is not None else t_bat_default

    args = [
        str(server_bin),
        "-m", str(model_path),
        "--alias", str(alias),
        "--host", "127.0.0.1",
        "--port", str(int(port)),
        "-ngl", str(plan["gpu_layers"]),
        "--fit", "off",
        "-c", str(int(plan["context"])),
        "-np", str(int(plan["parallel"])),
        "--load-mode", load_mode,
        "--lazy-mode", lazy_mode,
        "--override-tensor", "per_layer_token_embd.weight=CPU",
        "-t", str(t_dec),
        "-tb", str(t_bat),
        "-ctk", str(plan["cache_type"]),
        "-ctv", str(plan["cache_type"]),
        "-fa", "on",
        "-b", str(int(plan["batch"])),
        "-ub", str(int(plan["ubatch"])),
        "--jinja",
        "--temp", "1.0",
        "--top-p", "0.95",
        "--top-k", "20",
        "--min-p", "0.0",
        "--api-key-file", str(key_file),
        "--no-context-shift",
        "--ctx-checkpoints", "32",
        "--cache-ram", "16384" if ple_in_ram else "4096",
    ]
    if ple_in_ram:
        args += ["--no-host"]
    if int(plan.get("n_cpu_moe") or 0) > 0:
        args += ["--n-cpu-moe", str(int(plan["n_cpu_moe"]))]
    if projector_path is not None and plan.get("enable_vision", True):
        args += ["--mmproj", str(projector_path)]
    if plan.get("enable_mtp", False):
        if plan.get("embedded_mtp", False):
            args += [
                "--spec-type", "draft-mtp",
                "--spec-draft-n-max", str(int(plan.get("mtp_draft_max", DEFAULT_MTP_DRAFT_MAX))),
            ]
        elif mtp_path is not None:
            args += [
                "-md", str(mtp_path),
                "--spec-type", "draft-mtp",
                "-ngld", str(plan["gpu_layers"]),
                "-ctkd", str(plan["cache_type"]),
                "-ctvd", str(plan["cache_type"]),
                "--spec-draft-n-max", str(int(plan.get("mtp_draft_max", DEFAULT_MTP_DRAFT_MAX))),
            ]
    reasoning_mode = (reasoning or "").strip().lower()
    if reasoning_mode in REASONING_MODES:
        args += ["--reasoning", reasoning_mode]
    return args


def looks_like_oom(log_tail: str) -> bool:
    lower = (log_tail or "").lower()
    return any(pat in lower for pat in _OOM_PATTERNS)


def write_json_atomic(path: Path, value: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        while chunk := handle.read(16 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def evict_gguf_page_cache(model_dir: Path, log: Callable[[str], None] | None = None) -> int:
    """Advise Linux kernel (`POSIX_FADV_DONTNEED`) to drop GGUF file page cache after host-RAM load."""
    fadvise = getattr(os, "posix_fadvise", None)
    dontneed = getattr(os, "POSIX_FADV_DONTNEED", None)
    if fadvise is None or dontneed is None or not Path(model_dir).is_dir():
        return 0
    evicted = 0
    for gguf in sorted(Path(model_dir).rglob("*.gguf")):
        if gguf.is_symlink() or not gguf.is_file():
            continue
        try:
            size = gguf.stat().st_size
            fd = os.open(str(gguf), os.O_RDONLY)
            try:
                fadvise(fd, 0, 0, dontneed)
            finally:
                os.close(fd)
            evicted += size
        except OSError:
            continue
    if log is not None and evicted > 0:
        log(f"Released GGUF OS page cache hint across {evicted / (1024**3):.1f} GiB after host-RAM load")
    return evicted


def _snapshot_env(env: dict[str, str] | None = None) -> dict[str, str]:
    with _ENV_SPAWN_LOCK:
        return dict(env) if env is not None else dict(os.environ)


def _cmd_out(command: list[str], **kwargs: Any) -> str:
    explicit_env = kwargs.pop("env", None)
    for attempt in range(3):
        spawn_env = _snapshot_env(explicit_env)
        try:
            return subprocess.check_output(
                command,
                text=True,
                stderr=subprocess.STDOUT,
                env=spawn_env,
                **kwargs,
            ).strip()
        except OSError as err:
            if err.errno == errno.EFAULT and attempt < 2:
                time.sleep(0.05 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Unreachable _cmd_out exhaustion for {command!r}")


def _run_logged(command: list[str], log_file: Path, env: dict[str, str] | None = None) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    res: subprocess.CompletedProcess[Any] | None = None
    for attempt in range(3):
        spawn_env = _snapshot_env(env)
        try:
            with log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"\n$ {' '.join(str(x) for x in command)}\n")
                handle.flush()
                res = subprocess.run(command, stdout=handle, stderr=subprocess.STDOUT, env=spawn_env)
            break
        except OSError as err:
            if err.errno == errno.EFAULT and attempt < 2:
                time.sleep(0.05 * (attempt + 1))
                continue
            raise
    assert res is not None
    if res.returncode != 0:
        tail = "".join(log_file.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)[-40:])
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(command[:4])}\n{tail}")


_HEX40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_REQUIRED_SERVER_FLAGS = (
    "--api-key-file",
    "--ctx-checkpoints",
    "--lazy-mode",
    "--load-mode",
    "--n-cpu-moe",
    "--override-tensor",
    "--reasoning",
    "--spec-type",
    "--spec-draft-n-max",
)


def _resolve_llama_commit(llama_repo: str, llama_commit: str) -> str:
    raw = (llama_commit or "").strip()
    if _HEX40_RE.fullmatch(raw):
        return raw.lower()
    try:
        if not raw or raw.upper() == "HEAD":
            out = _cmd_out(["git", "ls-remote", llama_repo, "HEAD"], timeout=30)
            return out.splitlines()[0].split()[0].lower()
        clean = raw.removeprefix("refs/tags/").removeprefix("refs/heads/")
        out = _cmd_out(
            [
                "git", "ls-remote", llama_repo,
                f"refs/tags/{clean}^{{}}",
                f"refs/tags/{clean}",
                f"refs/heads/{clean}",
            ],
            timeout=30,
        )
        refs: dict[str, str] = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                refs[parts[1]] = parts[0].lower()
        for candidate in (f"refs/tags/{clean}^{{}}", f"refs/tags/{clean}", f"refs/heads/{clean}"):
            if candidate in refs:
                return refs[candidate]
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    return raw


def _stage_runtime_bins(build_dir: Path, bin_dir: Path) -> None:
    shutil.rmtree(bin_dir, ignore_errors=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    build_bin = build_dir / "bin"
    if build_bin.is_dir():
        shutil.copytree(build_bin, bin_dir, dirs_exist_ok=True, symlinks=True)

    for lib_candidate in sorted(build_dir.rglob("*.so*")):
        dest = bin_dir / lib_candidate.name
        if dest.exists() or dest.is_symlink():
            continue
        if not lib_candidate.is_symlink() and lib_candidate.is_file():
            shutil.copy2(lib_candidate, dest)

    for lib_candidate in sorted(build_dir.rglob("*.so*")):
        dest = bin_dir / lib_candidate.name
        if dest.exists() or dest.is_symlink() or not lib_candidate.is_symlink():
            continue
        resolved = lib_candidate.resolve()
        if resolved.is_file():
            sibling = bin_dir / resolved.name
            if sibling.is_file() and not sibling.is_symlink():
                dest.symlink_to(resolved.name)
            else:
                shutil.copy2(resolved, dest)

    bin_real = bin_dir.resolve()
    for entry in sorted(bin_dir.iterdir()):
        if not entry.is_symlink():
            continue
        resolved = entry.resolve()
        if not resolved.exists():
            entry.unlink()
            continue
        if resolved.parent == bin_real:
            target_name = resolved.name
            if os.readlink(entry) != target_name:
                entry.unlink()
                entry.symlink_to(target_name)
        elif resolved.is_file():
            sibling = bin_dir / resolved.name
            entry.unlink()
            if sibling.is_file() and not sibling.is_symlink():
                entry.symlink_to(resolved.name)
            else:
                shutil.copy2(resolved, entry)
        else:
            entry.unlink()


def _restore_valid_bin(bin_dir: Path, env: dict[str, str], require_cuda: bool = True) -> bool:
    server = bin_dir / "llama-server"
    if not server.is_file():
        return False
    try:
        server.chmod(0o755)
        _cmd_out([str(server), "--version"], env=env, timeout=20)
        if require_cuda:
            devices = _cmd_out([str(server), "--list-devices"], env=env, timeout=20)
            if "CUDA" not in devices:
                return False
        help_text = _cmd_out([str(server), "--help"], env=env, timeout=20)
        return all(flag in help_text for flag in _REQUIRED_SERVER_FLAGS)
    except (OSError, subprocess.SubprocessError):
        return False


def prepare_llama_runtime(
    *,
    work_dir: Path,
    cache_root: Path,
    llama_repo: str = DEFAULT_LLAMA_REPO,
    llama_commit: str = DEFAULT_LLAMA_COMMIT,
    gpu_info: dict[str, Any] | None = None,
    log: Callable[[str], None] = print,
) -> tuple[Path, dict[str, str], str]:
    """Build or restore cached `llama-server` for the current GPU architecture and pinned `llama_commit`."""
    gpu = gpu_info or detect_gpu_info()
    commit = _resolve_llama_commit(llama_repo, llama_commit)
    require_cuda = bool(gpu.get("present") and gpu.get("cuda_arch"))
    cuda_arch = str(gpu["cuda_arch"]) if require_cuda else "cpu"
    nvcc_ver = _cmd_out(["nvcc", "--version"], timeout=30) if (require_cuda and shutil.which("nvcc")) else "no-nvcc"
    os_rel = Path("/etc/os-release").read_text(encoding="utf-8", errors="replace") if Path("/etc/os-release").is_file() else ""
    signature = {
        "llama_commit": commit,
        "cuda_arch": cuda_arch,
        "cuda": nvcc_ver,
        "os_release": os_rel,
        "arch": platform.machine(),
        "glibc": list(platform.libc_ver()),
        "ggml_native": False,
        "targets": ["llama-server"],
    }
    key = hashlib.sha256(json.dumps(signature, sort_keys=True).encode("utf-8")).hexdigest()[:20]
    cache_dir = Path(cache_root) / f"sm{cuda_arch}-{key}"
    cache_dir.mkdir(parents=True, exist_ok=True)

    bin_dir = Path(work_dir) / "runtime" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    env = _snapshot_env()
    env["LD_LIBRARY_PATH"] = f"{bin_dir}:{env.get('LD_LIBRARY_PATH', '')}".rstrip(":")
    local_manifest = Path(work_dir) / "runtime-manifest.json"

    if any(bin_dir.iterdir()):
        try:
            cached_sig = json.loads(local_manifest.read_text(encoding="utf-8")) if local_manifest.is_file() else None
        except (OSError, ValueError):
            cached_sig = None
        if cached_sig != signature:
            shutil.rmtree(bin_dir, ignore_errors=True)
            bin_dir.mkdir(parents=True, exist_ok=True)

    archive = cache_dir / "runtime.tar"
    checksum = cache_dir / "runtime.sha256"
    if not _restore_valid_bin(bin_dir, env, require_cuda=require_cuda) and archive.is_file() and checksum.is_file():
        log(f"Restoring cached llama.cpp runtime ({commit[:10]}) from Drive: {cache_dir}")
        local_tar = Path(work_dir) / "runtime.tar"
        try:
            shutil.copyfile(archive, local_tar)
            expected_sha = checksum.read_text(encoding="utf-8").strip().split()[0].lower()
            if digest_file(local_tar) == expected_sha:
                shutil.rmtree(bin_dir, ignore_errors=True)
                bin_dir.mkdir(parents=True, exist_ok=True)
                with tarfile.open(local_tar) as bundle:
                    bundle.extractall(Path(work_dir) / "runtime", filter="data")
            else:
                log("Warning: Drive build cache checksum mismatch; rebuilding from source")
        except (OSError, tarfile.TarError, ValueError, IndexError) as err:
            log(f"Warning: Drive build cache restore failed ({type(err).__name__}: {err}); rebuilding from source")
            shutil.rmtree(bin_dir, ignore_errors=True)
            bin_dir.mkdir(parents=True, exist_ok=True)
        finally:
            local_tar.unlink(missing_ok=True)

    if not _restore_valid_bin(bin_dir, env, require_cuda=require_cuda):
        build_log = Path(work_dir) / "build.log"
        target_desc = f"CUDA sm_{cuda_arch}" if require_cuda else "CPU"
        log(f"Building llama.cpp ({commit[:10]}) for {target_desc} (log: {build_log})...")
        source = Path(work_dir) / "llama.cpp-src"
        shutil.rmtree(source, ignore_errors=True)
        _run_logged(["git", "clone", "--no-checkout", "--filter=blob:none", llama_repo, str(source)], build_log)
        _run_logged(["git", "-C", str(source), "fetch", "--depth", "1", "origin", commit], build_log)
        _run_logged(["git", "-C", str(source), "checkout", "--detach", "FETCH_HEAD"], build_log)
        cmake_args = [
            "cmake", "-S", str(source), "-B", str(source / "build"),
            f"-DGGML_CUDA={'ON' if require_cuda else 'OFF'}",
            "-DGGML_NATIVE=OFF",
            "-DCMAKE_BUILD_TYPE=Release",
            "-DLLAMA_OPENSSL=OFF",
            "-DLLAMA_BUILD_TESTS=OFF",
            "-DLLAMA_BUILD_EXAMPLES=OFF",
        ]
        if require_cuda:
            cmake_args.append(f"-DCMAKE_CUDA_ARCHITECTURES={cuda_arch}")
        _run_logged(cmake_args, build_log)
        _run_logged(
            ["cmake", "--build", str(source / "build"), "--config", "Release", "--target", "llama-server",
             "-j", str(min(12, os.cpu_count() or 4))],
            build_log,
        )
        _stage_runtime_bins(source / "build", bin_dir)
        shutil.rmtree(source, ignore_errors=True)
        if not _restore_valid_bin(bin_dir, env, require_cuda=require_cuda):
            raise RuntimeError("Built llama-server failed validation or did not detect CUDA")
        local_tar = Path(work_dir) / "runtime.tar"
        try:
            with tarfile.open(local_tar, "w", dereference=False) as bundle:
                bundle.add(bin_dir, arcname="bin")
            sha = digest_file(local_tar)
            partial = cache_dir / f"runtime.tar.{os.getpid()}.partial"
            shutil.copyfile(local_tar, partial)
            partial.replace(archive)
            checksum.write_text(sha + "\n", encoding="utf-8")
            write_json_atomic(cache_dir / "manifest.json", signature)
            log(f"Cached compiled llama.cpp runtime on Drive: {cache_dir}")
        except OSError as err:
            log(f"Runtime Drive cache save warning (non-fatal): {err}")
        finally:
            local_tar.unlink(missing_ok=True)

    write_json_atomic(local_manifest, signature)
    return bin_dir, env, commit


def _hf_client(work_dir: Path) -> tuple[Any, Any]:
    with _ENV_SPAWN_LOCK:
        os.environ["HF_XET_CHUNK_CACHE_SIZE_BYTES"] = "0"
        os.environ.setdefault("HF_XET_HIGH_PERFORMANCE", "1")
        os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    try:
        import hf_xet  # noqa: F401
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:
        _run_logged(
            [sys.executable, "-m", "pip", "install", "-q", "-U", "huggingface_hub", "hf_xet"],
            Path(work_dir) / "download.log",
        )
        from huggingface_hub import HfApi, hf_hub_download
    return HfApi, hf_hub_download


def _xet_available() -> bool:
    try:
        import hf_xet  # noqa: F401
    except ImportError:
        return False
    return True


def _cleanup_hf_scratch(local_dir: Path) -> None:
    shutil.rmtree(local_dir / ".cache", ignore_errors=True)
    for p in ("/root/.cache/huggingface/xet", "/root/.cache/huggingface/hub"):
        shutil.rmtree(p, ignore_errors=True)


def _valid_file(path: Path, item: dict[str, Any], *, check_sha256: bool = True) -> bool:
    if not path.is_file():
        return False
    expected_size = int(item.get("size") or 0)
    if expected_size > 0 and path.stat().st_size != expected_size:
        return False
    if not check_sha256:
        return True
    expected_sha = (item.get("sha256") or "").strip().lower()
    return (not expected_sha) or (digest_file(path) == expected_sha)


def _stage_file(
    *,
    item: dict[str, Any],
    repo: str,
    revision: str,
    local_dir: Path,
    drive_backup_root: Path | None,
    download_fn: Any,
    log: Callable[[str], None],
) -> Path:
    target = local_dir / item["name"]
    target.parent.mkdir(parents=True, exist_ok=True)
    strict_env = os.environ.get("CT_QWEN4_VERIFY_SHA256", "0") == "1"
    if _valid_file(target, item, check_sha256=False) and (not strict_env or _valid_file(target, item, check_sha256=True)):
        log(f"Reusing local SSD file: {item['name']} ({int(item.get('size') or 0) / 1e9:.2f} GB)")
        return target

    if download_fn is not None:
        file_tag = hashlib.sha256(item["name"].encode("utf-8")).hexdigest()[:12]
        scratch_dir = local_dir / f".hf-stage-{os.getpid()}-{file_tag}"
        shutil.rmtree(scratch_dir, ignore_errors=True)
        scratch_dir.mkdir(parents=True, exist_ok=True)
        try:
            log(f"Downloading {repo}/{item['name']} ({int(item.get('size') or 0) / 1e9:.2f} GB) -> local NVMe SSD...")
            with _ENV_SPAWN_LOCK:
                os.environ["HF_XET_CHUNK_CACHE_SIZE_BYTES"] = "0"
            downloaded = Path(
                download_fn(
                    repo_id=repo,
                    filename=item["name"],
                    revision=revision,
                    local_dir=str(scratch_dir),
                )
            )
            strict_sha = strict_env or not _xet_available()
            if not _valid_file(downloaded, item, check_sha256=strict_sha):
                downloaded.unlink(missing_ok=True)
                raise RuntimeError(f"Downloaded GGUF size/SHA256 mismatch: {item['name']}")
            target.parent.mkdir(parents=True, exist_ok=True)
            downloaded.replace(target)
            mode_label = "SHA256" if strict_sha else "xet Merkle + size"
            log(f"Verified {mode_label} ({int(item.get('size') or 0) / 1e9:.2f} GB): {target.name}")
            return target
        except Exception as err:
            err_text = f"{type(err).__name__}: {err}"
            if any(tok in err_text.lower() for tok in ("401", "403", "gated", "unauthorized", "access")):
                log(
                    f"HF download failed for {repo}/{item['name']} ({err_text}). "
                    "If this repository is gated, accept its terms on Hugging Face and pass `--hf-token` (or set HF_TOKEN)."
                )
            else:
                log(f"HF download failed for {item['name']} ({err_text}); checking Drive backup...")
        finally:
            shutil.rmtree(scratch_dir, ignore_errors=True)

    if drive_backup_root is not None:
        backup = Path(drive_backup_root) / repo / item["name"]
        if backup.is_file() and (int(item.get("size") or 0) <= 0 or backup.stat().st_size == int(item["size"])):
            log(f"Copying Drive backup -> local SSD: {item['name']}")
            partial = target.with_suffix(".gguf.drive.partial")
            h = hashlib.sha256()
            with backup.open("rb") as src, partial.open("wb") as dst:
                while chunk := src.read(16 * 1024 * 1024):
                    dst.write(chunk)
                    h.update(chunk)
            expected_sha = (item.get("sha256") or "").strip().lower()
            if expected_sha and h.hexdigest() != expected_sha:
                partial.unlink(missing_ok=True)
                raise RuntimeError(f"Drive backup SHA256 mismatch for {backup}")
            partial.replace(target)
            return target

    raise RuntimeError(f"Failed to stage {item['name']} from Hugging Face or Drive backup")


def stage_model_and_sidecars(
    *,
    repo: str,
    quant: str,
    enable_vision: bool,
    enable_mtp: bool,
    work_dir: Path,
    drive_backup_root: Path | None = None,
    log: Callable[[str], None] = print,
) -> tuple[Path, Path | None, Path | None]:
    """Download Qwen4-35B-A3B GGUF shard(s), optional BF16 mmproj, and optional MTP sidecar onto local SSD."""
    resolved = resolve_quant_choice(quant, 0)
    model_spec = PINNED_QUANT_SPECS.get(resolved)
    revision = DEFAULT_REVISION

    if model_spec is None:
        HfApi, hf_download = _hf_client(work_dir)
        api = HfApi()
        tree = list(api.list_repo_tree(repo, repo_type="model", recursive=True))
        ggufs = [item for item in tree if getattr(item, "path", "").endswith(".gguf")]
        matched = sorted(
            (
                g for g in ggufs
                if resolved.lower() in g.path.lower()
                and "mmproj" not in g.path.lower()
                and "mtp" not in g.path.lower()
                and "imatrix" not in g.path.lower()
            ),
            key=lambda g: g.path,
        )
        if not matched:
            raise RuntimeError(f"Could not find GGUF matching quant {quant!r} in {repo}")
        files = []
        for g in matched:
            lfs = getattr(g, "lfs", None)
            sha = lfs.get("sha256", "") if isinstance(lfs, dict) else ""
            files.append(_file(g.path, int(getattr(g, "size", 0) or 0), sha))
        model_repo = repo
        revision = "main"
    else:
        _hf_api, hf_download = _hf_client(work_dir)
        model_repo = str(model_spec["repo"])
        revision = str(model_spec["revision"])
        files = list(model_spec["files"])

    local_dir = Path(work_dir) / "models" / model_repo.replace("/", "__")
    local_dir.mkdir(parents=True, exist_ok=True)
    mmproj_spec, mtp_spec = sidecars_for_quant(resolved)

    jobs: list[tuple[str, str, str, dict[str, Any]]] = []
    for idx, fspec in enumerate(sorted(files, key=lambda x: x["name"])):
        jobs.append((f"model-{idx}", model_repo, revision, fspec))
    if enable_vision and mmproj_spec is not None:
        jobs.append(("mmproj", str(mmproj_spec["repo"]), str(mmproj_spec["revision"]), mmproj_spec))
    if enable_mtp and mtp_spec is not None:
        jobs.append(("mtp", str(mtp_spec["repo"]), str(mtp_spec["revision"]), mtp_spec))

    results: dict[str, Path] = {}
    with ThreadPoolExecutor(max_workers=min(4, max(1, len(jobs)))) as pool:
        futs = {
            tag: pool.submit(
                _stage_file,
                item=item_spec,
                repo=item_repo,
                revision=item_rev,
                local_dir=local_dir,
                drive_backup_root=drive_backup_root,
                download_fn=hf_download,
                log=log,
            )
            for tag, item_repo, item_rev, item_spec in jobs
        }
        for tag, fut in futs.items():
            results[tag] = fut.result()

    _cleanup_hf_scratch(local_dir)
    return results["model-0"], results.get("mmproj"), results.get("mtp")
