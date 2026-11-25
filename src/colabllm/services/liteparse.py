#!/usr/bin/env python3
"""LiteParse + OCRia-1 / OCRia-nano-1 document parsing on Colab (A100 default or CPU nano, Web UI + API behind Caddy).

  colabllm liteparse up                               # A100; both OCRia-1 (vLLM) & OCRia-nano-1 (CPU) + LibreOffice
  colabllm liteparse up --model ocria-nano --gpu none # pure CPU (OCRia-nano-1 only, ~1 min startup)
  colabllm liteparse parse ./document.pdf -O ./out    # auto complexity routing -> Markdown + JSON
  colabllm liteparse parse ./scan.png --model ocria-1 # force 4B OCRia-1 VLM
  colabllm liteparse compare ./report.pdf --page 2    # side-by-side OCRia-nano-1 vs OCRia-1 comparison
  colabllm liteparse inspect ./report.pdf             # page complexity check (needs_ocr & reasons)
  colabllm liteparse status | info | logs -f | down

Browser: open <public-url> (Basic Auth from `info --show-secrets`).
API: POST <public-url>/api/parse with `Authorization: Bearer <api_token>`.
See docs/liteparse.md.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from cli_support import CliError, http_timeout, nonnegative_seconds, resolve_endpoint, safe_urlopen  # noqa: E402
from colabsvc import Service, State, main  # noqa: E402
from http_client import build_multipart_form  # noqa: E402

SERVICE = Service(
    name="liteparse",
    notebook="liteparse.ipynb",
    service_port=8000,
    auth="caddy",
    public_port=18080,
    gpu="A100",
    default_hostname="liteparse",
    ready_timeout=3600,
    health_path="/health",
    env={},
)

SUPPORTED_SUFFIXES = {
    ".pdf",
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".svg",
    ".doc", ".docx", ".docm", ".odt", ".rtf",
    ".ppt", ".pptx", ".pptm", ".odp",
    ".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".tsv",
}
FORMAT_ALIASES = {
    "md": "markdown",
    "markdown": "markdown",
    "json": "json",
    "txt": "text",
    "text": "text",
}
UP_ENV_FLAGS = {
    "--model": ("CT_LITEPARSE_MODEL", "模型模式：both（默认，同时启用双模型）| ocria-1 | ocria-nano", ("both", "ocria-1", "ocria-nano")),
    "--gpu-mem-util": ("CT_LITEPARSE_GPU_MEM_UTIL", "vLLM --gpu-memory-utilization（默认 0.85）", None),
    "--max-num-seqs": ("CT_LITEPARSE_MAX_NUM_SEQS", "vLLM --max-num-seqs（默认按显存 <32G:8, <64G:16, >=64G:32）", None),
    "--max-model-len": ("CT_LITEPARSE_MAX_MODEL_LEN", "vLLM --max-model-len（默认 32768）", None),
    "--concurrency": ("CT_LITEPARSE_CONCURRENCY", "OCRia-1 并发页请求数（默认等于 max-num-seqs）", None),
    "--workers": ("CT_LITEPARSE_WORKERS", "LiteParse CPU worker 数（默认 4）", None),
}
_BASE_ENV = dict(SERVICE.env)


def parse_formats(value: str) -> list[str]:
    formats = []
    for item in value.split(","):
        key = item.strip().lower()
        if not key:
            continue
        if key not in FORMAT_ALIASES:
            raise argparse.ArgumentTypeError(f"不支持的输出格式 {item!r}；可选 md/markdown, json, txt/text")
        norm = FORMAT_ALIASES[key]
        if norm not in formats:
            formats.append(norm)
    if not formats:
        raise argparse.ArgumentTypeError("至少指定一种输出格式")
    return formats


def positive_int(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"必须是整数: {value!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"必须 >= 1: {value!r}")
    return n


def collect_inputs(specs: list[str]) -> list[Path]:
    files: list[Path] = []
    for spec in specs:
        path = Path(spec).expanduser()
        if path.is_dir():
            found = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)
            if not found:
                raise CliError(f"目录中没有可解析的 PDF/图片/Office 文档: {spec}")
            files.extend(found)
        elif path.is_file():
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                raise CliError(f"不支持的文件类型: {spec}（支持 PDF/常见图片/Office 文档）")
            files.append(path)
        else:
            raise CliError(f"本地文件不存在: {spec}")
    return files


def output_names(files: list[Path]) -> dict[Path, str]:
    names, used = {}, set()
    for path in files:
        base, index = path.stem or "document", 1
        candidate = base
        while candidate in used:
            index += 1
            candidate = f"{base}-{index}"
        used.add(candidate)
        names[path] = candidate
    return names


def _post_multipart(url: str, route: str, token: str, fields: list[tuple[str, str]], path: Path, timeout) -> dict:
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body, content_type = build_multipart_form(fields, [("file", path.name, ctype, path.read_bytes())])
    req = urllib.request.Request(
        url.rstrip("/") + route,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": content_type,
            "User-Agent": "colabllm-liteparse/1.0",
        },
    )
    try:
        with safe_urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise CliError(f"HTTP {error.code}: {detail}") from None


def _get_json(url: str, route: str, token: str, timeout) -> dict:
    req = urllib.request.Request(
        url.rstrip("/") + route,
        method="GET",
        headers={"Authorization": f"Bearer {token}", "User-Agent": "colabllm-liteparse/1.0"},
    )
    try:
        with safe_urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise CliError(f"HTTP {error.code}: {detail}") from None


def cmd_parse(args) -> int:
    formats = args.formats
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="LITEPARSE_URL", token_env="LITEPARSE_API_TOKEN",
    )
    files = collect_inputs(args.inputs)
    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    names = output_names(files)
    timeout = http_timeout(args.timeout, default=1800)

    fields = [("model", args.model)]
    if args.pages:
        fields.append(("target_pages", args.pages))
    if args.dpi is not None:
        fields.append(("dpi", str(args.dpi)))
    if args.keep_headers_footers:
        fields.append(("keep_headers_footers", "true"))
    if args.no_blocks:
        fields.append(("extract_blocks", "false"))
    if args.ocr_backend:
        fields.append(("ocr_backend", args.ocr_backend))
    if args.max_pixels is not None:
        fields.append(("max_pixels", str(args.max_pixels)))
    if args.max_tokens is not None:
        fields.append(("max_tokens", str(args.max_tokens)))

    results = []
    for path in files:
        print(f"解析 ({args.model}): {path}", file=sys.stderr, flush=True)
        payload = _post_multipart(url, "/api/parse", token, fields, path, timeout)
        saved = []
        if "markdown" in formats and isinstance(payload.get("markdown"), str):
            target = out_dir / f"{names[path]}.md"
            target.write_text(payload["markdown"], encoding="utf-8")
            saved.append(str(target))
        if "text" in formats and isinstance(payload.get("text"), str):
            target = out_dir / f"{names[path]}.txt"
            target.write_text(payload["text"], encoding="utf-8")
            saved.append(str(target))
        if "json" in formats:
            target = out_dir / f"{names[path]}.json"
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            saved.append(str(target))
        results.append({
            "source": str(path),
            "model": payload.get("model"),
            "total_pages": payload.get("total_pages"),
            "elapsed_ms": payload.get("elapsed_ms"),
            "routing_summary": payload.get("routing_summary"),
            "saved": saved,
        })
    print(json.dumps({"out_dir": str(out_dir), "files": results}, ensure_ascii=False, indent=2))
    return 0


def cmd_compare(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="LITEPARSE_URL", token_env="LITEPARSE_API_TOKEN",
    )
    path = collect_inputs([args.input])[0]
    timeout = http_timeout(args.timeout, default=1800)
    fields = [("page", str(args.page))]
    if args.dpi is not None:
        fields.append(("dpi", str(args.dpi)))
    if args.keep_headers_footers:
        fields.append(("keep_headers_footers", "true"))
    print(f"双模型对比第 {args.page} 页: {path}", file=sys.stderr, flush=True)
    payload = _post_multipart(url, "/api/compare", token, fields, path, timeout)
    if args.out:
        out_dir = Path(args.out).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{path.stem}.p{args.page}"
        (out_dir / f"{stem}.nano.md").write_text((payload.get("nano") or {}).get("markdown", ""), encoding="utf-8")
        (out_dir / f"{stem}.ocria1.md").write_text((payload.get("ocria1") or {}).get("markdown", ""), encoding="utf-8")
        (out_dir / f"{stem}.compare.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def cmd_inspect(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="LITEPARSE_URL", token_env="LITEPARSE_API_TOKEN",
    )
    files = collect_inputs(args.inputs)
    timeout = http_timeout(args.timeout, default=300)
    reports = []
    for path in files:
        print(f"检测复杂度: {path}", file=sys.stderr, flush=True)
        reports.append(_post_multipart(url, "/api/is-complex", token, [], path, timeout))
    print(json.dumps({"files": reports}, ensure_ascii=False, indent=2))
    return 0


def cmd_models(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="LITEPARSE_URL", token_env="LITEPARSE_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=30)
    print(json.dumps(_get_json(url, "/api/models", token, timeout), ensure_ascii=False, indent=2))
    return 0


def configure_cli(parser, commands, up):
    parse = commands.add_parser("parse", help="解析本机 PDF/图片/Office 文档为 Markdown/JSON/Text")
    parse.add_argument("inputs", nargs="+", help="本机文件或目录（目录递归）")
    parse.add_argument("--model", choices=["auto", "ocria-1", "ocria-nano"], default="auto",
                       help="解析模型：auto（按页复杂度分流，默认）| ocria-1 | ocria-nano")
    parse.add_argument("--formats", type=parse_formats, default=["markdown", "json"],
                       help="输出格式，逗号分隔：md,json,txt（默认 md,json）")
    parse.add_argument("--pages", help="页码范围，例如 1-5,8")
    parse.add_argument("--dpi", type=positive_int, help="渲染 DPI（默认 nano=250, ocria-1=300）")
    parse.add_argument("--keep-headers-footers", action="store_true", help="保留页眉/页脚")
    parse.add_argument("--no-blocks", action="store_true", help="禁用 nano 版面框提取")
    parse.add_argument("--ocr-backend", choices=["ocria-nano", "tesseract", "none"],
                       help="nano 模式 OCR 后端（默认 ocria-nano）")
    parse.add_argument("--max-pixels", type=positive_int, help="OCRia-1 单页缩放像素上限（默认 4100000）")
    parse.add_argument("--max-tokens", type=positive_int, help="OCRia-1 单页最大输出 token（默认 24576）")
    parse.add_argument("--out", "-O", default="liteparse-output", help="本机输出目录（默认 ./liteparse-output）")
    parse.add_argument("--url", help="覆盖服务 URL（默认读取运行实例）")
    parse.add_argument("--api-token", help="显式 Bearer API token（用于 --url 指向的其他服务）")
    parse.add_argument("--timeout", type=nonnegative_seconds, help="单文件请求超时秒数（默认 1800；0 不限时）")
    parse.set_defaults(command="parse")

    compare = commands.add_parser("compare", help="对同一页并排对比 OCRia-nano-1 与 OCRia-1")
    compare.add_argument("input", help="单个本机文件")
    compare.add_argument("--page", type=positive_int, default=1, help="要对比的 1-based 页码（默认 1）")
    compare.add_argument("--dpi", type=positive_int, help="渲染 DPI")
    compare.add_argument("--keep-headers-footers", action="store_true", help="保留页眉/页脚")
    compare.add_argument("--out", "-O", help="可选目录，保存双模型对比 Markdown 与 JSON")
    compare.add_argument("--url", help="覆盖服务 URL")
    compare.add_argument("--api-token", help="显式 Bearer API token")
    compare.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 1800）")
    compare.set_defaults(command="compare")

    inspect = commands.add_parser("inspect", help="检测文档各页复杂度（is_complex）与推荐模型")
    inspect.add_argument("inputs", nargs="+", help="本机文件或目录")
    inspect.add_argument("--url", help="覆盖服务 URL")
    inspect.add_argument("--api-token", help="显式 Bearer API token")
    inspect.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 300）")
    inspect.set_defaults(command="inspect")

    models = commands.add_parser("models", help="查看当前服务端启用的模型与能力状态")
    models.add_argument("--url", help="覆盖服务 URL")
    models.add_argument("--api-token", help="显式 Bearer API token")
    models.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 30）")
    models.set_defaults(command="models")

    for flag, (env, help_text, choices) in UP_ENV_FLAGS.items():
        kwargs = {"dest": "up_" + env, "help": help_text}
        if choices:
            kwargs["choices"] = list(choices)
        else:
            kwargs["metavar"] = "VALUE"
        up.add_argument(flag, **kwargs)
    up.add_argument("--no-office", action="store_true", dest="up_no_office",
                    help="跳过安装 LibreOffice（仅解析 PDF 与图片，加快启动）")


def prepare_up(args):
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for env, _, _ in UP_ENV_FLAGS.values():
        value = getattr(args, "up_" + env, None)
        if value is not None:
            SERVICE.env[env] = str(value)
    if getattr(args, "up_no_office", False):
        SERVICE.env["CT_LITEPARSE_OFFICE"] = "0"


if __name__ == "__main__":
    from cli_support import run_cli
    run_cli(
        lambda: main(
            SERVICE,
            configure=configure_cli,
            prepare_up=prepare_up,
            handlers={
                "parse": cmd_parse,
                "compare": cmd_compare,
                "inspect": cmd_inspect,
                "models": cmd_models,
            },
        )
    )
