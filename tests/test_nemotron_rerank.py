"""Tests for nemotron-rerank service CLI, middleware auth, /v1/rerank -> /classify adapter."""
from __future__ import annotations

import asyncio
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import nemotron_rerank_middleware as mw  # noqa: E402


def _load_service_module():
    path = ROOT / "src/colabllm/services/nemotron-rerank.py"
    spec = importlib.util.spec_from_file_location("nemotron_rerank_service_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _EchoInnerApp:
    def __init__(self):
        self.calls = []

    async def __call__(self, scope, receive, send):
        chunks = []
        while True:
            msg = await receive()
            if msg["type"] == "http.request":
                chunks.append(msg.get("body", b""))
                if not msg.get("more_body", False):
                    break
            elif msg["type"] == "http.disconnect":
                break
        self.calls.append((scope.get("method"), scope.get("path"), b"".join(chunks)))
        body = json.dumps({"id": "cls-1", "data": [{"probs": [0.42]}]}).encode("utf-8")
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


def _asgi_call(app, method: str, path: str, *, body: bytes = b"", headers=()):
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": [(k.encode("latin1"), v.encode("latin1")) for k, v in headers],
    }
    sent = []
    sent_body = False

    async def receive():
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        sent.append(msg)

    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    resp_hdrs = {k.decode("latin1").lower(): v.decode("latin1") for k, v in start.get("headers", [])}
    resp_body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], resp_hdrs, resp_body


class NemotronRerankMiddlewareTest(unittest.TestCase):
    def test_auth_is_fail_closed_and_allows_options(self):
        inner = _EchoInnerApp()
        app = mw.NemotronRerankMiddleware(inner)

        with patch.object(mw, "API_TOKEN", ""):
            for path in ("/health", "/v1/models", "/classify", "/v1/rerank", "/api/ct/info"):
                status, _, _ = _asgi_call(app, "GET", path, headers=[("Authorization", "Bearer anything")])
                self.assertEqual(status, 401, path)

        with patch.object(mw, "API_TOKEN", "sk-rr-secret"):
            for path in ("/health", "/v1/models", "/classify", "/v1/rerank", "/api/ct/info"):
                s_none, _, _ = _asgi_call(app, "GET", path)
                s_bad, _, _ = _asgi_call(app, "GET", path, headers=[("Authorization", "Bearer wrong")])
                self.assertEqual(s_none, 401, path)
                self.assertEqual(s_bad, 401, path)
            self.assertEqual(inner.calls, [])

            s_info, hdrs, raw_info = _asgi_call(
                app, "GET", "/api/ct/info", headers=[("Authorization", "Bearer sk-rr-secret")]
            )
            self.assertEqual(s_info, 200)
            self.assertEqual(hdrs.get("access-control-allow-origin"), "*")
            self.assertEqual(json.loads(raw_info)["service"], "nemotron-rerank")

            s_opt, opt_hdrs, _ = _asgi_call(app, "OPTIONS", "/v1/rerank")
            self.assertEqual(s_opt, 204)
            self.assertIn("POST", opt_hdrs.get("access-control-allow-methods", ""))

    def test_rerank_adapter_ranks_text_and_multimodal_docs_and_rejects_multi_image(self):
        inner = _EchoInnerApp()
        app = mw.NemotronRerankMiddleware(inner)
        auth_h = [("Authorization", "Bearer sk-rr-secret"), ("Content-Type", "application/json")]

        recorded_classify = []

        def fake_call_classify(payload, timeout=300):
            recorded_classify.append(payload)
            doc_blocks = payload["messages"][1]["content"]
            has_img = any(b.get("type") == "image_url" for b in doc_blocks)
            has_txt = any(b.get("type") == "text" and "NeMo" in b.get("text", "") for b in doc_blocks)
            score = -1.79 if (has_img and has_txt) else (-2.10 if has_txt else -2.96)
            return 200, {"data": [{"probs": [score]}], "usage": {"total_tokens": 12}}

        with patch.object(mw, "API_TOKEN", "sk-rr-secret"), patch.object(mw, "_call_classify", side_effect=fake_call_classify):
            req_body = json.dumps(
                {
                    "model": "nemotron-rerank",
                    "query": "What is NVIDIA NeMo?",
                    "documents": [
                        "Unrelated biology text",
                        {"text": "NeMo Framework develops LLMs."},
                        {"text": "NeMo diagram", "image": "data:image/png;base64,AAAA"},
                    ],
                    "top_n": 2,
                    "return_documents": True,
                }
            ).encode("utf-8")
            status, _, raw = _asgi_call(app, "POST", "/v1/rerank", body=req_body, headers=auth_h)
            self.assertEqual(status, 200)
            res = json.loads(raw)
            self.assertEqual(len(res["results"]), 2)
            self.assertEqual(res["results"][0]["index"], 2)
            self.assertAlmostEqual(res["results"][0]["relevance_score"], -1.79)
            self.assertEqual(res["results"][1]["index"], 1)
            self.assertEqual(res["usage"]["total_tokens"], 36)
            self.assertEqual(res["results"][1]["document"], {"text": "NeMo Framework develops LLMs."})
            self.assertEqual(len(recorded_classify), 3)

            # Reject document containing >1 image with HTTP 400.
            bad_doc = json.dumps(
                {
                    "model": "nemotron-rerank",
                    "query": "q",
                    "documents": [
                        [
                            {"type": "image_url", "image_url": {"url": "data:image/png;base64,A"}},
                            {"type": "image_url", "image_url": {"url": "data:image/png;base64,B"}},
                        ]
                    ],
                }
            ).encode("utf-8")
            bad_status, _, bad_raw = _asgi_call(app, "POST", "/v1/rerank", body=bad_doc, headers=auth_h)
            self.assertEqual(bad_status, 400)
            self.assertIn("at most 1 image", json.loads(bad_raw)["error"]["message"])

            # /classify passes directly through to inner ASGI app.
            cls_status, _, _ = _asgi_call(app, "POST", "/classify", body=b"{}", headers=auth_h)
            self.assertEqual(cls_status, 200)
            self.assertEqual(inner.calls[-1][1], "/classify")


