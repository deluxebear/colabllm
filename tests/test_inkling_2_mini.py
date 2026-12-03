"""Unit tests for inkling-2-mini 1M-context Looped MoE planning, DSpark/mmproj staging, and CLI."""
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

import inkling_2_mini_runtime as rt  # noqa: E402
from colabsvc import build_parser  # noqa: E402


def load_service_module():
    path = ROOT / "src/colabllm/services/inkling-2-mini.py"
    spec = importlib.util.spec_from_file_location("inkling_2_mini_service_under_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class Inkling2MiniPlanningTest(unittest.TestCase):
    def test_inkling2_loop_kv_bytes_per_token_and_1m_cache_budget(self):
        # 8 global slots * 8 KV heads * (128 K + 128 V) = 16,384 elems/token (+1 DSpark global = 18,432)
        self.assertEqual(rt.inkling2_kv_bytes_per_token("f16", parallel=1, enable_dspark=False), 32_768.0)
        self.assertEqual(rt.inkling2_kv_bytes_per_token("f16", parallel=1, enable_dspark=True), 36_864.0)
        self.assertEqual(rt.inkling2_kv_bytes_per_token("q8_0", parallel=1, enable_dspark=False), 17_408.0)
        self.assertEqual(rt.inkling2_kv_bytes_per_token("q8_0", parallel=1, enable_dspark=True), 19_584.0)
        self.assertEqual(rt.inkling2_kv_bytes_per_token("q4_0", parallel=1, enable_dspark=False), 9_216.0)

        self.assertEqual(rt.estimate_swa_kv_mib("q8_0", parallel=1, enable_dspark=False), 85.0)
        self.assertEqual(rt.estimate_swa_kv_mib("q8_0", parallel=1, enable_dspark=True), 89.2)
        self.assertEqual(rt.estimate_kv_cache_mib(1_048_576, "q8_0", parallel=1, enable_dspark=False), 17_493.0)
        self.assertEqual(rt.estimate_kv_cache_mib(1_048_576, "q8_0", parallel=1, enable_dspark=True), 19_673.2)

    def test_all_six_gpu_presets_select_expected_quant_dspark_and_context(self):
        l4 = rt.plan_hardware_config(vram_mib=23_034, ram_mib=54_272)
        self.assertEqual(l4["mode"], "full-gpu")
        self.assertEqual(l4["quant"], "unsloth-UD-IQ4_XS")
        self.assertTrue(l4["enable_dspark"])
        self.assertTrue(l4["enable_vision"])
        self.assertEqual(l4["context"], 229_376)

        t4 = rt.plan_hardware_config(vram_mib=15_360, ram_mib=12_980)
        self.assertEqual(t4["mode"], "full-gpu")
        self.assertEqual(t4["quant"], "GSQ-RCO-IQ3_XXS")
        self.assertFalse(t4["enable_dspark"])
        self.assertEqual(t4["context"], 114_688)

        a100_40 = rt.plan_hardware_config(vram_mib=40_960, ram_mib=85_504)
        self.assertEqual(a100_40["quant"], "unsloth-UD-Q4_K_XL")
        self.assertTrue(a100_40["enable_dspark"])
        self.assertEqual(a100_40["context"], 1_048_576)

        for vram, ram in ((81_920, 171_008), (81_559, 171_008), (97_887, 180_224)):
            high = rt.plan_hardware_config(vram_mib=vram, ram_mib=ram)
            self.assertEqual(high["quant"], "unsloth-UD-Q8_K_XL")
            self.assertTrue(high["enable_dspark"])
            self.assertEqual(high["context"], 1_048_576)

        cpu = rt.plan_hardware_config(vram_mib=0, ram_mib=32_768)
        self.assertEqual(cpu["mode"], "cpu-only")
        self.assertEqual(cpu["gpu_layers"], "0")
        self.assertFalse(cpu["enable_dspark"])
        self.assertEqual(cpu["context"], rt.CPU_AUTO_CONTEXT)

    def test_quant_aliases_and_sidecar_matching(self):
        self.assertEqual(rt.resolve_quant_choice("ud-iq4_xs", 23_034), "unsloth-UD-IQ4_XS")
        self.assertEqual(rt.resolve_quant_choice("iq3_xxs", 15_360), "GSQ-RCO-IQ3_XXS")
        self.assertEqual(rt.resolve_quant_choice("nvfp4", 40_960), "ggml-org-NVFP4")

        u_mm, u_ds = rt.sidecars_for_quant("unsloth-UD-IQ4_XS")
        self.assertEqual(u_mm["name"], "unsloth/mmproj-BF16.gguf")
        self.assertEqual(u_ds["name"], "unsloth/dspark-Inkling-2-Mini-Q8_0.gguf")

        g_mm, g_ds = rt.sidecars_for_quant("GSQ-RCO-IQ3_XXS")
        self.assertEqual(g_mm["name"], "GSQ-RCO/mmproj-Inkling-2-Mini-BF16.gguf")
        self.assertEqual(g_ds["name"], "GSQ-RCO/dspark-Inkling-2-Mini-BF16.gguf")

        o_mm, o_ds = rt.sidecars_for_quant("ggml-org-NVFP4")
        self.assertEqual(o_mm["name"], "ggml-org/mmproj-Inkling-2-Mini-BF16.gguf")
        self.assertEqual(o_ds["name"], "unsloth/dspark-Inkling-2-Mini-Q8_0.gguf")


class Inkling2MiniServerArgsAndStagingTest(unittest.TestCase):
    def test_build_server_args_includes_dspark_sampling_and_mmproj(self):
        plan = rt.plan_hardware_config(vram_mib=23_034, ram_mib=54_272)
        args = rt.build_server_args(
            server_bin="/tmp/llama-server",
            model_path="/tmp/Inkling-2-Mini-UD-IQ4_XS.gguf",
            alias="inkling-2-mini",
            port=8000,
            key_file="/tmp/api_key.txt",
            plan=plan,
            projector_path="/tmp/mmproj-BF16.gguf",
            dspark_path="/tmp/dspark-Inkling-2-Mini-Q8_0.gguf",
            reasoning="on",
        )
        self.assertIn("127.0.0.1", args)
        self.assertEqual(args[args.index("-ngl") + 1], "all")
        self.assertEqual(args[args.index("--fit") + 1], "off")
        self.assertEqual(args[args.index("-c") + 1], "229376")
        self.assertEqual(args[args.index("--temp") + 1], "1.0")
        self.assertEqual(args[args.index("--top-p") + 1], "1.0")
        self.assertEqual(args[args.index("--top-k") + 1], "0")
        self.assertEqual(args[args.index("--min-p") + 1], "0.0")
        self.assertIn("--jinja", args)
        self.assertEqual(args[args.index("--mmproj") + 1], "/tmp/mmproj-BF16.gguf")
        self.assertEqual(args[args.index("-md") + 1], "/tmp/dspark-Inkling-2-Mini-Q8_0.gguf")
        self.assertEqual(args[args.index("--spec-type") + 1], "draft-dspark")
        self.assertEqual(args[args.index("--spec-draft-n-max") + 1], "7")
        self.assertEqual(args[args.index("--spec-draft-p-min") + 1], "0.0")
        self.assertEqual(args[args.index("--api-key-file") + 1], "/tmp/api_key.txt")
        self.assertEqual(args[args.index("--reasoning") + 1], "on")

    def test_stage_model_and_sidecars_stages_model_mmproj_and_dspark(self):
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp) / "work"
            recorded_calls: list[tuple[str, str, str]] = []
            specs_by_name = {
                rt.PINNED_QUANT_SPECS["unsloth-UD-IQ4_XS"]["name"]: b"GGUF-model",
                rt.VISION_PROJECTOR_SPECS["unsloth"]["name"]: b"GGUF-mmproj",
                rt.DSPARK_SPECS["unsloth"]["name"]: b"GGUF-dspark",
            }
            custom_specs = {}
            for key, payload in (
                ("model", rt.PINNED_QUANT_SPECS["unsloth-UD-IQ4_XS"]),
                ("mmproj", rt.VISION_PROJECTOR_SPECS["unsloth"]),
                ("dspark", rt.DSPARK_SPECS["unsloth"]),
            ):
                payload_bytes = specs_by_name[payload["name"]]
                patched = dict(payload)
                patched["size"] = len(payload_bytes)
                patched["sha256"] = hashlib.sha256(payload_bytes).hexdigest()
                custom_specs[key] = patched

            def fake_hf_download(*, repo_id: str, filename: str, revision: str, local_dir: str, **_kw):
                recorded_calls.append((repo_id, filename, revision))
                dest = Path(local_dir) / filename
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(specs_by_name[filename])
                return str(dest)

            with patch.dict(
                rt.PINNED_QUANT_SPECS, {"unsloth-UD-IQ4_XS": custom_specs["model"]}
            ), patch.dict(
                rt.VISION_PROJECTOR_SPECS, {"unsloth": custom_specs["mmproj"]}
            ), patch.dict(
                rt.DSPARK_SPECS, {"unsloth": custom_specs["dspark"]}
            ), patch.object(
                rt, "_hf_client", return_value=(None, fake_hf_download)
            ):
                model_p, proj_p, ds_p = rt.stage_model_and_sidecars(
                    repo=rt.DEFAULT_REPO,
                    quant="unsloth-UD-IQ4_XS",
                    enable_vision=True,
                    enable_dspark=True,
                    work_dir=work_dir,
                    drive_backup_root=None,
                    log=lambda *_: None,
                )

            self.assertTrue(model_p.is_file())
            self.assertIsNotNone(proj_p)
            self.assertIsNotNone(ds_p)
            assert proj_p is not None and ds_p is not None
            self.assertTrue(proj_p.is_file())
            self.assertTrue(ds_p.is_file())
            self.assertEqual(
                sorted(recorded_calls),
                sorted([
                    (rt.DEFAULT_REPO, custom_specs["model"]["name"], rt.DEFAULT_REVISION),
                    (rt.DEFAULT_REPO, custom_specs["mmproj"]["name"], rt.DEFAULT_REVISION),
                    (rt.DEFAULT_REPO, custom_specs["dspark"]["name"], rt.DEFAULT_REVISION),
                ]),
            )


