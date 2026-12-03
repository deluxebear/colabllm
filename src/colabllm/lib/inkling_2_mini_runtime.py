"""Hardware-adaptive 1M-context planning, GGUF + DSpark sidecar staging, and llama.cpp runtime helpers for Inkling-2-Mini.

Targets `huihui-ai/Huihui-Inkling-2-Mini-abliterated-GGUF` (Apache 2.0, 26.4B Looped MoE with
24 physical -> 48 logical layers across 3 core loop passes, native 1,048,576 1M context window,
`mmproj-BF16.gguf` multimodal vision projector, and native DSpark Markov-head speculative draft sidecar)
served via `llama-server` (`4c0ad42e6886` / `b12948`) with native `--api-key-file` Bearer authentication.

Imported both locally (`src/colabllm/services/inkling-2-mini.py` CLI `plan` / validation / unit tests, stdlib only)
and inside the generated Colab notebook (`src/colabllm/services/inkling-2-mini.ipynb`).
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

DEFAULT_REPO = "huihui-ai/Huihui-Inkling-2-Mini-abliterated-GGUF"
DEFAULT_REVISION = "6d8e0e402357e249dca44ff401f6aac1a0bda256"

DEFAULT_QUANT = "auto"
L4_DEFAULT_QUANT = "unsloth-UD-IQ4_XS"
T4_DEFAULT_QUANT = "GSQ-RCO-IQ3_XXS"
A100_40G_DEFAULT_QUANT = "unsloth-UD-Q4_K_XL"
HIGH_VRAM_DEFAULT_QUANT = "unsloth-UD-Q8_K_XL"

DSPARK_MODES = ("auto", "on", "off")
DEFAULT_DSPARK_MODE = "auto"
DEFAULT_DSPARK_DRAFT_MAX = 7
DEFAULT_DSPARK_P_MIN = 0.0
MIN_DSPARK_AUTO_KV_BUDGET_MIB = 2_048

DEFAULT_ALIAS = "inkling-2-mini"
DEFAULT_LLAMA_REPO = "https://github.com/ggml-org/llama.cpp.git"
DEFAULT_LLAMA_VERSION = "b12948"
# ggml-org/llama.cpp master @ b12948+ (inkling2_loop + #32218 draft-dspark + Inkling2 fused CUDA kernels)
DEFAULT_LLAMA_COMMIT = "4c0ad42e6886b748ca8f5892f59312b65076de2e"

NATIVE_ORIG_CONTEXT = 1_048_576
DEFAULT_CONTEXT = 1_048_576
MODEL_MAX_CONTEXT = 1_048_576
CPU_AUTO_CONTEXT = 32_768
MIN_CONTEXT = 16_384
CONTEXT_ALIGN = 16_384

# Architecture from thinkingmachines/Inkling-2-Mini/config.json & src/models/inkling2-loop.cpp:
#   - 24 physical decoder layers -> 48 logical slots (core_start=6, core_end=18, num_passes=3)
#   - Global full-attention layers occur every 6 physical layers (indices 5, 11, 17, 23);
#     expanding core [6, 18) across 3 passes produces 8 global full-attn slots + 40 SWA (1024) slots
#   - Global slot: 8 KV heads * 128 head_dim * 2 (K+V) = 2,048 elems/token -> 16,384 elems/token total
#   - DSpark draft (mtp_config): 3 layers (2 SWA 1024 + 1 global full-attn -> +2,048 elems/token)
PHYSICAL_NUM_LAYERS = 24
LOGICAL_NUM_LAYERS = 48
GLOBAL_ATTN_SLOTS = 8
SWA_ATTN_SLOTS = 40
SWA_WINDOW_SIZE = 1024
ATTN_KV_HEADS = 8
ATTN_HEAD_DIM = 128
DSPARK_GLOBAL_ATTN_SLOTS = 1

FIXED_GPU_RUNTIME_RESERVE_MIB = 2_560  # CUDA context + FlashAttn workspace + inkling2 ViT activations

SUPPORTED_CACHE_TYPES = ("q8_0", "f16", "q4_0")
REASONING_MODES = ("on", "off", "auto")


def _spec(repo: str, revision: str, filename: str, size: int, sha256: str, family: str) -> dict[str, Any]:
    return {
        "repo": repo,
        "revision": revision,
        "name": filename,
        "size": size,
        "sha256": sha256,
        "family": family,
        "weights_mib": int(math.ceil(size / (1024 * 1024))),
    }


PINNED_QUANT_SPECS: dict[str, dict[str, Any]] = {
    "unsloth-UD-Q8_K_XL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-Q8_K_XL.gguf",
        22_867_453_024, "c79fbe6b87ba48c7bc7fe870e3a39b9dc8fccfbf5a3534ad2944ce8bada282c7", "unsloth",
    ),
    "unsloth-UD-Q4_K_XL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-Q4_K_XL.gguf",
        17_629_760_864, "b789fe6e1c6e00fd8976499b8215f353236c584a32620fbcb3014c52e6b9e249", "unsloth",
    ),
    "unsloth-UD-Q4_K_M": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-Q4_K_M.gguf",
        16_610_544_736, "f211c80c43c5ea936aa6462e8240cc5840b6cc826e77b9fe8f67df5f26362768", "unsloth",
    ),
    "unsloth-UD-IQ4_XS": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-IQ4_XS.gguf",
        15_733_756_640, "d21e142e021b0ee2bab286b5aa2c2394e7363f13face3aa591d856370febba92", "unsloth",
    ),
    "unsloth-UD-Q3_K_XL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-Q3_K_XL.gguf",
        13_631_779_424, "76ec89c0a8655ebad07c4a3bd2f952723d26d088656a407d873ef2350b320d69", "unsloth",
    ),
    "unsloth-UD-IQ3_XXS": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-IQ3_XXS.gguf",
        11_663_310_912, "d77459db0764d4f6b5e9362328ecaa4e2224983bb95898d605f4ad0f0d49cbda", "unsloth",
    ),
    "unsloth-UD-Q2_K_XL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-Q2_K_XL.gguf",
        9_138_716_736, "6dfb9047e85085546bd172f7b531c17441b9ab1cfb972a4561f45652ee817410", "unsloth",
    ),
    "unsloth-UD-IQ2_XXS": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-IQ2_XXS.gguf",
        8_486_237_760, "46401980febb6331fa081ec31f061dbb03c90a31bd9b6e913fe0bcd89984ba61", "unsloth",
    ),
    "unsloth-UD-IQ1_M": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-IQ1_M.gguf",
        8_024_442_432, "caeb1dbdcfd38a09ef93f902ba774d7c4d07b8cc99c11138b57b44f8fa7fbf6e", "unsloth",
    ),
    "unsloth-UD-IQ1_S": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/Inkling-2-Mini-UD-IQ1_S.gguf",
        7_764_293_184, "b5eb38b177c2d0b63cc69f83cdc85a192c0f51a4e65e15d9c9573681480df187", "unsloth",
    ),
    "GSQ-RCO-IQ3_S": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/Huihui-Inkling-2-Mini-abliterated-GSQ-RCO-IQ3_S.gguf",
        11_432_116_480, "2c687e58494b6822d64a5b0a02b41e5e65a8e251aa6356f9122677cd8430c28a", "GSQ-RCO",
    ),
    "GSQ-RCO-IQ3_XXS": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/Huihui-Inkling-2-Mini-abliterated-GSQ-RCO-IQ3_XXS.gguf",
        10_619_762_944, "3c1e1380cde6d479a6e19c8aa4a4f746da6630ebf95bf1460095eb5e15d9c235", "GSQ-RCO",
    ),
    "GSQ-RCO-Q2_K_XL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/Huihui-Inkling-2-Mini-abliterated-GSQ-RCO-Q2_K_XL.gguf",
        9_804_073_216, "a3f33e949e3d37209de2778ff2f51743432ac8fc6d5d665376f145ebd7443aee", "GSQ-RCO",
    ),
    "GSQ-RCO-IQ2_S": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/Huihui-Inkling-2-Mini-abliterated-GSQ-RCO-IQ2_S.gguf",
        8_990_185_216, "aa16970dc0e38fc7acea4fff442e1b956c3e291af97176c06bfb1220cd8eb215", "GSQ-RCO",
    ),
    "ggml-org-Q8_0": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "ggml-org/Huihui-Inkling-2-Mini-abliterated-Q8_0.gguf",
        27_820_099_392, "4cb9101573a2d800fad96bf21db29c3d851fc0017674c753b9c4cb8d8288a37a", "ggml-org",
    ),
    "ggml-org-IQ4_NL": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "ggml-org/Huihui-Inkling-2-Mini-abliterated-IQ4_NL.gguf",
        17_627_940_896, "a4a64857b9e4ae2519de6c8349b162894b9b623c35453399f729818602b13ec3", "ggml-org",
    ),
    "ggml-org-NVFP4": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "ggml-org/Huihui-Inkling-2-Mini-abliterated-NVFP4.gguf",
        17_627_963_616, "0f5239fa3499da51ecd8f19ddca108b8ca789cb86c32cb78d1e1a6e1f37daf1c", "ggml-org",
    ),
    "ggml-org-BF16": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "ggml-org/Huihui-Inkling-2-Mini-abliterated-BF16.gguf",
        52_226_509_632, "c1c0c021728b1ec839d40fdbd397216da112c6d29caa57479d371cbebbda7b3d", "ggml-org",
    ),
}

QUANT_ALIASES: dict[str, str] = {
    "ud-q8_k_xl": "unsloth-UD-Q8_K_XL",
    "ud-q4_k_xl": "unsloth-UD-Q4_K_XL",
    "ud-q4_k_m": "unsloth-UD-Q4_K_M",
    "ud-iq4_xs": "unsloth-UD-IQ4_XS",
    "ud-q3_k_xl": "unsloth-UD-Q3_K_XL",
    "ud-iq3_xxs": "unsloth-UD-IQ3_XXS",
    "ud-q2_k_xl": "unsloth-UD-Q2_K_XL",
    "ud-iq2_xxs": "unsloth-UD-IQ2_XXS",
    "ud-iq1_m": "unsloth-UD-IQ1_M",
    "ud-iq1_s": "unsloth-UD-IQ1_S",
    "iq3_s": "GSQ-RCO-IQ3_S",
    "iq3_xxs": "GSQ-RCO-IQ3_XXS",
    "q2_k_xl": "GSQ-RCO-Q2_K_XL",
    "iq2_s": "GSQ-RCO-IQ2_S",
    "q8_0": "ggml-org-Q8_0",
    "iq4_nl": "ggml-org-IQ4_NL",
    "nvfp4": "ggml-org-NVFP4",
    "bf16": "ggml-org-BF16",
}

VISION_PROJECTOR_SPECS: dict[str, dict[str, Any]] = {
    "unsloth": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/mmproj-BF16.gguf",
        641_805_760, "2c165c78790e78a3f45a2d1e9e931083e52ee69d45ff2a0dc9c281fdf1a666e7", "unsloth",
    ),
    "GSQ-RCO": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/mmproj-Inkling-2-Mini-BF16.gguf",
        641_806_176, "4f8608d079a581c585b502b456630d935066e2382c53aa4b2aef0a231505b4ba", "GSQ-RCO",
    ),
    "ggml-org": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "ggml-org/mmproj-Inkling-2-Mini-BF16.gguf",
        641_805_984, "e914997fe07fb2066bfdce855ec7275c15bc2b624e5423149f1027839593d9cb", "ggml-org",
    ),
}

DSPARK_SPECS: dict[str, dict[str, Any]] = {
    "unsloth": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "unsloth/dspark-Inkling-2-Mini-Q8_0.gguf",
        503_889_952, "3da00cf7c31bbe5662b3c0d373ecf782d74d32ef43990acc158ce60c2add72e0", "unsloth",
    ),
    "GSQ-RCO": _spec(
        DEFAULT_REPO, DEFAULT_REVISION,
        "GSQ-RCO/dspark-Inkling-2-Mini-BF16.gguf",
        749_372_160, "04bc541efc0d0f2088838d827f38df2c22fcfea74aa860eb0d8d4153993f18ae", "GSQ-RCO",
    ),
}

_OOM_PATTERNS = (
    "out of memory",
    "cuda_malloc failed",
    "cudamalloc failed",
    "failed to allocate",
    "ggml_gallocr_reserve_n: failed to allocate",
    "unable to allocate cuda",
    "insufficient memory",
)


def _ggml_bytes_per_elem(cache_type: str) -> float:
    ct = (cache_type or "q8_0").strip().lower()
    if ct in ("f16", "bf16"):
        return 2.0
    if ct == "q8_0":
        return 34.0 / 32.0
    if ct in ("q4_0", "q4_1", "iq4_nl"):
        return 18.0 / 32.0
    raise ValueError(f"Unsupported KV cache type {cache_type!r}; choose from {SUPPORTED_CACHE_TYPES}")


def inkling2_kv_bytes_per_token(
    cache_type: str = "q8_0",
    parallel: int = 1,
    *,
    enable_dspark: bool = True,
) -> float:
    """Per-token GPU KV cache bytes across Inkling-2-Mini's global full-attention layers (+ optional DSpark global layer)."""
    bpe = _ggml_bytes_per_elem(cache_type)
    global_layers = GLOBAL_ATTN_SLOTS + (DSPARK_GLOBAL_ATTN_SLOTS if enable_dspark else 0)
    elems_per_token = global_layers * 2 * ATTN_KV_HEADS * ATTN_HEAD_DIM
    return float(elems_per_token) * bpe * max(1, int(parallel))


