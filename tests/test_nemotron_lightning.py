"""Tests for nemotron-lightning service CLI and middleware auth."""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import nemotron_lightning_middleware as mw  # noqa: E402


def _load_service_module():
    path = ROOT / "src/colabllm/services/nemotron-lightning.py"
    spec = importlib.util.spec_from_file_location("nemotron_lightning_service_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _EchoInnerApp:
    def __init__(self):
        self.calls = []

    async def __call__(self, scope, receive, send):
        self.calls.append((scope.get("method"), scope.get("path")))
        body = json.dumps({"ok": True}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})


def _asgi_call(app, method: str, path: str, *, headers=()):
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": [(k.encode("latin1"), v.encode("latin1")) for k, v in headers],
    }
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg):
        sent.append(msg)

    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    resp_hdrs = {k.decode("latin1").lower(): v.decode("latin1") for k, v in start.get("headers", [])}
    resp_body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], resp_hdrs, resp_body


class NemotronLightningMiddlewareTest(unittest.TestCase):
    def test_auth_is_fail_closed_and_supports_bearer_and_x_api_key(self):
        inner = _EchoInnerApp()
        app = mw.NemotronLightningMiddleware(inner)

        with patch.object(mw, "API_TOKEN", ""):
            for path in ("/health", "/v1/models", "/v1/chat/completions", "/v1/messages", "/api/ct/info"):
                status, _, _ = _asgi_call(app, "GET", path, headers=[("Authorization", "Bearer anything")])
                self.assertEqual(status, 401, path)

        with patch.object(mw, "API_TOKEN", "sk-nl-secret"):
            for path in ("/health", "/v1/models", "/v1/chat/completions", "/v1/messages", "/api/ct/info"):
                self.assertEqual(_asgi_call(app, "GET", path)[0], 401)
                self.assertEqual(_asgi_call(app, "GET", path, headers=[("x-api-key", "wrong")])[0], 401)
            self.assertEqual(inner.calls, [])

            s_info, hdrs, raw_info = _asgi_call(
                app, "GET", "/api/ct/info", headers=[("Authorization", "Bearer sk-nl-secret")]
            )
            self.assertEqual(s_info, 200)
            self.assertEqual(hdrs.get("access-control-allow-origin"), "*")
            info = json.loads(raw_info)
            self.assertEqual(info["service"], "nemotron-lightning")
            self.assertEqual(info["reasoning_parser"], "nemotron_v3")
            self.assertEqual(info["tool_call_parser"], "qwen3_coder")

            s_anth, _, _ = _asgi_call(app, "POST", "/v1/messages", headers=[("x-api-key", "sk-nl-secret")])
            self.assertEqual(s_anth, 200)
            self.assertEqual(inner.calls[-1], ("POST", "/v1/messages"))

            s_opt, opt_hdrs, _ = _asgi_call(app, "OPTIONS", "/v1/chat/completions")
            self.assertEqual(s_opt, 204)
            self.assertIn("POST", opt_hdrs.get("access-control-allow-methods", ""))


class NemotronLightningCliTest(unittest.TestCase):
    def test_prepare_up_resets_defaults(self):
        svc = _load_service_module()
        baseline = dict(svc.SERVICE.env)
        svc.prepare_up(
            types.SimpleNamespace(
                up_CT_NEMOTRON_LIGHTNING_MAX_MODEL_LEN=131072,
                up_CT_NEMOTRON_LIGHTNING_MTP=4,
            )
        )
        self.assertEqual(svc.SERVICE.env["CT_NEMOTRON_LIGHTNING_MAX_MODEL_LEN"], "131072")
        self.assertEqual(svc.SERVICE.env["CT_NEMOTRON_LIGHTNING_MTP"], "4")
        svc.prepare_up(types.SimpleNamespace())
        self.assertEqual(svc.SERVICE.env, baseline)

    def test_chat_command_forwards_thinking_and_sampling(self):
        svc = _load_service_module()
        captured = []

        def fake_http_json(url, token, payload=None, *, timeout=300):
            captured.append((url, payload))
            if url.endswith("/v1/models"):
                return 200, {"data": [{"id": "nemotron-lightning"}]}
            return 200, {
                "choices": [
                    {"message": {"role": "assistant", "reasoning_content": "step1", "content": "Tokyo"}}
                ]
            }

        stdout = io.StringIO()
        with patch.object(svc, "_get_endpoint", return_value=("http://127.0.0.1:8000", "sk-tok")), patch.object(
            svc, "_http_json", side_effect=fake_http_json
        ), contextlib.redirect_stdout(stdout):
            rc = svc.cmd_chat(
                types.SimpleNamespace(
                    prompt="Capital of Japan?",
                    system=None,
                    thinking=False,
                    hide_thinking=False,
                    force_nonempty_content=True,
                    max_tokens=128,
                    temperature=1.0,
                    top_p=0.95,
                    stream=False,
                    model=None,
                    json=True,
                    timeout=60,
                    url=None,
                    api_token=None,
                )
            )
        self.assertEqual(rc, 0)
        body = captured[-1][1]
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False, "force_nonempty_content": True})
        self.assertEqual(json.loads(stdout.getvalue())["choices"][0]["message"]["content"], "Tokyo")


if __name__ == "__main__":
    unittest.main()
