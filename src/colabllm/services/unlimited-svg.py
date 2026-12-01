#!/usr/bin/env python3
"""Unlimited-SVG (baidu/Unlimited-SVG 2048x2048 MoE Image-to-SVG on Colab L4/A100/H100/G4, Web UI + API)."""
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
    name="unlimited-svg",
    notebook="unlimited-svg.ipynb",
    service_port=8000,
    auth="caddy",
    public_port=18080,
    gpu="L4",
    default_hostname="unlimited-svg",
    ready_timeout=3600,
    health_path="/health",
    env={},
)

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
PRESET_PARAMS = {
    "precise": {"temperature": 0.0, "top_p": 1.0, "top_k": 0, "repetition_penalty": 1.0},
    "balanced": {"temperature": 0.3, "top_p": 0.95, "top_k": 0, "repetition_penalty": 1.0},
    "artistic": {"temperature": 0.65, "top_p": 0.95, "top_k": 0, "repetition_penalty": 1.0},
}

UP_ENV_FLAGS = {
    "--gpu-mem-util": ("CT_UNLIMITED_SVG_GPU_MEM_UTIL", "vLLM --gpu-memory-utilization（默认 0.80）", None),
    "--max-num-seqs": ("CT_UNLIMITED_SVG_MAX_NUM_SEQS", "vLLM --max-num-seqs（默认 1）", None),
    "--max-model-len": ("CT_UNLIMITED_SVG_MAX_MODEL_LEN", "vLLM --max-model-len（默认 32768）", None),
    "--model-repo": ("CT_UNLIMITED_SVG_MODEL", "Hugging Face 模型仓库（默认 baidu/Unlimited-SVG）", None),
    "--alias": ("CT_UNLIMITED_SVG_ALIAS", "服务模型别名（默认 Unlimited-SVG）", None),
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


def _collect_convert_inputs(specs: list[str]) -> list[tuple[str, Path | str]]:
    items: list[tuple[str, Path | str]] = []
    for spec in specs:
        if _is_drive_spec(spec):
            items.append(("drive", spec))
            continue
        path = Path(spec).expanduser()
        if path.is_dir():
            found = sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)
            if not found:
                raise CliError(f"目录中没有受支持的图像文件: {spec}")
            for f in found:
                items.append(("local", f))
        elif path.is_file():
            if path.suffix.lower() not in SUPPORTED_SUFFIXES:
                raise CliError(f"不支持的图像类型: {spec}")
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


