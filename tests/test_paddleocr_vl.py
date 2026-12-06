"""Tests for PaddleOCR-VL 1.8 server, Spotting/OTSL/result parsers, Web UI security, notebook, and CLI."""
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

import paddleocr_vl_app as app_mod  # noqa: E402
import paddleocr_vl_ui as ui_mod  # noqa: E402


def _build_multipart(fields, files=()):
    boundary = "----pvtest123"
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


class PaddleOCRVLHelpersTest(unittest.TestCase):
    def test_mode_and_task_normalization(self):
        self.assertEqual(app_mod.normalize_mode_and_task(None, None), ("document", "ocr", "OCR:"))
        self.assertEqual(app_mod.normalize_mode_and_task("element", "spotting"), ("element", "spotting", "Spotting:"))
        self.assertEqual(app_mod.normalize_mode_and_task("element", "table"), ("element", "table", "Table Recognition:"))
        with self.assertRaises(ValueError):
            app_mod.normalize_mode_and_task("unknown", "ocr")
        with self.assertRaises(ValueError):
            app_mod.normalize_mode_and_task("element", "invalid_task")

    def test_page_range_parser(self):
        self.assertEqual(app_mod.parse_page_range("", 4), [0, 1, 2, 3])
        self.assertEqual(app_mod.parse_page_range("1-2, 4", 5), [0, 1, 3])
        with self.assertRaises(ValueError):
            app_mod.parse_page_range("3-1", 5)
        with self.assertRaises(ValueError):
            app_mod.parse_page_range("9", 3)

    def test_spotting_loc_token_parser(self):
        raw = (
            "Title Line<|LOC_100|><|LOC_50|><|LOC_400|><|LOC_50|><|LOC_400|><|LOC_120|><|LOC_100|><|LOC_120|>\n"
            "Second Box<|LOC_200|><|LOC_300|><|LOC_600|><|LOC_310|><|LOC_590|><|LOC_380|><|LOC_190|><|LOC_370|></s>"
        )
        blocks = app_mod.parse_spotting_output(raw, 1000, 1000)
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[0]["content"], "Title Line")
        self.assertEqual(blocks[0]["polygon"], [[100, 50], [400, 50], [400, 120], [100, 120]])
        self.assertEqual(blocks[1]["content"], "Second Box")
        self.assertEqual(blocks[1]["bbox"], [190, 300, 600, 380])

    def test_otsl_and_html_table_conversion(self):
        otsl = "<otsl><ched/>System<lcel/><ched/>Score<nl/><fcel/>PaddleOCR-VL-1.8<fcel/>L4<fcel/>97.44<nl/></otsl>"
        html_tbl, md_tbl, tbl_data = app_mod.otsl_to_html_and_markdown(otsl)
        self.assertIn("<th colspan=\"2\">System</th>", html_tbl)
        self.assertIn("| System |  | Score |", md_tbl)
        self.assertEqual(tbl_data["rows"][0][0]["colspan"], 2)

        raw_html = "<table><tr><th>Model</th><th>Pages/s</th></tr><tr><td>1.8</td><td>4.34</td></tr></table>"
        html2, md2, tbl2 = app_mod.otsl_to_html_and_markdown(raw_html)
        self.assertIn("<th>Model</th>", html2)
        self.assertIn("| 1.8 | 4.34 |", md2)
        self.assertEqual(len(tbl2["rows"]), 2)

    def test_normalize_result_and_document_exports(self):
        fake_res = {
            "res": {
                "parsing_res_list": [
                    {
                        "block_id": 0,
                        "block_label": "doc_title",
                        "block_bbox": [40, 30, 500, 80],
                        "block_polygon_points": [[40, 30], [500, 32], [498, 80], [42, 78]],
                        "block_content": "Document Title",
                        "block_order": 1,
                    },
                    {
                        "block_id": 1,
                        "block_label": "display_formula",
                        "block_bbox": [60, 110, 460, 160],
                        "block_content": "E = mc^2",
                        "block_order": 2,
                    },
                    {
                        "block_id": 2,
                        "block_label": "seal",
                        "block_bbox": [580, 620, 740, 780],
                        "block_content": "VERIFIED SEAL",
                        "block_order": 3,
                    },
                ]
            }
        }
        norm = app_mod.normalize_paddleocr_result(fake_res, 1, 840, 1040)
        self.assertEqual(len(norm["elements"]), 3)
        self.assertEqual(norm["elements"][0]["category_group"], "title")
        self.assertEqual(norm["elements"][0]["polygon"], [[40, 30], [500, 32], [498, 80], [42, 78]])
        self.assertEqual(norm["elements"][2]["category_group"], "seal")
        exports = app_mod.build_document_exports([norm], title="test-doc")
        self.assertIn("## Document Title", exports["markdown"])
        self.assertIn("E = mc^2", exports["html"])
        self.assertIn("VERIFIED SEAL", exports["plain_text"])

        # Dict subclass (BaseResult-like) containing PaddleOCRVLBlock-like objects
        class FakeBlock:
            def __init__(self, label, bbox, polygon_points, content):
                self.label = label
                self.bbox = bbox
                self.polygon_points = polygon_points
                self.content = content

        class FakeResultDict(dict):
            pass

        dict_sub = FakeResultDict({
            "parsing_res_list": [
                FakeBlock("doc_title", [10, 20, 300, 60], [[10, 20], [300, 22], [298, 60], [12, 58]], "Heading One"),
                FakeBlock("text", [10, 70, 300, 120], None, "Body text"),
            ]
        })
        norm_obj = app_mod.normalize_paddleocr_result(dict_sub, 1, 512, 512)
        self.assertEqual(len(norm_obj["elements"]), 2)
        self.assertEqual(norm_obj["elements"][0]["content"], "Heading One")
        self.assertEqual(norm_obj["elements"][0]["polygon"], [[10, 20], [300, 22], [298, 60], [12, 58]])


class PaddleOCRVLServerIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data_dir = cls.root / "data"
        cls.drive_dir = cls.root / "MyDrive"
        (cls.drive_dir / "docs").mkdir(parents=True)
        cls.sample_png = app_mod.build_specimen_png()
        (cls.drive_dir / "docs" / "sample.png").write_bytes(cls.sample_png)
        (cls.root / "secret.txt").write_text("outside-secret", encoding="utf-8")

        class MockVLLMHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                if self.path == "/v1/models":
                    payload = json.dumps({
                        "object": "list",
                        "data": [{"id": "PaddlePaddle/PaddleOCR-VL-1.8", "object": "model"}, {"id": "PaddleOCR-VL-1.8-0.9B", "object": "model"}],
                    }).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(length).decode("utf-8"))
                cls.last_vllm_req = req
                user_parts = (req.get("messages") or [{}])[-1].get("content") or []
                prompt_text = "".join(p.get("text", "") for p in user_parts if isinstance(p, dict) and p.get("type") == "text")
                if "Spotting:" in prompt_text:
                    reply = "Header<|LOC_50|><|LOC_40|><|LOC_420|><|LOC_40|><|LOC_420|><|LOC_80|><|LOC_50|><|LOC_80|>"
                elif "Table Recognition:" in prompt_text:
                    reply = "<otsl><ched/>ColA<ched/>ColB<nl/><fcel/>1<fcel/>2<nl/></otsl>"
                else:
                    reply = f"Mock OCR response for {prompt_text}"

                if req.get("stream"):
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    chunk1 = json.dumps({"id": "c1", "model": req.get("model"), "choices": [{"delta": {"content": reply}}]}).encode()
                    chunk2 = json.dumps({"id": "c1", "model": req.get("model"), "choices": [], "usage": {"prompt_tokens": 24, "completion_tokens": 12}}).encode()
                    self.wfile.write(b"data: " + chunk1 + b"\n\n")
                    self.wfile.write(b"data: " + chunk2 + b"\n\n")
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                    return

                out = json.dumps({
                    "id": "chatcmpl-1",
                    "object": "chat.completion",
                    "model": req.get("model"),
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 24, "completion_tokens": 12},
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        cls.mock_vllm = ThreadingHTTPServer(("127.0.0.1", 0), MockVLLMHandler)
        cls.vllm_thread = threading.Thread(target=cls.mock_vllm.serve_forever, daemon=True)
        cls.vllm_thread.start()
        vllm_port = cls.mock_vllm.server_address[1]

        def fake_document_runner(rendered, parsed_in, on_stage=None):
            if on_stage:
                on_stage("layout", "mock PP-DocLayoutV4 running")
            pages = []
            rectified = {}
            for idx, pg in enumerate(rendered, 1):
                raw = {
                    "res": {
                        "parsing_res_list": [
                            {
                                "block_id": 0,
                                "block_label": "doc_title",
                                "block_bbox": [36, 92, 320, 140],
                                "block_polygon_points": [[36, 92], [320, 94], [319, 140], [37, 138]],
                                "block_content": "1. Multimodal Document Parsing",
                                "block_order": 1,
                            },
                            {
                                "block_id": 1,
                                "block_label": "table",
                                "block_bbox": [40, 170, 470, 290],
                                "block_content": "<table><tr><th>System</th><th>OmniDoc</th></tr><tr><td>1.8</td><td>97.44</td></tr></table>",
                                "block_order": 2,
                            },
                            {
                                "block_id": 2,
                                "block_label": "seal",
                                "block_bbox": [360, 345, 460, 440],
                                "block_content": "VERIFIED SEAL",
                                "block_order": 3,
                            },
                        ]
                    }
                }
                pages.append(app_mod.normalize_paddleocr_result(raw, pg["page"], pg["width"], pg["height"]))
                if parsed_in.get("use_layout_deform"):
                    rectified[idx] = pg["png"]
            return pages, rectified

        cls.env_patch = patch.dict(
            os.environ,
            {
                "CT_DATA_DIR": str(cls.data_dir),
                "CT_DRIVE_ROOT": str(cls.drive_dir),
                "CT_PADDLEOCR_VL_VLLM_URL": f"http://127.0.0.1:{vllm_port}/v1",
                "CT_PADDLEOCR_VL_GPU_INFO": "NVIDIA L4 24.0 GiB sm8.9",
            },
        )
        cls.env_patch.start()
        cls.srv = app_mod.create_server("127.0.0.1", 0, document_runner=fake_document_runner)
        cls.srv_thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.srv_thread.start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.mock_vllm.shutdown()
        cls.mock_vllm.server_close()
        cls.env_patch.stop()
        cls.tmp.cleanup()

    def test_web_ui_csp_offline_and_modern_patterns(self):
        code, hdrs, body = _http_req(self.base + "/")
        self.assertEqual(code, 200)
        html = body.decode("utf-8")
        csp = hdrs.get("Content-Security-Policy", "")
        nonces = re.findall(r"nonce-([A-Za-z0-9_-]+)", csp)
        self.assertGreaterEqual(len(nonces), 2)
        self.assertEqual(len(set(nonces)), 1)
        self.assertIn(f'nonce="{nonces[0]}"', html)
        urls = set(re.findall(r"https?://[^\s\"'<>]+", html))
        self.assertLessEqual(urls, {"http://www.w3.org/2000/svg", "http://www.w3.org/1998/Math/MathML"})
        self.assertNotIn("innerHTML", html)
        self.assertIn('<meta name="color-scheme" content="light dark">', html)
        self.assertIn("dialog:modal", html)
        self.assertIn(":user-invalid", html)
        self.assertIn("@container", html)
        self.assertIn('focusgroup="tablist nomemory"', html)

    def test_health_info_and_sample(self):
        code, _, raw = _http_req(self.base + "/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(raw)["vllm_ready"])
        code, _, raw = _http_req(self.base + "/api/info")
        self.assertEqual(code, 200)
        info = json.loads(raw)
        self.assertEqual(info["model_repo"], "PaddlePaddle/PaddleOCR-VL-1.8")
        self.assertTrue(info["layout_engine_available"])
        code, hdrs, png = _http_req(self.base + "/api/sample")
        self.assertEqual(code, 200)
        self.assertEqual(hdrs.get("Content-Type"), "image/png")
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_document_parse_deform_history_and_crops(self):
        body, ctype = _build_multipart(
            [("mode", "document"), ("use_layout_deform", "true"), ("use_seal_recognition", "true")],
            [("file", "spec.png", "image/png", self.sample_png)],
        )
        code, _, raw = _http_req(self.base + "/api/parse", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        data = json.loads(raw)
        self.assertTrue(data["ok"])
        hid = data["history_id"]
        self.assertIn("rectified_image_url", data["pages"][0])
        self.assertIn("crop_url", data["pages"][0]["elements"][2])

        # Verify rectified page, crop image, sandboxed html preview, and delete flow
        code_r, _, r_png = _http_req(self.base + data["pages"][0]["rectified_image_url"])
        self.assertEqual(code_r, 200)
        self.assertTrue(r_png.startswith(b"\x89PNG"))
        code_c, _, c_png = _http_req(self.base + data["pages"][0]["elements"][2]["crop_url"])
        self.assertEqual(code_c, 200)
        self.assertTrue(c_png.startswith(b"\x89PNG"))
        code_p, hdrs_p, prev_html = _http_req(self.base + data["preview_html_url"])
        self.assertEqual(code_p, 200)
        self.assertIn("script-src 'none'", hdrs_p.get("Content-Security-Policy", ""))
        self.assertIn("Multimodal Document Parsing", prev_html.decode("utf-8"))

        code_del, _, _ = _http_req(self.base + f"/api/history/{hid}", method="DELETE")
        self.assertEqual(code_del, 200)
        code_gone, _, _ = _http_req(self.base + f"/api/history/{hid}")
        self.assertEqual(code_gone, 404)

    def test_element_spotting_stream(self):
        body, ctype = _build_multipart([("mode", "element"), ("task", "spotting"), ("use_sample", "true")])
        code, hdrs, raw = _http_req(self.base + "/api/parse/stream", method="POST", body=body, headers={"Content-Type": ctype})
        self.assertEqual(code, 200)
        self.assertIn("text/event-stream", hdrs.get("Content-Type", ""))
        self.assertEqual((hdrs.get("Connection") or "").lower(), "close")
        text = raw.decode("utf-8")
        self.assertIn("event: page_start", text)
        self.assertIn("event: page_done", text)
        self.assertIn("event: done", text)
        self.assertIn("Header", text)

    def test_drive_containment_and_v1_isolation(self):
        # Valid listing
        code, _, raw = _http_req(
            self.base + "/api/drive-list",
            method="POST",
            body=json.dumps({"path": "docs"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["files"][0]["drive_path"], "drive://docs/sample.png")

        # Traversal rejected
        code_esc, _, _ = _http_req(
            self.base + "/api/drive-list",
            method="POST",
            body=json.dumps({"path": "../../"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code_esc, 400)

        # OpenAI /v1/chat/completions rejects Drive fields
        code_forb, _, _ = _http_req(
            self.base + "/v1/chat/completions",
            method="POST",
            body=json.dumps({"model": "PaddleOCR-VL-1.8-0.9B", "messages": [], "save_to_drive": True}).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code_forb, 400)

        # OpenAI /v1/chat/completions succeeds and strips untrusted mm_processor_kwargs
        code_ok, _, raw_ok = _http_req(
            self.base + "/v1/chat/completions",
            method="POST",
            body=json.dumps({
                "model": "PaddleOCR-VL-1.8-0.9B",
                "mm_processor_kwargs": {"max_pixels": 99999999},
                "extra_body": {"mm_processor_kwargs": {"min_pixels": 1}, "keep": True},
                "messages": [{"role": "user", "content": [{"type": "text", "text": "OCR:"}]}],
            }).encode(),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(code_ok, 200)
        self.assertIn("Mock OCR response", json.loads(raw_ok)["choices"][0]["message"]["content"])
        self.assertNotIn("mm_processor_kwargs", self.last_vllm_req)
        self.assertNotIn("mm_processor_kwargs", self.last_vllm_req.get("extra_body", {}))
        self.assertTrue(self.last_vllm_req.get("extra_body", {}).get("keep"))

    def test_cli_module_load_and_prepare_up(self):
        mod = runpy.run_path(str(ROOT / "src/colabllm/services/paddleocr-vl.py"))
        svc = mod["SERVICE"]
        self.assertEqual(svc.name, "paddleocr-vl")
        self.assertEqual(svc.auth, "caddy")
        self.assertEqual(svc.gpu, "L4")
        mod["prepare_up"](types.SimpleNamespace(up_CT_PADDLEOCR_VL_VLM_ONLY="1"))
        self.assertEqual(svc.env["CT_PADDLEOCR_VL_VLM_ONLY"], "1")
        mod["prepare_up"](types.SimpleNamespace())
        self.assertEqual(svc.env, {})
