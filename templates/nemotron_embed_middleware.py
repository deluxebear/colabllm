"""Authenticated ASGI middleware and retrieval helpers for Nemotron-3-Embed-1B-BF16."""
from __future__ import annotations

import asyncio
import base64
from http import HTTPStatus
import json
import math
import os
from pathlib import Path
import struct
import subprocess
from typing import Any
from urllib.parse import parse_qs

from colab_asgi_common import tail_service_log, verify_bearer_auth

try:
    from starlette.datastructures import Headers
    from starlette.responses import JSONResponse, Response
    from starlette.types import ASGIApp, Message, Receive, Scope, Send
except ImportError:  # pragma: no cover - local unit-test fallback without starlette
    ASGIApp = Receive = Scope = Send = Message = Any  # type: ignore[assignment,misc]

    class Headers:  # type: ignore[no-redef]
        def __init__(self, scope: dict[str, Any]) -> None:
            self._d = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}

        def get(self, key: str, default: str = "") -> str:
            return self._d.get(key.lower(), default)

    class Response:  # type: ignore[no-redef]
        def __init__(self, content: bytes = b"", status_code: int = 200, media_type: str | None = None) -> None:
            self.body = content
            self.status_code = int(status_code)
            self.media_type = media_type

        async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
            hdrs = [(b"content-length", str(len(self.body)).encode("ascii"))]
            if self.media_type:
                hdrs.append((b"content-type", self.media_type.encode("ascii")))
            await send({"type": "http.response.start", "status": self.status_code, "headers": hdrs})
            await send({"type": "http.response.body", "body": self.body, "more_body": False})

    class JSONResponse(Response):  # type: ignore[no-redef]
        def __init__(self, content: Any, status_code: int = 200) -> None:
            super().__init__(json.dumps(content).encode("utf-8"), status_code=status_code, media_type="application/json")


API_TOKEN = os.environ.get("CT_API_TOKEN", "")
SERVICE_PORT = int((os.environ.get("CT_SERVICE_PORT") or "").strip() or "8000")
DATA_DIR = Path(os.environ.get("CT_DATA_DIR", "/content/drive/MyDrive/colab-llm/nemotron-embed"))
MODEL_REPO = os.environ.get("CT_NEMOTRON_EMBED_REPO", "nvidia/Nemotron-3-Embed-1B-BF16").strip()
MODEL_ALIAS = os.environ.get("CT_NEMOTRON_EMBED_ALIAS", "nemotron-embed").strip()
DTYPE = os.environ.get("CT_NEMOTRON_EMBED_DTYPE", "bfloat16").strip().lower() or "bfloat16"
QUANTIZATION = os.environ.get("CT_NEMOTRON_EMBED_QUANTIZATION", "none").strip().lower() or "none"
MAX_MODEL_LEN = int((os.environ.get("CT_NEMOTRON_EMBED_MAX_MODEL_LEN") or "").strip() or "32768")
MAX_NUM_BATCHED_TOKENS = int(
    (os.environ.get("CT_NEMOTRON_EMBED_MAX_BATCHED_TOKENS") or "").strip() or str(MAX_MODEL_LEN)
)
MAX_NUM_SEQS = int((os.environ.get("CT_NEMOTRON_EMBED_MAX_NUM_SEQS") or "").strip() or "64")
MAX_BODY_BYTES = 64 * 1024 * 1024
EMBEDDING_DIM = 2048

PROMPT_PREFIXES: dict[str, str] = {
    "query": "query: ",
    "document": "passage: ",
    "passage": "passage: ",
}

CORS_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
    (b"access-control-allow-headers", b"Authorization, Content-Type, X-API-Key"),
    (b"access-control-max-age", b"86400"),
)


def _verify_auth(headers: Any) -> bool:
    return verify_bearer_auth(headers, API_TOKEN)


def _inject_cors_headers(raw_headers: list[tuple[bytes, bytes]]) -> list[tuple[bytes, bytes]]:
    existing = {k.lower() for k, _ in raw_headers}
    merged = list(raw_headers)
    for ck, cv in CORS_HEADERS:
        if ck not in existing:
            merged.append((ck, cv))
    return merged


def _error_response(status_code: int, message: str, *, err_type: str = "invalid_request_error") -> JSONResponse:
    return JSONResponse(
        {
            "error": {
                "message": message,
                "type": err_type,
                "code": int(status_code),
            }
        },
        status_code=int(status_code),
    )


def _gpu_summary() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total,compute_cap", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=10,
        ).strip()
        return out or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "cpu/no-gpu"


