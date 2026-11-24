"""Tests for nemotron-embed service CLI, middleware auth/prefix rewriting, and notebook wiring."""
from __future__ import annotations

import asyncio
import base64
import contextlib
import importlib.util
import io
import json
import math
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import nemotron_embed_middleware as mw  # noqa: E402


def _load_service_module():
    path = ROOT / "src/colabllm/services/nemotron-embed.py"
    spec = importlib.util.spec_from_file_location("nemotron_embed_service_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _EchoInnerApp:
    def __init__(self, *, response_obj=None, status=200):
        self.calls = []
        self.response_obj = response_obj or {"object": "list", "data": []}
        self.status = status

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
        hdrs = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        self.calls.append((scope.get("method"), scope.get("path"), b"".join(chunks), hdrs))
        body = json.dumps(self.response_obj).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": self.status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})


def _asgi_call(app, method: str, path: str, *, body: bytes = b"", headers=(), query_string: bytes = b""):
    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string,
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


class NemotronEmbedMiddlewareTest(unittest.TestCase):
    def test_auth_is_fail_closed_across_all_routes(self):
        inner = _EchoInnerApp()
        app = mw.NemotronEmbedMiddleware(inner)

        with patch.object(mw, "API_TOKEN", ""):
            for path in ("/health", "/v1/models", "/v1/embeddings", "/v2/embed", "/api/ct/info", "/pooling"):
                status, _, _ = _asgi_call(app, "GET", path, headers=[("Authorization", "Bearer anything")])
                self.assertEqual(status, 401, f"empty token must fail closed on {path}")

        with patch.object(mw, "API_TOKEN", "sk-test-secret"):
            for path in ("/health", "/v1/models", "/v1/embeddings", "/v2/embed", "/api/ct/info", "/pooling"):
                s_none, _, _ = _asgi_call(app, "GET", path)
                s_bad, _, _ = _asgi_call(app, "GET", path, headers=[("Authorization", "Bearer wrong")])
                self.assertEqual(s_none, 401, path)
                self.assertEqual(s_bad, 401, path)
            self.assertEqual(inner.calls, [])

            s_ok, hdrs, raw_info = _asgi_call(
                app, "GET", "/api/ct/info", headers=[("Authorization", "Bearer sk-test-secret")]
            )
            self.assertEqual(s_ok, 200)
            self.assertEqual(hdrs.get("access-control-allow-origin"), "*")
            info = json.loads(raw_info)
            self.assertEqual(info["service"], "nemotron-embed")
            self.assertEqual(info["embedding_dim"], 2048)

            s_xkey, _, _ = _asgi_call(app, "GET", "/v1/models", headers=[("X-API-Key", "sk-test-secret")])
            self.assertEqual(s_xkey, 200)

            s_opt, opt_hdrs, _ = _asgi_call(app, "OPTIONS", "/v1/embeddings")
            self.assertEqual(s_opt, 204)
            self.assertIn("POST", opt_hdrs.get("access-control-allow-methods", ""))

    def test_v1_embeddings_prefix_rewriting_and_validation(self):
        inner = _EchoInnerApp()
        app = mw.NemotronEmbedMiddleware(inner)
        auth_h = [("Authorization", "Bearer sk-test-secret"), ("Content-Type", "application/json")]

        with patch.object(mw, "API_TOKEN", "sk-test-secret"):
            # Plain OpenAI payload passes through untouched.
            plain = json.dumps({"model": "nemotron-embed", "input": ["hello", "world"]}).encode("utf-8")
            status, _, _ = _asgi_call(app, "POST", "/v1/embeddings", body=plain, headers=auth_h)
            self.assertEqual(status, 200)
            self.assertEqual(inner.calls[-1][2], plain)

            # input_type='query' prepends 'query: ' without double-prefixing.
            q_body = json.dumps(
                {
                    "model": "nemotron-embed",
                    "input_type": "query",
                    "input": ["What is RAG?", "query: Already prefixed"],
                }
            ).encode("utf-8")
            status, _, _ = _asgi_call(app, "POST", "/v1/embeddings", body=q_body, headers=auth_h)
            self.assertEqual(status, 200)
            forwarded = json.loads(inner.calls[-1][2].decode("utf-8"))
            self.assertNotIn("input_type", forwarded)
            self.assertEqual(forwarded["input"], ["query: What is RAG?", "query: Already prefixed"])
            self.assertEqual(inner.calls[-1][3]["content-length"], str(len(inner.calls[-1][2])))

            # prompt_name='document' prepends 'passage: ' to string input; token IDs untouched.
            d_body = json.dumps(
                {
                    "model": "nemotron-embed",
                    "prompt_name": "document",
                    "input": "A passage",
                }
            ).encode("utf-8")
            status, _, _ = _asgi_call(app, "POST", "/v1/embeddings", body=d_body, headers=auth_h)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(inner.calls[-1][2])["input"], "passage: A passage")

            tok_body = json.dumps(
                {"model": "nemotron-embed", "input_type": "query", "input": [[1, 2, 3]]}
            ).encode("utf-8")
            status, _, _ = _asgi_call(app, "POST", "/v1/embeddings", body=tok_body, headers=auth_h)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(inner.calls[-1][2])["input"], [[1, 2, 3]])

            # Invalid input_type returns 400 and never reaches vLLM.
            bad_body = json.dumps({"model": "nemotron-embed", "input_type": "classification", "input": "x"}).encode("utf-8")
            calls_before = len(inner.calls)
            status, _, raw_err = _asgi_call(app, "POST", "/v1/embeddings", body=bad_body, headers=auth_h)
            self.assertEqual(status, 400)
            self.assertIn("Unsupported input_type", json.loads(raw_err)["error"]["message"])
            self.assertEqual(len(inner.calls), calls_before)

    def test_v1_embeddings_matryoshka_dimensions_slicing(self):
        auth_h = [("Authorization", "Bearer sk-test-secret"), ("Content-Type", "application/json")]
        raw_vec = [3.0, 4.0, 0.0, 0.0, 12.0, 5.0] + [0.0] * (mw.EMBEDDING_DIM - 6)
        b64_vec = base64.b64encode(struct.pack(f"<{len(raw_vec)}f", *raw_vec)).decode("ascii")

        with patch.object(mw, "API_TOKEN", "sk-test-secret"):
            # Float list slicing to 4 dims + L2 normalization
            inner_float = _EchoInnerApp(
                response_obj={
                    "object": "list",
                    "data": [{"object": "embedding", "index": 0, "embedding": list(raw_vec)}],
                }
            )
            app_float = mw.NemotronEmbedMiddleware(inner_float)
            req = json.dumps(
                {"model": "nemotron-embed", "input_type": "query", "input": "hello", "dimensions": 4}
            ).encode("utf-8")
            status, hdrs, raw_resp = _asgi_call(app_float, "POST", "/v1/embeddings", body=req, headers=auth_h)
            self.assertEqual(status, 200)
            forwarded = json.loads(inner_float.calls[-1][2])
            self.assertNotIn("dimensions", forwarded)
            self.assertEqual(forwarded["input"], "query: hello")
            resp_obj = json.loads(raw_resp)
            emb = resp_obj["data"][0]["embedding"]
            self.assertEqual(len(emb), 4)
            self.assertAlmostEqual(emb[0], 0.6, places=6)
            self.assertAlmostEqual(emb[1], 0.8, places=6)
            self.assertAlmostEqual(math.sqrt(sum(x * x for x in emb)), 1.0, places=6)
            self.assertEqual(hdrs["content-length"], str(len(raw_resp)))

            # Base64 float32 slicing to 4 dims + L2 normalization
            inner_b64 = _EchoInnerApp(
                response_obj={
                    "object": "list",
                    "data": [{"object": "embedding", "index": 0, "embedding": b64_vec}],
                }
            )
            app_b64 = mw.NemotronEmbedMiddleware(inner_b64)
            req_b64 = json.dumps(
                {"model": "nemotron-embed", "input": "hello", "encoding_format": "base64", "dimensions": 4}
            ).encode("utf-8")
            status, _, raw_resp_b64 = _asgi_call(app_b64, "POST", "/v1/embeddings", body=req_b64, headers=auth_h)
            self.assertEqual(status, 200)
            b64_out = json.loads(raw_resp_b64)["data"][0]["embedding"]
            decoded_bytes = base64.b64decode(b64_out)
            self.assertEqual(len(decoded_bytes), 16)
            decoded_vec = struct.unpack("<4f", decoded_bytes)
            self.assertAlmostEqual(decoded_vec[0], 0.6, places=5)
            self.assertAlmostEqual(decoded_vec[1], 0.8, places=5)

            # Full dimension (2048) strips 'dimensions' upstream and passes response through unchanged.
            inner_full = _EchoInnerApp(
                response_obj={
                    "object": "list",
                    "data": [{"object": "embedding", "index": 0, "embedding": list(raw_vec)}],
                }
            )
            app_full = mw.NemotronEmbedMiddleware(inner_full)
            req_full = json.dumps({"model": "nemotron-embed", "input": "hi", "dimensions": 2048}).encode("utf-8")
            status, _, raw_resp_full = _asgi_call(app_full, "POST", "/v1/embeddings", body=req_full, headers=auth_h)
            self.assertEqual(status, 200)
            self.assertNotIn("dimensions", json.loads(inner_full.calls[-1][2]))
            self.assertEqual(len(json.loads(raw_resp_full)["data"][0]["embedding"]), mw.EMBEDDING_DIM)

            # Invalid dimensions rejected with HTTP 400 before reaching vLLM.
            calls_before = len(inner_full.calls)
            for bad_dim in (0, -1, 2049, True, "512"):
                bad_req = json.dumps({"model": "nemotron-embed", "input": "x", "dimensions": bad_dim}).encode("utf-8")
                status, _, raw_err = _asgi_call(app_full, "POST", "/v1/embeddings", body=bad_req, headers=auth_h)
                self.assertEqual(status, 400, f"dimensions={bad_dim!r} should fail with 400")
                self.assertIn("dimensions", json.loads(raw_err)["error"]["message"])
            self.assertEqual(len(inner_full.calls), calls_before)


