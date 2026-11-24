"""Authenticated ASGI middleware and Cohere-compatible /v1/rerank -> /classify adapter for Nemotron-3.5-Rerank-8B-BF16."""
from __future__ import annotations

import asyncio
from http import HTTPStatus
import json
import os
from pathlib import Path
import subprocess
from typing import Any
import urllib.error
from urllib.parse import parse_qs
import urllib.request
import uuid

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
DATA_DIR = Path(os.environ.get("CT_DATA_DIR", "/content/drive/MyDrive/colab-llm/nemotron-rerank"))
MODEL_REPO = os.environ.get("CT_NEMOTRON_RERANK_MODEL", "nvidia/Nemotron-3.5-Rerank-8B-BF16").strip()
MODEL_ALIAS = os.environ.get("CT_NEMOTRON_RERANK_ALIAS", "nemotron-rerank").strip()
DTYPE = os.environ.get("CT_NEMOTRON_RERANK_DTYPE", "bfloat16").strip().lower() or "bfloat16"
MAX_MODEL_LEN = int((os.environ.get("CT_NEMOTRON_RERANK_MAX_MODEL_LEN") or "").strip() or "32768")
MAX_NUM_SEQS = max(1, int((os.environ.get("CT_NEMOTRON_RERANK_MAX_NUM_SEQS") or "").strip() or "4"))
MAX_BODY_BYTES = 64 * 1024 * 1024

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
    served = list(dict.fromkeys([m for m in (MODEL_REPO, MODEL_ALIAS, "nemotron-rerank") if m]))
    return {
        "service": "nemotron-rerank",
        "model_repo": MODEL_REPO,
        "model_alias": MODEL_ALIAS,
        "served_models": served,
        "dtype": DTYPE,
        "max_model_len": MAX_MODEL_LEN,
        "max_num_seqs": MAX_NUM_SEQS,
        "limit_mm_per_prompt": {"image": 1},
        "pooler_config": {"seq_pooling_type": "MEAN", "use_activation": False},
        "multimodal": True,
        "endpoints": [
            "/v1/models",
            "/v1/rerank",
            "/v2/rerank",
            "/rerank",
            "/classify",
            "/health",
            "/api/ct/info",
            "/api/ct/logs",
        ],
        "gpu": _gpu_summary(),
    }


def _extract_image_url(val: Any) -> str:
    if isinstance(val, str):
        s = val.strip()
        if not s:
            raise ValueError("Empty image URL in document")
        return s
    if isinstance(val, dict):
        u = val.get("url")
        if isinstance(u, str) and u.strip():
            return u.strip()
    raise ValueError("Invalid image reference; expected URL/data-URI string or {'url': ...}")


def _normalize_content_blocks(items: list[Any]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    image_count = 0
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Each document content block must be a JSON object")
        btype = str(item.get("type") or "").strip().lower()
        if btype == "text":
            txt = item.get("text")
            if not isinstance(txt, str):
                raise ValueError("Text content block requires string 'text'")
            blocks.append({"type": "text", "text": txt})
        elif btype in ("image_url", "image"):
            raw_img = item.get("image_url") if "image_url" in item else item.get("image")
            url = _extract_image_url(raw_img)
            image_count += 1
            blocks.append({"type": "image_url", "image_url": {"url": url}})
        else:
            raise ValueError(f"Unsupported document content block type {btype!r}")
    if image_count > 1:
        raise ValueError("Each document may contain at most 1 image")
    if not blocks:
        raise ValueError("Document content block list must not be empty")
    return blocks


def _normalize_document(doc: Any, idx: int) -> tuple[list[dict[str, Any]], Any]:
    if isinstance(doc, str):
        if not doc:
            raise ValueError(f"Document at index {idx} must not be empty")
        return [{"type": "text", "text": doc}], doc

    if isinstance(doc, list):
        blocks = _normalize_content_blocks(doc)
        return blocks, doc

    if isinstance(doc, dict):
        if "content" in doc:
            content = doc.get("content")
            if not isinstance(content, list):
                raise ValueError(f"Document at index {idx} 'content' must be a list of content blocks")
            return _normalize_content_blocks(content), doc

        blocks: list[dict[str, Any]] = []
        txt = doc.get("text")
        if txt is not None:
            if not isinstance(txt, str):
                raise ValueError(f"Document at index {idx} 'text' must be a string")
            if txt:
                blocks.append({"type": "text", "text": txt})

        has_image = doc.get("image") is not None
        has_image_url = doc.get("image_url") is not None
        if has_image and has_image_url:
            raise ValueError(f"Document at index {idx} may contain at most 1 image")
        if has_image or has_image_url:
            raw_img = doc.get("image_url") if has_image_url else doc.get("image")
            blocks.append({"type": "image_url", "image_url": {"url": _extract_image_url(raw_img)}})

        if not blocks:
            raise ValueError(f"Document at index {idx} must include 'text' and/or 'image'/'image_url'")
        return blocks, doc

    raise ValueError(f"Unsupported document type at index {idx}: expected string, object, or block list")


def _parse_rerank_request(raw_body: bytes) -> dict[str, Any]:
    if not raw_body:
        raise ValueError("Request body is empty")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        raise ValueError(f"Invalid JSON request body: {err}") from err
    if not isinstance(payload, dict):
        raise ValueError("JSON request body must be an object")

    raw_query = payload.get("query")
    if isinstance(raw_query, dict):
        raw_query = raw_query.get("text")
    if not isinstance(raw_query, str) or not raw_query.strip():
        raise ValueError("'query' must be a non-empty string")

    documents = payload.get("documents")
    if not isinstance(documents, list) or not documents:
        raise ValueError("'documents' must be a non-empty list")

    normalized_docs = [_normalize_document(doc, idx) for idx, doc in enumerate(documents)]

    top_n = payload.get("top_n")
    if top_n is not None:
        if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1:
            raise ValueError("'top_n' must be a positive integer")

    return_documents = bool(payload.get("return_documents", False))
    use_activation = bool(payload.get("use_activation", False))
    model = str(payload.get("model") or MODEL_ALIAS or MODEL_REPO).strip()
    if not model:
        model = MODEL_REPO

    return {
        "model": model,
        "query": raw_query,
        "normalized_docs": normalized_docs,
        "top_n": top_n,
        "return_documents": return_documents,
        "use_activation": use_activation,
    }


def _call_classify(payload: dict[str, Any], timeout: int = 300) -> tuple[int, dict[str, Any]]:
    headers = {"Content-Type": "application/json"}
    if API_TOKEN:
        headers["Authorization"] = f"Bearer {API_TOKEN}"
    req = urllib.request.Request(
        f"http://127.0.0.1:{SERVICE_PORT}/classify",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else {})
    except urllib.error.HTTPError as err:
        raw_err = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw_err)
        except Exception:
            return err.code, {"error": {"message": raw_err, "code": err.code}}


