#!/usr/bin/env python3
"""Qwen4-35B-A3B (Q8_0, 1M Native Context, PLE Host-RAM, MTP Speculative + BF16 Vision) on Colab G4.

Deploys `Qwen/Qwen4-35B-A3B` (`qwen4_moe`, Apache 2.0: 35B MoE / 3B active across 40 hybrid layers = 30
Gated DeltaNet + 10 Qwen Sparse Attention layers, 20B per-layer n-gram PLE embeddings, 2B 1-layer MTP
speculative head, and BF16 vision encoder) via `ggml-org/llama.cpp` (`b12973`) with native `--api-key-file`
Bearer authentication.

Key properties:
  * Hardware: `G4` (`RTX PRO 6000 Blackwell` `sm_120`, `97,887 MiB ≈ 95.6 GiB` VRAM, `176 GiB` DDR5 RAM)
    requested WITHOUT `--high-mem`; also compatible with `--gpu H100`, `--gpu A100`, `--gpu L4`, `--gpu T4`.
  * G4 full-1M near-lossless default (`ggml-org-Q8_0` + `MTP` + `1M` `q8_0` KV + `BF16` vision):
      - `per_layer_token_embd.weight` (`~20.3 GiB` 3-gram PLE table) pinned in host DDR5 RAM via
        `--override-tensor per_layer_token_embd.weight=CPU --load-mode none --lazy-mode off --no-host`
        (`0 MiB` GPU VRAM, zero SSD page faults).
      - `ggml-org-Q8_0` (`35,858 MiB`) + BF16 vision (`861 MiB`) + MTP `Q8_0` (`1,926 MiB`) + native
        `1,048,576` (1M) `q8_0` KV/QSA/MTP/SSM cache (`15,056 MiB`) = `53,701 MiB` VRAM (`0` CPU MoE
        layers, `~43.2 GiB` VRAM headroom; supports `--parallel 2 --context 1m` or unquantized `--quant BF16`).
  * Auth: native `llama-server --api-key-file` (`auth="builtin"`).
  * Default domain when `--domain` is passed without a value: `qwen4.<base-domain>`.

Usage:
  colabllm qwen4-35b up --domain                  # G4 + ggml-org-Q8_0 + MTP + 1M context + fixed domain
  colabllm qwen4-35b up                           # G4 + global transport / quick tunnel
  colabllm qwen4-35b up --quant BF16 --domain     # G4 + unquantized BF16 + MTP + 1M context
  colabllm qwen4-35b up --gpu A100 --domain       # A100-80G Q8_0 1M (or A100-40G Q4_K_M ~976K)
  colabllm qwen4-35b plan                         # Preview VRAM/RAM/MTP/KV budget across all GPU presets
  colabllm qwen4-35b models                       # Query live server alias, allocated n_ctx & vision
  colabllm qwen4-35b ps | info [-i ID] | logs [-i ID] -f | status [-i ID] | down [-i ID | --all]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from cli_support import UsageError, http_timeout, resolve_endpoint, run_cli, safe_urlopen  # noqa: E402
from colabsvc import Service, State, main  # noqa: E402
from qwen4_35b_runtime import (  # noqa: E402
    DEFAULT_ALIAS,
    DEFAULT_CONTEXT,
    DEFAULT_LLAMA_COMMIT,
    DEFAULT_LLAMA_REPO,
    DEFAULT_LLAMA_VERSION,
    DEFAULT_MTP_DRAFT_MAX,
    DEFAULT_MTP_MODE,
    DEFAULT_QUANT,
    DEFAULT_REPO,
    MIN_CONTEXT,
    MODEL_MAX_CONTEXT,
    MODEL_NUM_LAYERS,
    MTP_MODES,
    PINNED_QUANT_SPECS,
    REASONING_MODES,
    SUPPORTED_CACHE_TYPES,
    parse_context_spec,
    parse_cpu_moe_spec,
    plan_hardware_config,
)

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
)

HARDWARE_PRESETS: dict[str, tuple[int, int]] = {
    "G4": (97_887, 180_224),
    "H100": (81_559, 171_008),
    "A100-80G": (81_920, 171_008),
    "A100-40G": (40_960, 85_504),
    "L4": (23_034, 54_272),
    "T4": (15_360, 12_980),
}

SERVICE = Service(
    name="qwen4-35b",
    notebook="qwen4-35b.ipynb",
    service_port=8000,
    auth="builtin",                   # llama-server --api-key-file handles Bearer auth natively
    public_port=8000,
    gpu="G4",                         # G4 (96 GB Blackwell) default without --high-mem
    high_mem=False,
    default_hostname="qwen4",
    ready_timeout=3600,
    health_path="/health",
    env={
        "CT_QWEN4_REPO": DEFAULT_REPO,
        "CT_QWEN4_QUANT": DEFAULT_QUANT,
        "CT_QWEN4_ALIAS": DEFAULT_ALIAS,
        "CT_QWEN4_CONTEXT": "auto",
        "CT_QWEN4_CACHE_TYPE": "q8_0",
        "CT_QWEN4_CPU_MOE": "auto",
        "CT_QWEN4_PARALLEL": "1",
        "CT_QWEN4_BATCH": "512",
        "CT_QWEN4_UBATCH": "128",
        "CT_QWEN4_REASONING": "on",
        "CT_QWEN4_VISION": "1",
        "CT_QWEN4_MTP": DEFAULT_MTP_MODE,
        "CT_QWEN4_MTP_DRAFT": str(DEFAULT_MTP_DRAFT_MAX),
        "CT_LLAMA_REPO": DEFAULT_LLAMA_REPO,
        "CT_LLAMA_COMMIT": DEFAULT_LLAMA_COMMIT,
    },
)

UP_ENV_FLAGS = {
    "--repo": "CT_QWEN4_REPO",
    "--quant": "CT_QWEN4_QUANT",
    "--alias": "CT_QWEN4_ALIAS",
    "--context": "CT_QWEN4_CONTEXT",
    "--cache-type": "CT_QWEN4_CACHE_TYPE",
    "--cpu-moe": "CT_QWEN4_CPU_MOE",
    "--parallel": "CT_QWEN4_PARALLEL",
    "--batch": "CT_QWEN4_BATCH",
    "--ubatch": "CT_QWEN4_UBATCH",
    "--reasoning": "CT_QWEN4_REASONING",
    "--mtp": "CT_QWEN4_MTP",
    "--mtp-draft": "CT_QWEN4_MTP_DRAFT",
    "--llama-commit": "CT_LLAMA_COMMIT",
}
_BASE_ENV = dict(SERVICE.env)


def _validate_positive_int(raw: str) -> int:
    try:
        val = int(str(raw).strip())
    except ValueError as err:
        raise argparse.ArgumentTypeError("expected a positive integer") from err
    if val < 1:
        raise argparse.ArgumentTypeError("value must be >= 1")
    return val


def _validate_context_arg(raw: str) -> str:
    try:
        parsed = parse_context_spec(raw)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err
    return "auto" if parsed is None else str(parsed)


def _validate_cpu_moe_arg(raw: str) -> str:
    try:
        parsed = parse_cpu_moe_spec(raw)
    except ValueError as err:
        raise argparse.ArgumentTypeError(str(err)) from err
    return "auto" if parsed is None else str(parsed)


def _get_endpoint(url_override: str | None = None, token_override: str | None = None) -> tuple[str, str]:
    return resolve_endpoint(
        State(SERVICE).load(),
        url_override,
        token_override,
        url_env="QWEN4_35B_URL",
        token_env="QWEN4_35B_TOKEN",
    )


def _api_get_json(base_url: str, path: str, token: str, timeout: float) -> Any:
    req = urllib.request.Request(
        base_url.rstrip("/") + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": BROWSER_UA,
        },
    )
    try:
        with safe_urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:300]
        raise UsageError(f"远端请求失败 ({path} -> HTTP {err.code}): {detail}") from err
    except urllib.error.URLError as err:
        raise UsageError(f"无法连接 {base_url}{path}: {err.reason}") from err


def cmd_models(args: argparse.Namespace) -> int:
    base_url, token = _get_endpoint(args.url, args.token)
    timeout = http_timeout(30.0)
    models_payload = _api_get_json(base_url, "/v1/models", token, timeout)
    props_payload: dict[str, Any] = {}
    try:
        props_payload = _api_get_json(base_url, "/props", token, timeout)
    except UsageError:
        props_payload = {}
    default_gen = props_payload.get("default_generation_settings") or {}
    result = {
        "service": SERVICE.name,
        "base_url": base_url.rstrip("/") + "/v1",
        "models": [m.get("id") for m in (models_payload.get("data") or []) if isinstance(m, dict)],
        "context_allocated": default_gen.get("n_ctx"),
        "total_slots": props_payload.get("total_slots"),
        "modalities": props_payload.get("modalities") or {},
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    mtp_arg = "off" if getattr(args, "no_mtp", False) else args.mtp
    common_kwargs = dict(
        quant=args.quant,
        requested_context=args.context,
        cache_type=args.cache_type,
        requested_cpu_moe=args.cpu_moe,
        enable_vision=not args.no_vision,
        mtp=mtp_arg,
        mtp_draft_max=args.mtp_draft,
        parallel=args.parallel,
        batch=args.batch,
        ubatch=args.ubatch,
    )
    if args.vram_gb is not None or args.ram_gb is not None:
        vram_mib = int(round((args.vram_gb or 0.0) * 1024))
        ram_mib = int(round((args.ram_gb if args.ram_gb is not None else 176.0) * 1024))
        try:
            planned = plan_hardware_config(vram_mib=vram_mib, ram_mib=ram_mib, **common_kwargs)
        except ValueError as err:
            raise UsageError(str(err)) from err
        print(json.dumps(planned, indent=2, ensure_ascii=False))
        return 0

    matrix: dict[str, Any] = {}
    for preset_name, (vram_mib, ram_mib) in HARDWARE_PRESETS.items():
        if args.preset and args.preset != preset_name:
            continue
        try:
            matrix[preset_name] = plan_hardware_config(vram_mib=vram_mib, ram_mib=ram_mib, **common_kwargs)
        except ValueError as err:
            matrix[preset_name] = {"error": str(err), "vram_mib": vram_mib, "ram_mib": ram_mib}
    output = matrix[args.preset] if args.preset else matrix
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


def _add_planning_options(parser: argparse.ArgumentParser, *, prefix: str = "") -> None:
    def dest(key: str) -> str:
        return f"{prefix}{key}" if prefix else key

    parser.add_argument(
        "--context",
        dest=dest("CT_QWEN4_CONTEXT") if prefix else "context",
        default=None if prefix else "auto",
        type=_validate_context_arg,
        help=(
            f"Context window tokens: 'auto' (1M on G4/H100/A100-80G) or integer in "
            f"{MIN_CONTEXT}..{MODEL_MAX_CONTEXT} (accepts k/m suffixes, e.g. 256k, 512k, 1m)"
        ),
    )
    parser.add_argument(
        "--cache-type",
        dest=dest("CT_QWEN4_CACHE_TYPE") if prefix else "cache_type",
        default=None if prefix else "q8_0",
        choices=SUPPORTED_CACHE_TYPES,
        help="KV + QSA k-pool indexer cache precision (-ctk/-ctv, default: q8_0 -> 14.7 GiB at 1M with MTP)",
    )
    parser.add_argument(
        "--cpu-moe",
        "--cpu-moe-layers",
        dest=dest("CT_QWEN4_CPU_MOE") if prefix else "cpu_moe",
        default=None if prefix else "auto",
        type=_validate_cpu_moe_arg,
        help=f"Routed MoE expert layers offloaded to host RAM (--n-cpu-moe: auto -> 0 on G4/H100/A100, or 0..{MODEL_NUM_LAYERS})",
    )
    parser.add_argument(
        "--mtp",
        dest=dest("CT_QWEN4_MTP") if prefix else "mtp",
        default=None if prefix else DEFAULT_MTP_MODE,
        choices=MTP_MODES,
        help="1-layer MTP speculative draft sidecar ('auto' default: enabled on G4/H100/A100, 'on', or 'off')",
    )
    parser.add_argument(
        "--mtp-draft",
        dest=dest("CT_QWEN4_MTP_DRAFT") if prefix else "mtp_draft",
        default=None if prefix else DEFAULT_MTP_DRAFT_MAX,
        type=_validate_positive_int,
        help=f"Maximum tokens drafted per MTP step (--spec-draft-n-max, default: {DEFAULT_MTP_DRAFT_MAX})",
    )
    parser.add_argument(
        "--parallel",
        dest=dest("CT_QWEN4_PARALLEL") if prefix else "parallel",
        default=None if prefix else 1,
        type=_validate_positive_int,
        help="Concurrent server slots (-np, default: 1)",
    )
    parser.add_argument(
        "--batch",
        dest=dest("CT_QWEN4_BATCH") if prefix else "batch",
        default=None if prefix else 512,
        type=_validate_positive_int,
        help="Logical prompt batch size (-b, default: 512)",
    )
    parser.add_argument(
        "--ubatch",
        dest=dest("CT_QWEN4_UBATCH") if prefix else "ubatch",
        default=None if prefix else 128,
        type=_validate_positive_int,
        help="Physical micro-batch size (-ub, default: 128)",
    )


def configure_cli(
    _root: argparse.ArgumentParser,
    sub: argparse._SubParsersAction,
    up: argparse.ArgumentParser,
) -> None:
    quant_list = ", ".join(("auto", *PINNED_QUANT_SPECS.keys()))
    up.add_argument(
        "--repo",
        dest="up_CT_QWEN4_REPO",
        help=f"Hugging Face GGUF repository (default: {DEFAULT_REPO})",
    )
    up.add_argument(
        "--quant",
        dest="up_CT_QWEN4_QUANT",
        help=(
            f"GGUF quantization ('auto' -> G4/H100/A100-80G ggml-org-Q8_0, A100-40G ggml-org-Q4_K_M, "
            f"L4 unsloth-UD-IQ4_XS, T4 unsloth-UD-Q3_K_XL; or gated abliterated 'mix-33g'/'mix-31g' with --hf-token; "
            f"choices: {quant_list})"
        ),
    )
    up.add_argument(
        "--alias",
        dest="up_CT_QWEN4_ALIAS",
        help=f"OpenAI model alias advertised by llama-server (default: {DEFAULT_ALIAS})",
    )
    _add_planning_options(up, prefix="up_")
    up.add_argument(
        "--reasoning",
        dest="up_CT_QWEN4_REASONING",
        choices=REASONING_MODES,
        help="Default thinking mode when reasoning_effort/enable_thinking is omitted (default: on)",
    )
    up.add_argument(
        "--llama-commit",
        dest="up_CT_LLAMA_COMMIT",
        help=f"Pinned ggml-org/llama.cpp commit or tag (default: {DEFAULT_LLAMA_COMMIT[:12]} = {DEFAULT_LLAMA_VERSION})",
    )
    up.add_argument(
        "--no-vision",
        dest="up_no_vision",
        action="store_true",
        help="Skip loading mmproj BF16 vision projector (~0.84 GiB)",
    )
    up.add_argument(
        "--no-mtp",
        dest="up_no_mtp",
        action="store_true",
        help="Disable 1-layer MTP speculative draft sidecar (--spec-type draft-mtp)",
    )

    models_p = sub.add_parser("models", help="query served model alias, allocated context window, and vision status")
    models_p.add_argument("--url", help="override service base URL (or set QWEN4_35B_URL)")
    models_p.add_argument("--token", help="override Bearer API token (or set QWEN4_35B_TOKEN)")

    plan_p = sub.add_parser("plan", help="preview 1M context window, PLE host-RAM, MTP draft, and KV VRAM budget offline")
    plan_p.add_argument(
        "--preset",
        choices=tuple(HARDWARE_PRESETS),
        help="inspect a single Colab GPU preset (G4, H100, A100-80G, A100-40G, L4, T4)",
    )
    plan_p.add_argument("--quant", default=DEFAULT_QUANT, help="quantization ('auto', 'ggml-org-Q8_0', 'ggml-org-BF16', 'mix-33g', 'mix-31g', 'unsloth-UD-IQ4_XS', ...)")
    plan_p.add_argument("--vram-gb", type=float, help="custom GPU VRAM in GiB (0 for CPU-only)")
    plan_p.add_argument("--ram-gb", type=float, help="custom system RAM in GiB (default: 176 when --vram-gb is set)")
    _add_planning_options(plan_p)
    plan_p.add_argument("--no-vision", action="store_true", help="plan without the BF16 vision projector")
    plan_p.add_argument("--no-mtp", action="store_true", help="plan without the MTP speculative draft sidecar")
    plan_p.add_argument("--json", action="store_true", help="output machine-readable JSON (default)")


def prepare_up(args: argparse.Namespace) -> None:
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for _flag, env_key in UP_ENV_FLAGS.items():
        val = getattr(args, "up_" + env_key, None)
        if val is not None:
            SERVICE.env[env_key] = str(val)
    if getattr(args, "up_no_vision", False):
        SERVICE.env["CT_QWEN4_VISION"] = "0"
    if getattr(args, "up_no_mtp", False):
        SERVICE.env["CT_QWEN4_MTP"] = "off"


if __name__ == "__main__":
    run_cli(
        lambda: main(
            SERVICE,
            configure=configure_cli,
            prepare_up=prepare_up,
            handlers={
                "models": cmd_models,
                "plan": cmd_plan,
            },
        )
    )
