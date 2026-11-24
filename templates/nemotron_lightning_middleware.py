"""Authenticated ASGI middleware and info/log endpoints for Nemotron-3.5-Lightning-30B-A3B-BF16."""
from __future__ import annotations

from http import HTTPStatus
import json
import os
from pathlib import Path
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
DATA_DIR = Path(os.environ.get("CT_DATA_DIR", "/content/drive/MyDrive/colab-llm/nemotron-lightning"))
MODEL_REPO = os.environ.get(
    "CT_NEMOTRON_LIGHTNING_MODEL",
    "nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16",
).strip()
MODEL_ALIAS = os.environ.get("CT_NEMOTRON_LIGHTNING_ALIAS", "nemotron-lightning").strip()
MAX_MODEL_LEN = int((os.environ.get("CT_NEMOTRON_LIGHTNING_MAX_MODEL_LEN") or "").strip() or "262144")
MAX_NUM_SEQS = int((os.environ.get("CT_NEMOTRON_LIGHTNING_MAX_NUM_SEQS") or "").strip() or "128")
MAMBA_DTYPE = os.environ.get("CT_NEMOTRON_LIGHTNING_MAMBA_DTYPE", "float16").strip().lower() or "float16"
MTP_TOKENS = int((os.environ.get("CT_NEMOTRON_LIGHTNING_MTP") or "").strip() or "0")

CORS_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"access-control-allow-origin", b"*"),
    (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
    (b"access-control-allow-headers", b"Authorization, Content-Type, X-API-Key, anthropic-version"),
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
    served = list(dict.fromkeys([m for m in (MODEL_REPO, MODEL_ALIAS, "nemotron-lightning") if m]))
    return {
        "service": "nemotron-lightning",
        "model_repo": MODEL_REPO,
        "model_alias": MODEL_ALIAS,
        "served_models": served,
        "dtype": "bfloat16",
        "max_model_len": MAX_MODEL_LEN,
        "max_num_seqs": MAX_NUM_SEQS,
        "mamba_ssm_cache_dtype": MAMBA_DTYPE,
        "mtp_tokens": MTP_TOKENS,
        "reasoning_parser": "nemotron_v3",
        "tool_call_parser": "qwen3_coder",
        "recommended_sampling": {"temperature": 1.0, "top_p": 0.95},
        "endpoints": [
            "/v1/models",
            "/v1/chat/completions",
            "/v1/completions",
            "/v1/responses",
            "/v1/messages",
            "/health",
            "/api/ct/info",
            "/api/ct/logs",
        ],
        "gpu": _gpu_summary(),
    }


class NemotronLightningMiddleware:
    """ASGI middleware enforcing fail-closed Bearer / X-API-Key auth and exposing runtime info."""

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

        await self.app(scope, receive, send_with_cors)


nemotron_lightning_middleware = NemotronLightningMiddleware