async def _handle_rerank(parsed: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    sem = asyncio.Semaphore(MAX_NUM_SEQS)
    model = parsed["model"]
    query = parsed["query"]
    use_activation = parsed["use_activation"]
    return_documents = parsed["return_documents"]
    normalized_docs = parsed["normalized_docs"]

    async def score_one(idx: int, blocks: list[dict[str, Any]], raw_doc: Any) -> dict[str, Any]:
        classify_req = {
            "model": model,
            "messages": [
                {"role": "query", "content": [{"type": "text", "text": query}]},
                {"role": "document", "content": blocks},
            ],
            "add_special_tokens": False,
            "use_activation": use_activation,
        }
        async with sem:
            status, resp = await asyncio.to_thread(_call_classify, classify_req)
        if status != 200:
            raise RuntimeError(f"classify_http_{status}:{json.dumps(resp, ensure_ascii=False)}")
        data_items = resp.get("data") or []
        probs = (data_items[0].get("probs") or []) if data_items and isinstance(data_items[0], dict) else []
        if not probs:
            raise RuntimeError(f"classify_bad_response:{json.dumps(resp, ensure_ascii=False)[:300]}")
        usage = resp.get("usage") or {}
        toks = int(usage.get("total_tokens", 0)) if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int) else 0
        out: dict[str, Any] = {
            "index": idx,
            "relevance_score": float(probs[0]),
            "_tokens": toks,
        }
        if return_documents:
            out["document"] = {"text": raw_doc} if isinstance(raw_doc, str) else raw_doc
        return out

    try:
        scored = await asyncio.gather(
            *(score_one(i, blocks, raw_doc) for i, (blocks, raw_doc) in enumerate(normalized_docs))
        )
    except RuntimeError as err:
        msg = str(err)
        if msg.startswith("classify_http_"):
            code_part, _, payload_part = msg[len("classify_http_") :].partition(":")
            try:
                err_code = int(code_part)
            except ValueError:
                err_code = 502
            try:
                err_obj = json.loads(payload_part)
            except Exception:
                err_obj = {"error": {"message": payload_part, "code": err_code}}
            return err_code, err_obj
        return 502, {"error": {"message": msg, "type": "UpstreamError", "code": 502}}

    total_tokens = sum(item.pop("_tokens", 0) for item in scored)
    ranked = sorted(scored, key=lambda item: item["relevance_score"], reverse=True)
    top_n = parsed["top_n"]
    if top_n is not None:
        ranked = ranked[:top_n]

    return 200, {
        "id": f"rerank-{uuid.uuid4().hex[:16]}",
        "model": model,
        "results": ranked,
        "usage": {"total_tokens": total_tokens},
    }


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


class NemotronRerankMiddleware:
    """ASGI middleware enforcing fail-closed Bearer auth and Cohere /v1/rerank -> /classify adaptation."""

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

        if method == "POST" and path in ("/v1/rerank", "/v2/rerank", "/rerank"):
            try:
                raw_body = await _read_bounded_body(receive)
            except OverflowError as err:
                resp = _error_response(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(err))
                await resp(scope, receive, send_with_cors)
                return
            if raw_body is None:
                return

            try:
                parsed = _parse_rerank_request(raw_body)
            except ValueError as err:
                resp = _error_response(HTTPStatus.BAD_REQUEST, str(err))
                await resp(scope, receive, send_with_cors)
                return

            status_code, out_payload = await _handle_rerank(parsed)
            resp = JSONResponse(out_payload, status_code=status_code)
            await resp(scope, receive, send_with_cors)
            return

        await self.app(scope, receive, send_with_cors)


nemotron_rerank_middleware = NemotronRerankMiddleware
