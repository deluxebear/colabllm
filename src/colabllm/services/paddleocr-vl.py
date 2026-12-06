#!/usr/bin/env python3
"""PaddleOCR-VL 1.8 (PP-DocLayoutV4 + PaddleOCR-VL-1.8-0.9B Document Parsing Workbench on Colab L4/T4/A100/H100/G4)."""
from __future__ import annotations

import argparse
import json
import mimetypes
from pathlib import Path
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from cli_support import CliError, http_timeout, nonnegative_seconds, resolve_endpoint, safe_urlopen  # noqa: E402
from colabsvc import Service, State, main  # noqa: E402
from http_client import BROWSER_UA, build_multipart_form  # noqa: E402

SERVICE = Service(
    name="paddleocr-vl",
    notebook="paddleocr-vl.ipynb",
    service_port=8000,
    auth="caddy",
    public_port=18080,
    gpu="L4",
    default_hostname="paddleocr-vl",
    ready_timeout=3600,
    health_path="/health",
    env={},
)

SUPPORTED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
MODE_CHOICES = ("document", "element")
TASK_CHOICES = ("ocr", "table", "formula", "chart", "spotting", "seal")
FORMAT_CHOICES = ("markdown", "html", "json", "text", "all")

UP_ENV_FLAGS = {
    "--gpu-mem-util": ("CT_PADDLEOCR_VL_GPU_MEM_UTIL", "vLLM --gpu-memory-utilization（默认 0.65）", None),
    "--max-num-seqs": ("CT_PADDLEOCR_VL_MAX_NUM_SEQS", "vLLM --max-num-seqs（L4/T4 默认 16）", None),
    "--max-model-len": ("CT_PADDLEOCR_VL_MAX_MODEL_LEN", "vLLM --max-model-len（默认 16384）", None),
    "--layout-device": ("CT_PADDLEOCR_VL_LAYOUT_DEVICE", "PP-DocLayoutV4 运行设备（默认 gpu，可选 cpu）", ("gpu", "cpu")),
    "--vlm-only": ("CT_PADDLEOCR_VL_VLM_ONLY", "仅启动 0.9B VLM 专项模式，跳过 PaddlePaddle 版面环境（0/1）", ("0", "1")),
    "--model-repo": ("CT_PADDLEOCR_VL_MODEL", "Hugging Face 模型仓库（默认 PaddlePaddle/PaddleOCR-VL-1.8）", None),
    "--alias": ("CT_PADDLEOCR_VL_ALIAS", "服务模型别名（默认 PaddleOCR-VL-1.8-0.9B）", None),
}
_BASE_ENV = dict(SERVICE.env)


def positive_int(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"必须是整数: {value!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"必须 >= 1: {value!r}")
    return n


def _is_drive_spec(spec: str) -> bool:
    return spec.startswith(("drive://", "gdrive://", "MyDrive/", "/content/drive/"))


def _collect_inputs(specs: list[str]) -> list[tuple[str, Path | str]]:
    items: list[tuple[str, Path | str]] = []
    for spec in specs:
        if _is_drive_spec(spec):
            items.append(("drive", spec))
            continue
        path = Path(spec).expanduser()
        if path.is_dir():
            found = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)
            if not found:
                raise CliError(f"目录中没有受支持的 PDF 或图像文件: {spec}")
            for f in found:
                items.append(("local", f))
        elif path.is_file():
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                raise CliError(f"不支持的文件类型: {spec}")
            items.append(("local", path))
        else:
            raise CliError(f"本地文件不存在: {spec}")
    return items


def _request_json(
    url: str,
    route: str,
    token: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    raw_body: bytes | None = None,
    content_type: str | None = None,
    timeout: float | int | None = 120,
) -> dict:
    headers = {"Authorization": f"Bearer {token}", "User-Agent": BROWSER_UA}
    data = raw_body
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url.rstrip("/") + route, data=data, method=method, headers=headers)
    try:
        with safe_urlopen(req, timeout=http_timeout(timeout)) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:500]
        raise CliError(f"HTTP {err.code}: {detail}") from None


