"""Tests for Granite Docling V2 server, DocLang/OTSL parsing, Web UI security, notebook, and CLI."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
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

import granite_docling_app as app_mod  # noqa: E402
import granite_docling_ui as ui_mod  # noqa: E402

SAMPLE_DOCLANG = (
    r'''<doclang>'''
    r'''<page_header><layer value="furniture"/><location value="38"/><location value="24"/><location value="474"/><location value="38"/>Specimen Header</page_header>'''
    r'''<heading level="1"><location value="34"/><location value="52"/><location value="474"/><location value="68"/>1. Findings &amp; Data</heading>'''
    r'''<text><location value="34"/><location value="74"/><location value="474"/><location value="112"/><![CDATA[Phase curves probe A & B contrast.]]></text>'''
    r'''<formula><location value="44"/><location value="118"/><location value="468"/><location value="152"/>E = m c ^ 2</formula>'''
    r'''<table><location value="34"/><location value="168"/><location value="476"/><location value="272"/>'''
    r'''<caption>Table 1. Results</caption>'''
    r'''<otsl><ched/>Model<lcel/><ched/>Score<nl/><fcel/>2B<fcel/>MTP<fcel/>95.8<nl/></otsl></table>'''
    r'''<picture><location value="34"/><location value="282"/><location value="476"/><location value="408"/>'''
    r'''<caption>Figure 1. Plot</caption><description>Scaling curve rising steeply.</description></picture>'''
    r'''<list ordered="true"><location value="34"/><location value="410"/><location value="476"/><location value="440"/>'''
    r'''<ldiv><marker>1.</marker></ldiv><list_text>First point</list_text><ldiv><marker>2.</marker></ldiv><list_text>Second point</list_text></list>'''
    r'''<code class="python"><location value="34"/><location value="442"/><location value="476"/><location value="480"/>print("docling")</code>'''
    r'''</doclang>'''
)


def _build_multipart(fields, files=()):
    boundary = "----gdtest123"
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
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        data = err.read()
        hdrs = dict(err.headers)
        code = err.code
        err.close()
        return code, hdrs, data


class GraniteDoclingHelpersTest(unittest.TestCase):
    def test_prompt_normalization_and_validation(self):
        self.assertEqual(app_mod.normalize_doclang_prompt(), "<doclang>")
        self.assertEqual(app_mod.normalize_doclang_prompt(preset="detailed"), "<doclang> [<detailed>]")
        self.assertEqual(app_mod.normalize_doclang_prompt(tasks=["table", "<formula>", "table"]), "<doclang> [<table>, <formula>]")
        self.assertEqual(app_mod.normalize_doclang_prompt(prompt="<doclang> [ <ocr> , <layout> ]"), "<doclang> [<ocr>, <layout>]")
        with self.assertRaises(ValueError):
            app_mod.normalize_doclang_prompt(prompt="Summarize this document in French")
        with self.assertRaises(ValueError):
            app_mod.normalize_doclang_prompt(tasks=["unknown_task"])

    def test_page_range_parser(self):
        self.assertEqual(app_mod.parse_page_range("", 4), [0, 1, 2, 3])
        self.assertEqual(app_mod.parse_page_range("1-2, 4", 5), [0, 1, 3])
        with self.assertRaises(ValueError):
            app_mod.parse_page_range("3-1", 5)
        with self.assertRaises(ValueError):
            app_mod.parse_page_range("9", 3)

    def test_doclang_and_otsl_parser_plus_streaming_partial(self):
        elems = app_mod.parse_doclang_elements(SAMPLE_DOCLANG)
        self.assertEqual(len(elems), 8)
        self.assertEqual(elems[1]["category"], "heading")
        self.assertEqual(elems[1]["content"], "1. Findings & Data")
        self.assertEqual(elems[1]["bbox"], [34, 52, 474, 68])
        self.assertEqual(elems[4]["category"], "table")
        self.assertEqual(elems[4]["table"]["rows"][0][0]["colspan"], 2)
        self.assertIn("| Model |", elems[4]["content"])
        self.assertEqual(elems[5]["caption"], "Figure 1. Plot")
        self.assertEqual(elems[5]["description"], "Scaling curve rising steeply.")
        self.assertEqual(elems[6]["category"], "list")
        self.assertIn("1. First point", elems[6]["content"])

        # Partial unclosed streaming output still parses cleanly
        partial = '<doclang><heading level="2"><location value="10"/><location value="20"/><location value="200"/><location value="40"/>Partial Title'
        p_elems = app_mod.parse_doclang_elements(partial)
        self.assertEqual(len(p_elems), 1)
        self.assertFalse(p_elems[0]["closed"])
        self.assertEqual(p_elems[0]["content"], "Partial Title")

        exports = app_mod.convert_doclang_outputs(
            [SAMPLE_DOCLANG],
            [app_mod.build_specimen_png()],
            crop_url_builder=lambda p, idx: f"/api/history/abc123def456/crop/{p}/{idx}.png",
        )
        self.assertIn("# 1. Findings & Data", exports["markdown"])
        self.assertIn("/api/history/abc123def456/crop/1/6.png", exports["markdown"])
        self.assertIn("<h1", exports["html"])
        self.assertIn("data:image/png;base64,", exports["html"])
        self.assertIn("<math ", exports["html"])

    def test_stdlib_png_cropper_and_latex_mathml(self):
        png = app_mod.build_specimen_png()
        crop = app_mod.crop_page_region(png, [34, 282, 476, 408])
        self.assertIsNotNone(crop)
        self.assertTrue(crop.startswith(b"\x89PNG\r\n\x1a\n"))
        w, h = app_mod._png_dimensions(crop)
        self.assertGreater(w, 300)
        self.assertGreater(h, 80)

        mml = app_mod.latex_to_mathml(r"T_{\text{bright}}(\lambda) = \frac{h c}{k \lambda}", display=True)
        self.assertIn("<math ", mml)
        self.assertIn('display="block"', mml)
        self.assertIn("<mfrac>", mml)
        self.assertIn("\u03bb", mml)

    def test_ui_html_csp_and_security_hygiene(self):
        nonce = "abc123nonce"
        csp = ui_mod.make_csp(nonce)
        self.assertIn(f"script-src 'nonce-{nonce}'", csp)
        self.assertIn("frame-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        html = ui_mod.render_granite_docling_ui(nonce, {"vllm_ready": True, "mtp_tokens": 3})
        self.assertIn('<meta name="color-scheme" content="light dark">', html)
        self.assertIn(f'<script nonce="{nonce}"', html)
        self.assertIn("<dialog", html)
        self.assertIn("sandbox=\"\"", html)
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "transition: all", "https://cdn", "http://cdn", "\u2014", " \u2013 "):
            self.assertNotIn(forbidden, html)
        # No inline style= or onclick= attributes anywhere in HTML markup
        markup_only = html.split("<script", 1)[0]
        self.assertNotRegex(markup_only, r"\s(?:style|on[a-z]+)=")


class GraniteDoclingServerAndCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="gd-test-")
        root = Path(self.tmp.name)
        self.data_dir = root / "data"
        self.drive_root = root / "drive"
        (self.drive_root / "docs").mkdir(parents=True)
        (self.drive_root / "docs" / "sample.png").write_bytes(app_mod.build_specimen_png())
        (root / "secret.png").write_bytes(app_mod.build_specimen_png())

        recorded: list[dict] = []
        self.recorded = recorded

        class MockVllm(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path.endswith("/models"):
                    body = json.dumps({"object": "list", "data": [{"id": "ibm-granite/granite-docling-v2-2b", "object": "model"}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(n).decode())
                recorded.append(req)
                if req.get("stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    mid = len(SAMPLE_DOCLANG) // 2
                    for chunk in (SAMPLE_DOCLANG[:mid], SAMPLE_DOCLANG[mid:] + "<|end_of_text|>"):
                        ev = {"id": "c1", "choices": [{"delta": {"content": chunk}, "index": 0}]}
                        self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
                    self.wfile.write(("data: " + json.dumps({"id": "c1", "choices": [{"delta": {}, "index": 0}], "usage": {"prompt_tokens": 50, "completion_tokens": 120}}) + "\n\n").encode())
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                else:
                    body = json.dumps({
                        "id": "c1",
                        "choices": [{"message": {"role": "assistant", "content": SAMPLE_DOCLANG + "<|end_of_text|>"}}],
                        "usage": {"prompt_tokens": 50, "completion_tokens": 120},
                    }).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

        self.vllm_srv = ThreadingHTTPServer(("127.0.0.1", 0), MockVllm)
        threading.Thread(target=self.vllm_srv.serve_forever, daemon=True).start()

        self._env_backup = dict(os.environ)
        os.environ["CT_DATA_DIR"] = str(self.data_dir)
        os.environ["CT_DRIVE_ROOT"] = str(self.drive_root)
        os.environ["CT_GRANITE_DOCLING_VLLM_URL"] = f"http://127.0.0.1:{self.vllm_srv.server_address[1]}/v1"
        os.environ["CT_GRANITE_DOCLING_GPU_INFO"] = "NVIDIA L4 22.5 GiB sm89"

        self.srv = app_mod.create_server("127.0.0.1", 0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.vllm_srv.shutdown()
        self.vllm_srv.server_close()
        os.environ.clear()
        os.environ.update(self._env_backup)
        self.tmp.cleanup()

    def test_http_routes_stream_drive_history_and_v1_proxy(self):
        code, hdrs, html_bytes = _http_req(self.base + "/")
        self.assertEqual(code, 200)
        self.assertIn("Content-Security-Policy", hdrs)

        code, _, raw = _http_req(self.base + "/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(raw)["vllm_ready"])

        # Traversal rejected on drive-list & parse
        code, _, _ = _http_req(self.base + "/api/drive-list", method="POST", body=json.dumps({"path": "../secret"}).encode(), headers={"Content-Type": "application/json"})
        self.assertEqual(code, 400)

        code, _, raw = _http_req(self.base + "/api/drive-list", method="POST", body=json.dumps({"path": "docs"}).encode(), headers={"Content-Type": "application/json"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["entries"][0]["name"], "sample.png")

        # Sync /api/parse with sample + save_to_drive
        code, _, raw = _http_req(
            self.base + "/api/parse",
            method="POST",
            body=json.dumps({"use_sample": True, "preset": "detailed", "save_to_drive": True}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code, 200)
        res = json.loads(raw)
        self.assertTrue(res["ok"])
        self.assertEqual(res["prompt"], "<doclang> [<detailed>]")
        self.assertFalse(self.recorded[-1]["skip_special_tokens"])
        self.assertNotIn("<|end_of_text|>", res["doclang"])
        self.assertTrue(Path(res["saved_path"], "specimen.md").is_file())
        self.assertTrue(Path(res["saved_path"], "figures", "page_1_fig_6.png").is_file())
        hid = res["history_id"]
        sid = res["session_id"]

        # Cropped figure & sandboxed preview endpoints on both session & history
        code, _, crop_png = _http_req(self.base + f"/api/history/{hid}/crop/1/6.png")
        self.assertEqual(code, 200)
        self.assertTrue(crop_png.startswith(b"\x89PNG"))
        code, _, sess_crop = _http_req(self.base + f"/api/session/{sid}/crop/1/6.png")
        self.assertEqual(code, 200)
        self.assertEqual(crop_png, sess_crop)
        code, prev_hdrs, prev_html = _http_req(self.base + f"/api/history/{hid}/preview.html")
        self.assertEqual(code, 200)
        self.assertIn("script-src 'none'", prev_hdrs.get("Content-Security-Policy", ""))
        self.assertEqual(prev_hdrs.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertIn(b"data:image/png;base64,", prev_html)

        # Stream /api/parse/stream
        body, ctype = _build_multipart([("preset", "full"), ("drive_path", "drive://docs/sample.png")])
        code, _, sse = _http_req(self.base + "/api/parse/stream", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        sse_txt = sse.decode("utf-8")
        self.assertIn("event: page_start", sse_txt)
        self.assertIn("event: delta", sse_txt)
        self.assertIn("event: done", sse_txt)

        # History endpoints & deletion
        code, _, raw = _http_req(self.base + "/api/history")
        self.assertEqual(len(json.loads(raw)["items"]), 2)
        code, _, raw = _http_req(self.base + f"/api/history/{hid}")
        self.assertEqual(code, 200)
        code, _, png = _http_req(self.base + f"/api/history/{hid}/page/1.png")
        self.assertEqual(code, 200)
        self.assertTrue(png.startswith(b"\x89PNG"))
        code, _, _ = _http_req(self.base + f"/api/history/{hid}", method="DELETE")
        self.assertEqual(code, 200)

        # OpenAI /v1/chat/completions proxy enforces skip_special_tokens=False & rejects Drive fields
        code, _, _ = _http_req(
            self.base + "/v1/chat/completions",
            method="POST",
            body=json.dumps({"model": "Granite-Docling-V2-2B", "drive_path": "docs/sample.png", "messages": []}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code, 400)

        code, _, raw = _http_req(
            self.base + "/v1/chat/completions",
            method="POST",
            body=json.dumps({"model": "Granite-Docling-V2-2B", "messages": [{"role": "user", "content": "<doclang>"}]}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code, 200)
        self.assertFalse(self.recorded[-1]["skip_special_tokens"])

    def test_cli_parse_models_history_and_up_env(self):
        mod = runpy.run_path(str(ROOT / "src/colabllm/services/granite-docling.py"))
        svc = mod["SERVICE"]
        self.assertEqual(svc.gpu, "L4")
        self.assertEqual(svc.default_hostname, "granite-docling")

        out_md = Path(self.tmp.name) / "cli-out.md"
        src_png = Path(self.tmp.name) / "in.png"
        src_png.write_bytes(app_mod.build_specimen_png())

        ns_parse = types.SimpleNamespace(
            inputs=[str(src_png)],
            preset="full",
            tasks=None,
            prompt=None,
            dpi=144,
            pages=None,
            max_tokens=4096,
            format="markdown",
            output=str(out_md),
            output_dir=None,
            save_drive=False,
            drive_output_dir=None,
            no_stream=False,
            url=self.base,
            api_token="tok-local-test",
            timeout=30,
        )
        with patch.object(sys.modules[mod["resolve_endpoint"].__module__], "safe_urlopen", urllib.request.urlopen):
            rc = mod["cmd_parse"](ns_parse)
        self.assertEqual(rc, 0)
        self.assertTrue(out_md.is_file())
        self.assertIn("Findings", out_md.read_text(encoding="utf-8"))

    def test_generated_notebook_invariants(self):
        nb_path = ROOT / "src/colabllm/services/granite-docling.ipynb"
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
        self.assertTrue(nb["cells"])
        self.assertTrue(all(not cell.get("outputs") for cell in nb["cells"]))
        joined = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
        self.assertIn("ibm-granite/granite-docling-v2-2b", joined)
        self.assertIn("transformers==5.23.0", joined)
        self.assertIn("--model-impl", joined)
        self.assertIn("mtp", joined)
        self.assertIn("HF_XET_CHUNK_CACHE_SIZE_BYTES", joined)
        self.assertIn("ct_public_gate", joined)
        self.assertIn("colab_cache", joined)
        self.assertNotRegex(joined, r"/home/[A-Za-z0-9_-]+")


if __name__ == "__main__":
    unittest.main()
