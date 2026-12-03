"""Offline unit and integration tests for ming-layer (Ming-Image-0.2-Design-Layer Studio, PSD export & CLI)."""
from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import ming_layer_app as app  # noqa: E402
import ming_layer_ui as ui  # noqa: E402


def _make_solid_png(width: int, height: int, rgba: tuple[int, int, int, int]) -> bytes:
    pixel = bytes(rgba)
    return app.encode_png_rgba(width, height, pixel * (width * height))


class MingLayerUnitTests(unittest.TestCase):
    def test_prompt_builders_and_bbox_clamping(self):
        p_design, n_design = app.build_design_prompt(num_layers=4)
        self.assertEqual(n_design, 4)
        self.assertIn("Number of layers: 4", p_design)
        self.assertIn("Layer 4:", p_design)

        p_rig, n_rig = app.build_rigging_prompt(preset="standard-11")
        self.assertEqual(n_rig, 11)
        self.assertIn("Layer 1: Front Hair.", p_rig)
        self.assertIn("Layer 11: Background.", p_rig)

        p_box, n_box = app.build_bbox_prompt(
            [{"x1": -20, "y1": 50, "x2": 1200, "y2": 800, "label": "Cat figurine"}],
            background_desc="Desk and wall.",
        )
        self.assertEqual(n_box, 2)
        self.assertIn("bbox [0, 50, 999, 800]", p_box)
        self.assertIn("target: Cat figurine.", p_box)
        self.assertIn("Layer 2: Desk and wall.", p_box)

        with self.assertRaises(ValueError):
            app.build_bbox_prompt([])

    def test_resolution_snapping_and_alpha_coverage(self):
        self.assertEqual(app.resolve_working_size(1920, 1080, 512), (512, 288))
        self.assertEqual(app.resolve_working_size(1000, 2000, 1024), (512, 1024))
        rgba_half = (b"\xff\x00\x00\xff" * 50) + (b"\x00\x00\x00\x00" * 50)
        self.assertEqual(app.alpha_coverage_pct(rgba_half), 50.0)

    def test_psd_binary_structure_and_png_roundtrip(self):
        w, h = 16, 12
        layer1 = b"\xff\x00\x00\x80" * (w * h)
        layer2 = b"\x00\x00\xff\xff" * (w * h)
        psd = app.build_psd_bytes(w, h, [("L01_Text", layer1), ("L02_BG", layer2)], composite_rgba=layer2)
        self.assertTrue(psd.startswith(b"8BPS"))
        ver, _res, channels, ph, pw, depth, mode = struct.unpack(">H6sHIIHH", psd[4:26])
        self.assertEqual((ver, channels, ph, pw, depth, mode), (1, 4, h, w, 8, 3))

        sample_png = app.make_sample_poster_png(64, 64)
        dw, dh, drgba = app.decode_image_rgba(sample_png)
        self.assertEqual((dw, dh, len(drgba)), (64, 64, 64 * 64 * 4))

    def test_ui_csp_offline_and_trusted_types_hygiene(self):
        nonce = "test-nonce-xyz"
        html = ui.render_ming_layer_ui(nonce)
        csp = ui.make_csp(nonce)
        self.assertIn(f"script-src 'nonce-{nonce}'", csp)
        self.assertIn(f"style-src 'nonce-{nonce}'", csp)
        self.assertIn("Ming Layer Studio", html)
        self.assertIn('<meta name="color-scheme" content="light dark">', html)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("inner" + "HTML", html)
        self.assertNotIn("style=\"", html)


