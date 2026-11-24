#!/usr/bin/env python3
"""NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16 reasoning & tool-calling LLM on Colab G4 (vLLM OpenAI + Anthropic).

  colabllm nemotron-lightning up                           # G4 GPU (default, 96 GB Blackwell) + 256K ctx
  colabllm nemotron-lightning models                       # List served models & runtime parameters
  colabllm nemotron-lightning chat "Explain Mamba-2 MoE"   # Chat completion with reasoning enabled
  colabllm nemotron-lightning chat --no-thinking "Capital of Japan?"
  colabllm nemotron-lightning status | info | logs -f | down

Endpoints (all require `Authorization: Bearer <api_token>` or `x-api-key`):
  - OpenAI-compatible:    GET /v1/models, POST /v1/chat/completions, POST /v1/completions, POST /v1/responses
  - Anthropic-compatible: POST /v1/messages
See docs/nemotron-lightning.md.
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
from cli_support import CliError, http_timeout, nonnegative_seconds, resolve_endpoint, safe_urlopen  # noqa: E402
from colabsvc import Service, State, log, main  # noqa: E402

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
)

SERVICE = Service(
    name="nemotron-lightning",
    notebook="nemotron-lightning.ipynb",
    service_port=8000,
    auth="builtin",
    public_port=8000,
    gpu="G4",
    default_hostname="lightning",
    ready_timeout=3600,
    health_path="/health",
    env={
        "CT_NEMOTRON_LIGHTNING_MODEL": "nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16",
        "CT_NEMOTRON_LIGHTNING_ALIAS": "nemotron-lightning",
        "CT_NEMOTRON_LIGHTNING_MAX_MODEL_LEN": "262144",
        "CT_NEMOTRON_LIGHTNING_MAX_NUM_SEQS": "128",
        "CT_NEMOTRON_LIGHTNING_GPU_MEM": "0.90",
        "CT_NEMOTRON_LIGHTNING_MAMBA_DTYPE": "float16",
        "CT_NEMOTRON_LIGHTNING_MTP": "0",
    },
)

_BASE_ENV = dict(SERVICE.env)

UP_ENV_FLAGS: dict[str, dict[str, Any]] = {
    "--model": {
        "env": "CT_NEMOTRON_LIGHTNING_MODEL",
        "help": "Hugging Face repo ID (default: nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16)",
    },
    "--alias": {
        "env": "CT_NEMOTRON_LIGHTNING_ALIAS",
        "help": "Short served model alias alongside repo ID (default: nemotron-lightning)",
    },
    "--max-model-len": {
        "flags": ("--max-model-len", "--context"),
        "env": "CT_NEMOTRON_LIGHTNING_MAX_MODEL_LEN",
        "type": int,
        "help": "Maximum context length (default: 262144 for single 80-96 GiB GPU BF16)",
    },
    "--max-num-seqs": {
        "env": "CT_NEMOTRON_LIGHTNING_MAX_NUM_SEQS",
        "type": int,
        "help": "Max concurrent sequences in vLLM scheduler (default: 128)",
    },
    "--gpu-mem-util": {
        "env": "CT_NEMOTRON_LIGHTNING_GPU_MEM",
        "type": float,
        "help": "vLLM --gpu-memory-utilization in [0.2, 0.96] (default: 0.90)",
    },
    "--mamba-cache-dtype": {
        "env": "CT_NEMOTRON_LIGHTNING_MAMBA_DTYPE",
        "choices": ("float16", "float32"),
        "help": "Mamba-2 SSM cache dtype (default: float16)",
    },
    "--mtp-tokens": {
        "env": "CT_NEMOTRON_LIGHTNING_MTP",
        "type": int,
        "help": "Optional MTP speculative token count (0 = disabled, default: 0)",
    },
}


def _get_endpoint(url_override: str | None = None, token_override: str | None = None) -> tuple[str, str]:
    return resolve_endpoint(
        State(SERVICE).load(),
        url_override,
        token_override,
        url_env="NEMOTRON_LIGHTNING_URL",
        token_env="NEMOTRON_LIGHTNING_API_TOKEN",
    )


def _http_json(
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: int | float | None = 300,
) -> tuple[int, dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": BROWSER_UA,
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST" if data is not None else "GET",
    )
    try:
        with safe_urlopen(req, timeout=http_timeout(timeout)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else {"raw": raw})
    except urllib.error.HTTPError as err:
        raw_err = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw_err)
        except Exception:
            return err.code, {"error": raw_err}


def _resolve_model_name(base_url: str, token: str, explicit_model: str | None) -> str:
    if explicit_model:
        return explicit_model
    code, models_data = _http_json(f"{base_url}/v1/models", token, timeout=30)
    if code == 200 and isinstance(models_data.get("data"), list):
        ids = [m.get("id") for m in models_data["data"] if isinstance(m, dict) and m.get("id")]
        if "nemotron-lightning" in ids:
            return "nemotron-lightning"
        if ids:
            return str(ids[0])
    return _BASE_ENV["CT_NEMOTRON_LIGHTNING_ALIAS"]


def cmd_models(args: argparse.Namespace) -> int:
    base_url, token = _get_endpoint(args.url, args.api_token)
    code_m, models_data = _http_json(f"{base_url}/v1/models", token, timeout=30)
    code_i, info_data = _http_json(f"{base_url}/api/ct/info", token, timeout=30)
    if code_m != 200:
        print(json.dumps(models_data, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1
    combined = {
        "models": [m.get("id") for m in (models_data.get("data") or []) if isinstance(m, dict)],
        "info": info_data if code_i == 200 else {},
    }
    if args.json:
        print(json.dumps(combined, indent=2, ensure_ascii=False))
        return 0
    info = combined["info"]
    log(
        f"Models: {', '.join(combined['models'])} | GPU: {info.get('gpu', '?')} | "
        f"max_len={info.get('max_model_len', 262144)} max_seqs={info.get('max_num_seqs', 128)} "
        f"mamba={info.get('mamba_ssm_cache_dtype', 'float16')} mtp={info.get('mtp_tokens', 0)}"
    )
    return 0


def cmd_chat(args: argparse.Namespace) -> int:
    base_url, token = _get_endpoint(args.url, args.api_token)
    model = _resolve_model_name(base_url, token, args.model)
    messages: list[dict[str, str]] = []
    if args.system:
        messages.append({"role": "system", "content": args.system})
    messages.append({"role": "user", "content": args.prompt})

    chat_kwargs: dict[str, Any] = {"enable_thinking": bool(args.thinking)}
    if args.force_nonempty_content:
        chat_kwargs["force_nonempty_content"] = True

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "top_p": args.top_p,
        "stream": bool(args.stream),
        "chat_template_kwargs": chat_kwargs,
    }

    if args.stream:
        req = urllib.request.Request(
            f"{base_url}/v1/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": BROWSER_UA,
            },
            method="POST",
        )
        try:
            with safe_urlopen(req, timeout=http_timeout(args.timeout)) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except Exception:
                        continue
                    delta = ((chunk.get("choices") or [{}])[0]).get("delta") or {}
                    text_part = delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning") or ""
                    if text_part:
                        print(text_part, end="", flush=True)
            print()
            return 0
        except urllib.error.HTTPError as err:
            raise CliError(f"POST /v1/chat/completions failed (HTTP {err.code}): {err.read().decode(errors='replace')}")

    code, data = _http_json(f"{base_url}/v1/chat/completions", token, payload, timeout=args.timeout)
    if code != 200:
        raise CliError(f"POST /v1/chat/completions failed (HTTP {code}): {json.dumps(data, ensure_ascii=False)}")

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    msg = ((data.get("choices") or [{}])[0]).get("message") or {}
    reasoning = msg.get("reasoning_content") or msg.get("reasoning")
    content = msg.get("content") or ""
    if reasoning and not args.hide_thinking:
        print(f"[thinking]\n{reasoning}\n[/thinking]\n", file=sys.stderr)
    print(content)
    return 0


def _add_endpoint_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--url", help="Override public service URL")
    sp.add_argument("--api-token", help="Override Bearer API token")


def configure_cli(parser, commands, up):
    mp = commands.add_parser("models", help="Show served Nemotron Lightning models and GPU runtime parameters")
    mp.add_argument("--json", action="store_true", help="Output raw JSON")
    _add_endpoint_flags(mp)

    cp = commands.add_parser("chat", help="Send a chat completion request to /v1/chat/completions")
    cp.add_argument("prompt", help="User prompt")
    cp.add_argument("--system", default=None, help="Optional system prompt")
    cp.add_argument(
        "--thinking",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable reasoning mode via chat_template_kwargs.enable_thinking (default: enabled)",
    )
    cp.add_argument("--hide-thinking", action="store_true", help="Suppress printing reasoning_content to stderr")
    cp.add_argument(
        "--force-nonempty-content",
        action="store_true",
        help="Pass chat_template_kwargs.force_nonempty_content=True for coding-agent tool loops",
    )
    cp.add_argument("--max-tokens", type=int, default=1024, help="Maximum output tokens (default: 1024)")
    cp.add_argument("--temperature", type=float, default=1.0, help="Sampling temperature (default: 1.0)")
    cp.add_argument("--top-p", type=float, default=0.95, help="Top-p nucleus sampling (default: 0.95)")
    cp.add_argument(
        "--stream",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Stream tokens via SSE",
    )
    cp.add_argument("-m", "--model", default=None, help="Served model name override")
    cp.add_argument("--json", action="store_true", help="Output raw OpenAI JSON response")
    cp.add_argument("--timeout", type=nonnegative_seconds, default=300, help="HTTP timeout in seconds (0 = unlimited)")
    _add_endpoint_flags(cp)

    for flag, spec in UP_ENV_FLAGS.items():
        flags = spec.get("flags") or (flag,)
        kwargs: dict[str, Any] = {"dest": "up_" + spec["env"], "help": spec["help"]}
        if "choices" in spec:
            kwargs["choices"] = spec["choices"]
        if "type" in spec:
            kwargs["type"] = spec["type"]
        up.add_argument(*flags, **kwargs)


def prepare_up(args):
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for spec in UP_ENV_FLAGS.values():
        env_key = spec["env"]
        value = getattr(args, "up_" + env_key, None)
        if value is not None:
            SERVICE.env[env_key] = str(value)


if __name__ == "__main__":
    from cli_support import run_cli

    run_cli(
        lambda: main(
            SERVICE,
            configure=configure_cli,
            prepare_up=prepare_up,
            handlers={
                "models": cmd_models,
                "chat": cmd_chat,
            },
        )
    )