def _build_info_payload() -> dict[str, Any]:
    served = list(dict.fromkeys([m for m in (MODEL_REPO, MODEL_ALIAS, "nemotron-embed") if m]))
    return {
        "service": "nemotron-embed",
        "model_repo": MODEL_REPO,
        "model_alias": MODEL_ALIAS,
        "served_models": served,
        "dtype": DTYPE,
        "quantization": QUANTIZATION,
        "embedding_dim": 2048,
        "matryoshka_slicing": True,
        "normalization": "l2",
        "pooling": "mean",
        "max_model_len": MAX_MODEL_LEN,
        "max_num_batched_tokens": MAX_NUM_BATCHED_TOKENS,
        "max_num_seqs": MAX_NUM_SEQS,
        "prompts": {
            "query": "query: ",
            "document": "passage: ",
        },
        "endpoints": [
            "/v1/models",
            "/v1/embeddings",
            "/v2/embed",
            "/health",
            "/api/ct/info",
            "/api/ct/logs",
        ],
        "gpu": _gpu_summary(),
    }


def _apply_prompt_prefix(text: str, prefix: str) -> str:
    if text.startswith(("query: ", "passage: ")):
        return text
    return prefix + text


def _prepare_embeddings_request(raw_body: bytes) -> tuple[bytes, bool, int | None, str]:
    """Optionally rewrite OpenAI `/v1/embeddings` requests (`input_type`/`prompt_name`/`dimensions`)."""
    if not raw_body:
        return raw_body, False, None, "float"
    if b"input_type" not in raw_body and b"prompt_name" not in raw_body and b"dimensions" not in raw_body:
        return raw_body, False, None, "float"
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        raise ValueError(f"Invalid JSON request body: {err}") from err
    if not isinstance(payload, dict):
        return raw_body, False, None, "float"

    has_it = "input_type" in payload
    has_pn = "prompt_name" in payload
    has_dim = "dimensions" in payload
    if not has_it and not has_pn and not has_dim:
        return raw_body, False, None, "float"

    encoding_format = str(payload.get("encoding_format") or "float").strip().lower() or "float"

    target_dims: int | None = None
    if has_dim:
        raw_dims = payload.pop("dimensions", None)
        if raw_dims is not None:
            if isinstance(raw_dims, bool) or not isinstance(raw_dims, int) or raw_dims < 1 or raw_dims > EMBEDDING_DIM:
                raise ValueError(f"Invalid 'dimensions': expected integer between 1 and {EMBEDDING_DIM}")
            target_dims = int(raw_dims)

    raw_it = payload.pop("input_type", None)
    raw_pn = payload.pop("prompt_name", None)
    if raw_it is not None and raw_pn is not None and str(raw_it).strip().lower() != str(raw_pn).strip().lower():
        raise ValueError("Conflicting 'input_type' and 'prompt_name' values")

    selected = raw_it if raw_it is not None else raw_pn
    if selected is not None:
        if not isinstance(selected, str):
            raise ValueError("Invalid 'input_type': expected string ('query', 'document', or 'passage')")

        key = selected.strip().lower()
        if key not in PROMPT_PREFIXES:
            raise ValueError(
                f"Unsupported input_type {selected!r}; expected one of: query, document, passage"
            )
        prefix = PROMPT_PREFIXES[key]

        inp = payload.get("input")
        if isinstance(inp, str):
            payload["input"] = _apply_prompt_prefix(inp, prefix)
        elif isinstance(inp, list):
            updated: list[Any] = []
            for item in inp:
                if isinstance(item, str):
                    updated.append(_apply_prompt_prefix(item, prefix))
                else:
                    updated.append(item)
            payload["input"] = updated

    return json.dumps(payload, ensure_ascii=False).encode("utf-8"), True, target_dims, encoding_format


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0.0:
        return [x / norm for x in vec]
    return vec


