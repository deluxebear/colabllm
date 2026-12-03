#!/usr/bin/env python3
"""Inkling-2-Mini Abliterated (26.4B Looped MoE, 1M Context, DSpark Speculative + BF16 Vision) on Colab G4/A100/H100/L4.

Deploys `huihui-ai/Huihui-Inkling-2-Mini-abliterated-GGUF` (Apache 2.0, unsloth/GSQ-RCO/ggml-org
GGUF conversions, default `unsloth-UD-Q8_K_XL` + full 1M context on G4/H100/A100-80G,
`unsloth-UD-Q4_K_XL` + 1M context on A100-40G, `unsloth-UD-IQ4_XS` on L4, `GSQ-RCO-IQ3_XXS` on T4) +
native DSpark Markov-head speculative draft (`--spec-type draft-dspark`) + BF16 multimodal vision
projector via `llama-server` with native `--api-key-file` Bearer authentication.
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
from inkling_2_mini_runtime import (  # noqa: E402
    DEFAULT_ALIAS,
    DEFAULT_CONTEXT,
    DEFAULT_DSPARK_DRAFT_MAX,
    DEFAULT_DSPARK_MODE,
    DEFAULT_LLAMA_COMMIT,
    DEFAULT_LLAMA_REPO,
    DEFAULT_LLAMA_VERSION,
    DEFAULT_QUANT,
    DEFAULT_REPO,
    DSPARK_MODES,
    MIN_CONTEXT,
    MODEL_MAX_CONTEXT,
    REASONING_MODES,
    SUPPORTED_CACHE_TYPES,
    parse_context_spec,
    plan_hardware_config,
)

BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"

HARDWARE_PRESETS: dict[str, tuple[int, int]] = {
    "L4": (23_034, 54_272),
    "T4": (15_360, 12_980),
    "A100-40G": (40_960, 85_504),
    "A100-80G": (81_920, 171_008),
    "H100": (81_559, 171_008),
    "G4": (97_887, 180_224),
}

SERVICE = Service(
    name="inkling-2-mini",
    notebook="inkling-2-mini.ipynb",
    service_port=8000,
    auth="builtin",
    public_port=8000,
    gpu="G4",
    high_mem=False,
    default_hostname="inkling",
    ready_timeout=2400,
    env={
        "CT_INKLING_REPO": DEFAULT_REPO,
        "CT_INKLING_QUANT": DEFAULT_QUANT,
        "CT_INKLING_ALIAS": DEFAULT_ALIAS,
        "CT_INKLING_CONTEXT": "auto",
        "CT_INKLING_CACHE_TYPE": "q8_0",
        "CT_INKLING_PARALLEL": "1",
        "CT_INKLING_BATCH": "2048",
        "CT_INKLING_UBATCH": "512",
        "CT_INKLING_REASONING": "on",
        "CT_INKLING_VISION": "1",
        "CT_INKLING_DSPARK": DEFAULT_DSPARK_MODE,
        "CT_INKLING_DSPARK_DRAFT": str(DEFAULT_DSPARK_DRAFT_MAX),
        "CT_LLAMA_REPO": DEFAULT_LLAMA_REPO,
        "CT_LLAMA_COMMIT": DEFAULT_LLAMA_COMMIT,
    },
)

UP_ENV_FLAGS = {
    "--repo": "CT_INKLING_REPO",
    "--quant": "CT_INKLING_QUANT",
    "--alias": "CT_INKLING_ALIAS",
    "--context": "CT_INKLING_CONTEXT",
    "--cache-type": "CT_INKLING_CACHE_TYPE",
    "--parallel": "CT_INKLING_PARALLEL",
    "--batch": "CT_INKLING_BATCH",
    "--ubatch": "CT_INKLING_UBATCH",
    "--reasoning": "CT_INKLING_REASONING",
    "--dspark": "CT_INKLING_DSPARK",
    "--dspark-draft": "CT_INKLING_DSPARK_DRAFT",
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


def _get_endpoint(url_override: str | None = None, token_override: str | None = None) -> tuple[str, str]:
    return resolve_endpoint(
        State(SERVICE).load(),
        url_override,
        token_override,
        url_env="INKLING_2_MINI_URL",
        token_env="INKLING_2_MINI_TOKEN",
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
    dspark_arg = "off" if getattr(args, "no_dspark", False) else args.dspark
    common_kwargs = dict(
        quant=args.quant,
        requested_context=args.context,
        cache_type=args.cache_type,
        enable_vision=not args.no_vision,
        dspark=dspark_arg,
        dspark_draft_max=args.dspark_draft,
        parallel=args.parallel,
        batch=args.batch,
        ubatch=args.ubatch,
    )
    if args.vram_gb is not None or args.ram_gb is not None:
        vram_mib = int(round((args.vram_gb or 0.0) * 1024))
        ram_mib = int(round((args.ram_gb if args.ram_gb is not None else 53.0) * 1024))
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
        dest=dest("CT_INKLING_CONTEXT") if prefix else "context",
        default=None if prefix else "auto",
        type=_validate_context_arg,
        help=(
            f"Context window tokens: 'auto' (hardware-adaptive up to {DEFAULT_CONTEXT} = 1M) or integer in "
            f"{MIN_CONTEXT}..{MODEL_MAX_CONTEXT} (accepts k/m suffixes, e.g. 64k, 128k, 256k, 512k, 1m)"
        ),
    )
    parser.add_argument(
        "--cache-type",
        dest=dest("CT_INKLING_CACHE_TYPE") if prefix else "cache_type",
        default=None if prefix else "q8_0",
        choices=SUPPORTED_CACHE_TYPES,
        help="KV cache precision across global attention + DSpark draft layers (default: q8_0)",
    )
    parser.add_argument(
        "--dspark",
        dest=dest("CT_INKLING_DSPARK") if prefix else "dspark",
        default=None if prefix else DEFAULT_DSPARK_MODE,
        choices=DSPARK_MODES,
        help="DSpark Markov-head speculative draft ('auto' default, 'on', or 'off')",
    )
    parser.add_argument(
        "--dspark-draft",
        dest=dest("CT_INKLING_DSPARK_DRAFT") if prefix else "dspark_draft",
        default=None if prefix else DEFAULT_DSPARK_DRAFT_MAX,
        type=_validate_positive_int,
        help=f"Maximum tokens drafted per DSpark step (--spec-draft-n-max, default: {DEFAULT_DSPARK_DRAFT_MAX})",
    )
    parser.add_argument(
        "--parallel",
        dest=dest("CT_INKLING_PARALLEL") if prefix else "parallel",
        default=None if prefix else 1,
        type=_validate_positive_int,
        help="Concurrent server slots (-np, default: 1)",
    )
    parser.add_argument(
        "--batch",
        dest=dest("CT_INKLING_BATCH") if prefix else "batch",
        default=None if prefix else 2048,
        type=_validate_positive_int,
        help="Logical prompt batch size (-b, default: 2048)",
    )
    parser.add_argument(
        "--ubatch",
        dest=dest("CT_INKLING_UBATCH") if prefix else "ubatch",
        default=None if prefix else 512,
        type=_validate_positive_int,
        help="Physical micro-batch size (-ub, default: 512)",
    )


def configure_cli(
    _root: argparse.ArgumentParser,
    sub: argparse._SubParsersAction,
    up: argparse.ArgumentParser,
) -> None:
    quant_list = ", ".join((
        "auto", "unsloth-UD-IQ4_XS", "unsloth-UD-Q4_K_XL", "unsloth-UD-Q8_K_XL",
        "GSQ-RCO-IQ3_XXS", "ggml-org-Q8_0", "ggml-org-BF16",
    ))
    up.add_argument(
        "--repo",
        dest="up_CT_INKLING_REPO",
        help=f"Hugging Face GGUF repository (default: {DEFAULT_REPO})",
    )
    up.add_argument(
        "--quant",
        dest="up_CT_INKLING_QUANT",
        help=f"GGUF quantization ('auto' -> G4/H100 UD-Q8_K_XL / A100-40G UD-Q4_K_XL / L4 UD-IQ4_XS / T4 IQ3_XXS; e.g. {quant_list})",
    )
    up.add_argument(
        "--alias",
        dest="up_CT_INKLING_ALIAS",
        help=f"OpenAI model alias advertised by llama-server (default: {DEFAULT_ALIAS})",
    )
    _add_planning_options(up, prefix="up_")
    up.add_argument(
        "--reasoning",
        dest="up_CT_INKLING_REASONING",
        choices=REASONING_MODES,
        help="Default thinking mode when chat_template_kwargs.enable_thinking is omitted (default: on)",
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
        help="Skip loading mmproj-BF16.gguf (~0.60 GiB)",
    )
    up.add_argument(
        "--no-dspark",
        dest="up_no_dspark",
        action="store_true",
        help="Disable native DSpark Markov-head speculative draft sidecar (~0.47-0.70 GiB)",
    )

    models_p = sub.add_parser("models", help="query served model alias, allocated context window, and vision status")
    models_p.add_argument("--url", help="override service base URL (or set INKLING_2_MINI_URL)")
    models_p.add_argument("--token", help="override Bearer API token (or set INKLING_2_MINI_TOKEN)")

    plan_p = sub.add_parser("plan", help="preview 1M context window, quant selection, DSpark draft, and KV VRAM budget offline")
    plan_p.add_argument(
        "--preset",
        choices=tuple(HARDWARE_PRESETS),
        help="inspect a single Colab GPU preset (L4, T4, A100-40G, A100-80G, H100, G4)",
    )
    plan_p.add_argument("--quant", default=DEFAULT_QUANT, help="quantization ('auto', 'unsloth-UD-IQ4_XS', 'unsloth-UD-Q4_K_XL', 'unsloth-UD-Q8_K_XL', ...)")
    plan_p.add_argument("--vram-gb", type=float, help="custom GPU VRAM in GiB (0 for CPU-only)")
    plan_p.add_argument("--ram-gb", type=float, help="custom system RAM in GiB (default: 53 when --vram-gb is set)")
    _add_planning_options(plan_p)
    plan_p.add_argument("--no-vision", action="store_true", help="plan without the BF16 vision projector")
    plan_p.add_argument("--no-dspark", action="store_true", help="plan without the DSpark speculative draft sidecar")
    plan_p.add_argument("--json", action="store_true", help="output machine-readable JSON (default)")


def prepare_up(args: argparse.Namespace) -> None:
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for _flag, env_key in UP_ENV_FLAGS.items():
        val = getattr(args, "up_" + env_key, None)
        if val is not None:
            SERVICE.env[env_key] = str(val)
    if getattr(args, "up_no_vision", False):
        SERVICE.env["CT_INKLING_VISION"] = "0"
    if getattr(args, "up_no_dspark", False):
        SERVICE.env["CT_INKLING_DSPARK"] = "off"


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
