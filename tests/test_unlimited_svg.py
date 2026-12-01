"""Tests for Unlimited-SVG server, Web UI security, preprocessing, notebook, and CLI."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import re
import runpy
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import unlimited_svg_app as app_mod  # noqa: E402
import unlimited_svg_ui as ui_mod  # noqa: E402

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
    b"\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
)

SAMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2048 2048" width="2048" height="2048">'
    '<defs><linearGradient id="g"><stop offset="0" stop-color="#1652f0"/></linearGradient></defs>'
    '<g id="layer1"><rect x="100" y="100" width="800" height="600" fill="#ffffff" stroke="#101720"/>'
    '<path d="M120 120 L900 120 L900 700 Z" fill="url(#g)"/>'
    '<text x="140" y="200">Studio</text></g></svg>'
)


def _build_multipart(fields, files=()):
    boundary = "----usvgtest123"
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
        data = err.read()
        hdrs = dict(err.headers)
        code = err.code
        err.close()
        return code, hdrs, data


class UnlimitedSVGHelpersTest(unittest.TestCase):
    def test_preprocess_applies_exif_white_alpha_and_2048_gray_pad(self):
        calls = {}

        class FakeResampling:
            BICUBIC = "BICUBIC"

        class FakeImageObj:
            def __init__(self, mode="RGBA", size=(640, 480), color=None):
                self.mode = mode
                self.size = size
                self.info = {}
                self.color = color
                self.pasted = []

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def convert(self, mode):
                return FakeImageObj(mode=mode, size=self.size)

            def getchannel(self, ch):
                return f"chan:{ch}"

            def paste(self, im, mask=None):
                self.pasted.append((im.mode, mask))

            def save(self, buf, format="PNG"):
                calls["saved_format"] = format
                buf.write(PNG_1X1)

        fake_pil_image = types.ModuleType("PIL.Image")
        fake_pil_image.Resampling = FakeResampling
        fake_pil_image.BICUBIC = "BICUBIC"
        fake_pil_image.open = lambda fp: FakeImageObj(mode="RGBA", size=(800, 400))

        def fake_new(mode, size, color):
            calls["white_canvas"] = (mode, size, color)
            return FakeImageObj(mode=mode, size=size, color=color)

        fake_pil_image.new = fake_new

        fake_pil_ops = types.ModuleType("PIL.ImageOps")

        def fake_exif(img):
            calls["exif_transposed"] = True
            return img

        def fake_pad(img, size, method=None, color=None):
            calls["pad"] = (size, method, color)
            return FakeImageObj(mode=img.mode, size=size)

        fake_pil_ops.exif_transpose = fake_exif
        fake_pil_ops.pad = fake_pad

        fake_pil = types.ModuleType("PIL")
        fake_pil.Image = fake_pil_image
        fake_pil.ImageOps = fake_pil_ops

        with patch.dict(sys.modules, {"PIL": fake_pil, "PIL.Image": fake_pil_image, "PIL.ImageOps": fake_pil_ops}):
            out_bytes, info = app_mod.preprocess_image_bytes(PNG_1X1)

        self.assertEqual(out_bytes, PNG_1X1)
        self.assertTrue(calls["exif_transposed"])
        self.assertEqual(calls["white_canvas"], ("RGB", (800, 400), (255, 255, 255)))
        self.assertEqual(calls["pad"], ((2048, 2048), "BICUBIC", (127, 127, 127)))
        self.assertEqual(calls["saved_format"], "PNG")
        self.assertEqual(info["orig_width"], 800)
        self.assertEqual(info["orig_height"], 400)
        self.assertEqual(info["padded_width"], 2048)
        self.assertEqual(info["padded_height"], 2048)
        self.assertTrue(info["had_alpha"])

    def test_extract_and_analyze_svg_complete_partial_and_malformed(self):
        good = app_mod.extract_and_analyze_svg(f"Sure:\n{SAMPLE_SVG}\nDone.")
        self.assertTrue(good["complete"])
        self.assertTrue(good["xml_valid"])
        self.assertEqual(good["stats"]["paths"], 1)
        self.assertEqual(good["stats"]["rect"], 1)
        self.assertEqual(good["stats"]["text"], 1)
        self.assertEqual(good["stats"]["shapes"], 1)
        self.assertEqual(good["stats"]["groups"], 1)
        self.assertEqual(good["stats"]["viewBox"], "0 0 2048 2048")

        partial = app_mod.extract_and_analyze_svg('<svg viewBox="0 0 100 100"><path d="M0 0"/>')
        self.assertFalse(partial["complete"])
        self.assertFalse(partial["xml_valid"])
        self.assertEqual(partial["svg"], "")
        self.assertTrue(partial["partial_svg"].endswith("</svg>"))

        broken = app_mod.extract_and_analyze_svg("<svg><path></svg>")
        self.assertTrue(broken["complete"])
        self.assertFalse(broken["xml_valid"])
        self.assertTrue(broken["xml_error"])

    def test_drive_path_containment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "MyDrive"
            root.mkdir()
            (root / "ok.png").write_bytes(PNG_1X1)
            self.assertEqual(app_mod.resolve_drive_path("drive://ok.png", root), (root / "ok.png").resolve())
            self.assertEqual(app_mod.resolve_drive_path("MyDrive/ok.png", root), (root / "ok.png").resolve())
            for bad in ("../secret.png", "drive://../../etc/passwd", "/etc/passwd", ""):
                with self.assertRaises(ValueError):
                    app_mod.resolve_drive_path(bad, root)


class UnlimitedSVGServerIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.vllm_requests = []
        test_case = self

        class MockVllmHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                if self.path == "/v1/models":
                    raw = json.dumps({
                        "object": "list",
                        "data": [{"id": "baidu/Unlimited-SVG"}, {"id": "Unlimited-SVG"}, {"id": "unlimited-svg"}],
                    }).encode()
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
                    if req_json.get("stream"):
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream")
                        self.end_headers()
                        half = len(SAMPLE_SVG) // 2
                        for part in (SAMPLE_SVG[:half], SAMPLE_SVG[half:]):
                            chunk = {"choices": [{"delta": {"content": part}}]}
                            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                        usage_chunk = {"choices": [], "usage": {"prompt_tokens": 1024, "completion_tokens": 42}}
                        self.wfile.write(f"data: {json.dumps(usage_chunk)}\n\n".encode())
                        self.wfile.write(b"data: [DONE]\n\n")
                        self.wfile.flush()
                        return
                    resp_json = {
                        "id": "chatcmpl-test",
                        "object": "chat.completion",
                        "model": req_json.get("model", "Unlimited-SVG"),
                        "choices": [{"message": {"role": "assistant", "content": SAMPLE_SVG}}],
                        "usage": {"prompt_tokens": 1024, "completion_tokens": 42},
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

        p = patch.object(
            app_mod,
            "preprocess_image_bytes",
            side_effect=lambda b: (b, {"orig_width": 640, "orig_height": 480, "padded_width": 2048, "padded_height": 2048, "had_alpha": False, "mode": "RGB"}),
        )
        p.start()
        self.addCleanup(p.stop)

    def _start_app(self) -> str:
        engine = app_mod.UnlimitedSVGEngine(
            vllm_url=self.vllm_url,
            served_names=("baidu/Unlimited-SVG", "Unlimited-SVG", "unlimited-svg"),
            default_model="Unlimited-SVG",
            data_dir=self.data_dir,
            drive_root=self.drive_root,
            max_model_len=32768,
            max_num_seqs=1,
            gpu_info="NVIDIA L4 22.5 GiB sm89",
        )
        srv = app_mod.create_server("127.0.0.1", 0, engine=engine)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def test_web_ui_security_headers_and_gemini_design_hygiene(self):
        base = self._start_app()
        code1, hdrs1, body1 = _http_req(base + "/")
        code2, hdrs2, _ = _http_req(base + "/demo")
        self.assertEqual(code1, 200)
        self.assertEqual(code2, 200)
        html = body1.decode("utf-8")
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
        self.assertIn(f'nonce="{m1.group(1)}"', html)
        self.assertIn('<meta name="color-scheme" content="light dark">', html)
        self.assertIn('<dialog id="confirm-dialog"', html)
        self.assertIn('id="live-stage"', html)
        self.assertIn('id="live-cursor"', html)
        self.assertIn('id="replay-bar"', html)
        self.assertIn('id="replay-export-btn"', html)
        self.assertIn("autofocus", html)
        self.assertIn("prefers-reduced-motion: reduce", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html.replace("http://www.w3.org/2000/svg", ""))
        self.assertNotIn(".innerHTML", html)
        self.assertNotIn(".outerHTML", html)
        self.assertNotIn("insertAdjacentHTML", html)
        self.assertNotIn("transition: all", html)
        self.assertNotIn("—", html)
        self.assertNotRegex(html, r'<\w+[^>]*\sstyle\s*=')
        self.assertNotRegex(html, r'<\w+[^>]*\sonclick\s*=')

    def test_convert_stream_history_drive_and_openai_proxy(self):
        base = self._start_app()
        (self.drive_root / "sample.png").write_bytes(PNG_1X1)

        code_h, _, raw_h = _http_req(base + "/health")
        self.assertEqual(code_h, 200)
        self.assertTrue(json.loads(raw_h)["vllm_ready"])

        # 1. Multipart sync convert + save_drive_path
        body, ctype = _build_multipart(
            [("temperature", "0"), ("save_to_drive", "true"), ("save_drive_path", "exports/sample.svg")],
            [("file", "sample.png", "image/png", PNG_1X1)],
        )
        c_sync, _, r_sync = _http_req(base + "/api/convert", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(c_sync, 200)
        d_sync = json.loads(r_sync)
        self.assertTrue(d_sync["ok"])
        self.assertTrue(d_sync["complete"])
        self.assertTrue(d_sync["xml_valid"])
        self.assertTrue(d_sync["history_id"])
        self.assertTrue((self.drive_root / "exports/sample.svg").is_file())
        self.assertEqual(self.vllm_requests[-1]["messages"][0]["content"][1]["text"], "<image> SVG:")

        # 2. History endpoints & sandboxed SVG header
        hid = d_sync["history_id"]
        c_lst, _, r_lst = _http_req(base + "/api/history")
        self.assertEqual(c_lst, 200)
        self.assertEqual(len(json.loads(r_lst)["items"]), 1)

        c_svg, h_svg, r_svg = _http_req(base + f"/api/history/{hid}/svg")
        self.assertEqual(c_svg, 200)
        self.assertIn("sandbox", h_svg.get("Content-Security-Policy", ""))
        self.assertIn(b"<svg", r_svg)

        c_del, _, _ = _http_req(base + f"/api/history/{hid}", method="DELETE")
        self.assertEqual(c_del, 200)

        # 3. Streaming SSE convert
        sbody, sctype = _build_multipart(
            [("drive_path", "drive://sample.png"), ("save_to_drive", "false")],
        )
        c_sse, _, r_sse = _http_req(base + "/api/convert/stream", method="POST", body=sbody, headers={"Content-Type": sctype})
        self.assertEqual(c_sse, 200)
        sse_text = r_sse.decode("utf-8")
        self.assertIn("event: start", sse_text)
        self.assertIn("event: delta", sse_text)
        self.assertIn("event: done", sse_text)

        # 4. Drive path traversal blocked -> 400
        bad_body = json.dumps({"drive_path": "../outside.png"}).encode()
        c_bad, _, _ = _http_req(base + "/api/convert", method="POST", body=bad_body, headers={"Content-Type": "application/json"})
        self.assertEqual(c_bad, 400)

        # 5. Drive list
        c_dl, _, r_dl = _http_req(base + "/api/drive-list", method="POST", body=json.dumps({"inputs": ["."]}).encode(), headers={"Content-Type": "application/json"})
        self.assertEqual(c_dl, 200)
        self.assertEqual(json.loads(r_dl)["files"][0]["path"], "drive://sample.png")

        # 6. OpenAI /v1/models and /v1/chat/completions pass-through
        c_m, _, r_m = _http_req(base + "/v1/models")
        self.assertEqual(c_m, 200)
        ids = {m["id"] for m in json.loads(r_m)["data"]}
        self.assertIn("baidu/Unlimited-SVG", ids)
        self.assertIn("Unlimited-SVG", ids)

        oai_req = {
            "model": "Unlimited-SVG",
            "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(PNG_1X1).decode()}}, {"type": "text", "text": "<image> SVG:"}]}],
            "stream": False,
        }
        c_oai, _, r_oai = _http_req(base + "/v1/chat/completions", method="POST", body=json.dumps(oai_req).encode(), headers={"Content-Type": "application/json"})
        self.assertEqual(c_oai, 200)
        self.assertIn("<svg", json.loads(r_oai)["choices"][0]["message"]["content"])

    def test_cli_convert_models_history_and_ls_drive(self):
        base = self._start_app()
        mod = runpy.run_path(str(ROOT / "src/colabllm/services/unlimited-svg.py"))
        img_path = self.root / "input.png"
        img_path.write_bytes(PNG_1X1)
        out_svg = self.root / "out.svg"

        code = mod["cmd_convert"](types.SimpleNamespace(
            inputs=[str(img_path)],
            preset="precise",
            temperature=None,
            top_p=None,
            top_k=None,
            repetition_penalty=None,
            max_tokens=24000,
            output=str(out_svg),
            output_dir=None,
            save_raw=True,
            save_drive=True,
            drive_output_dir=None,
            no_stream=False,
            json=True,
            url=base,
            api_token="dummy",
            timeout=30,
        ))
        self.assertEqual(code, 0)
        self.assertIn("<svg", out_svg.read_text(encoding="utf-8"))
        self.assertTrue(out_svg.with_suffix(".txt").is_file())

        self.assertEqual(mod["cmd_models"](types.SimpleNamespace(url=base, api_token="dummy", timeout=30)), 0)
        self.assertEqual(mod["cmd_history"](types.SimpleNamespace(limit=10, get=None, output=None, delete=None, url=base, api_token="dummy", timeout=30)), 0)
        self.assertEqual(mod["cmd_ls_drive"](types.SimpleNamespace(inputs=["."], no_recursive=False, url=base, api_token="dummy", timeout=30)), 0)
