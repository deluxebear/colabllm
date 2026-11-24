#!/usr/bin/env python3
"""NVIDIA Nemotron-3-Embed-1B-BF16 text embedding runtime on Colab L4 (vLLM OpenAI /v1/embeddings + Cohere /v2/embed).

  colabllm nemotron-embed up                                # L4 GPU (default) + configured tunnel
  colabllm nemotron-embed up --quantization fp8             # Optional FP8 on Ada/Hopper (L4/H100)
  colabllm nemotron-embed models                            # List served models & runtime parameters
  colabllm nemotron-embed embed "Hello world" --input-type query
  colabllm nemotron-embed similarity -q "What is RAG?" "RAG combines retrieval..." "Bananas are yellow."
  colabllm nemotron-embed status | info | logs -f | down

Endpoints (all require `Authorization: Bearer <api_token>`):
  - OpenAI-compatible: GET /v1/models, POST /v1/embeddings (2048-dim, optional `dimensions` slicing)
  - Retrieval-native:  POST /v2/embed (`input_type: "query"|"document"` applies saved prompts automatically)
See docs/nemotron-embed.md.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
from pathlib import Path
import struct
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
    name="nemotron-embed",
    notebook="nemotron-embed.ipynb",
    service_port=8000,
    auth="builtin",
    public_port=8000,
    gpu="L4",
    default_hostname="embed",
    ready_timeout=2400,
    health_path="/health",
    env={
        "CT_NEMOTRON_EMBED_MODEL": "nvidia/Nemotron-3-Embed-1B-BF16",
        "CT_NEMOTRON_EMBED_ALIAS": "nemotron-embed",
        "CT_NEMOTRON_EMBED_DTYPE": "bfloat16",
        "CT_NEMOTRON_EMBED_QUANTIZATION": "none",
        "CT_NEMOTRON_EMBED_MAX_MODEL_LEN": "32768",
        "CT_NEMOTRON_EMBED_MAX_BATCHED_TOKENS": "32768",
        "CT_NEMOTRON_EMBED_MAX_NUM_SEQS": "64",
        "CT_NEMOTRON_EMBED_GPU_MEM": "0.85",
    },
)

_BASE_ENV = dict(SERVICE.env)

UP_ENV_FLAGS: dict[str, dict[str, Any]] = {
    "--model": {
        "env": "CT_NEMOTRON_EMBED_MODEL",
        "help": "Hugging Face repo ID (default: nvidia/Nemotron-3-Embed-1B-BF16)",
    },
    "--alias": {
        "env": "CT_NEMOTRON_EMBED_ALIAS",
        "help": "Short served model alias alongside repo ID (default: nemotron-embed)",
    },
    "--dtype": {
        "env": "CT_NEMOTRON_EMBED_DTYPE",
        "choices": ("bfloat16", "float16"),
        "help": "Model precision dtype (default: bfloat16; requires sm>=8.0 for bf16)",
    },
    "--quantization": {
        "env": "CT_NEMOTRON_EMBED_QUANTIZATION",
        "choices": ("none", "fp8"),
        "help": "Optional quantization: none (BF16 default) or fp8 (fp8_per_tensor on Ada/Hopper sm>=8.9)",
    },
    "--max-model-len": {
        "env": "CT_NEMOTRON_EMBED_MAX_MODEL_LEN",
        "type": int,
        "help": "Maximum sequence length per input (default: 32768)",
    },
    "--max-num-batched-tokens": {
        "env": "CT_NEMOTRON_EMBED_MAX_BATCHED_TOKENS",
        "type": int,
        "help": "Max batched tokens per step; must be >= max-model-len (default: 32768)",
    },
    "--max-num-seqs": {
        "env": "CT_NEMOTRON_EMBED_MAX_NUM_SEQS",
        "type": int,
        "help": "Max concurrent sequences in vLLM scheduler (default: 64 on L4, 128 on >=32 GiB)",
    },
    "--gpu-mem-util": {
        "env": "CT_NEMOTRON_EMBED_GPU_MEM",
        "type": float,
        "help": "vLLM --gpu-memory-utilization in [0.2, 0.95] (default: 0.85)",
    },
}


def _get_endpoint(url_override: str | None = None, token_override: str | None = None) -> tuple[str, str]:
    return resolve_endpoint(
        State(SERVICE).load(),
        url_override,
        token_override,
        url_env="NEMOTRON_EMBED_URL",
        token_env="NEMOTRON_EMBED_API_TOKEN",
    )


def _http_json(
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: int | float | None = 120,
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


def _collect_texts(positional: list[str], file_spec: str | None, *, label: str = "input text") -> list[str]:
    texts = [t for t in positional if t is not None]
    if file_spec:
        if file_spec == "-":
            raw = sys.stdin.read()
        else:
            p = Path(file_spec).expanduser()
            if not p.is_file():
                raise CliError(f"Input file not found: {file_spec}")
            raw = p.read_text(encoding="utf-8")
        for line in raw.splitlines():
            s = line.strip()
            if s:
                texts.append(s)
    if not texts:
        raise CliError(f"No {label} provided. Pass positional text(s) or --file.")
    return texts


def _resolve_model_name(base_url: str, token: str, explicit_model: str | None) -> str:
    if explicit_model:
        return explicit_model
    code, models_data = _http_json(f"{base_url}/v1/models", token, timeout=30)
    if code == 200 and isinstance(models_data.get("data"), list):
        ids = [m.get("id") for m in models_data["data"] if isinstance(m, dict) and m.get("id")]
        if "nemotron-embed" in ids:
            return "nemotron-embed"
        if ids:
            return str(ids[0])
    return _BASE_ENV["CT_NEMOTRON_EMBED_ALIAS"]


def _decode_b64_floats(encoded: str) -> list[float]:
    raw = base64.b64decode(encoded)
    if len(raw) % 4 != 0:
        raise CliError(f"Invalid base64 float32 embedding length: {len(raw)}")
    count = len(raw) // 4
    return list(struct.unpack(f"<{count}f", raw))


def _l2_norm(vec: list[float]) -> float:
    return math.sqrt(sum(x * x for x in vec))


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    na = _l2_norm(a)
    nb = _l2_norm(b)
    if na == 0.0 or nb == 0.0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def _request_embeddings_batch(
    base_url: str,
    token: str,
    *,
    model: str,
    texts: list[str],
    endpoint: str,
    input_type: str,
    dimensions: int | None,
    encoding_format: str,
    timeout: int | float | None,
) -> tuple[list[list[float]], dict[str, Any]]:
    if endpoint == "v2":
        body: dict[str, Any] = {
            "model": model,
            "texts": texts,
            "input_type": "document" if input_type in ("none", "passage") else input_type,
            "embedding_types": ["float"],
            "truncate": "END",
        }
        if dimensions is not None:
            body["output_dimension"] = dimensions
        code, resp = _http_json(f"{base_url}/v2/embed", token, body, timeout=timeout)
        if code != 200:
            raise CliError(f"POST /v2/embed failed (HTTP {code}): {json.dumps(resp, ensure_ascii=False)}")
        vecs = ((resp.get("embeddings") or {}).get("float")) or []
        if not isinstance(vecs, list) or len(vecs) != len(texts):
            raise CliError(f"Unexpected /v2/embed response shape: {json.dumps(resp, ensure_ascii=False)[:400]}")
        return [[float(v) for v in row] for row in vecs], resp

    body = {
        "model": model,
        "input": texts,
        "encoding_format": encoding_format,
    }
    if input_type and input_type != "none":
        body["input_type"] = input_type
    if dimensions is not None:
        body["dimensions"] = dimensions
    code, resp = _http_json(f"{base_url}/v1/embeddings", token, body, timeout=timeout)
    if code != 200:
        raise CliError(f"POST /v1/embeddings failed (HTTP {code}): {json.dumps(resp, ensure_ascii=False)}")
    items = sorted((resp.get("data") or []), key=lambda item: item.get("index", 0))
    if len(items) != len(texts):
        raise CliError(f"Unexpected /v1/embeddings response shape: {json.dumps(resp, ensure_ascii=False)[:400]}")
    out_vecs: list[list[float]] = []
    for item in items:
        emb = item.get("embedding")
        if isinstance(emb, str):
            out_vecs.append(_decode_b64_floats(emb))
        elif isinstance(emb, list):
            out_vecs.append([float(v) for v in emb])
        else:
            raise CliError(f"Unsupported embedding entry in response: {type(emb).__name__}")
    return out_vecs, resp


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
        f"dtype={info.get('dtype', 'bfloat16')} quant={info.get('quantization', 'none')} "
        f"dim={info.get('embedding_dim', 2048)} max_len={info.get('max_model_len', 32768)}"
    )
    return 0


def cmd_embed(args: argparse.Namespace) -> int:
    if args.batch_size < 1:
        die("--batch-size must be >= 1")
    if args.dimensions is not None and (args.dimensions < 1 or args.dimensions > 2048):
        die("--dimensions must be between 1 and 2048")
    texts = _collect_texts(args.texts, args.file, label="input text")
    base_url, token = _get_endpoint(args.url, args.api_token)
    model = _resolve_model_name(base_url, token, args.model)

    all_vectors: list[list[float]] = []
    raw_batches: list[dict[str, Any]] = []
    total_tokens = 0
    for offset in range(0, len(texts), args.batch_size):
        chunk = texts[offset : offset + args.batch_size]
        vecs, raw_resp = _request_embeddings_batch(
            base_url,
            token,
            model=model,
            texts=chunk,
            endpoint=args.endpoint,
            input_type=args.input_type,
            dimensions=args.dimensions,
            encoding_format=args.encoding_format,
            timeout=args.timeout,
        )
        all_vectors.extend(vecs)
        raw_batches.append(raw_resp)
        usage = raw_resp.get("usage")
        if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int):
            total_tokens += usage["total_tokens"]

    result = {
        "object": "list",
        "model": model,
        "endpoint": "/v2/embed" if args.endpoint == "v2" else "/v1/embeddings",
        "input_type": args.input_type,
        "dimensions": len(all_vectors[0]) if all_vectors else 0,
        "count": len(all_vectors),
        "total_tokens": total_tokens,
        "data": [
            {
                "object": "embedding",
                "index": idx,
                "text": txt,
                "embedding": vec,
            }
            for idx, (txt, vec) in enumerate(zip(texts, all_vectors))
        ],
    }

    if args.output:
        out_path = Path(args.output).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        log(f"Saved {len(all_vectors)} embedding(s) (dim={result['dimensions']}) -> {out_path}")

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    for idx, (txt, vec) in enumerate(zip(texts, all_vectors)):
        preview = ", ".join(f"{v:.5f}" for v in vec[:6])
        snippet = txt[:48] + ("..." if len(txt) > 48 else "")
        print(f"[{idx}] dim={len(vec)} norm={_l2_norm(vec):.4f} [{preview}, ...] | {snippet}")
    return 0


def cmd_similarity(args: argparse.Namespace) -> int:
    if args.dimensions is not None and (args.dimensions < 1 or args.dimensions > 2048):
        die("--dimensions must be between 1 and 2048")
    queries = [q for q in (args.query or []) if q]
    if not queries:
        raise CliError("At least one --query (-q) is required.")
    docs = _collect_texts(args.documents, args.docs_file, label="document/passage")

    base_url, token = _get_endpoint(args.url, args.api_token)
    model = _resolve_model_name(base_url, token, args.model)

    q_vecs, _ = _request_embeddings_batch(
        base_url,
        token,
        model=model,
        texts=queries,
        endpoint=args.endpoint,
        input_type="query",
        dimensions=args.dimensions,
        encoding_format="float",
        timeout=args.timeout,
    )
    d_vecs, _ = _request_embeddings_batch(
        base_url,
        token,
        model=model,
        texts=docs,
        endpoint=args.endpoint,
        input_type="document",
        dimensions=args.dimensions,
        encoding_format="float",
        timeout=args.timeout,
    )

    matrix: list[list[float]] = []
    rankings: list[dict[str, Any]] = []
    top_k = args.top_k if args.top_k and args.top_k > 0 else len(docs)
    for qi, (q_text, qv) in enumerate(zip(queries, q_vecs)):
        row = [round(_cosine_similarity(qv, dv), 6) for dv in d_vecs]
        matrix.append(row)
        ranked = sorted(
            (
                {"doc_index": di, "score": row[di], "text": docs[di]}
                for di in range(len(docs))
            ),
            key=lambda item: item["score"],
            reverse=True,
        )[:top_k]
        rankings.append({"query_index": qi, "query": q_text, "top": ranked})

    payload = {
        "model": model,
        "endpoint": "/v2/embed" if args.endpoint == "v2" else "/v1/embeddings",
        "dimensions": len(q_vecs[0]) if q_vecs else 0,
        "queries": queries,
        "documents": docs,
        "scores": matrix,
        "rankings": rankings,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    for entry in rankings:
        print(f"Query [{entry['query_index']}]: {entry['query']}")
        for rank, item in enumerate(entry["top"], 1):
            snippet = item["text"].replace("\n", " ")
            if len(snippet) > 90:
                snippet = snippet[:87] + "..."
            print(f"  #{rank} (d[{item['doc_index']}] score={item['score']:.4f}): {snippet}")
    return 0


def _add_endpoint_flags(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--url", help="Override public service URL")
    sp.add_argument("--api-token", help="Override Bearer API token")


def configure_cli(parser, commands, up):
    mp = commands.add_parser("models", help="Show served embedding models and GPU runtime parameters")
    mp.add_argument("--json", action="store_true", help="Output raw JSON")
    _add_endpoint_flags(mp)

    ep = commands.add_parser("embed", help="Compute text embeddings via /v1/embeddings or /v2/embed")
    ep.add_argument("texts", nargs="*", help="One or more input texts")
    ep.add_argument("-f", "--file", help="Read one input text per line from UTF-8 file (or '-' for stdin)")
    ep.add_argument(
        "--endpoint",
        choices=("openai", "v2"),
        default="openai",
        help="Target endpoint: openai (/v1/embeddings, default) or v2 (/v2/embed)",
    )
    ep.add_argument(
        "--input-type",
        choices=("none", "query", "document", "passage"),
        default="none",
        help="Retrieval prompt mode: query ('query: '), document/passage ('passage: '), or none (default)",
    )
    ep.add_argument("-d", "--dimensions", type=int, default=None, help="Optional Matryoshka slice dimension (1..2048)")
    ep.add_argument(
        "--encoding-format",
        choices=("float", "base64"),
        default="float",
        help="OpenAI /v1/embeddings encoding_format (default: float)",
    )
    ep.add_argument("-m", "--model", default=None, help="Served model name override (default: auto-detected alias)")
    ep.add_argument("--batch-size", type=int, default=32, help="Batch size per HTTP call (default: 32)")
    ep.add_argument("-o", "--output", help="Write full embeddings JSON payload to a local file")
    ep.add_argument("--json", action="store_true", help="Output full JSON payload on stdout")
    ep.add_argument("--timeout", type=nonnegative_seconds, default=120, help="HTTP timeout in seconds (0 = unlimited)")
    _add_endpoint_flags(ep)

    sp = commands.add_parser("similarity", help="Compute query-vs-passage cosine similarity rankings")
    sp.add_argument("-q", "--query", action="append", required=True, help="Query text (repeatable)")
    sp.add_argument("documents", nargs="*", help="Document/passage texts")
    sp.add_argument("--docs-file", help="Read one passage per line from a UTF-8 file")
    sp.add_argument(
        "--endpoint",
        choices=("v2", "openai"),
        default="v2",
        help="Target endpoint: v2 (/v2/embed, default) or openai (/v1/embeddings)",
    )
    sp.add_argument("-d", "--dimensions", type=int, default=None, help="Optional Matryoshka slice dimension (1..2048)")
    sp.add_argument("-m", "--model", default=None, help="Served model name override")
    sp.add_argument("-k", "--top-k", type=int, default=None, help="Limit printed results per query to Top-K")
    sp.add_argument("--json", action="store_true", help="Output similarity matrix and rankings as JSON")
    sp.add_argument("--timeout", type=nonnegative_seconds, default=120, help="HTTP timeout in seconds (0 = unlimited)")
    _add_endpoint_flags(sp)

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
                "embed": cmd_embed,
                "similarity": cmd_similarity,
            },
        )
    )