def _stream_parse_request(
    url: str,
    token: str,
    *,
    raw_body: bytes,
    content_type: str,
    timeout: float | int | None = 1800,
) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": content_type,
        "Accept": "text/event-stream",
        "User-Agent": BROWSER_UA,
    }
    req = urllib.request.Request(url.rstrip("/") + "/api/parse/stream", data=raw_body, method="POST", headers=headers)
    done_payload: dict | None = None
    last_reported = 0
    try:
        with safe_urlopen(req, timeout=http_timeout(timeout)) as resp:
            event_name = "message"
            data_lines: list[str] = []
            while True:
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                if line == "":
                    if data_lines:
                        data_str = "\n".join(data_lines)
                        data_lines.clear()
                        payload = json.loads(data_str)
                        if event_name == "page_start":
                            print(
                                f"  第 {payload.get('page', 1)}/{payload.get('pages_total', 1)} 页开始识别...",
                                file=sys.stderr,
                                flush=True,
                            )
                            last_reported = 0
                        elif event_name == "stage":
                            print(
                                f"  {payload.get('message') or payload.get('stage')}",
                                file=sys.stderr,
                                flush=True,
                            )
                        elif event_name == "delta":
                            toks = int(payload.get("tokens") or 0)
                            if toks - last_reported >= 200:
                                print(f"    已解码 {toks} tokens...", file=sys.stderr, flush=True)
                                last_reported = toks
                        elif event_name == "done":
                            done_payload = payload
                            break
                        elif event_name == "error":
                            raise CliError(payload.get("error") or "流式解析失败")
                        event_name = "message"
                    continue
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:500]
        raise CliError(f"HTTP {err.code}: {detail}") from None
    if done_payload is None:
        raise CliError("SSE 流意外结束，未收到完整 done 事件")
    return done_payload


def _write_formatted_outputs(
    payload: dict,
    *,
    fmt: str,
    candidate: str,
    out_dir: Path,
    explicit_output: str | None,
) -> list[str]:
    ext_map = {
        "markdown": (".md", payload.get("markdown") or ""),
        "html": (".html", payload.get("html") or ""),
        "json": (".json", json.dumps(payload.get("json_doc") or {}, ensure_ascii=False, indent=2)),
        "text": (".txt", payload.get("plain_text") or ""),
    }
    written: list[str] = []
    if explicit_output:
        target = Path(explicit_output).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        pick = "markdown" if fmt == "all" else fmt
        _, text = ext_map[pick]
        target.write_text(text, encoding="utf-8")
        written.append(str(target))
        if fmt != "all":
            return written
        base_dir = target.parent
        stem = target.stem
    else:
        base_dir = out_dir
        stem = candidate

    keys = list(ext_map) if fmt == "all" else [fmt]
    for key in keys:
        ext, text = ext_map[key]
        out_path = base_dir / f"{stem}{ext}"
        if str(out_path) in written:
            continue
        out_path.write_text(text, encoding="utf-8")
        written.append(str(out_path))
    return written