class NemotronEmbedCliTest(unittest.TestCase):
    def test_prepare_up_resets_defaults_without_leaking(self):
        svc = _load_service_module()
        baseline = dict(svc.SERVICE.env)
        svc.prepare_up(
            types.SimpleNamespace(
                up_CT_NEMOTRON_EMBED_QUANTIZATION="fp8",
                up_CT_NEMOTRON_EMBED_MAX_NUM_SEQS=128,
            )
        )
        self.assertEqual(svc.SERVICE.env["CT_NEMOTRON_EMBED_QUANTIZATION"], "fp8")
        self.assertEqual(svc.SERVICE.env["CT_NEMOTRON_EMBED_MAX_NUM_SEQS"], "128")
        svc.prepare_up(types.SimpleNamespace())
        self.assertEqual(svc.SERVICE.env, baseline)

    def test_embed_and_similarity_commands_with_mocked_http(self):
        svc = _load_service_module()
        captured_requests = []

        def fake_http_json(url, token, payload=None, *, timeout=120):
            captured_requests.append((url, token, payload))
            if url.endswith("/v1/models"):
                return 200, {"object": "list", "data": [{"id": "nvidia/Nemotron-3-Embed-1B-BF16"}, {"id": "nemotron-embed"}]}
            if url.endswith("/v1/embeddings"):
                return 200, {
                    "object": "list",
                    "data": [
                        {"object": "embedding", "index": i, "embedding": [1.0, 0.0] if i == 0 else [0.0, 1.0]}
                        for i in range(len(payload["input"]))
                    ],
                    "usage": {"prompt_tokens": 5, "total_tokens": 5},
                }
            if url.endswith("/v2/embed"):
                if payload.get("input_type") == "query":
                    vecs = [[1.0, 0.0]]
                else:
                    vecs = [[0.9, 0.1], [0.0, 1.0]]
                return 200, {"embeddings": {"float": vecs}}
            raise AssertionError(f"Unexpected URL: {url}")

        stdout = io.StringIO()
        with patch.object(svc, "_get_endpoint", return_value=("http://127.0.0.1:8000", "sk-tok")), patch.object(
            svc, "_http_json", side_effect=fake_http_json
        ), contextlib.redirect_stdout(stdout):
            rc = svc.cmd_embed(
                types.SimpleNamespace(
                    texts=["hello", "world"],
                    file=None,
                    endpoint="openai",
                    input_type="query",
                    dimensions=512,
                    encoding_format="float",
                    model=None,
                    batch_size=32,
                    output=None,
                    json=True,
                    timeout=30,
                    url=None,
                    api_token=None,
                )
            )
        self.assertEqual(rc, 0)
        out_json = json.loads(stdout.getvalue())
        self.assertEqual(out_json["count"], 2)
        self.assertEqual(out_json["dimensions"], 2)
        self.assertEqual(captured_requests[-1][2]["input_type"], "query")
        self.assertEqual(captured_requests[-1][2]["dimensions"], 512)

        stdout2 = io.StringIO()
        with patch.object(svc, "_get_endpoint", return_value=("http://127.0.0.1:8000", "sk-tok")), patch.object(
            svc, "_http_json", side_effect=fake_http_json
        ), contextlib.redirect_stdout(stdout2):
            rc2 = svc.cmd_similarity(
                types.SimpleNamespace(
                    query=["What is RAG?"],
                    documents=["RAG stands for retrieval-augmented generation.", "Bananas are yellow."],
                    docs_file=None,
                    endpoint="v2",
                    dimensions=None,
                    model="nemotron-embed",
                    top_k=None,
                    json=True,
                    timeout=30,
                    url=None,
                    api_token=None,
                )
            )
        self.assertEqual(rc2, 0)
        sim_json = json.loads(stdout2.getvalue())
        self.assertEqual(sim_json["rankings"][0]["top"][0]["doc_index"], 0)
        self.assertGreater(sim_json["scores"][0][0], sim_json["scores"][0][1])


if __name__ == "__main__":
    unittest.main()