def estimate_swa_kv_mib(
    cache_type: str = "q8_0",
    parallel: int = 1,
    *,
    enable_dspark: bool = True,
) -> float:
    """Fixed sliding-window (1024-token) + short-conv state MiB across the 40 SWA slots."""
    bpe = _ggml_bytes_per_elem(cache_type)
    swa_slots = SWA_ATTN_SLOTS + (2 if enable_dspark else 0)
    swa_bytes = swa_slots * SWA_WINDOW_SIZE * 2 * ATTN_KV_HEADS * ATTN_HEAD_DIM * bpe * max(1, int(parallel))
    return round(swa_bytes / (1024.0 * 1024.0), 1)


def estimate_kv_cache_mib(
    context: int,
    cache_type: str = "q8_0",
    parallel: int = 1,
    *,
    enable_dspark: bool = True,
) -> float:
    kv_bytes = int(context) * inkling2_kv_bytes_per_token(cache_type, parallel, enable_dspark=enable_dspark)
    kv_mib = kv_bytes / (1024.0 * 1024.0)
    return round(kv_mib + estimate_swa_kv_mib(cache_type, parallel, enable_dspark=enable_dspark), 1)


def parse_context_spec(raw: str | int | None) -> int | None:
    """Parse context token spec ('auto', '1m', '1048576', '512k', '256k'); None means 'auto'."""
    if raw is None:
        return None
    s = str(raw).strip().lower().replace("_", "").replace(",", "")
    if not s or s == "auto":
        return None
    if s in ("1m", "1048k"):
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