class MingLayerServerIntegrationTests(unittest.TestCase):
    def _start_mock_vllm(self, seen_requests: list[dict]):
        comp_png = _make_solid_png(64, 48, (30, 60, 120, 255))
        l1_png = _make_solid_png(64, 48, (255, 40, 40, 200))
        l2_png = _make_solid_png(64, 48, (20, 30, 40, 255))

        class MockVllmHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                if self.path == "/v1/models":
                    payload = {"object": "list", "data": [{"id": "inclusionAI/Ming-Image-0.2-Design-Layer", "object": "model"}]}
                    raw = json.dumps(payload).encode("utf-8")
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
                    n = int(self.headers.get("Content-Length") or "0")
                    body = json.loads(self.rfile.read(n).decode("utf-8"))
                    seen_requests.append(body)
                    extra = body.get("extra_body") or {}
                    num_layers = int(extra.get("num_layers") or 2)
                    imgs = [comp_png] + [l1_png if i == 0 else l2_png for i in range(num_layers)]
                    content = [
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(im).decode("ascii")}}
                        for im in imgs
                    ]
                    resp_obj = {
                        "id": "chatcmpl-ming-mock",
                        "object": "chat.completion",
                        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
                    }
                    raw = json.dumps(resp_obj).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                self.send_response(404)
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), MockVllmHandler)
        srv.daemon_threads = True
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv

    def test_end_to_end_decompose_sse_psd_zip_drive_and_cli(self):
        seen: list[dict] = []
        vllm_srv = self._start_mock_vllm(seen)
        vllm_url = f"http://127.0.0.1:{vllm_srv.server_address[1]}/v1"

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "work"
            drive_root = Path(tmp) / "MyDrive"
            drive_root.mkdir(parents=True)
            sample_drive = drive_root / "poster.png"
            sample_drive.write_bytes(_make_solid_png(80, 60, (240, 240, 240, 255)))

            app_srv = app.create_server("127.0.0.1", 0, vllm_url=vllm_url, work_dir=work_dir, drive_root=drive_root)
            app_srv.daemon_threads = True
            threading.Thread(target=app_srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{app_srv.server_address[1]}"

            try:
                # 1. HTML + CSP header + health + sample
                with urllib.request.urlopen(base + "/") as resp:
                    csp = resp.headers.get("Content-Security-Policy") or ""
                    html = resp.read().decode("utf-8")
                self.assertIn("Ming Layer Studio", html)
                self.assertIn("script-src 'nonce-", csp)
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")

                with urllib.request.urlopen(base + "/health") as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])
                self.assertTrue(health["vllm_ready"])

                # 2. Drive path containment must block traversal
                bad_req = urllib.request.Request(
                    base + "/api/drive-list",
                    data=json.dumps({"path": "../../etc"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(bad_req)
                self.assertEqual(ctx.exception.code, 400)

                # 3. Gateway /v1/chat/completions must reject Drive fields
                bad_v1 = urllib.request.Request(
                    base + "/v1/chat/completions",
                    data=json.dumps({"model": "ming-layer", "messages": [], "save_to_drive": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx2:
                    urllib.request.urlopen(bad_v1)
                self.assertEqual(ctx2.exception.code, 400)

                # 4. Run CLI decompose in bbox mode with --psd & --zip + --save-drive
                out_dir = Path(tmp) / "cli_out"
                cli_proc = subprocess.run(
                    [
                        str(ROOT / "colabllm"),
                        "ming-layer",
                        "decompose",
                        str(sample_drive),
                        "--url",
                        base,
                        "--api-token",
                        "test-token",
                        "--mode",
                        "bbox",
                        "--bbox",
                        "100,120,400,500:Red Card",
                        "--psd",
                        "--zip",
                        "--save-drive",
                        "-O",
                        str(out_dir),
                    ],
                    env={**os.environ, "COLABLLM_HOME": str(Path(tmp) / "home")},
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(cli_proc.returncode, 0, cli_proc.stderr)
                cli_json = json.loads(cli_proc.stdout)
                hid = cli_json["history_id"]
                self.assertEqual(cli_json["mode"], "bbox")
                self.assertEqual(cli_json["num_layers"], 2)
                self.assertTrue(Path(cli_json["psd"]).is_file())
                self.assertTrue(Path(cli_json["zip"]).is_file())
                self.assertTrue((Path(cli_json["saved_path"]) / "layers.psd").is_file())

                with zipfile.ZipFile(cli_json["zip"]) as zf:
                    self.assertIn("layer_01.png", zf.namelist())
                    self.assertIn("layer_02.png", zf.namelist())
                    self.assertIn("layers.psd", zf.namelist())
                    self.assertIn("layers.json", zf.namelist())

                self.assertTrue(seen)
                extra = seen[-1]["extra_body"]
                self.assertEqual(extra["num_layers"], 2)
                self.assertEqual((extra["width"], extra["height"]), (512, 384))

                # 5. History get & delete via HTTP
                with urllib.request.urlopen(base + "/api/history") as resp:
                    items = json.loads(resp.read().decode("utf-8"))["items"]
                self.assertEqual([it["id"] for it in items], [hid])
                del_req = urllib.request.Request(base + f"/api/history/{hid}", method="DELETE")
                with urllib.request.urlopen(del_req) as resp:
                    self.assertTrue(json.loads(resp.read().decode("utf-8"))["ok"])
            finally:
                app_srv.shutdown()
                app_srv.server_close()
                vllm_srv.shutdown()
                vllm_srv.server_close()

    def test_service_dry_run_and_notebook_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stub = root / "colab"
            stub.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
            stub.chmod(0o755)
            res = subprocess.run(
                [str(ROOT / "colabllm"), "ming-layer", "up", "--dry-run", "--quick-tunnel", "--gpu", "H100", "--cpu-offload"],
                env={
                    **os.environ,
                    "COLABLLM_HOME": str(root / "home"),
                    "PATH": str(root) + os.pathsep + os.environ.get("PATH", ""),
                },
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("Ming-Image-0.2-Design-Layer", res.stdout)

        nb = json.loads((ROOT / "src/colabllm/services/ming-layer.ipynb").read_text(encoding="utf-8"))
        joined = "\n".join("".join(c.get("source") or []) for c in nb["cells"])
        self.assertIn("inclusionAI/Ming-Image-0.2-Design-Layer", joined)
        self.assertIn("vllm-omni==0.34.0", joined)
        self.assertIn("pipeline: ming_image", joined)
        self.assertIn('os.environ.get("CT_MING_LAYER_ATTN_BACKEND", "AUTO")', joined)
        self.assertIn('if ATTN_BACKEND != "AUTO":', joined)

        import importlib.util

        spec = importlib.util.spec_from_file_location("ming_layer_svc_test", ROOT / "src/colabllm/services/ming-layer.py")
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        self.assertIn("AUTO", mod.ATTN_BACKENDS)
        self.assertIn("CUDNN_ATTN", mod.ATTN_BACKENDS)

    def test_health_returns_503_when_vllm_unreachable(self):
        dead_srv = self._start_mock_vllm([])
        dead_port = dead_srv.server_address[1]
        dead_srv.shutdown()
        dead_srv.server_close()

        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "work"
            app_srv = app.create_server(
                "127.0.0.1",
                0,
                vllm_url=f"http://127.0.0.1:{dead_port}/v1",
                work_dir=work_dir,
                drive_root=Path(tmp),
            )
            app_srv.daemon_threads = True
            threading.Thread(target=app_srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{app_srv.server_address[1]}"
            try:
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(base + "/health")
                self.assertEqual(ctx.exception.code, 503)
                payload = json.loads(ctx.exception.read().decode("utf-8"))
                self.assertFalse(payload["ok"])
                self.assertFalse(payload["vllm_ready"])
            finally:
                app_srv.shutdown()
                app_srv.server_close()


if __name__ == "__main__":
    unittest.main()