def cmd_parse(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(),
        args.url,
        args.api_token,
        url_env="PADDLEOCR_VL_URL",
        token_env="PADDLEOCR_VL_API_TOKEN",
    )
    items = _collect_inputs(args.inputs)
    if args.output and len(items) > 1:
        raise CliError("--output / -o 只能用于单个输入文件；批量处理请使用 --output-dir / -O")
    timeout = http_timeout(args.timeout, default=1800)

    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else Path.cwd()
    if args.output_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    mode = args.mode
    if args.command == "spot":
        mode = "element"
        task = "spotting"
    else:
        task = args.task

    used_names: set[str] = set()
    results = []
    for kind, item in items:
        src_label = item if kind == "drive" else str(item)
        stem = Path(str(item).removeprefix("drive://").removeprefix("gdrive://")).stem or "document"
        candidate = stem
        idx = 1
        while candidate in used_names:
            idx += 1
            candidate = f"{stem}-{idx}"
        used_names.add(candidate)

        fields = [
            ("mode", mode),
            ("task", task),
            ("use_layout_deform", "true" if args.deform else "false"),
            ("use_chart_recognition", "true" if args.chart else "false"),
            ("use_seal_recognition", "true" if args.seal else "false"),
            ("restructure_pages", "true" if args.restructure else "false"),
            ("dpi", str(args.dpi)),
            ("max_tokens", str(args.max_tokens)),
            ("save_to_drive", "true" if (args.save_drive or args.drive_output_dir) else "false"),
        ]
        if args.pages:
            fields.append(("pages", args.pages))
        if args.drive_output_dir:
            fields.append(("save_drive_dir", args.drive_output_dir))

        if kind == "drive":
            fields.append(("drive_path", str(item)))
            files = []
        else:
            path = Path(item)
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            files = [("file", path.name, ctype, path.read_bytes())]

        print(f"解析文档 ({mode}/{task}): {src_label}", file=sys.stderr, flush=True)
        body, content_type = build_multipart_form(fields, files)
        if args.no_stream:
            payload = _request_json(
                url, "/api/parse", token, method="POST", raw_body=body, content_type=content_type, timeout=timeout
            )
        else:
            payload = _stream_parse_request(url, token, raw_body=body, content_type=content_type, timeout=timeout)

        written = _write_formatted_outputs(
            payload,
            fmt=args.format,
            candidate=candidate,
            out_dir=out_dir,
            explicit_output=args.output,
        )
        results.append(
            {
                "source": src_label,
                "outputs": written,
                "mode": payload.get("mode"),
                "task": payload.get("task"),
                "pages_total": payload.get("pages_total"),
                "usage": payload.get("usage"),
                "elapsed_ms": payload.get("elapsed_ms"),
                "saved_path": payload.get("saved_path") or "",
                "history_id": payload.get("history_id") or "",
            }
        )

    out_obj = results[0] if len(results) == 1 else {"files": results}
    print(json.dumps(out_obj, ensure_ascii=False, indent=2))
    return 0