class Inkling2MiniCliAndNotebookTest(unittest.TestCase):
    def test_service_defaults_prepare_up_and_plan_cli(self):
        svc = load_service_module()
        self.assertEqual(svc.SERVICE.name, "inkling-2-mini")
        self.assertEqual(svc.SERVICE.gpu, "G4")
        self.assertEqual(svc.SERVICE.default_hostname, "inkling")
        self.assertEqual(svc.SERVICE.auth, "builtin")
        self.assertEqual(rt.DEFAULT_LLAMA_VERSION, "b12948")
        self.assertEqual(rt.DEFAULT_LLAMA_COMMIT, "4c0ad42e6886b748ca8f5892f59312b65076de2e")
        self.assertEqual(rt.DEFAULT_REVISION, "6d8e0e402357e249dca44ff401f6aac1a0bda256")
        self.assertEqual(
            rt.PINNED_QUANT_SPECS["unsloth-UD-IQ4_XS"]["sha256"],
            "d21e142e021b0ee2bab286b5aa2c2394e7363f13face3aa591d856370febba92",
        )

        parser = build_parser(svc.SERVICE, svc.configure_cli)
        parsed = parser.parse_args(
            [
                "up", "--quant", "unsloth-UD-Q4_K_XL", "--context", "1m",
                "--no-vision", "--no-dspark", "--dspark-draft", "5", "--reasoning", "off",
            ]
        )
        svc.prepare_up(parsed)
        self.assertEqual(svc.SERVICE.env["CT_INKLING_QUANT"], "unsloth-UD-Q4_K_XL")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_CONTEXT"], "1048576")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_VISION"], "0")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_DSPARK"], "off")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_DSPARK_DRAFT"], "5")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_REASONING"], "off")

        svc.prepare_up(parser.parse_args(["up"]))
        self.assertEqual(svc.SERVICE.env["CT_INKLING_QUANT"], "auto")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_VISION"], "1")
        self.assertEqual(svc.SERVICE.env["CT_INKLING_DSPARK"], "auto")

        plan_args = parser.parse_args(["plan", "--preset", "A100-40G"])
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = svc.cmd_plan(plan_args)
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["quant"], "unsloth-UD-Q4_K_XL")
        self.assertTrue(out["enable_dspark"])
        self.assertEqual(out["context"], 1_048_576)

    def test_notebook_setup_evicts_stale_runtime_module_on_warm_kernel(self) -> None:
        nb = json.loads((ROOT / "src/colabllm/services/inkling-2-mini.ipynb").read_text(encoding="utf-8"))
        code_cells = [
            "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
            for c in nb["cells"]
            if c.get("cell_type") == "code"
        ]
        setup_cells = [src for src in code_cells if "from inkling_2_mini_runtime import" in src]
        self.assertEqual(len(setup_cells), 1)
        setup_src = setup_cells[0]
        import_pos = setup_src.find("from inkling_2_mini_runtime import")
        for guard in ("INKLING_SETUP_OK = False", "importlib.invalidate_caches()", 'sys.modules.pop("inkling_2_mini_runtime", None)'):
            guard_pos = setup_src.find(guard)
            self.assertGreaterEqual(guard_pos, 0, f"missing {guard!r}")
            self.assertLess(guard_pos, import_pos)


if __name__ == "__main__":
    unittest.main()
