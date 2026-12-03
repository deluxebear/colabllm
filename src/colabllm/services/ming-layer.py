#!/usr/bin/env python3
"""Ming-Image-0.2-Design-Layer (inclusionAI/Ming-Image-0.2-Design-Layer 6B RGBA Layer Decomposition on Colab G4/H100, Web UI + API)."""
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
    name="ming-layer",
    notebook="ming-layer.ipynb",
    service_port=8000,
    auth="caddy",
    public_port=18080,
    gpu="G4",
    default_hostname="ming-layer",
    ready_timeout=3600,
    health_path="/health",
    env={},
)

SUPPORTED_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
MODE_CHOICES = ("design", "rigging", "bbox")
RIGGING_PRESETS = ("standard-11", "portrait-7", "chibi-8")
ATTN_BACKENDS = ("AUTO", "CUDNN_ATTN", "FLASHINFER_ATTN", "FLASH_ATTN", "TORCH_SDPA")
CACHE_BACKENDS = ("none", "tea_cache", "cache_dit")

UP_ENV_FLAGS = {
    "--stage0-gpu-mem": ("CT_MING_LAYER_STAGE0_GPU_MEM", "Stage 0 MLLM gpu_memory_utilization（0.30-0.70）", None),
    "--attn-backend": ("CT_MING_LAYER_ATTN_BACKEND", "DiT 注意力后端（默认 AUTO：Blackwell 自动 CUDNN_ATTN，Hopper/Ampere 自动 FLASH_ATTN）", ATTN_BACKENDS),
    "--cache-backend": ("CT_MING_LAYER_CACHE_BACKEND", "步间缓存加速（默认 none）", CACHE_BACKENDS),
    "--model-repo": ("CT_MING_LAYER_MODEL", "Hugging Face 模型仓库（默认 inclusionAI/Ming-Image-0.2-Design-Layer）", None),
    "--alias": ("CT_MING_LAYER_ALIAS", "服务模型别名（默认 Ming-Image-0.2-Design-Layer）", None),
}
UP_BOOL_FLAGS = {
    "--eager": ("CT_MING_LAYER_EAGER", "强制 Stage 1 关闭 CUDA Graph（80GB GPU 自动开启）"),
    "--cpu-offload": ("CT_MING_LAYER_CPU_OFFLOAD", "启用 Stage 1 DiT CPU offload 降低显存峰值"),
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


def parse_bbox_spec(spec: str) -> dict:
    """Parse ``x1,y1,x2,y2[:label]`` normalized 0-999 coordinates."""
    if ":" in spec:
        coord_part, label = spec.split(":", 1)
    else:
        coord_part, label = spec, ""
    parts = [p.strip() for p in coord_part.split(",") if p.strip()]
    if len(parts) != 4:
        raise CliError(f"bbox 参数格式应为 x1,y1,x2,y2[:label]，收到: {spec!r}")
    try:
        x1, y1, x2, y2 = (int(round(float(p))) for p in parts)
    except ValueError:
        raise CliError(f"bbox 坐标必须是数字: {spec!r}") from None
    return {
        "x1": max(0, min(998, x1)),
        "y1": max(0, min(998, y1)),
        "x2": max(1, min(999, x2)),
        "y2": max(1, min(999, y2)),
        "label": label.strip(),
    }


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


def _request_bytes(url: str, route: str, token: str, *, timeout: float | int | None = 120) -> bytes:
    headers = {"Authorization": f"Bearer {token}", "User-Agent": BROWSER_UA}
    req = urllib.request.Request(url.rstrip("/") + route, method="GET", headers=headers)
    try:
        with safe_urlopen(req, timeout=http_timeout(timeout)) as resp:
            return resp.read()
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")[:500]
        raise CliError(f"HTTP {err.code}: {detail}") from None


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


def _stream_decompose_request(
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
    req = urllib.request.Request(url.rstrip("/") + "/api/decompose/stream", data=raw_body, method="POST", headers=headers)
    done_payload: dict | None = None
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
                        if event_name == "start":
                            print(
                                f"  工作尺寸 {payload.get('width')}x{payload.get('height')} · 目标 {payload.get('num_layers')} 层...",
                                file=sys.stderr,
                                flush=True,
                            )
                        elif event_name == "heartbeat":
                            print(
                                f"    DiT 去噪中 ({payload.get('elapsed_s', 0)}s)...",
                                file=sys.stderr,
                                flush=True,
                            )
                        elif event_name == "done":
                            done_payload = payload
                        elif event_name == "error":
                            raise CliError(payload.get("error") or "流式拆层失败")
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


def _download_history_outputs(
    url: str,
    token: str,
    payload: dict,
    *,
    dest_dir: Path,
    download_psd: bool,
    download_zip: bool,
    timeout: float | int | None,
) -> dict:
    dest_dir.mkdir(parents=True, exist_ok=True)
    hid = payload["history_id"]
    written_layers: list[str] = []
    if payload.get("composite_url"):
        comp_bytes = _request_bytes(url, payload["composite_url"], token, timeout=timeout)
        comp_path = dest_dir / "composite.png"
        comp_path.write_bytes(comp_bytes)
        written_layers.append(str(comp_path))
    for layer in payload.get("layers") or []:
        idx = int(layer["index"])
        lbytes = _request_bytes(url, layer["url"], token, timeout=timeout)
        lp = dest_dir / f"layer_{idx:02d}.png"
        lp.write_bytes(lbytes)
        written_layers.append(str(lp))

    manifest_path = dest_dir / "layers.json"
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    out = {"layers_dir": str(dest_dir), "files": written_layers, "manifest": str(manifest_path)}

    if download_psd and payload.get("psd_url"):
        psd_path = dest_dir / f"{hid}_layers.psd"
        psd_path.write_bytes(_request_bytes(url, payload["psd_url"], token, timeout=timeout))
        out["psd"] = str(psd_path)
    if download_zip and payload.get("zip_url"):
        zip_path = dest_dir / f"{hid}_layers.zip"
        zip_path.write_bytes(_request_bytes(url, payload["zip_url"], token, timeout=timeout))
        out["zip"] = str(zip_path)
    return out


def cmd_decompose(args) -> int:
    url, token = resolve_endpoint(
        State(SERVICE).load(),
        args.url,
        args.api_token,
        url_env="MING_LAYER_URL",
        token_env="MING_LAYER_API_TOKEN",
    )
    items = _collect_inputs(args.inputs)
    timeout = http_timeout(args.timeout, default=1800)

    prompt_text = args.prompt
    if args.prompt_file:
        pf = Path(args.prompt_file).expanduser()
        if not pf.is_file():
            raise CliError(f"提示词文件不存在: {args.prompt_file}")
        prompt_text = pf.read_text(encoding="utf-8")

    boxes = [parse_bbox_spec(b) for b in (args.bboxes or [])]
    if args.mode == "bbox" and not boxes:
        raise CliError("--mode bbox 需要至少传入一个 --bbox x1,y1,x2,y2[:label]")

    base_out = Path(args.output_dir).expanduser().resolve() if args.output_dir else (Path.cwd() / "ming-layer-outputs")
    used_names: set[str] = set()
    results = []
    for kind, item in items:
        src_label = item if kind == "drive" else str(item)
        stem = Path(str(item).removeprefix("drive://").removeprefix("gdrive://")).stem or "image"
        candidate = stem
        idx = 1
        while candidate in used_names:
            idx += 1
            candidate = f"{stem}-{idx}"
        used_names.add(candidate)

        fields = [
            ("mode", args.mode),
            ("num_layers", str(args.num_layers)),
            ("rigging_preset", args.rigging_preset),
            ("background_desc", args.bg),
            ("resolution", str(args.resolution)),
            ("steps", str(args.steps)),
            ("cfg", str(args.cfg)),
            ("seed", str(args.seed)),
            ("save_to_drive", "true" if (args.save_drive or args.drive_output_dir) else "false"),
        ]
        if prompt_text:
            fields.append(("prompt", prompt_text))
        if boxes:
            fields.append(("boxes_json", json.dumps(boxes, ensure_ascii=False)))
        if args.drive_output_dir:
            fields.append(("save_drive_dir", args.drive_output_dir))

        if kind == "drive":
            fields.append(("drive_path", str(item)))
            files = []
        else:
            path = Path(item)
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            files = [("file", path.name, ctype, path.read_bytes())]

        print(f"图层拆解 ({args.mode}, res={args.resolution}): {src_label}", file=sys.stderr, flush=True)
        body, content_type = build_multipart_form(fields, files)
        if args.no_stream:
            payload = _request_json(
                url, "/api/decompose", token, method="POST", raw_body=body, content_type=content_type, timeout=timeout
            )
        else:
            payload = _stream_decompose_request(url, token, raw_body=body, content_type=content_type, timeout=timeout)

        target_dir = base_out if len(items) == 1 and args.output_dir else (base_out / candidate)
        dl = _download_history_outputs(
            url,
            token,
            payload,
            dest_dir=target_dir,
            download_psd=args.psd,
            download_zip=args.zip,
            timeout=timeout,
        )
        results.append(
            {
                "source": src_label,
                "history_id": payload.get("history_id"),
                "mode": payload.get("mode"),
                "num_layers": payload.get("num_layers"),
                "width": payload.get("width"),
                "height": payload.get("height"),
                "elapsed_ms": payload.get("elapsed_ms"),
                "saved_path": payload.get("saved_path") or "",
                **dl,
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
        url_env="MING_LAYER_URL",
        token_env="MING_LAYER_API_TOKEN",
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
        url_env="MING_LAYER_URL",
        token_env="MING_LAYER_API_TOKEN",
    )
    timeout = http_timeout(args.timeout, default=120)
    if args.delete:
        res = _request_json(url, f"/api/history/{args.delete}", token, method="DELETE", timeout=timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if args.get:
        item = _request_json(url, f"/api/history/{args.get}", token, timeout=timeout)
        if args.output_dir or args.psd or args.zip:
            dest_dir = Path(args.output_dir or f"ming-layer-{args.get}").expanduser().resolve()
            dl = _download_history_outputs(
                url,
                token,
                item,
                dest_dir=dest_dir,
                download_psd=args.psd,
                download_zip=args.zip,
                timeout=timeout,
            )
            item["downloaded"] = dl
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
        url_env="MING_LAYER_URL",
        token_env="MING_LAYER_API_TOKEN",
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
    p = commands.add_parser("decompose", aliases=["split", "layers"], help="将设计稿或角色图拆分为透明 RGBA 图层与 PSD")
    p.add_argument("inputs", nargs="+", help="本机图像/目录或 drive:// 路径")
    p.add_argument("--mode", choices=MODE_CHOICES, default="design", help="拆层模式: design / rigging / bbox（默认 design）")
    p.add_argument("--prompt", help="完整层级规划提示词或简洁描述")
    p.add_argument("--prompt-file", help="从文本文件读取层级规划提示词")
    p.add_argument("--num-layers", type=positive_int, default=6, help="未传自定义提示词时的默认拆分层数（默认 6）")
    p.add_argument("--rigging-preset", choices=RIGGING_PRESETS, default="standard-11", help="2D 角色拆层预设")
    p.add_argument("--bbox", dest="bboxes", action="append", help="框选目标 x1,y1,x2,y2[:label]（0-999，可多次传参）")
    p.add_argument("--bg", default="The remaining background.", help="bbox 模式底层背景描述")
    p.add_argument("--resolution", type=int, choices=[512, 1024], default=512, help="工作分辨率桶（512 或 1024，默认 512）")
    p.add_argument("--steps", type=positive_int, default=12, help="采样步数（默认 12）")
    p.add_argument("--cfg", type=float, default=2.0, help="CFG 引导尺度（默认 2.0）")
    p.add_argument("--seed", type=int, default=42, help="随机种子（默认 42）")
    p.add_argument("--psd", action="store_true", help="同时下载多图层 Adobe Photoshop .psd 文件")
    p.add_argument("--zip", action="store_true", help="同时下载完整图层压缩包 .zip")
    p.add_argument("-O", "--output-dir", help="本机输出目录（默认 ./ming-layer-outputs）")
    p.add_argument("--save-drive", action="store_true", help="将结果同时保存到 Google Drive")
    p.add_argument("--drive-output-dir", help="自定义 Google Drive 输出目录")
    p.add_argument("--no-stream", action="store_true", help="使用非流式 /api/decompose")
    p.add_argument("--url", help="覆盖服务 URL")
    p.add_argument("--api-token", help="显式 Bearer API token")
    p.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 1800；0 不限时）")
    p.set_defaults(command="decompose")

    models = commands.add_parser("models", help="查看 Ming-Image-0.2-Design-Layer 运行时信息与模型列表")
    models.add_argument("--url", help="覆盖服务 URL")
    models.add_argument("--api-token", help="显式 Bearer API token")
    models.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 30）")
    models.set_defaults(command="models")

    hist = commands.add_parser("history", help="查看、下载（PNG/PSD/ZIP）或删除历史拆层记录")
    hist.add_argument("--limit", type=positive_int, default=20, help="列出记录条数上限")
    hist.add_argument("--get", metavar="ID", help="获取指定历史记录详情")
    hist.add_argument("--psd", action="store_true", help="配合 --get 下载 .psd")
    hist.add_argument("--zip", action="store_true", help="配合 --get 下载 .zip")
    hist.add_argument("-O", "--output-dir", help="配合 --get 下载输出到本地目录")
    hist.add_argument("--delete", metavar="ID", help="删除指定历史记录")
    hist.add_argument("--url", help="覆盖服务 URL")
    hist.add_argument("--api-token", help="显式 Bearer API token")
    hist.add_argument("--timeout", type=nonnegative_seconds, help="请求超时秒数（默认 120）")
    hist.set_defaults(command="history")

    ls_d = commands.add_parser("ls-drive", help="列出 Google Drive 中受支持的图像文件")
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
    for flag, (env, help_text) in UP_BOOL_FLAGS.items():
        up.add_argument(flag, dest="up_" + env, action="store_true", default=None, help=help_text)


def prepare_up(args):
    SERVICE.env.clear()
    SERVICE.env.update(_BASE_ENV)
    for env, _, _ in UP_ENV_FLAGS.values():
        value = getattr(args, "up_" + env, None)
        if value is not None:
            SERVICE.env[env] = str(value)
    for env, _ in UP_BOOL_FLAGS.values():
        if getattr(args, "up_" + env, None):
            SERVICE.env[env] = "1"


if __name__ == "__main__":
    from cli_support import run_cli
    run_cli(
        lambda: main(
            SERVICE,
            configure=configure_cli,
            prepare_up=prepare_up,
            handlers={
                "decompose": cmd_decompose,
                "split": cmd_decompose,
                "layers": cmd_decompose,
                "models": cmd_models,
                "history": cmd_history,
                "ls-drive": cmd_ls_drive,
            },
        )
    )