def normalize_dspark_mode(raw: str | bool | None) -> str:
    if isinstance(raw, bool):
        return "on" if raw else "off"
    s = (str(raw) if raw is not None else DEFAULT_DSPARK_MODE).strip().lower()
    if s in ("", "auto"):
        return "auto"
    if s in ("1", "true", "yes", "on", "enable", "enabled"):
        return "on"
    if s in ("0", "false", "no", "off", "disable", "disabled"):
        return "off"
    raise ValueError(f"Invalid dspark mode {raw!r}; choose from {DSPARK_MODES}")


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


def sidecars_for_quant(resolved_quant: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return matching (vision_projector_spec, dspark_spec) for ``resolved_quant``."""
    family = PINNED_QUANT_SPECS.get(resolved_quant, {}).get("family", "unsloth")
    mmproj = VISION_PROJECTOR_SPECS.get(family, VISION_PROJECTOR_SPECS["unsloth"])
    dspark = DSPARK_SPECS.get(family, DSPARK_SPECS["unsloth"])
    return mmproj, dspark


def plan_hardware_config(
    *,
    vram_mib: int,
    ram_mib: int,
    quant: str = DEFAULT_QUANT,
    requested_context: str | int | None = "auto",
    cache_type: str = "q8_0",
    enable_vision: bool = True,
    dspark: str | bool = DEFAULT_DSPARK_MODE,
    dspark_draft_max: int = DEFAULT_DSPARK_DRAFT_MAX,
    dspark_p_min: float = DEFAULT_DSPARK_P_MIN,
    parallel: int = 1,
    batch: int = 2048,
    ubatch: int = 512,
) -> dict[str, Any]:
    """Compute VRAM-safe quantization, DSpark draft budget, and context plan for Inkling-2-Mini."""
    ct = (cache_type or "q8_0").strip().lower()
    if ct not in SUPPORTED_CACHE_TYPES:
        raise ValueError(f"Unsupported cache_type {cache_type!r}; choose from {SUPPORTED_CACHE_TYPES}")
    dspark_mode = normalize_dspark_mode(dspark)
    if int(dspark_draft_max) < 1:
        raise ValueError("dspark_draft_max must be >= 1")
    if not (0.0 <= float(dspark_p_min) <= 1.0):
        raise ValueError("dspark_p_min must be in [0.0, 1.0]")

    explicit_ctx = parse_context_spec(requested_context)
    resolved_quant = resolve_quant_choice(quant, vram_mib)
    quant_auto = (quant or "auto").strip().lower() in ("", "auto")

    spec = PINNED_QUANT_SPECS.get(resolved_quant)
    model_mib = spec["weights_mib"] if spec else 16_000
    mmproj_spec, dspark_spec = sidecars_for_quant(resolved_quant)
    mmproj_mib = mmproj_spec["weights_mib"] if enable_vision else 0
    dspark_weights_mib = dspark_spec["weights_mib"]
    base_weights_mib = model_mib + mmproj_mib

    if int(vram_mib) <= 0:
        dspark_enabled = dspark_mode == "on"
        weights_mib = base_weights_mib + (dspark_weights_mib if dspark_enabled else 0)
        target_ctx = explicit_ctx if explicit_ctx is not None else CPU_AUTO_CONTEXT
        kv_mib = estimate_kv_cache_mib(target_ctx, ct, parallel, enable_dspark=dspark_enabled)
        return {
            "mode": "cpu-only",
            "quant": resolved_quant,
            "quant_auto": quant_auto,
            "resolved_repo": DEFAULT_REPO,
            "gpu_layers": "0",
            "context": int(target_ctx),
            "context_auto": explicit_ctx is None,
            "cache_type": ct,
            "parallel": int(parallel),
            "batch": int(batch),
            "ubatch": int(ubatch),
            "enable_vision": bool(enable_vision),
            "enable_dspark": bool(dspark_enabled),
            "dspark_mode": dspark_mode,
            "dspark_draft_max": int(dspark_draft_max),
            "dspark_p_min": float(dspark_p_min),
            "vram_mib": 0,
            "ram_mib": int(ram_mib),
            "estimated_gpu_weights_mib": 0,
            "estimated_cpu_weights_mib": int(weights_mib),
            "kv_cache_mib": kv_mib,
            "estimated_vram_headroom_mib": 0.0,
        }

    if dspark_mode == "off":
        dspark_enabled = False
    elif dspark_mode == "on":
        dspark_enabled = True
    else:
        dspark_kv_room = (
            float(vram_mib)
            - (base_weights_mib + dspark_weights_mib)
            - FIXED_GPU_RUNTIME_RESERVE_MIB
            - estimate_swa_kv_mib(ct, parallel, enable_dspark=True)
        )
        dspark_enabled = dspark_kv_room >= MIN_DSPARK_AUTO_KV_BUDGET_MIB

    weights_mib = base_weights_mib + (dspark_weights_mib if dspark_enabled else 0)
    swa_mib = estimate_swa_kv_mib(ct, parallel, enable_dspark=dspark_enabled)

    if explicit_ctx is not None:
        target_ctx = explicit_ctx
    else:
        vram_for_kv = max(0.0, float(vram_mib) - weights_mib - FIXED_GPU_RUNTIME_RESERVE_MIB - swa_mib)
        max_tokens = int(
            (vram_for_kv * 1024.0 * 1024.0) / inkling2_kv_bytes_per_token(ct, parallel, enable_dspark=dspark_enabled)
        )
        if max_tokens >= DEFAULT_CONTEXT:
            target_ctx = DEFAULT_CONTEXT
        else:
            aligned = (max_tokens // CONTEXT_ALIGN) * CONTEXT_ALIGN
            target_ctx = max(MIN_CONTEXT, aligned)

    kv_mib = estimate_kv_cache_mib(target_ctx, ct, parallel, enable_dspark=dspark_enabled)
    free_vram_margin_mib = round(float(vram_mib) - weights_mib - kv_mib, 1)

    return {
        "mode": "full-gpu",
        "quant": resolved_quant,
        "quant_auto": quant_auto,
        "resolved_repo": DEFAULT_REPO,
        "gpu_layers": "all",
        "context": int(target_ctx),
        "context_auto": explicit_ctx is None,
        "cache_type": ct,
        "parallel": int(parallel),
        "batch": int(batch),
        "ubatch": int(ubatch),
        "enable_vision": bool(enable_vision),
        "enable_dspark": bool(dspark_enabled),
        "dspark_mode": dspark_mode,
        "dspark_draft_max": int(dspark_draft_max),
        "dspark_p_min": float(dspark_p_min),
        "vram_mib": int(vram_mib),
        "ram_mib": int(ram_mib),
        "estimated_gpu_weights_mib": int(weights_mib),
        "estimated_cpu_weights_mib": 0,
        "kv_cache_mib": kv_mib,
        "estimated_vram_headroom_mib": free_vram_margin_mib,
    }


def detect_host_ram_mib() -> int:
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
    phys = max(2, cpus // 2)
    return (min(8, phys), min(12, max(4, cpus - 1)))


def build_server_args(
    *,
    server_bin: Path | str,
    model_path: Path | str,
    alias: str,
    port: int,
    key_file: Path | str,
    plan: dict[str, Any],
    projector_path: Path | str | None = None,
    dspark_path: Path | str | None = None,
    reasoning: str = "on",
    threads: int | None = None,
    threads_batch: int | None = None,
) -> list[str]:
    """Construct exact loopback `llama-server` CLI arguments for Inkling-2-Mini."""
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
        "-t", str(t_dec),
        "-tb", str(t_bat),
        "-ctk", str(plan["cache_type"]),
        "-ctv", str(plan["cache_type"]),
        "-fa", "on",
        "-b", str(int(plan["batch"])),
        "-ub", str(int(plan["ubatch"])),
        "--jinja",
        "--temp", "1.0",
        "--top-p", "1.0",
        "--top-k", "0",
        "--min-p", "0.0",
        "--api-key-file", str(key_file),
        "--no-context-shift",
        "--ctx-checkpoints", "32",
        "--cache-ram", "4096",
    ]
    if projector_path is not None and plan.get("enable_vision", True):
        args += ["--mmproj", str(projector_path)]
    if dspark_path is not None and plan.get("enable_dspark", False):
        args += [
            "-md", str(dspark_path),
            "--spec-type", "draft-dspark",
            "-ngld", str(plan["gpu_layers"]),
            "-ctkd", str(plan["cache_type"]),
            "-ctvd", str(plan["cache_type"]),
            "--spec-draft-n-max", str(int(plan.get("dspark_draft_max", DEFAULT_DSPARK_DRAFT_MAX))),
            "--spec-draft-p-min", str(plan.get("dspark_p_min", DEFAULT_DSPARK_P_MIN)),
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
    if not path.is_file() or path.stat().st_size != int(item["size"]):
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
    strict_env = os.environ.get("CT_INKLING_VERIFY_SHA256", "0") == "1"
    if _valid_file(target, item, check_sha256=False) and (not strict_env or _valid_file(target, item, check_sha256=True)):
        log(f"Reusing local SSD file: {item['name']} ({item['size'] / 1e9:.2f} GB)")
        return target

    if download_fn is not None:
        file_tag = hashlib.sha256(item["name"].encode("utf-8")).hexdigest()[:12]
        scratch_dir = local_dir / f".hf-stage-{os.getpid()}-{file_tag}"
        shutil.rmtree(scratch_dir, ignore_errors=True)
        scratch_dir.mkdir(parents=True, exist_ok=True)
        try:
            log(f"Downloading {repo}/{item['name']} ({item['size'] / 1e9:.2f} GB) -> local NVMe SSD...")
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
            log(f"Verified {mode_label} ({item['size'] / 1e9:.2f} GB): {target.name}")
            return target
        except Exception as err:
            log(f"HF download failed for {item['name']} ({type(err).__name__}: {err}); checking Drive backup...")
        finally:
            shutil.rmtree(scratch_dir, ignore_errors=True)

    if drive_backup_root is not None:
        backup = Path(drive_backup_root) / repo / item["name"]
        if backup.is_file() and backup.stat().st_size == int(item["size"]):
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
    enable_dspark: bool,
    work_dir: Path,
    drive_backup_root: Path | None = None,
    log: Callable[[str], None] = print,
) -> tuple[Path, Path | None, Path | None]:
    """Download quantized GGUF, optional BF16 vision mmproj, and optional DSpark draft onto local NVMe SSD."""
    resolved = resolve_quant_choice(quant, 0)
    model_spec = PINNED_QUANT_SPECS.get(resolved)
    revision = DEFAULT_REVISION

    if model_spec is None:
        HfApi, hf_download = _hf_client(work_dir)
        api = HfApi()
        tree = list(api.list_repo_tree(repo, repo_type="model", recursive=True))
        ggufs = [item for item in tree if getattr(item, "path", "").endswith(".gguf")]
        chosen = next(
            (g for g in ggufs if resolved.lower() in g.path.lower() and "mmproj" not in g.path.lower() and "dspark" not in g.path.lower()),
            None,
        )
        if chosen is None:
            raise RuntimeError(f"Could not find GGUF matching quant {quant!r} in {repo}")
        sha = (getattr(chosen, "lfs", None) or {}).get("sha256", "") if isinstance(getattr(chosen, "lfs", None), dict) else ""
        model_spec = {
            "repo": repo,
            "revision": "main",
            "name": chosen.path,
            "size": int(getattr(chosen, "size", 0) or 0),
            "sha256": sha,
            "family": "unsloth",
        }
        revision = "main"
    else:
        _hf_api, hf_download = _hf_client(work_dir)
        revision = model_spec["revision"]

    local_dir = Path(work_dir) / "models" / repo.replace("/", "__")
    local_dir.mkdir(parents=True, exist_ok=True)
    mmproj_spec, dspark_spec = sidecars_for_quant(resolved)

    jobs: list[tuple[str, dict[str, Any]]] = [("model", model_spec)]
    if enable_vision:
        jobs.append(("mmproj", mmproj_spec))
    if enable_dspark:
        jobs.append(("dspark", dspark_spec))

    results: dict[str, Path] = {}
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futs = {
            tag: pool.submit(
                _stage_file,
                item=spec,
                repo=model_spec["repo"] if tag == "model" else spec["repo"],
                revision=revision if tag == "model" else spec["revision"],
                local_dir=local_dir,
                drive_backup_root=drive_backup_root,
                download_fn=hf_download,
                log=log,
            )
            for tag, spec in jobs
        }
        for tag, fut in futs.items():
            results[tag] = fut.result()

    _cleanup_hf_scratch(local_dir)
    return results["model"], results.get("mmproj"), results.get("dspark")