def _slice_and_normalize_embeddings(raw_response: bytes, target_dims: int, encoding_format: str) -> bytes:
    """Slice OpenAI `/v1/embeddings` vectors to `target_dims` and L2 re-normalize them."""
    try:
        payload = json.loads(raw_response.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return raw_response
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return raw_response

    for item in payload["data"]:
        if not isinstance(item, dict) or "embedding" not in item:
            continue
        emb = item["embedding"]
        if encoding_format == "base64" and isinstance(emb, str):
            try:
                raw_vec = base64.b64decode(emb)
            except (ValueError, TypeError):
                continue
            if len(raw_vec) >= 4 and len(raw_vec) % 4 == 0:
                count = len(raw_vec) // 4
                vec = list(struct.unpack(f"<{count}f", raw_vec))[:target_dims]
                normed = _l2_normalize(vec)
                item["embedding"] = base64.b64encode(struct.pack(f"<{len(normed)}f", *normed)).decode("ascii")
        elif isinstance(emb, list):
            vec = [float(x) for x in emb[:target_dims]]
            item["embedding"] = _l2_normalize(vec)

    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


async def _read_bounded_body(receive: Receive, max_bytes: int = MAX_BODY_BYTES) -> bytes | None:
    chunks: list[bytes] = []
    total = 0
    while True:
        msg = await receive()
        if msg["type"] == "http.request":
            body = msg.get("body", b"")
            if body:
                total += len(body)
                if total > max_bytes:
                    raise OverflowError(f"Request body exceeds limit ({max_bytes} bytes)")
                chunks.append(body)
            if not msg.get("more_body", False):
                return b"".join(chunks)
        elif msg["type"] == "http.disconnect":
            return None


def _with_rewritten_request(scope: Scope, *, length: int) -> Scope:
    new_scope = dict(scope)
    raw_headers = [
        (k, v)
        for (k, v) in scope.get("headers", [])
        if k.lower() not in (b"content-length", b"content-type")
    ]
    raw_headers.append((b"content-type", b"application/json"))
    raw_headers.append((b"content-length", str(length).encode("ascii")))
    new_scope["headers"] = raw_headers
    return new_scope


class NemotronEmbedMiddleware:
    """ASGI middleware enforcing fail-closed Bearer auth and Nemotron-3-Embed retrieval convenience."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        if scope["type"] == "http" and scope.get("method") == "OPTIONS":
            resp = Response(status_code=HTTPStatus.NO_CONTENT)

            async def cors_options_send(message: Message) -> None:
                if message["type"] == "http.response.start":
                    message = dict(message)
                    message["headers"] = _inject_cors_headers(list(message.get("headers", [])))
                await send(message)

            await resp(scope, receive, cors_options_send)
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = dict(message)
                message["headers"] = _inject_cors_headers(list(message.get("headers", [])))
            await send(message)

        root_path = scope.get("root_path", "")
        path = scope["path"].removeprefix(root_path)
        headers = Headers(scope=scope)

        if not _verify_auth(headers):
            resp = _error_response(
                HTTPStatus.UNAUTHORIZED,
                "Unauthorized: invalid or missing Bearer token",
                err_type="AuthenticationError",
            )
            await resp(scope, receive, send_with_cors)
            return

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET")

        if method == "GET" and path == "/api/ct/info":
            resp = JSONResponse(_build_info_payload())
            await resp(scope, receive, send_with_cors)
            return

        if method == "GET" and path == "/api/ct/logs":
            qs = parse_qs((scope.get("query_string") or b"").decode("utf-8", errors="replace"))
            try:
                n_lines = int((qs.get("lines") or ["120"])[0])
            except ValueError:
                n_lines = 120
            resp = JSONResponse(tail_service_log(log_file=Path("/content/ct/service.log"), lines=n_lines))
            await resp(scope, receive, send_with_cors)
            return

        if method == "POST" and path == "/v1/embeddings":
            try:
                raw_body = await _read_bounded_body(receive)
            except OverflowError as err:
                resp = _error_response(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(err))
                await resp(scope, receive, send_with_cors)
                return
            if raw_body is None:
                return

            try:
                forward_body, rewritten, target_dims, encoding_format = _prepare_embeddings_request(raw_body)
            except ValueError as err:
                resp = _error_response(HTTPStatus.BAD_REQUEST, str(err))
                await resp(scope, receive, send_with_cors)
                return

            body_sent = False

            async def replay_receive() -> Message:
                nonlocal body_sent
                if not body_sent:
                    body_sent = True
                    return {"type": "http.request", "body": forward_body, "more_body": False}
                return await receive()

            target_scope = _with_rewritten_request(scope, length=len(forward_body)) if rewritten else scope
            if target_dims is not None and target_dims < EMBEDDING_DIM:
                resp_start: dict[str, Any] | None = None
                resp_chunks: list[bytes] = []

                async def capture_and_slice_send(message: Message) -> None:
                    nonlocal resp_start
                    if message["type"] == "http.response.start":
                        resp_start = dict(message)
                        return
                    if message["type"] == "http.response.body":
                        chunk = message.get("body", b"")
                        if chunk:
                            resp_chunks.append(chunk)
                        if message.get("more_body", False):
                            return
                        full_body = b"".join(resp_chunks)
                        if resp_start is None:
                            return
                        status = int(resp_start.get("status", 200))
                        hdrs = list(resp_start.get("headers", []))
                        ctype = ""
                        for k, v in hdrs:
                            if k.lower() == b"content-type":
                                ctype = v.decode("latin1").lower()
                                break
                        if status == 200 and "application/json" in ctype:
                            full_body = _slice_and_normalize_embeddings(full_body, target_dims, encoding_format)
                            hdrs = [(k, v) for (k, v) in hdrs if k.lower() != b"content-length"]
                            hdrs.append((b"content-length", str(len(full_body)).encode("ascii")))
                        resp_start["headers"] = _inject_cors_headers(hdrs)
                        await send(resp_start)
                        await send({"type": "http.response.body", "body": full_body, "more_body": False})
                        return
                    await send(message)

                await self.app(target_scope, replay_receive, capture_and_slice_send)
            else:
                await self.app(target_scope, replay_receive, send_with_cors)
            return

        await self.app(scope, receive, send_with_cors)


nemotron_embed_middleware = NemotronEmbedMiddleware
