#!/usr/bin/env python3
"""NVIDIA Nemotron-3.5-Rerank-8B-BF16 multimodal reranking on Colab A100 (vLLM /classify + /v1/rerank).

  colabllm nemotron-rerank up                              # A100 GPU (default) + configured tunnel
  colabllm nemotron-rerank models                          # List served models & runtime parameters
  colabllm nemotron-rerank rerank -q "What is NeMo?" "NeMo builds LLMs." "Bananas are yellow."
  colabllm nemotron-rerank rerank -q "Architecture?" --image ./diagram.png "Text doc"
  colabllm nemotron-rerank classify -q "What is NeMo?" --text "NeMo..." --image ./diagram.png
  colabllm nemotron-rerank status | info | logs -f | down

Endpoints (all require `Authorization: Bearer <api_token>`):
  - Standard rerank:  POST /v1/rerank (also /v2/rerank, /rerank) supporting text, image & image+text docs
  - Native vLLM:      POST /classify (query/document chat messages), GET /v1/models
See docs/nemotron-rerank.md.
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
from pathlib import Path
import sys
from typing import Any
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from cli_support import CliError, http_timeout, nonnegative_seconds, resolve_endpoint, safe_urlopen  # noqa: E402
from colabsvc import Service, State, die, log, main  # noqa: E402

BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
)

SERVICE = Service(
    name="nemotron-rerank",
    notebook="nemotron-rerank.ipynb",
    service_port=8000,
    auth="builtin",
    public_port=8000,
    gpu="A100",
    default_hostname="rerank",
    ready_timeout=3600,
    health_path="/health",
    env={
        "CT_NEMOTRON_RERANK_MODEL": "nvidia/Nemotron-3.5-Rerank-8B-BF16",
        "CT_NEMOTRON_RERANK_ALIAS": "nemotron-rerank",
        "CT_NEMOTRON_RERANK_DTYPE": "bfloat16",
        "CT_NEMOTRON_RERANK_MAX_MODEL_LEN": "32768",
        "CT_NEMOTRON_RERANK_MAX_NUM_SEQS": "4",
        "CT_NEMOTRON_RERANK_GPU_MEM": "0.85",
    },
)

_BASE_ENV = dict(SERVICE.env)

UP_ENV_FLAGS: dict[str, dict[str, Any]] = {
    "--model": {
        "env": "CT_NEMOTRON_RERANK_MODEL",
        "help": "Hugging Face repo ID (default: nvidia/Nemotron-3.5-Rerank-8B-BF16)",
    },
    "--alias": {
        "env": "CT_NEMOTRON_RERANK_ALIAS",
        "help": "Short served model alias alongside repo ID (default: nemotron-rerank)",
    },
    "--dtype": {
        "env": "CT_NEMOTRON_RERANK_DTYPE",
        "choices": ("bfloat16", "float16"),
        "help": "Model dtype (default: bfloat16; requires sm>=8.0 for bf16)",
    },
    "--max-model-len": {
        "env": "CT_NEMOTRON_RERANK_MAX_MODEL_LEN",
        "type": int,
        "help": "Maximum combined query+document sequence length (default: 32768)",
    },
    "--max-num-seqs": {
        "env": "CT_NEMOTRON_RERANK_MAX_NUM_SEQS",
        "type": int,
        "help": "Max concurrent rerank sequences in vLLM (default: 4)",
    },
    "--gpu-mem-util": {
        "env": "CT_NEMOTRON_RERANK_GPU_MEM",
        "type": float,
        "help": "vLLM --gpu-memory-utilization in [0.2, 0.95] (default: 0.85)",
    },
}


def _get_endpoint(url_override: str | None = None, token_override: str | None = None) -> tuple[str, str]:
    return resolve_endpoint(
        State(SERVICE).load(),
        url_override,
        token_override,
        url_env="NEMOTRON_RERANK_URL",
        token_env="NEMOTRON_RERANK_API_TOKEN",
    )


def _http_json(
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: int | float | None = 180,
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
        if "nemotron-rerank" in ids:
            return "nemotron-rerank"
        if ids:
            return str(ids[0])
    return _BASE_ENV["CT_NEMOTRON_RERANK_ALIAS"]


def _image_to_data_uri(path_spec: str) -> str:
    p = Path(path_spec).expanduser()
    if not p.is_file():
        raise CliError(f"Image file not found: {path_spec}")
    raw = p.read_bytes()
    if not raw:
        raise CliError(f"Image file is empty: {path_spec}")
    mime, _ = mimetypes.guess_type(p.name)
    if not mime or not mime.startswith("image/"):
        mime = "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _load_docs_file(path_spec: str) -> list[Any]:
    p = Path(path_spec).expanduser()
    if not p.is_file():
        raise CliError(f"Documents file not found: {path_spec}")
    raw = p.read_text(encoding="utf-8").strip()
    if not raw:
        raise CliError(f"Documents file is empty: {path_spec}")
    suffix = p.suffix.lower()
    if suffix == ".json":
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            raise CliError(f"JSON file {path_spec} must contain a list of documents")
        return parsed
    if suffix == ".jsonl":
        return [json.loads(line) for line in raw.splitlines() if line.strip()]
    return [line.strip() for line in raw.splitlines() if line.strip()]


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
        f"dtype={info.get('dtype', 'bfloat16')} max_len={info.get('max_model_len', 32768)} "
        f"max_seqs={info.get('max_num_seqs', 4)}"
    )
    return 0


def cmd_rerank(args: argparse.Namespace) -> int:
    docs: list[Any] = list(args.documents or [])
    if args.docs_file:
        docs.extend(_load_docs_file(args.docs_file))
    for img_path in args.image or []:
        docs.append({"image": _image_to_data_uri(img_path)})
    if not docs:
        raise CliError("No candidate documents provided. Pass positional text(s), --docs-file, or --image.")

    base_url, token = _get_endpoint(args.url, args.api_token)
    model = _resolve_model_name(base_url, token, args.model)

    payload: dict[str, Any] = {
        "model": model,
        "query": args.query,
        "documents": docs,
        "return_documents": bool(args.return_documents),
        "use_activation": bool(args.sigmoid),
    }
    if args.top_n is not None:
        if args.top_n < 1:
            die("--top-n must be >= 1")
        payload["top_n"] = args.top_n

    code, data = _http_json(f"{base_url}/v1/rerank", token, payload, timeout=args.timeout)
    if code != 200:
        raise CliError(f"POST /v1/rerank failed (HTTP {code}): {json.dumps(data, ensure_ascii=False)}")

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0

    for rank, item in enumerate(data.get("results") or [], 1):
        idx = item.get("index")
        score = float(item.get("relevance_score", 0.0))
        doc_obj = docs[idx] if isinstance(idx, int) and 0 <= idx < len(docs) else ""
        if isinstance(doc_obj, dict):
            summary = str(doc_obj.get("text") or "[image]")
        else:
            summary = str(doc_obj)
        summary = summary.replace("\n", " ")
        if len(summary) > 90:
            summary = summary[:87] + "..."
        print(f"#{rank} (doc[{idx}] score={score:.4f}): {summary}")
    return 0


def cmd_classify(args: argparse.Namespace) -> int:
    content: list[dict[str, Any]] = []
    if args.text:
        content.append({"type": "text", "text": args.text})
    if args.image:
        content.append({"type": "image_url", "image_url": {"url": _image_to_data_uri(args.image)}})
    if not content:
        raise CliError("Provide --text and/or --image for the candidate document.")

    base_url, token = _get_endpoint(args.url, args.api_token)
    model = _resolve_model_name(base_url, token, args.model)
    payload = {
        "model": model,
        "messages": [
            {"role": "query", "content": [{"type": "text", "text": args.query}]},
            {"role": "document", "content": content},
        ],
        "add_special_tokens": False,
        "use_activation": bool(args.sigmoid),
    }
    code, data = _http_json(f"{base_url}/classify", token, payload, timeout=args.timeout)
    if code != 200:
        raise CliError(f"POST /classify failed (HTTP {code}): {json.dumps(data, ensure_ascii=False)}")
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return 0
    score = float(((data.get("data") or [{}])[0].get("probs") or [0.0])[0])
    print(f"score={score:.6f} (use_activation={bool(args.sigmoid)})")
    return 0


def _add_endpoint_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--url", help="Override public service URL")
    sp.add_argument("--api-token", help="Override Bearer API token")


def configure_cli(parser, commands, up):
    mp = commands.add_parser("models", help="Show served reranker models and GPU runtime parameters")
    mp.add_argument("--json", action="store_true", help="Output raw JSON")
    _add_endpoint_flags(mp)

    rp = commands.add_parser("rerank", help="Rerank text, image, or multimodal documents via /v1/rerank")
    rp.add_argument("-q", "--query", required=True, help="Query text")
    rp.add_argument("documents", nargs="*", help="Candidate text documents")
    rp.add_argument("--docs-file", help="Load candidate documents from .txt, .json, or .jsonl")
    rp.add_argument("--image", action="append", help="Add a local image file as a candidate document (repeatable)")
    rp.add_argument("-n", "--top-n", type=int, default=None, help="Return only Top-N ranked results")
    rp.add_argument("--return-documents", action="store_true", help="Include document payloads in JSON output")
    rp.add_argument("--sigmoid", action="store_true", help="Apply sigmoid activation (0..1) instead of raw logit")
    rp.add_argument("-m", "--model", default=None, help="Served model name override")
    rp.add_argument("--json", action="store_true", help="Output full JSON response")
    rp.add_argument("--timeout", type=nonnegative_seconds, default=180, help="HTTP timeout in seconds (0 = unlimited)")
    _add_endpoint_flags(rp)

    cp = commands.add_parser("classify", help="Score one query/document pair directly via /classify")
    cp.add_argument("-q", "--query", required=True, help="Query text")
    cp.add_argument("--text", default="", help="Candidate document text")
    cp.add_argument("--image", default="", help="Candidate document image file path")
    cp.add_argument("--sigmoid", action="store_true", help="Apply sigmoid activation instead of raw logit")
    cp.add_argument("-m", "--model", default=None, help="Served model name override")
    cp.add_argument("--json", action="store_true", help="Output raw JSON")
    cp.add_argument("--timeout", type=nonnegative_seconds, default=180, help="HTTP timeout in seconds (0 = unlimited)")
    _add_endpoint_flags(cp)

    for flag, spec in UP_ENV_FLAGS.items():
        kwargs: dict[str, Any] = {"dest": "up_" + spec["env"], "help": spec["help"]}
        if "choices" in spec:
            kwargs["choices"] = spec["choices"]
        if "type" in spec:
            kwargs["type"] = spec["type"]
        up.add_argument(flag, **kwargs)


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
                "rerank": cmd_rerank,
                "classify": cmd_classify,
            },
        )
    )