class NemotronRerankCliTest(unittest.TestCase):
    def test_prepare_up_resets_defaults(self):
        svc = _load_service_module()
        baseline = dict(svc.SERVICE.env)
        svc.prepare_up(types.SimpleNamespace(up_CT_NEMOTRON_RERANK_MAX_NUM_SEQS=8))
        self.assertEqual(svc.SERVICE.env["CT_NEMOTRON_RERANK_MAX_NUM_SEQS"], "8")
        svc.prepare_up(types.SimpleNamespace())
        self.assertEqual(svc.SERVICE.env, baseline)

    def test_rerank_cli_encodes_local_image_and_prints_json(self):
        svc = _load_service_module()
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "page.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake")

            captured = []

            def fake_http_json(url, token, payload=None, *, timeout=180):
                captured.append((url, payload))
                if url.endswith("/v1/models"):
                    return 200, {"data": [{"id": "nemotron-rerank"}]}
                return 200, {
                    "id": "rerank-1",
                    "model": "nemotron-rerank",
                    "results": [{"index": 1, "relevance_score": -1.5}, {"index": 0, "relevance_score": -2.8}],
                }

            stdout = io.StringIO()
            with patch.object(svc, "_get_endpoint", return_value=("http://127.0.0.1:8000", "sk-tok")), patch.object(
                svc, "_http_json", side_effect=fake_http_json
            ), contextlib.redirect_stdout(stdout):
                rc = svc.cmd_rerank(
                    types.SimpleNamespace(
                        query="Find chart",
                        documents=["Plain text doc"],
                        docs_file=None,
                        image=[str(img)],
                        top_n=2,
                        return_documents=False,
                        sigmoid=False,
                        model=None,
                        json=True,
                        timeout=60,
                        url=None,
                        api_token=None,
                    )
                )
            self.assertEqual(rc, 0)
            req_payload = captured[-1][1]
            self.assertEqual(len(req_payload["documents"]), 2)
            self.assertTrue(req_payload["documents"][1]["image"].startswith("data:image/png;base64,"))


if __name__ == "__main__":
    unittest.main()