def cmd_models(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(),
        args.url,
        args.api_token,
        url_env="PADDLEOCR_VL_URL",
        token_env="PADDLEOCR_VL_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=30)
    info = _request_json(url, "/api/info", token, timeout=timeout)
    v1_models = _request_json(url, "/v1/models", token, timeout=timeout)
    print(json.dumps({"info": info, "v1_models": v1_models}, ensure_ascii=False, indent=2))
    return 0


def cmd_history(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(),
        args.url,
        args.api_token,
        url_env="PADDLEOCR_VL_URL",
        token_env="PADDLEOCR_VL_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=60)
    if args.delete:
        res = _request_json(url, f"/api/history/{args.delete}", token, method="DELETE", timeout=timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.get:
        item = _request_json(url, f"/api/history/{args.get}", token, timeout=timeout)
        if args.output:
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            content = item.get("markdown") or item.get("plain_text") or ""
            target.write_text(content, encoding="utf-8")
            item["saved_local"] = str(target)
        print(json.dumps(item, ensure_ascii=False, indent=2))
        return 0
    listing = _request_json(url, "/api/history", token, timeout=timeout)
    if args.limit and isinstance(listing.get("items"), list):
        listing["items"] = listing["items"][: args.limit]
    print(json.dumps(listing, ensure_ascii=False, indent=2))
    return 0


def cmd_ls_drive(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(),
        args.url,
        args.api_token,
        url_env="PADDLEOCR_VL_URL",
        token_env="PADDLEOCR_VL_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=60)
    res = _request_json(
        url,
        "/api/drive-list",
        token,
        method="POST",
        payload={"path": args.path or ""},
        timeout=timeout,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def configure_cli(parser, commands, up):
    p = commands.add_parser("parse", aliases=["ocr", "spot"], help="使用 PaddleOCR-VL 1.8 解析 PDF/图像或执行专项元素识别")
    p.add_argument("inputs", nargs="+", help="本机 PDF/图像/目录或 drive:// 路径")
    p.add_argument("--mode", choices=MODE_CHOICES, default="document", help="解析模式：document（PP-DocLayoutV4 全文版面）或 element（VLM 专项）")
    p.add_argument("--task", choices=TASK_CHOICES, default="ocr", help="element 模式下的专项任务（默认 ocr）")
    p.add_argument("--deform", "--use-layout-deform", dest="deform", action="store_true", help="启用 PP-DocLayoutV4 页面畸变矫正")
    p.add_argument("--chart", "--use-chart-recognition", dest="chart", action="store_true", help="启用图表数据转表格识别")
    p.add_argument("--seal", "--use-seal-recognition", dest="seal", action="store_true", help="启用印章区域识别")
    p.add_argument("--restructure", dest="restructure", action="store_true", default=True, help="多页文档启用跨页表格合并与标题重组（默认开启）")
    p.add_argument("--no-restructure", dest="restructure", action="store_false", help="关闭多页跨页重组")
    p.add_argument("--dpi", type=positive_int, default=144, help="PDF 渲染 DPI（72-300，默认 144）")
    p.add_argument("--pages", help="PDF 页码范围（1-based，例如 '1-3,5'）")
    p.add_argument("--max-tokens", type=positive_int, default=4096, help="单区域/单页最大生成 token（默认 4096）")
    p.add_argument("--format", choices=FORMAT_CHOICES, default="markdown", help="导出格式（默认 markdown，可选 all）")
    p.add_argument("-o", "--output", help="单文件输出路径")
    p.add_argument("-O", "--output-dir", help="本机输出目录（默认当前目录）")
    p.add_argument("--save-drive", action="store_true", help="将导出结果同时保存到 Google Drive")
    p.add_argument("--drive-output-dir", help="自定义 Google Drive 输出目录")
    p.add_argument("--no-stream", action="store_true", help="使用非流式 /api/parse（默认 SSE 流式输出进度）")
    p.add_argument("--url", help="覆盖服务 URL")
    p.add_argument("--api-token", help="显式 Bearer API token")
    p.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 1800；0 不限时）")
    p.set_defaults(command="parse")

    models = commands.add_parser("models", help="查看当前 PaddleOCR-VL 1.8 模型与能力信息")
    models.add_argument("--url", help="覆盖服务 URL")
    models.add_argument("--api-token", help="显式 Bearer API token")
    models.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 30）")
    models.set_defaults(command="models")

    hist = commands.add_parser("history", help="查看、下载或删除历史解析记录")
    hist.add_argument("--limit", type=positive_int, default=20, help="列出记录条数上限（默认 20）")
    hist.add_argument("--get", metavar="ID", help="获取指定历史记录详情")
    hist.add_argument("-o", "--output", help="配合 --get 将 Markdown/纯文本保存到本机")
    hist.add_argument("--delete", metavar="ID", help="删除指定历史记录")
    hist.add_argument("--url", help="覆盖服务 URL")
    hist.add_argument("--api-token", help="显式 Bearer API token")
    hist.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 60）")
    hist.set_defaults(command="history")

    ls_d = commands.add_parser("ls-drive", help="列出 Google Drive 中受支持的 PDF 与图像文件")
    ls_d.add_argument("path", nargs="?", default="", help="Drive 子目录路径（默认根目录）")
    ls_d.add_argument("--url", help="覆盖服务 URL")
    ls_d.add_argument("--api-token", help="显式 Bearer API token")
    ls_d.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 60）")
    ls_d.set_defaults(command="ls-drive")

    for flag, (env, help_text, choices) in UP_ENV_FLAGS.items():
        kwargs = {"dest": "up_" + env, "help": help_text}
        if choices:
            kwargs["choices"] = list(choices)
        else:
            kwargs["metavar"] = "VALUE"
        up.add_argument(flag, **kwargs)


def prepare_up(args):
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for env, _, _ in UP_ENV_FLAGS.values():
        value = getattr(args, "up_" + env, None)
        if value is not None:
            SERVICE.env[env] = str(value)


if __name__ == "__main__":
    from cli_support import run_cli
    run_cli(
        lambda: main(
            SERVICE,
            configure=configure_cli,
            prepare_up=prepare_up,
            handlers={
                "parse": cmd_parse,
                "ocr": cmd_parse,
                "spot": cmd_parse,
                "models": cmd_models,
                "history": cmd_history,
                "ls-drive": cmd_ls_drive,
            },
        )
    )
