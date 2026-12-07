#!/usr/bin/env python3
"""Enforce ColabLLM service, template, notebook, web-ui, and gateway invariants."""
from __future__ import annotations

import ast
import importlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
LIB = SRC / "colabllm" / "lib"
TEMPLATES = ROOT / "templates"

for _p in (str(SRC), str(LIB), str(TEMPLATES)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

_SECRET_ENV_KEYS = {"CT_API_TOKEN", "CT_AUTH_PASS", "CT_TUNNEL_TOKEN", "CT_FRP_TOKEN"}
_SECRET_LITERAL_RE = re.compile(r"\bsk-[A-Za-z0-9]{20,}")
_SECRET_OPT_TOKENS = ("secret", "password", "api-key", "api_key", "api-token", "api_token", "hf-token", "hf_token")
_CACHE_ENV_VARS = (
    "FLASHINFER_WORKSPACE_BASE",
    "TRITON_CACHE_DIR",
    "VLLM_CACHE_ROOT",
    "TORCHINDUCTOR_CACHE_DIR",
    "SGLANG_JIT_CACHE_DIR",
    "SGLANG_DG_CACHE_DIR",
)
_BASELINE_DRIVE_FORBIDDEN = ("save_to_drive", "save_drive_path", "drive_only")


def _load_module(path: Path, prefix: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(f"{prefix}_{path.stem.replace('-', '_')}", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check_services(errors: list[str]) -> None:
    from colabsvc import build_parser
    from kagglesvc import build_parser as build_kaggle_parser

    colab_dir = SRC / "colabllm" / "services"
    kaggle_dir = SRC / "colabllm" / "kaggle_services"

    colab_scripts = sorted(p for p in colab_dir.glob("*.py") if p.with_suffix(".ipynb").is_file())
    kaggle_scripts = sorted(
        p for p in kaggle_dir.glob("*.py") if p.name != "__init__.py" and p.with_suffix(".ipynb").is_file()
    )

    for is_kaggle, paths in ((False, colab_scripts), (True, kaggle_scripts)):
        for path in paths:
            rel = path.relative_to(ROOT)
            try:
                mod = _load_module(path, "lint_kaggle" if is_kaggle else "lint_colab")
            except Exception as exc:
                errors.append(f"{rel}:1: failed to import service module: {exc}")
                continue

            doc = (mod.__doc__ or "").strip()
            if not doc:
                errors.append(f"{rel}:1: missing module docstring first-line summary (required by colabllm web)")

            svc = getattr(mod, "SERVICE", None)
            if svc is None:
                errors.append(f"{rel}:1: missing SERVICE definition")
                continue

            expected_name = f"kaggle-{path.stem}" if is_kaggle else path.stem
            if svc.name != expected_name and (not is_kaggle or svc.name != path.stem):
                errors.append(f"{rel}: SERVICE.name={svc.name!r} must match file stem {path.stem!r}")

            if svc.notebook != f"{path.stem}.ipynb":
                errors.append(f"{rel}: SERVICE.notebook={svc.notebook!r} must be {path.stem + '.ipynb'!r}")

            if svc.auth not in ("caddy", "builtin"):
                errors.append(f"{rel}: SERVICE.auth={svc.auth!r} must be 'caddy' or 'builtin' (never 'none')")

            if not is_kaggle:
                if svc.public_port in (8080, 8012):
                    errors.append(f"{rel}: SERVICE.public_port={svc.public_port} collides with Colab reserved port (8080/8012)")
                if svc.service_port in (8080, 8012):
                    errors.append(f"{rel}: SERVICE.service_port={svc.service_port} collides with Colab reserved port (8080/8012)")

            if svc.default_hostname is not None:
                if not svc.default_hostname or "." in svc.default_hostname:
                    errors.append(
                        f"{rel}: SERVICE.default_hostname={svc.default_hostname!r} must be None or a short alias without dots"
                    )

            for k, v in (svc.env or {}).items():
                if k in _SECRET_ENV_KEYS or (isinstance(v, str) and _SECRET_LITERAL_RE.search(v)):
                    errors.append(f"{rel}: secret key/literal {k!r} must not be hardcoded in SERVICE.env")

            builder = build_kaggle_parser if is_kaggle else build_parser
            parser = builder(svc, getattr(mod, "configure_cli", None))
            for action in parser._actions:
                if "-a" in action.option_strings:
                    errors.append(f"{rel}: root service parser must not register '-a' (use '--account' globally)")

            prepare_up = getattr(mod, "prepare_up", None)
            if callable(prepare_up):
                baseline_env = dict(svc.env)
                baseline_hm = getattr(svc, "high_mem", False)
                default_up_args = parser.parse_args(["up"])
                has_high_mem_opt = hasattr(default_up_args, "up_high_mem")
                mutates_env = "SERVICE.env" in path.read_text(encoding="utf-8")
                try:
                    if mutates_env:
                        svc.env["__LINT_SENTINEL__"] = "1"
                    if has_high_mem_opt:
                        svc.high_mem = not baseline_hm
                    prepare_up(default_up_args)
                    if dict(svc.env) != baseline_env or (has_high_mem_opt and getattr(svc, "high_mem", False) != baseline_hm):
                        errors.append(
                            f"{rel}: prepare_up(parser.parse_args(['up'])) did not reset SERVICE.env / high_mem to baseline defaults"
                        )
                except Exception as exc:
                    errors.append(f"{rel}: prepare_up(parser.parse_args(['up'])) raised {type(exc).__name__}: {exc}")
                finally:
                    svc.env.clear()
                    svc.env.update(baseline_env)
                    if hasattr(svc, "high_mem"):
                        svc.high_mem = baseline_hm


def _has_timeout_arg(node: ast.Call, positional_index: int | None = None) -> bool:
    for kw in node.keywords:
        if kw.arg == "timeout":
            if isinstance(kw.value, ast.Constant) and kw.value.value is None:
                return False
            return True
    if positional_index is not None and len(node.args) > positional_index:
        arg = node.args[positional_index]
        if isinstance(arg, ast.Constant) and arg.value is None:
            return False
        return True
    return False


def _check_templates(errors: list[str]) -> None:
    app_files = sorted(TEMPLATES.glob("*_app.py"))
    ui_files = sorted(TEMPLATES.glob("*_ui.py"))
    demo_files = sorted(TEMPLATES.glob("*_demo.py"))

    for path in sorted(TEMPLATES.glob("*.py")):
        if path.name in ("build_notebooks.py", "service.py"):
            continue
        rel = path.relative_to(ROOT)
        src = path.read_text(encoding="utf-8")

        if path.name.endswith("_middleware.py") or path.name == "tangoflux_server.py":
            try:
                importlib.import_module(path.stem)
            except Exception as exc:
                errors.append(f"{rel}:1: middleware must be importable with stdlib alone ({type(exc).__name__}: {exc})")
            if "verify_bearer_auth" not in src:
                errors.append(f"{rel}:1: middleware must use colab_asgi_common.verify_bearer_auth for fail-closed Bearer auth")

        try:
            tree = ast.parse(src, filename=str(path))
        except SyntaxError as exc:
            errors.append(f"{rel}:{exc.lineno}: syntax error: {exc.msg}")
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr == "urlopen":
                if not _has_timeout_arg(node, positional_index=2):
                    errors.append(f"{rel}:{node.lineno}: urlopen() call must specify a finite timeout=")
            elif isinstance(fn, ast.Name) and fn.id == "urlopen":
                if not _has_timeout_arg(node, positional_index=2):
                    errors.append(f"{rel}:{node.lineno}: urlopen() call must specify a finite timeout=")
            elif (
                isinstance(fn, ast.Attribute)
                and isinstance(fn.value, ast.Name)
                and fn.value.id == "subprocess"
                and fn.attr == "run"
            ):
                if not _has_timeout_arg(node):
                    errors.append(f"{rel}:{node.lineno}: subprocess.run() call must specify a finite timeout=")

    for path in [*app_files, *ui_files, *demo_files]:
        rel = path.relative_to(ROOT)
        src = path.read_text(encoding="utf-8")
        if re.search(r"\b(innerHTML|outerHTML|insertAdjacentHTML)\b", src):
            errors.append(f"{rel}: forbidden DOM HTML injection API (innerHTML/outerHTML/insertAdjacentHTML); use textContent/createElement")
        if re.search(r"""(?:src|href)\s*=\s*["']https?://""", src):
            errors.append(f"{rel}: external http(s):// asset URL forbidden in embedded Web UI")

    for path in app_files:
        rel = path.relative_to(ROOT)
        src = path.read_text(encoding="utf-8")
        if "text/html" in src or "<html" in src.lower():
            companion_texts = [src]
            for suffix in ("_ui.py", "_demo.py"):
                comp = TEMPLATES / path.name.replace("_app.py", suffix)
                if comp.is_file():
                    companion_texts.append(comp.read_text(encoding="utf-8"))
            combined = "\n".join(companion_texts)
            if "Content-Security-Policy" not in combined:
                errors.append(f"{rel}: embedded HTML app must set Content-Security-Policy header with nonce")
            if "X-Content-Type-Options" not in combined:
                errors.append(f"{rel}: embedded HTML app must set X-Content-Type-Options: nosniff")
            if "color-scheme" not in combined:
                errors.append(f"{rel}: embedded HTML app must declare <meta name=\"color-scheme\" content=\"light dark\"> / color-scheme")


def _check_notebooks(errors: list[str]) -> None:
    for path in sorted([*(SRC / "colabllm" / "services").glob("*.ipynb"), *(SRC / "colabllm" / "kaggle_services").glob("*.ipynb")]):
        rel = path.relative_to(ROOT)
        nb = json.loads(path.read_text(encoding="utf-8"))
        source = "\n".join(
            "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
            for c in nb.get("cells", [])
        )
        for lineno, line in enumerate(source.splitlines(), 1):
            if any(var in line for var in _CACHE_ENV_VARS) and "/content/drive" in line:
                errors.append(f"{rel}:{lineno}: compiler cache env var must point to local SSD, never /content/drive")
            if re.search(r"\bcp\s+-r[nu]\b", line):
                errors.append(f"{rel}:{lineno}: cp -rn/-ru directory mirroring forbidden; use colab_cache tar archives")


def _check_web_ui(errors: list[str]) -> None:
    from colabllm.web_ui import introspect

    app_js_path = SRC / "colabllm" / "web_ui" / "static" / "app.js"
    app_js = app_js_path.read_text(encoding="utf-8")
    m = re.search(r"CATEGORY_LABELS\s*=\s*\{([^}]+)\}", app_js)
    if not m:
        errors.append(f"{app_js_path.relative_to(ROOT)}: missing CATEGORY_LABELS object")
    else:
        js_keys = set(re.findall(r"\b([a-z_]+)\s*:", m.group(1)))
        py_keys = set(introspect.CATEGORY_LABELS.keys())
        if js_keys != py_keys:
            errors.append(
                f"src/colabllm/web_ui/introspect.py vs static/app.js: CATEGORY_LABELS keys mismatch ({sorted(py_keys)} != {sorted(js_keys)})"
            )

    cat = introspect.discover_service_paths()
    for svc_name in sorted(cat):
        schema = introspect.get_service_schema(svc_name)
        groups = [schema.get("up_options", [])]
        for sub in schema.get("subcommands", []):
            groups.append(sub.get("options", []))
        for group in groups:
            for opt in group:
                flags = " ".join(opt.get("flags", []))
                name = opt.get("name", "")
                hay = f"{flags} {name}".lower()
                if any(tok in hay for tok in _SECRET_OPT_TOKENS) and not opt.get("secret"):
                    errors.append(
                        f"web_ui/introspect: service {svc_name!r} option {flags or name!r} looks sensitive but secret=False"
                    )


def _check_gateway_catalog(errors: list[str]) -> None:
    from colabllm.gateway_runtime.catalog import GATEWAY_RUNTIME_SPECS
    from instance_discovery import discover_kaggle_service_pairs, discover_service_pairs, kaggle_catalog_name

    colab_paired = set(discover_service_pairs(SRC / "colabllm" / "services"))
    kaggle_paired = {kaggle_catalog_name(s) for s in discover_kaggle_service_pairs(SRC / "colabllm" / "kaggle_services")}
    expected = colab_paired | kaggle_paired
    actual = set(GATEWAY_RUNTIME_SPECS.keys())
    if expected != actual:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        errors.append(
            f"src/colabllm/gateway_runtime/catalog.py: GATEWAY_RUNTIME_SPECS mismatch (missing={missing}, extra={extra})"
        )

    for name, spec in sorted(GATEWAY_RUNTIME_SPECS.items()):
        if not spec.gateway_enabled:
            continue
        routes = set(spec.allowed_v1_routes)
        if ("GET", "/v1/models") not in routes:
            errors.append(f"gateway catalog {name!r}: missing ('GET', '/v1/models') in allowed_v1_routes")
        for req_field in _BASELINE_DRIVE_FORBIDDEN:
            if req_field not in spec.drive_forbidden_fields:
                errors.append(f"gateway catalog {name!r}: drive_forbidden_fields missing baseline field {req_field!r}")
        if ("POST", "/v1/images/generations") in routes or ("POST", "/v1/images/edits") in routes:
            if not spec.reject_url_response_format:
                errors.append(f"gateway catalog {name!r}: image runtime must set reject_url_response_format=True")
            if not spec.check_bare_url_on_images_api:
                errors.append(f"gateway catalog {name!r}: image runtime must set check_bare_url_on_images_api=True")
            for img_drive in ("drive_image", "drive_images"):
                if img_drive not in spec.drive_forbidden_fields:
                    errors.append(f"gateway catalog {name!r}: image runtime must forbid {img_drive!r} in drive_forbidden_fields")
        if ("POST", "/v1/audio/transcriptions") in routes or ("POST", "/v1/audio/translations") in routes:
            if not spec.check_file_on_asr_api:
                errors.append(f"gateway catalog {name!r}: ASR runtime must set check_file_on_asr_api=True")
        for pm, pp in spec.prefixed_only_routes:
            if pm != "GET":
                errors.append(f"gateway catalog {name!r}: prefixed_only_routes must be read-only GET, got {(pm, pp)!r}")
            if (pm, pp) in routes or any(pm == am and pp.startswith(ap) for am, ap in spec.allowed_v1_prefixes):
                errors.append(f"gateway catalog {name!r}: prefixed_only_routes {(pm, pp)!r} overlaps allowed_v1_routes/prefixes")


def main() -> int:
    errors: list[str] = []
    _check_services(errors)
    _check_templates(errors)
    _check_notebooks(errors)
    _check_web_ui(errors)
    _check_gateway_catalog(errors)
    if errors:
        for err in errors:
            print(f"LINT ERROR: {err}", file=sys.stderr)
        print(f"lint_repo.py failed with {len(errors)} error(s).", file=sys.stderr)
        return 1
    print("lint_repo.py: all service, template, notebook, web-ui, and gateway checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
