"""Tests for LiteParse (OCRia-nano-1 + OCRia-1) server, Web UI, notebook, and CLI."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import liteparse_app as app_mod  # noqa: E402
import liteparse_ui as ui_mod  # noqa: E402

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
    b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _build_multipart(fields, files=()):
    boundary = "----liteparsetest123"
    parts = []
    for k, v in fields:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, fn, ctype, data in files:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _http_req(url: str, *, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        body = err.read()
        hdrs = dict(err.headers)
        code = err.code
        err.close()
        return code, hdrs, body


class FakeLiteParseEngine(app_mod.LiteParseEngine):
    """Test engine backed by a real loopback mock vLLM server for OCRia-1."""

    def is_complex(self, file_path: Path) -> list[dict]:
        return [
            {"page_number": 1, "text_length": 420, "text_coverage": 0.42, "needs_ocr": False, "reasons": [], "layout": None},
            {"page_number": 2, "text_length": 0, "text_coverage": 0.0, "needs_ocr": True, "reasons": ["scanned"], "layout": None},
        ]

    def screenshot_pages(self, file_path: Path, page_numbers=None, dpi: int = 300) -> list[dict]:
        pages = page_numbers or [1, 2]
        return [{"page_num": p, "width": 800, "height": 1000, "image_bytes": PNG_1X1} for p in pages]

    def parse_with_nano(
        self,
        file_path: Path,
        *,
        target_pages=None,
        dpi=None,
        ocr_backend="ocria-nano",
        keep_headers_footers=False,
        extract_blocks=True,
    ) -> dict:
        if not self.enable_nano:
            raise RuntimeError("当前实例未启用 ocria-nano 模型")
        wanted = app_mod.parse_page_spec(target_pages, 2)
        pages = []
        for p in wanted:
            blocks = (
                [{"kind": "heading", "text": f"Page {p}", "level": 1, "bbox": {"x": 20, "y": 20, "width": 200, "height": 40}}]
                if extract_blocks
                else []
            )
            pages.append({
                "page_num": p,
                "width": 612.0,
                "height": 792.0,
                "markdown": f"# Nano Page {p}",
                "text": f"Nano Page {p}",
                "blocks": blocks,
                "model_used": "ocria-nano",
                "elapsed_ms": 12,
            })
        return {
            "total_pages": 2,
            "markdown": "\n\n---\n\n".join(x["markdown"] for x in pages),
            "text": "\n\n".join(x["text"] for x in pages),
            "pages": pages,
            "elapsed_ms": 15,
        }


class LiteParseHelpersTest(unittest.TestCase):
    def test_helpers_multipart_pages_fences_and_drive_containment(self):
        body, ctype = _build_multipart(
            [("model", "ocria-1"), ("keep_headers_footers", "true")],
            [("file", "sample.pdf", "application/pdf", b"%PDF-1.7\nhello")],
        )
        fields, files = app_mod.parse_multipart(ctype, body)
        self.assertEqual(fields["model"], ["ocria-1"])
        self.assertEqual(fields["keep_headers_footers"], ["true"])
        self.assertEqual(files["file"][0][0], "sample.pdf")
        self.assertEqual(files["file"][0][2], b"%PDF-1.7\nhello")

        self.assertEqual(app_mod.parse_page_spec("3, 1-2, 2", 5), [1, 2, 3])
        with self.assertRaises(ValueError):
            app_mod.parse_page_spec("3-1", 5)

        raw = "```markdown\n<page_header>HDR</page_header>\n# Title\n<table><tr><td>1</td></tr></table>\n```"
        self.assertEqual(
            app_mod.strip_markdown_fence(raw, keep_headers_footers=True),
            "<page_header>HDR</page_header>\n# Title\n<table><tr><td>1</td></tr></table>",
        )
        self.assertEqual(
            app_mod.strip_markdown_fence(raw, keep_headers_footers=False),
            "# Title\n<table><tr><td>1</td></tr></table>",
        )

        with tempfile.TemporaryDirectory() as tmp:
            drive_root = Path(tmp) / "MyDrive"
            drive_root.mkdir()
            sub = drive_root / "scans"
            sub.mkdir()
            target = sub / "doc.pdf"
            target.write_bytes(b"%PDF")
            self.assertEqual(app_mod.resolve_drive_path("drive://scans/doc.pdf", drive_root), target.resolve())
            self.assertEqual(app_mod.resolve_drive_path("MyDrive/scans/doc.pdf", drive_root), target.resolve())
            with self.assertRaises(ValueError):
                app_mod.resolve_drive_path("drive://../etc/passwd", drive_root)

        self.assertFalse(app_mod.page_needs_ocria1({"needs_ocr": False, "reasons": []}))
        self.assertTrue(app_mod.page_needs_ocria1({"needs_ocr": True, "reasons": ["scanned"]}))


class LiteParseServerIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.vllm_requests = []

        test_case = self

        class MockVllmHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                if self.path == "/v1/models":
                    raw = json.dumps({"data": [{"id": "ocria-1"}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if self.path == "/v1/chat/completions":
                    ln = int(self.headers.get("Content-Length", "0"))
                    req_json = json.loads(self.rfile.read(ln).decode())
                    test_case.vllm_requests.append(req_json)
                    resp_json = {
                        "choices": [{"message": {"content": "```markdown\n# OCRia-1 Result\n<table><tr><td>42</td></tr></table>\n```"}}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 25},
                    }
                    raw = json.dumps(resp_json).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.send_response(404)
                self.end_headers()

        self.vllm_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockVllmHandler)
        self.addCleanup(self.vllm_srv.server_close)
        threading.Thread(target=self.vllm_srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.vllm_srv.shutdown)
        self.vllm_url = f"http://127.0.0.1:{self.vllm_srv.server_address[1]}/v1"

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.drive_root = self.root / "MyDrive"
        self.drive_root.mkdir()
        self.data_dir = self.root / "data"

        # Patch downscale_image_bytes so tests do not require Pillow installed locally.
        p = patch.object(app_mod, "downscale_image_bytes", side_effect=lambda b, max_pixels=4_100_000: (b, 800, 1000))
        p.start()
        self.addCleanup(p.stop)

    def _start_app(self, *, enable_nano=True, enable_ocria1=True):
        engine = FakeLiteParseEngine(
            enable_nano=enable_nano,
            enable_ocria1=enable_ocria1,
            vllm_url=self.vllm_url,
            vllm_model="ocria-1",
            prompt_text="OFFICIAL_OCRIA1_PROMPT",
        )
        svc = app_mod.LiteParseService(
            engine=engine,
            data_dir=self.data_dir,
            drive_root=self.drive_root,
            concurrency=2,
            office_enabled=True,
            gpu_info="NVIDIA A100-SXM4-40GB 40.0 GiB sm80",
        )
        srv = app_mod.create_server("127.0.0.1", 0, service=svc)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def test_web_ui_security_headers_and_offline_compliance(self):
        base = self._start_app()
        code1, hdrs1, body1 = _http_req(base + "/")
        code2, hdrs2, body2 = _http_req(base + "/demo")
        self.assertEqual(code1, 200)
        self.assertEqual(code2, 200)
        html1 = body1.decode("utf-8")
        html2 = body2.decode("utf-8")
        self.assertEqual(hdrs1.get("X-Content-Type-Options"), "nosniff")
        csp1 = hdrs1.get("Content-Security-Policy", "")
        csp2 = hdrs2.get("Content-Security-Policy", "")
        self.assertIn("frame-ancestors 'none'", csp1)
        self.assertIn("object-src 'none'", csp1)
        m1 = re.search(r"script-src 'nonce-([^']+)'", csp1)
        m2 = re.search(r"script-src 'nonce-([^']+)'", csp2)
        self.assertIsNotNone(m1)
        self.assertIsNotNone(m2)
        self.assertNotEqual(m1.group(1), m2.group(1))
        self.assertIn(f'nonce="{m1.group(1)}"', html1)
        self.assertIn('<meta name="color-scheme" content="light dark">', html1)
        self.assertIn('<dialog id="confirm-dialog"', html1)
        self.assertNotIn("https://", html1)
        self.assertNotIn("http://", html1.replace("http://www.w3.org/2000/svg", ""))
        self.assertNotIn(".innerHTML", html1)

    def test_sync_parse_models_auto_routing_and_compare(self):
        base = self._start_app(enable_nano=True, enable_ocria1=True)
        code, _, raw = _http_req(base + "/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(raw)["ok"])

        # 1. nano mode
        body, ctype = _build_multipart([("model", "ocria-nano")], [("file", "doc.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/api/parse", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        data = json.loads(raw)
        self.assertEqual(data["model"], "ocria-nano")
        self.assertEqual(data["routing_summary"], {"ocria-nano": 2, "ocria-1": 0})
        self.assertEqual(len(data["pages"][0]["blocks"]), 1)

        # 2. ocria-1 mode checks exact prompt, temperature=0.0, and enable_thinking=False
        body, ctype = _build_multipart([("model", "ocria-1")], [("file", "doc.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/parse", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        data = json.loads(raw)
        self.assertEqual(data["model"], "ocria-1")
        self.assertEqual(data["routing_summary"], {"ocria-nano": 0, "ocria-1": 2})
        self.assertIn("<table><tr><td>42</td></tr></table>", data["markdown"])
        self.assertNotIn("```markdown", data["markdown"])
        last_vllm = self.vllm_requests[-1]
        self.assertEqual(last_vllm["messages"][0], {"role": "system", "content": "OFFICIAL_OCRIA1_PROMPT"})
        self.assertEqual(last_vllm["temperature"], 0.0)
        self.assertEqual(last_vllm["chat_template_kwargs"], {"enable_thinking": False})

        # 3. auto routing splits page 1 (nano) and page 2 (ocria-1)
        body, ctype = _build_multipart([("model", "auto")], [("file", "mix.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/api/parse", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        data = json.loads(raw)
        self.assertEqual(data["routing_summary"], {"ocria-nano": 1, "ocria-1": 1})
        self.assertEqual([p["model_used"] for p in data["pages"]], ["ocria-nano", "ocria-1"])

        # 4. compare & is-complex
        body, ctype = _build_multipart([("page", "2")], [("file", "mix.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/api/compare", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        cmp_data = json.loads(raw)
        self.assertIn("# Nano Page 2", cmp_data["nano"]["markdown"])
        self.assertIn("# OCRia-1 Result", cmp_data["ocria1"]["markdown"])

        body, ctype = _build_multipart([], [("file", "mix.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/api/is-complex", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["recommended_model"], "ocria-1")

    def test_cpu_only_rejects_ocria1_and_async_jobs_lifecycle(self):
        base = self._start_app(enable_nano=True, enable_ocria1=False)
        body, ctype = _build_multipart([("model", "ocria-1")], [("file", "doc.pdf", "application/pdf", b"%PDF-1.7")])
        code, _, raw = _http_req(base + "/api/parse", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 503)

        # Drive traversal rejected with 400
        code, _, _ = _http_req(
            base + "/api/parse",
            method="POST",
            body=json.dumps({"drive_path": "drive://../../etc/passwd"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code, 400)

        # Async job submission -> poll -> page image -> download -> delete
        body, ctype = _build_multipart([("model", "ocria-nano")], [("file", "report.docx", "application/octet-stream", b"PK")])
        code, _, raw = _http_req(base + "/api/jobs", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 202)
        job_id = json.loads(raw)["job_id"]

        for _ in range(50):
            code, _, raw = _http_req(base + f"/api/jobs/{job_id}")
            self.assertEqual(code, 200)
            job = json.loads(raw)
            if job["status"] == "completed":
                break
            time.sleep(0.05)
        self.assertEqual(job["status"], "completed")

        code, hdrs, img = _http_req(base + f"/api/jobs/{job_id}/pages/1/image")
        self.assertEqual(code, 200)
        self.assertEqual(hdrs.get("Content-Type"), "image/png")
        self.assertEqual(img, PNG_1X1)

        code, hdrs, md_bytes = _http_req(base + f"/api/jobs/{job_id}/download?format=md")
        self.assertEqual(code, 200)
        self.assertIn("Nano Page 1", md_bytes.decode("utf-8"))

        code, _, _ = _http_req(base + f"/api/jobs/{job_id}", method="DELETE")
        self.assertEqual(code, 200)
        code, _, _ = _http_req(base + f"/api/jobs/{job_id}")
        self.assertEqual(code, 404)


class LiteParseNotebookAndCliTest(unittest.TestCase):
    def test_notebook_contains_required_markers(self):
        nb = json.loads((ROOT / "src/colabllm/services/liteparse.ipynb").read_text(encoding="utf-8"))
        cells = ["".join(c["source"]) if isinstance(c["source"], list) else c["source"] for c in nb["cells"]]
        setup, service, keepalive = cells[2], cells[3], cells[-1]
        self.assertIn('LITEPARSE_VERSION = "2.21.2"', setup)
        self.assertIn("vllm==0.32.0", setup)
        self.assertIn("ocria-nano", setup)
        self.assertIn("libreoffice-core", setup)
        self.assertIn("HF_XET_CHUNK_CACHE_SIZE_BYTES", setup)
        self.assertIn('"--host", "127.0.0.1"', service)
        self.assertIn("enable_thinking", service)
        self.assertNotIn("0.0.0.0", service)
        for marker in ("lp_verify_auth(CADDY_LOCAL)", "ct_public_gate", "save_cache"):
            self.assertLess(keepalive.index(marker), keepalive.index('print("CT_READY"'))
        self.assertIn("ct_watchdog(", keepalive)

    def test_cli_helpers_and_prepare_up(self):
        spec = importlib.util.spec_from_file_location("liteparse_cli", ROOT / "src/colabllm/services/liteparse.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        self.assertEqual(cli.SERVICE.gpu, "A100")
        self.assertEqual(cli.SERVICE.default_hostname, "liteparse")
        self.assertEqual(cli.parse_formats("md, json,txt"), ["markdown", "json", "text"])
        with self.assertRaises(Exception):
            cli.parse_formats("zip")
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "a.docx"
            doc.write_bytes(b"PK")
            sub = Path(tmp) / "sub"
            sub.mkdir()
            img = sub / "a.png"
            img.write_bytes(PNG_1X1)
            files = cli.collect_inputs([str(doc), str(sub)])
            self.assertEqual(sorted(cli.output_names(files).values()), ["a", "a-2"])


if __name__ == "__main__":
    unittest.main()