def _stream_convert_request(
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
    req = urllib.request.Request(url.rstrip("/") + "/api/convert/stream", data=raw_body, method="POST", headers=headers)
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
                        if event_name == "delta":
                            toks = int(payload.get("tokens") or 0)
                            if toks - last_reported >= 500:
                                print(f"  已生成 {toks} tokens...", file=sys.stderr, flush=True)
                                last_reported = toks
                        elif event_name == "done":
                            done_payload = payload
                        elif event_name == "error":
                            raise CliError(payload.get("error") or "流式生成失败")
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


def cmd_convert(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="UNLIMITED_SVG_URL", token_env="UNLIMITED_SVG_API_TOKEN",
    )
    items = _collect_convert_inputs(args.inputs)
    if args.output and len(items) > 1:
        raise CliError("--output / -o 只能用于单个输入文件；批量处理请使用 --output-dir / -O")

    preset = PRESET_PARAMS[args.preset]
    temperature = preset["temperature"] if args.temperature is None else args.temperature
    top_p = preset["top_p"] if args.top_p is None else args.top_p
    top_k = preset["top_k"] if args.top_k is None else args.top_k
    rep_pen = preset["repetition_penalty"] if args.repetition_penalty is None else args.repetition_penalty
    timeout = http_timeout(args.timeout, default=1800)

    out_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else Path.cwd()
    if args.output_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    used_names: set[str] = set()
    results = []
    for kind, item in items:
        src_label = item if kind == "drive" else str(item)
        stem = Path(str(item).removeprefix("drive://").removeprefix("gdrive://")).stem or "output"
        candidate = stem
        idx = 1
        while candidate in used_names:
            idx += 1
            candidate = f"{stem}-{idx}"
        used_names.add(candidate)

        fields = [
            ("temperature", str(temperature)),
            ("top_p", str(top_p)),
            ("top_k", str(top_k)),
            ("repetition_penalty", str(rep_pen)),
            ("max_tokens", str(args.max_tokens)),
            ("save_to_drive", "true" if args.save_drive else "false"),
        ]
        if args.drive_output_dir:
            base_drive = args.drive_output_dir.rstrip("/")
            fields.append(("save_drive_path", f"{base_drive}/{candidate}.svg"))

        if kind == "drive":
            fields.append(("drive_path", str(item)))
            files = []
        else:
            path = Path(item)
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            files = [("file", path.name, ctype, path.read_bytes())]

        print(f"矢量化 ({args.preset}): {src_label}", file=sys.stderr, flush=True)
        body, content_type = build_multipart_form(fields, files)
        if args.no_stream:
            payload = _request_json(
                url, "/api/convert", token, method="POST", raw_body=body, content_type=content_type, timeout=timeout,
            )
        else:
            payload = _stream_convert_request(url, token, raw_body=body, content_type=content_type, timeout=timeout)

        svg_text = payload.get("svg") or payload.get("partial_svg") or ""
        if args.output:
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
        else:
            target = out_dir / f"{candidate}.svg"
        if svg_text:
            target.write_text(svg_text, encoding="utf-8")
        if args.save_raw and payload.get("raw"):
            target.with_suffix(".txt").write_text(payload["raw"], encoding="utf-8")

        results.append(
            {
                "source": src_label,
                "output": str(target) if svg_text else "",
                "complete": payload.get("complete"),
                "xml_valid": payload.get("xml_valid"),
                "stats": payload.get("stats"),
                "usage": payload.get("usage"),
                "elapsed_ms": payload.get("elapsed_ms"),
                "tokens_per_sec": payload.get("tokens_per_sec"),
                "saved_path": payload.get("saved_path") or "",
                "history_id": payload.get("history_id") or "",
            }
        )

    out_obj = results[0] if len(results) == 1 else {"files": results}
    print(json.dumps(out_obj, ensure_ascii=False, indent=2))
    return 0


def cmd_models(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="UNLIMITED_SVG_URL", token_env="UNLIMITED_SVG_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=30)
    info = _request_json(url, "/api/info", token, timeout=timeout)
    v1_models = _request_json(url, "/v1/models", token, timeout=timeout)
    print(json.dumps({"info": info, "v1_models": v1_models}, ensure_ascii=False, indent=2))
    return 0


def cmd_history(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="UNLIMITED_SVG_URL", token_env="UNLIMITED_SVG_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=60)
    if args.delete:
        res = _request_json(url, f"/api/history/{args.delete}", token, method="DELETE", timeout=timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.get:
        item = _request_json(url, f"/api/history/{args.get}", token, timeout=timeout)
        if args.output and item.get("svg"):
            target = Path(args.output).expanduser().resolve()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["svg"], encoding="utf-8")
            item["saved_local"] = str(target)
        print(json.dumps(item, ensure_ascii=False, indent=2))
        return 0
    listing = _request_json(url, f"/api/history?limit={args.limit}", token, timeout=timeout)
    print(json.dumps(listing, ensure_ascii=False, indent=2))
    return 0


def cmd_ls_drive(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(), args.url, args.api_token,
        url_env="UNLIMITED_SVG_URL", token_env="UNLIMITED_SVG_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=60)
    res = _request_json(
        url,
        "/api/drive-list",
        token,
        method="POST",
        payload={"inputs": args.inputs or ["."], "recursive": not args.no_recursive},
        timeout=timeout,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def configure_cli(parser, commands, up):
    conv = commands.add_parser("convert", aliases=["svg", "trace"], help="将本机或 Drive 图像转换为 SVG 矢量图")
    conv.add_argument("inputs", nargs="+", help="本机图像/目录或 drive:// 路径")
    conv.add_argument("--preset", choices=list(PRESET_PARAMS), default="precise",
                      help="采样预设：precise（精确几何，默认）| balanced | artistic")
    conv.add_argument("--temperature", type=float, help="覆盖采样温度（0.0–1.0）")
    conv.add_argument("--top-p", type=float, help="覆盖 nucleus top_p")
    conv.add_argument("--top-k", type=int, help="覆盖 top_k（0 关闭）")
    conv.add_argument("--repetition-penalty", type=float, help="覆盖 repetition_penalty")
    conv.add_argument("--max-tokens", type=positive_int, default=24000, help="最大生成 token（默认 24000）")
    conv.add_argument("-o", "--output", help="单文件输出 .svg 路径")
    conv.add_argument("-O", "--output-dir", help="本机输出目录（默认当前目录）")
    conv.add_argument("--save-raw", action="store_true", help="同时保存原始模型文本到 .txt")
    conv.add_argument("--save-drive", action="store_true", help="将结果保存到服务端历史目录（Drive/DATA_DIR）")
    conv.add_argument("--drive-output-dir", help="将 SVG 直接保存到指定 Drive 目录（如 SVG/outputs）")
    conv.add_argument("--no-stream", action="store_true", help="使用非流式 /api/convert（默认流式显示进度）")
    conv.add_argument("--json", action="store_true", help="输出结构化 JSON（默认即为 JSON）")
    conv.add_argument("--url", help="覆盖服务 URL")
    conv.add_argument("--api-token", help="显式 Bearer API token")
    conv.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 1800；0 不限时）")
    conv.set_defaults(command="convert")

    models = commands.add_parser("models", help="查看当前 Unlimited-SVG 服务模型与能力信息")
    models.add_argument("--url", help="覆盖服务 URL")
    models.add_argument("--api-token", help="显式 Bearer API token")
    models.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 30）")
    models.set_defaults(command="models")

    hist = commands.add_parser("history", help="查看、下载或删除历史矢量化记录")
    hist.add_argument("--limit", type=positive_int, default=20, help="列出记录条数上限（默认 20）")
    hist.add_argument("--get", metavar="ID", help="获取指定历史记录详情")
    hist.add_argument("-o", "--output", help="配合 --get 将 SVG 保存到本机路径")
    hist.add_argument("--delete", metavar="ID", help="删除指定历史记录")
    hist.add_argument("--url", help="覆盖服务 URL")
    hist.add_argument("--api-token", help="显式 Bearer API token")
    hist.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 60）")
    hist.set_defaults(command="history")

    ls_d = commands.add_parser("ls-drive", help="列出 Google Drive 中受支持的图像文件")
    ls_d.add_argument("inputs", nargs="*", default=["."], help="Drive 目录或路径（默认根目录）")
    ls_d.add_argument("--no-recursive", action="store_true", help="仅列出顶层目录")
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
                "convert": cmd_convert,
                "svg": cmd_convert,
                "trace": cmd_convert,
                "models": cmd_models,
                "history": cmd_history,
                "ls-drive": cmd_ls_drive,
            },
        )
    )
