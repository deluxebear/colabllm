"""Unit tests for qwen4-35b 1M-context planning, PLE host-RAM placement, MTP/mmproj staging, and CLI."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/colabllm/lib"))

import qwen4_35b_runtime as rt  # noqa: E402
from colabsvc import build_parser  # noqa: E402


def load_service_module():
    path = ROOT / "src/colabllm/services/qwen4-35b.py"
    spec = importlib.util.spec_from_file_location("qwen4_35b_service_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class Qwen435BPlanningTest(unittest.TestCase):
    def test_qwen4_kv_bytes_per_token_and_1m_cache_budget(self):
        # 10 QSA full-attention layers * 1,280 elems/tok = 12,800 (+1 MTP QSA = 14,080)
        self.assertEqual(rt.qwen4_kv_bytes_per_token("f16", parallel=1, enable_mtp=False), 25_600.0)
        self.assertEqual(rt.qwen4_kv_bytes_per_token("f16", parallel=1, enable_mtp=True), 28_160.0)
        self.assertEqual(rt.qwen4_kv_bytes_per_token("q8_0", parallel=1, enable_mtp=False), 13_600.0)
        self.assertEqual(rt.qwen4_kv_bytes_per_token("q8_0", parallel=1, enable_mtp=True), 14_960.0)
        self.assertEqual(rt.qwen4_kv_bytes_per_token("q4_0", parallel=1, enable_mtp=False), 7_200.0)

        self.assertEqual(rt.estimate_kv_cache_mib(1_048_576, "q8_0", parallel=1, enable_mtp=False), 13_696.0)
        self.assertEqual(rt.estimate_kv_cache_mib(1_048_576, "q8_0", parallel=1, enable_mtp=True), 15_056.0)

    def test_all_six_gpu_presets_and_variants(self):
        for vram, ram in ((97_887, 180_224), (81_559, 171_008), (81_920, 171_008)):
            high = rt.plan_hardware_config(vram_mib=vram, ram_mib=ram)
            self.assertEqual(high["mode"], "full-gpu")
            self.assertEqual(high["quant"], "ggml-org-Q8_0")
            self.assertEqual(high["n_cpu_moe"], 0)
            self.assertTrue(high["ple_in_ram"])
            self.assertTrue(high["enable_mtp"])
            self.assertTrue(high["enable_vision"])
            self.assertEqual(high["context"], 1_048_576)

        g4_bf16 = rt.plan_hardware_config(vram_mib=97_887, ram_mib=180_224, quant="bf16")
        self.assertEqual(g4_bf16["mode"], "full-gpu")
        self.assertEqual(g4_bf16["quant"], "ggml-org-BF16")
        self.assertTrue(g4_bf16["ple_in_ram"])
        self.assertTrue(g4_bf16["enable_mtp"])
        self.assertEqual(g4_bf16["context"], 1_048_576)
        self.assertGreater(g4_bf16["estimated_vram_headroom_mib"], 10_000.0)

        g4_p2 = rt.plan_hardware_config(vram_mib=97_887, ram_mib=180_224, parallel=2)
        self.assertEqual(g4_p2["mode"], "full-gpu")
        self.assertEqual(g4_p2["context"], 1_048_576)
        self.assertGreater(g4_p2["estimated_vram_headroom_mib"], 25_000.0)

        a100_40 = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504)
        self.assertEqual(a100_40["mode"], "full-gpu")
        self.assertEqual(a100_40["quant"], "ggml-org-Q4_K_M")
        self.assertTrue(a100_40["ple_in_ram"])
        self.assertTrue(a100_40["enable_mtp"])
        self.assertEqual(a100_40["context"], 737_280)

        a100_40_nomtp = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504, mtp="off")
        self.assertEqual(a100_40_nomtp["mode"], "full-gpu")
        self.assertFalse(a100_40_nomtp["enable_mtp"])
        self.assertEqual(a100_40_nomtp["context"], 1_032_192)

        l4 = rt.plan_hardware_config(vram_mib=23_034, ram_mib=54_272)
        self.assertEqual(l4["mode"], "hybrid-cpu-moe-17")
        self.assertEqual(l4["quant"], "unsloth-UD-IQ4_XS")
        self.assertTrue(l4["ple_in_ram"])
        self.assertFalse(l4["enable_mtp"])
        self.assertEqual(l4["context"], 262_144)

        t4 = rt.plan_hardware_config(vram_mib=15_360, ram_mib=12_980)
        self.assertEqual(t4["mode"], "hybrid-cpu-moe-24")
        self.assertEqual(t4["quant"], "unsloth-UD-Q3_K_XL")
        self.assertFalse(t4["ple_in_ram"])
        self.assertFalse(t4["enable_mtp"])
        self.assertEqual(t4["context"], 16_384)

        cpu = rt.plan_hardware_config(vram_mib=0, ram_mib=32_768)
        self.assertEqual(cpu["mode"], "cpu-only")
        self.assertEqual(cpu["gpu_layers"], "0")
        self.assertFalse(cpu["enable_mtp"])
        self.assertEqual(cpu["context"], rt.CPU_AUTO_CONTEXT)

    def test_quant_aliases_and_sidecar_matching(self):
        self.assertEqual(rt.resolve_quant_choice("q8_0", 97_887), "ggml-org-Q8_0")
        self.assertEqual(rt.resolve_quant_choice("bf16", 97_887), "ggml-org-BF16")
        self.assertEqual(rt.resolve_quant_choice("q4_k_m", 40_960), "ggml-org-Q4_K_M")
        self.assertEqual(rt.resolve_quant_choice("ud-iq4_xs", 23_034), "unsloth-UD-IQ4_XS")
        self.assertEqual(rt.resolve_quant_choice("ud-q3_k_xl", 15_360), "unsloth-UD-Q3_K_XL")

        g_mm, g_mtp = rt.sidecars_for_quant("ggml-org-Q8_0")
        self.assertEqual(g_mm["name"], "mmproj-Qwen4-35B-A3B-BF16.gguf")
        self.assertEqual(g_mtp["name"], "mtp-Qwen4-35B-A3B-Q8_0.gguf")

        g4_mm, g4_mtp = rt.sidecars_for_quant("ggml-org-Q4_K_M")
        self.assertEqual(g4_mm["name"], "mmproj-Qwen4-35B-A3B-BF16.gguf")
        self.assertEqual(g4_mtp["name"], "mtp-Qwen4-35B-A3B-Q4_K_M.gguf")

        u_mm, u_mtp = rt.sidecars_for_quant("unsloth-UD-Q4_K_XL")
        self.assertEqual(u_mm["name"], "mmproj-BF16.gguf")
        self.assertEqual(u_mtp["name"], "MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf")

        self.assertEqual(rt.resolve_quant_choice("mix-33g", 40_960), "orcarouter-Mix-33G")
        self.assertEqual(rt.resolve_quant_choice("mix-31g", 23_034), "orcarouter-Mix-31G")
        self.assertEqual(rt.sidecars_for_quant("orcarouter-Mix-33G"), (None, None))
        self.assertEqual(rt.sidecars_for_quant("orcarouter-Mix-31G"), (None, None))

    def test_orcarouter_embedded_mtp_and_text_only_planning(self):
        a100_33g = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504, quant="mix-33g")
        self.assertEqual(a100_33g["mode"], "full-gpu")
        self.assertEqual(a100_33g["quant"], "orcarouter-Mix-33G")
        self.assertEqual(a100_33g["resolved_repo"], rt.ORCAROUTER_REPO)
        self.assertTrue(a100_33g["embedded_mtp"])
        self.assertTrue(a100_33g["enable_mtp"])
        self.assertFalse(a100_33g["enable_vision"])
        self.assertEqual(a100_33g["n_cpu_moe"], 0)
        self.assertEqual(a100_33g["context"], 901_120)

        a100_33g_nomtp = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504, quant="mix-33g", mtp="off")
        self.assertFalse(a100_33g_nomtp["enable_mtp"])
        self.assertEqual(a100_33g_nomtp["context"], 1_048_576)

        l4_31g = rt.plan_hardware_config(vram_mib=23_034, ram_mib=54_272, quant="mix-31g")
        self.assertEqual(l4_31g["quant"], "orcarouter-Mix-31G")
        self.assertTrue(l4_31g["embedded_mtp"])
        self.assertFalse(l4_31g["enable_mtp"])
        self.assertFalse(l4_31g["enable_vision"])
        self.assertEqual(l4_31g["context"], 262_144)


class Qwen435BServerArgsAndStagingTest(unittest.TestCase):
    def test_build_server_args_g4_and_t4_modes(self):
        g4_plan = rt.plan_hardware_config(vram_mib=97_887, ram_mib=180_224)
        args = rt.build_server_args(
            server_bin="/tmp/llama-server",
            model_path="/tmp/Qwen4-35B-A3B-Q8_0.gguf",
            alias="qwen4-35b-a3b",
            port=8000,
            key_file="/tmp/api_key.txt",
            plan=g4_plan,
            projector_path="/tmp/mmproj-Qwen4-35B-A3B-BF16.gguf",
            mtp_path="/tmp/mtp-Qwen4-35B-A3B-Q8_0.gguf",
            reasoning="on",
        )
        self.assertIn("127.0.0.1", args)
        self.assertEqual(args[args.index("-ngl") + 1], "all")
        self.assertEqual(args[args.index("--fit") + 1], "off")
        self.assertEqual(args[args.index("-c") + 1], "1048576")
        self.assertEqual(args[args.index("--load-mode") + 1], "none")
        self.assertEqual(args[args.index("--lazy-mode") + 1], "off")
        self.assertEqual(args[args.index("--override-tensor") + 1], "per_layer_token_embd.weight=CPU")
        self.assertIn("--no-host", args)
        self.assertNotIn("--n-cpu-moe", args)
        self.assertEqual(args[args.index("--temp") + 1], "1.0")
        self.assertEqual(args[args.index("--top-p") + 1], "0.95")
        self.assertEqual(args[args.index("--top-k") + 1], "20")
        self.assertEqual(args[args.index("--min-p") + 1], "0.0")
        self.assertEqual(args[args.index("--mmproj") + 1], "/tmp/mmproj-Qwen4-35B-A3B-BF16.gguf")
        self.assertEqual(args[args.index("-md") + 1], "/tmp/mtp-Qwen4-35B-A3B-Q8_0.gguf")
        self.assertEqual(args[args.index("--spec-type") + 1], "draft-mtp")
        self.assertEqual(args[args.index("--spec-draft-n-max") + 1], "3")

        t4_plan = rt.plan_hardware_config(vram_mib=15_360, ram_mib=12_980)
        t4_args = rt.build_server_args(
            server_bin="/tmp/llama-server",
            model_path="/tmp/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf",
            alias="qwen4-35b-a3b",
            port=8000,
            key_file="/tmp/api_key.txt",
            plan=t4_plan,
            projector_path="/tmp/mmproj-BF16.gguf",
            mtp_path=None,
            reasoning="on",
        )
        self.assertEqual(t4_args[t4_args.index("--load-mode") + 1], "mmap")
        self.assertEqual(t4_args[t4_args.index("--lazy-mode") + 1], "on")
        self.assertNotIn("--no-host", t4_args)
        self.assertEqual(t4_args[t4_args.index("--n-cpu-moe") + 1], "24")
        self.assertNotIn("--spec-type", t4_args)

        orca_plan = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504, quant="mix-33g")
        orca_args = rt.build_server_args(
            server_bin="/tmp/llama-server",
            model_path="/tmp/Qwen4-35B-A3B-abliterated-Mix-33G.gguf",
            alias="qwen4-35b-a3b",
            port=8000,
            key_file="/tmp/api_key.txt",
            plan=orca_plan,
            projector_path=None,
            mtp_path=None,
            reasoning="on",
        )
        self.assertNotIn("-md", orca_args)
        self.assertNotIn("--mmproj", orca_args)
        self.assertEqual(orca_args[orca_args.index("--spec-type") + 1], "draft-mtp")
        self.assertEqual(orca_args[orca_args.index("--spec-draft-n-max") + 1], "3")

    def test_oom_patterns_and_tunnel_marker_contract(self):
        self.assertTrue(rt.looks_like_oom("CUDA error: the resource allocation failed in cublasCreate_v2"))
        self.assertTrue(rt.looks_like_oom("W h_nextn_dev_alloc: failed to allocate the h_nextn device buffer"))
        tunnel_src = (ROOT / "templates/tunnel_client.py").read_text(encoding="utf-8")
        self.assertIn("tunnel-process.proc.json", tunnel_src)
        self.assertIn("ct_stop_marked_proc", tunnel_src)

    def test_stage_file_prefers_drive_backup_when_hf_download_fails(self):
        payload = b"GGUF-qwen4-test-shard"
        sha = hashlib.sha256(payload).hexdigest()
        item = {"name": "Qwen4-35B-A3B-Q8_0.gguf", "size": len(payload), "sha256": sha}
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            local_dir = tmp_path / "local"
            drive_root = tmp_path / "drive_models"
            backup = drive_root / rt.DEFAULT_REPO / item["name"]
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(payload)

            def failing_dl(**_kwargs):
                raise RuntimeError("offline")

            staged = rt._stage_file(
                item=item,
                repo=rt.DEFAULT_REPO,
                revision=rt.DEFAULT_REVISION,
                local_dir=local_dir,
                drive_backup_root=drive_root,
                download_fn=failing_dl,
                log=lambda _m: None,
            )
            self.assertEqual(staged.read_bytes(), payload)

    def test_stage_multi_shard_and_sidecars(self):
        s1 = b"shard1"
        s2 = b"shard2"
        mm = b"mmproj"
        mtp = b"mtp"
        spec_patch = {
            "unsloth-UD-IQ4_XS": {
                "repo": "test/repo",
                "revision": "rev1",
                "family": "unsloth",
                "mtp_key": "unsloth-Q8_0",
                "trunk_mib": 19_566,
                "ple_mib": 10_987,
                "moe_layer_mib": 407,
                "files": [
                    {"name": "UD-IQ4_XS/model-00001-of-00002.gguf", "size": len(s1), "sha256": hashlib.sha256(s1).hexdigest()},
                    {"name": "UD-IQ4_XS/model-00002-of-00002.gguf", "size": len(s2), "sha256": hashlib.sha256(s2).hexdigest()},
                ],
                "size": len(s1) + len(s2),
                "weights_mib": 1,
            }
        }
        mm_patch = {
            "unsloth": {"repo": "test/repo", "revision": "rev1", "name": "mmproj-BF16.gguf", "size": len(mm), "sha256": hashlib.sha256(mm).hexdigest(), "weights_mib": 1}
        }
        mtp_patch = {
            "unsloth-Q8_0": {"repo": "test/repo", "revision": "rev1", "name": "MTP/mtp.gguf", "size": len(mtp), "sha256": hashlib.sha256(mtp).hexdigest(), "weights_mib": 1}
        }
        contents = {
            "UD-IQ4_XS/model-00001-of-00002.gguf": s1,
            "UD-IQ4_XS/model-00002-of-00002.gguf": s2,
            "mmproj-BF16.gguf": mm,
            "MTP/mtp.gguf": mtp,
        }

        def fake_dl(repo_id, filename, revision, local_dir):
            out = Path(local_dir) / filename
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(contents[filename])
            return str(out)

        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(rt.PINNED_QUANT_SPECS, spec_patch), \
             patch.dict(rt.VISION_PROJECTOR_SPECS, mm_patch), \
             patch.dict(rt.MTP_SPECS, mtp_patch), \
             patch.object(rt, "_hf_client", return_value=(None, fake_dl)):
            m_path, p_path, mtp_path = rt.stage_model_and_sidecars(
                repo="test/repo",
                quant="unsloth-UD-IQ4_XS",
                enable_vision=True,
                enable_mtp=True,
                work_dir=Path(tmp),
                log=lambda _m: None,
            )
            self.assertEqual(m_path.name, "model-00001-of-00002.gguf")
            self.assertTrue((m_path.parent / "model-00002-of-00002.gguf").is_file())
            self.assertIsNotNone(p_path)
            self.assertIsNotNone(mtp_path)

    def test_stage_orcarouter_returns_no_sidecars(self):
        payload = b"orcarouter-gguf"
        spec_patch = {
            "orcarouter-Mix-33G": {
                "repo": "orcarouter/Qwen4-35B-A3B-abliterated-GGUF",
                "revision": "rev-orca",
                "family": "orcarouter",
                "mtp_key": "",
                "trunk_mib": 20_582,
                "ple_mib": 10_987,
                "moe_layer_mib": 420,
                "embedded_mtp": True,
                "vision_supported": False,
                "gated": True,
                "files": [
                    {"name": "Qwen4-35B-A3B-abliterated-Mix-33G.gguf", "size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()},
                ],
                "size": len(payload),
                "weights_mib": 1,
            }
        }

        def fake_dl(repo_id, filename, revision, local_dir):
            out = Path(local_dir) / filename
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(payload)
            return str(out)

        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(rt.PINNED_QUANT_SPECS, spec_patch), \
             patch.object(rt, "_hf_client", return_value=(None, fake_dl)):
            m_path, p_path, mtp_path = rt.stage_model_and_sidecars(
                repo="orcarouter/Qwen4-35B-A3B-abliterated-GGUF",
                quant="mix-33g",
                enable_vision=True,
                enable_mtp=True,
                work_dir=Path(tmp),
                log=lambda _m: None,
            )
            self.assertEqual(m_path.name, "Qwen4-35B-A3B-abliterated-Mix-33G.gguf")
            self.assertIsNone(p_path)
            self.assertIsNone(mtp_path)


class Qwen435BServiceCliTest(unittest.TestCase):
    def test_service_defaults_and_cli_parsing(self):
        svc = load_service_module()
        self.assertEqual(svc.SERVICE.name, "qwen4-35b")
        self.assertEqual(svc.SERVICE.gpu, "G4")
        self.assertFalse(svc.SERVICE.high_mem)
        self.assertEqual(svc.SERVICE.default_hostname, "qwen4")
        self.assertEqual(svc.SERVICE.auth, "builtin")

        parser = build_parser(svc.SERVICE, svc.configure_cli)
        up_args = parser.parse_args(
            ["up", "--quant", "bf16", "--context", "512k", "--cpu-moe", "0", "--no-mtp", "--no-vision", "--dry-run"]
        )
        svc.prepare_up(up_args)
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_QUANT"], "bf16")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_CONTEXT"], "524288")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_CPU_MOE"], "0")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_MTP"], "off")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_VISION"], "0")

        svc.prepare_up(parser.parse_args(["up", "--dry-run"]))
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_QUANT"], "auto")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_MTP"], "auto")
        self.assertEqual(svc.SERVICE.env["CT_QWEN4_VISION"], "1")

    def test_plan_command_outputs_preset_json(self):
        svc = load_service_module()
        parser = build_parser(svc.SERVICE, svc.configure_cli)
        args = parser.parse_args(["plan", "--preset", "G4"])
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = svc.cmd_plan(args)
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["quant"], "ggml-org-Q8_0")
        self.assertEqual(parsed["context"], 1_048_576)
        self.assertTrue(parsed["ple_in_ram"])
        self.assertTrue(parsed["enable_mtp"])

    def test_notebook_embeds_runtime_and_qwen4_flags(self):
        nb = json.loads((ROOT / "src/colabllm/services/qwen4-35b.ipynb").read_text(encoding="utf-8"))
        src = "\n".join("".join(c.get("source", [])) for c in nb["cells"])
        self.assertIn("qwen4_35b_runtime.py", src)
        self.assertIn("per_layer_token_embd.weight=CPU", src)
        self.assertIn("draft-mtp", src)
        self.assertIn("evict_gguf_page_cache", src)
        self.assertIn("CT_READY", src)


if __name__ == "__main__":
    unittest.main()
