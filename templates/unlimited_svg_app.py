"""Unlimited-SVG Studio HTTP/SSE API & vLLM proxy server."""
from __future__ import annotations

import base64
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.etree import ElementTree

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from unlimited_svg_ui import make_csp, render_ui_html

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
HISTORY_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
SVG_COMPLETE_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL | re.IGNORECASE)
SVG_OPEN_RE = re.compile(r"<svg\b", re.IGNORECASE)
DATA_URI_RE = re.compile(r"^data:([^;,]+)?;base64,(.+)$", re.DOTALL | re.IGNORECASE)

DEFAULT_PROMPT = "<image> SVG:"
DEFAULT_MAX_TOKENS = 24000
MAX_TOKENS_CAP = 32000
MAX_BODY_BYTES = 48 * 1024 * 1024

PRESETS: dict[str, dict] = {
    "precise": {
        "label": "精确几何",
        "temperature": 0.0,
        "top_p": 1.0,
        "top_k": 0,
        "repetition_penalty": 1.0,
        "description": "贪心解码，适合 CAD、图表、图标与文字排版",
    },
    "balanced": {
        "label": "平衡矢量",
        "temperature": 0.3,
        "top_p": 0.95,
        "top_k": 0,
        "repetition_penalty": 1.0,
        "description": "兼顾几何结构与曲线变化，适合插画与海报",
    },
    "artistic": {
        "label": "自然写意",
        "temperature": 0.65,
        "top_p": 0.95,
        "top_k": 0,
        "repetition_penalty": 1.0,
        "description": "抑制重复循环并增加笔触表现力，适合自然照片",
    },
}


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _parse_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def resolve_drive_path(spec: str, drive_root: Path | None = None) -> Path:
    """Resolve a user-supplied Drive path strictly inside ``drive_root``."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("Drive 路径不能为空")
    root = (drive_root or Path(os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive"))).resolve()
    cleaned = spec.strip()
    if cleaned.startswith("drive://"):
        cleaned = cleaned[len("drive://"):]
    elif cleaned.startswith("gdrive://"):
        cleaned = cleaned[len("gdrive://"):]
    if cleaned == "MyDrive":
        cleaned = "."
    elif cleaned.startswith("MyDrive/"):
        cleaned = cleaned[len("MyDrive/"):]
    candidate = Path(cleaned)
    resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"路径必须位于 Drive 根目录内: {root}")
    return resolved


def parse_multipart(
    content_type: str, body: bytes
) -> tuple[dict[str, list[str]], dict[str, list[tuple[str, str, bytes]]]]:
    """Pure-stdlib multipart/form-data parser."""
    if not content_type:
        raise ValueError("缺少 Content-Type")
    boundary_match = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type, re.I)
    if not boundary_match:
        raise ValueError("multipart Content-Type 缺少 boundary")
    boundary_token = (boundary_match.group(1) or boundary_match.group(2)).encode("latin-1")
    delimiter = b"--" + boundary_token
    fields: dict[str, list[str]] = {}
    files: dict[str, list[tuple[str, str, bytes]]] = {}

    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        elif part.startswith(b"\n"):
            part = part[1:]
        sep = b"\r\n\r\n"
        idx = part.find(sep)
        if idx < 0:
            sep = b"\n\n"
            idx = part.find(sep)
        if idx < 0:
            continue
        raw_headers = part[:idx].decode("utf-8", errors="replace")
        payload = part[idx + len(sep):]
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        elif payload.endswith(b"\n"):
            payload = payload[:-1]

        disp_line = ""
        part_ctype = "application/octet-stream"
        for hdr in raw_headers.splitlines():
            low = hdr.lower()
            if low.startswith("content-disposition:"):
                disp_line = hdr
            elif low.startswith("content-type:"):
                part_ctype = hdr.split(":", 1)[1].strip()
        name_m = re.search(r'name="([^"]+)"', disp_line)
        if not name_m:
            continue
        field_name = name_m.group(1)
        fn_m = re.search(r'filename="([^"]*)"', disp_line)
        if fn_m is not None:
            filename = Path(fn_m.group(1)).name or "upload.png"
            files.setdefault(field_name, []).append((filename, part_ctype, payload))
        else:
            fields.setdefault(field_name, []).append(payload.decode("utf-8", errors="replace"))
    return fields, files


def flatten_alpha(image):
    """Composite transparent pixels onto white so they do not turn black."""
    if image.mode not in ("RGBA", "LA", "PA") and "transparency" not in getattr(image, "info", {}):
        return image.convert("RGB")
    from PIL import Image

    rgba = image.convert("RGBA")
    white = Image.new("RGB", rgba.size, (255, 255, 255))
    white.paste(rgba, mask=rgba.getchannel("A"))
    return white


def preprocess_image_bytes(raw_bytes: bytes) -> tuple[bytes, dict]:
    """Apply the official Unlimited-SVG 2048x2048 white-alpha + gray-pad preprocessing."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(raw_bytes)) as opened:
        orig_mode = opened.mode
        had_alpha = orig_mode in ("RGBA", "LA", "PA") or "transparency" in getattr(opened, "info", {})
        transposed = ImageOps.exif_transpose(opened)
        orig_w, orig_h = transposed.size
        rgb = flatten_alpha(transposed)
        resampling = getattr(getattr(Image, "Resampling", Image), "BICUBIC", Image.BICUBIC)
        padded = ImageOps.pad(rgb, (2048, 2048), method=resampling, color=(127, 127, 127))
        out_buf = io.BytesIO()
        padded.save(out_buf, format="PNG")
        return out_buf.getvalue(), {
            "orig_width": orig_w,
            "orig_height": orig_h,
            "padded_width": 2048,
            "padded_height": 2048,
            "had_alpha": had_alpha,
            "mode": orig_mode,
        }


def _build_partial_svg_preview(raw_text: str) -> str:
    m = SVG_OPEN_RE.search(raw_text or "")
    if not m:
        return ""
    tail = (raw_text or "")[m.start():]
    end = re.search(r"</svg\s*>", tail, re.IGNORECASE)
    if end:
        return tail[: end.end()]
    last_gt = tail.rfind(">")
    if last_gt < 0:
        return ""
    return tail[: last_gt + 1] + "</svg>"


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def extract_and_analyze_svg(raw_text: str) -> dict:
    """Extract <svg>...</svg>, validate XML, and compute element counts."""
    raw = raw_text if isinstance(raw_text, str) else str(raw_text or "")
    match = SVG_COMPLETE_RE.search(raw)
    if match is None:
        partial = _build_partial_svg_preview(raw)
        return {
            "complete": False,
            "xml_valid": False,
            "xml_error": "输出未包含闭合的 </svg> 标签" if partial else "输出未包含 <svg> 标签",
            "svg": "",
            "partial_svg": partial,
            "stats": {
                "paths": len(re.findall(r"<path\b", partial, re.IGNORECASE)),
                "elements": len(re.findall(r"<[a-zA-Z][\w:-]*\b", partial)),
                "bytes": len(partial.encode("utf-8")),
                "shapes": 0,
                "text": 0,
                "groups": 0,
                "defs": 0,
                "viewBox": "",
                "width": "",
                "height": "",
            },
        }

    svg = match.group(0)
    xml_valid = False
    xml_error = ""
    counts = {
        "paths": 0,
        "rect": 0,
        "circle": 0,
        "ellipse": 0,
        "polygon": 0,
        "polyline": 0,
        "line": 0,
        "text": 0,
        "groups": 0,
        "defs": 0,
        "elements": 0,
    }
    view_box = ""
    width_attr = ""
    height_attr = ""
    try:
        root = ElementTree.fromstring(svg)
        xml_valid = True
        view_box = root.attrib.get("viewBox", "")
        width_attr = root.attrib.get("width", "")
        height_attr = root.attrib.get("height", "")
        for elem in root.iter():
            counts["elements"] += 1
            tag = _local_tag(elem.tag)
            if tag == "path":
                counts["paths"] += 1
            elif tag == "g":
                counts["groups"] += 1
            elif tag in counts:
                counts[tag] += 1
    except ElementTree.ParseError as exc:
        xml_error = str(exc)

    shapes = sum(counts[k] for k in ("rect", "circle", "ellipse", "polygon", "polyline", "line"))
    return {
        "complete": True,
        "xml_valid": xml_valid,
        "xml_error": xml_error,
        "svg": svg,
        "partial_svg": svg,
        "stats": {
            **counts,
            "shapes": shapes,
            "bytes": len(svg.encode("utf-8")),
            "viewBox": view_box,
            "width": width_attr,
            "height": height_attr,
        },
    }


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{secrets.token_hex(4)}")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _atomic_write_text(path: Path, text: str) -> None:
    _atomic_write_bytes(path, text.encode("utf-8"))


class UnlimitedSVGEngine:
    """Client to local vLLM Unlimited-SVG endpoint plus image preprocessing and history."""

    def __init__(
        self,
        *,
        vllm_url: str,
        served_names: list[str] | tuple[str, ...],
        default_model: str,
        data_dir: Path,
        drive_root: Path,
        max_model_len: int = 32768,
        max_num_seqs: int = 1,
        gpu_info: str = "",
    ) -> None:
        self.vllm_url = vllm_url.rstrip("/")
        self.served_names = list(dict.fromkeys(str(m).strip() for m in served_names if str(m).strip()))
        self.default_model = default_model or (self.served_names[0] if self.served_names else "Unlimited-SVG")
        self.data_dir = Path(data_dir)
        self.history_dir = self.data_dir / "history"
        self.history_dir.mkdir(parents=True, exist_ok=True)
        self.drive_root = Path(drive_root)
        self.max_model_len = max_model_len
        self.max_num_seqs = max_num_seqs
        self.gpu_info = gpu_info
        self._lock = threading.Lock()

    def _vllm_parts(self, sub_path: str) -> tuple[str, int, str]:
        parsed = urllib.parse.urlsplit(self.vllm_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        base_path = parsed.path.rstrip("/")
        if base_path.endswith("/v1") and sub_path.startswith("/v1"):
            full_path = base_path + sub_path[3:]
        else:
            full_path = base_path + sub_path
        return host, port, full_path

    def check_vllm_health(self, timeout: float = 5.0) -> tuple[bool, list[str]]:
        try:
            host, port, path = self._vllm_parts("/v1/models")
            conn = http.client.HTTPConnection(host, port, timeout=timeout)
            try:
                conn.request("GET", path)
                resp = conn.getresponse()
                raw = resp.read()
            finally:
                conn.close()
            if resp.status != 200:
                return False, []
            payload = json.loads(raw.decode("utf-8"))
            ids = [str(m.get("id")) for m in (payload.get("data") or []) if isinstance(m, dict) and m.get("id")]
            return bool(ids), ids
        except Exception:
            return False, []

    def _build_vllm_payload(
        self,
        png_bytes: bytes,
        *,
        model: str | None = None,
        temperature: float = 0.0,
        top_p: float = 1.0,
        top_k: int = 0,
        repetition_penalty: float = 1.0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        stream: bool = False,
    ) -> dict:
        data_url = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
        extra_body = {
            "top_k": int(top_k),
            "repetition_penalty": float(repetition_penalty),
        }
        return {
            "model": model or self.default_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": data_url}},
                        {"type": "text", "text": DEFAULT_PROMPT},
                    ],
                }
            ],
            "temperature": float(temperature),
            "top_p": float(top_p),
            "max_tokens": int(max_tokens),
            "stream": bool(stream),
            **({"stream_options": {"include_usage": True}} if stream else {}),
            **extra_body,
        }

    def convert_sync(
        self,
        raw_image_bytes: bytes,
        *,
        source_name: str = "image.png",
        drive_path: str = "",
        temperature: float = 0.0,
        top_p: float = 1.0,
        top_k: int = 0,
        repetition_penalty: float = 1.0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        save_to_drive: bool = True,
        save_drive_path: str | None = None,
    ) -> dict:
        t0 = time.monotonic()
        png_bytes, input_info = preprocess_image_bytes(raw_image_bytes)
        payload = self._build_vllm_payload(
            png_bytes,
            temperature=temperature,
            top_p=top_p,
            top_k=top_k,
            repetition_penalty=repetition_penalty,
            max_tokens=max_tokens,
            stream=False,
        )
        host, port, path = self._vllm_parts("/v1/chat/completions")
        body = json.dumps(payload).encode("utf-8")
        conn = http.client.HTTPConnection(host, port, timeout=3600)
        try:
            conn.request(
                "POST",
                path,
                body=body,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
            resp = conn.getresponse()
            resp_raw = resp.read()
        finally:
            conn.close()
        if resp.status != 200:
            detail = resp_raw.decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"vLLM 返回 HTTP {resp.status}: {detail}")
        data = json.loads(resp_raw.decode("utf-8"))
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("vLLM 返回空 choices")
        msg = (choices[0] or {}).get("message") or {}
        content = msg.get("content") or ""
        usage = data.get("usage") or {}
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        comp_tokens = int(usage.get("completion_tokens") or 0)
        tok_per_sec = round(comp_tokens / max(0.001, elapsed_ms / 1000.0), 2) if comp_tokens else 0.0

        analysis = extract_and_analyze_svg(content)
        result = {
            "ok": True,
            "complete": analysis["complete"],
            "xml_valid": analysis["xml_valid"],
            "xml_error": analysis["xml_error"],
            "svg": analysis["svg"],
            "partial_svg": analysis["partial_svg"],
            "raw": content,
            "stats": analysis["stats"],
            "usage": usage,
            "elapsed_ms": elapsed_ms,
            "tokens_per_sec": tok_per_sec,
            "input_info": input_info,
            "source_name": source_name,
            "drive_path": drive_path,
            "saved_path": "",
            "history_id": "",
        }
        if save_to_drive:
            hist = self.save_history(
                raw_image_bytes=raw_image_bytes,
                svg_text=analysis["svg"] or analysis["partial_svg"],
                raw_text=content,
                meta=result,
            )
            result["history_id"] = hist["id"]
            result["id"] = hist["id"]
        else:
            result["id"] = secrets.token_hex(8)
        if save_drive_path:
            target = resolve_drive_path(save_drive_path, self.drive_root)
            svg_out = analysis["svg"] or analysis["partial_svg"]
            if svg_out:
                _atomic_write_text(target, svg_out)
                result["saved_path"] = str(target)
        return result

    def stream_convert(
        self,
        raw_image_bytes: bytes,
        *,
        source_name: str = "image.png",
        drive_path: str = "",
        temperature: float = 0.0,
        top_p: float = 1.0,
        top_k: int = 0,
        repetition_penalty: float = 1.0,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        save_to_drive: bool = True,
        save_drive_path: str | None = None,
        emit_event,
    ) -> None:
        t0 = time.monotonic()
        png_bytes, input_info = preprocess_image_bytes(raw_image_bytes)
        emit_event("start", {"source_name": source_name, "input_info": input_info})

        payload = self._build_vllm_payload(
            png_bytes,
            temperature=temperature,
            top_p=top_p,
            top_k=top_k,
            repetition_penalty=repetition_penalty,
            max_tokens=max_tokens,
            stream=True,
        )
        host, port, path = self._vllm_parts("/v1/chat/completions")
        body = json.dumps(payload).encode("utf-8")
        conn = http.client.HTTPConnection(host, port, timeout=3600)

        chunks: list[str] = []
        usage: dict = {}
        token_count = 0
        pending_text: list[str] = []
        last_emit = time.monotonic()

        try:
            conn.request(
                "POST",
                path,
                body=body,
                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            )
            resp = conn.getresponse()
            if resp.status != 200:
                detail = resp.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(f"vLLM 返回 HTTP {resp.status}: {detail}")

            while True:
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk_obj = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                if isinstance(chunk_obj.get("usage"), dict):
                    usage = chunk_obj["usage"]
                choices = chunk_obj.get("choices") or []
                if choices:
                    delta = ((choices[0] or {}).get("delta") or {}).get("content") or ""
                    if delta:
                        chunks.append(delta)
                        pending_text.append(delta)
                        token_count += 1
                now = time.monotonic()
                if pending_text and (now - last_emit >= 0.06):
                    emit_event("delta", {"delta": "".join(pending_text), "tokens": token_count})
                    pending_text.clear()
                    last_emit = now

            if pending_text:
                emit_event("delta", {"delta": "".join(pending_text), "tokens": token_count})
                pending_text.clear()

            raw_text = "".join(chunks)
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            comp_tokens = int(usage.get("completion_tokens") or token_count)
            if not usage:
                usage = {"completion_tokens": comp_tokens}
            tok_per_sec = round(comp_tokens / max(0.001, elapsed_ms / 1000.0), 2) if comp_tokens else 0.0

            analysis = extract_and_analyze_svg(raw_text)
            result = {
                "ok": True,
                "complete": analysis["complete"],
                "xml_valid": analysis["xml_valid"],
                "xml_error": analysis["xml_error"],
                "svg": analysis["svg"],
                "partial_svg": analysis["partial_svg"],
                "raw": raw_text,
                "stats": analysis["stats"],
                "usage": usage,
                "elapsed_ms": elapsed_ms,
                "tokens_per_sec": tok_per_sec,
                "input_info": input_info,
                "source_name": source_name,
                "drive_path": drive_path,
                "saved_path": "",
                "history_id": "",
            }
            if save_to_drive:
                hist = self.save_history(
                    raw_image_bytes=raw_image_bytes,
                    svg_text=analysis["svg"] or analysis["partial_svg"],
                    raw_text=raw_text,
                    meta=result,
                )
                result["history_id"] = hist["id"]
                result["id"] = hist["id"]
            else:
                result["id"] = secrets.token_hex(8)
            if save_drive_path:
                target = resolve_drive_path(save_drive_path, self.drive_root)
                svg_out = analysis["svg"] or analysis["partial_svg"]
                if svg_out:
                    _atomic_write_text(target, svg_out)
                    result["saved_path"] = str(target)
            emit_event("done", result)
        finally:
            conn.close()

    def save_history(
        self,
        *,
        raw_image_bytes: bytes,
        svg_text: str,
        raw_text: str,
        meta: dict,
    ) -> dict:
        item_id = secrets.token_hex(8)
        item_dir = self.history_dir / item_id
        with self._lock:
            item_dir.mkdir(parents=True, exist_ok=True)
            if raw_image_bytes:
                _atomic_write_bytes(item_dir / "source.bin", raw_image_bytes)
            _atomic_write_text(item_dir / "output.svg", svg_text or "")
            _atomic_write_text(item_dir / "raw.txt", raw_text or "")
            stored_meta = {
                "id": item_id,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "source_name": meta.get("source_name") or "image.png",
                "drive_path": meta.get("drive_path") or "",
                "complete": bool(meta.get("complete")),
                "xml_valid": bool(meta.get("xml_valid")),
                "xml_error": meta.get("xml_error") or "",
                "stats": meta.get("stats") or {},
                "usage": meta.get("usage") or {},
                "elapsed_ms": meta.get("elapsed_ms") or 0,
                "tokens_per_sec": meta.get("tokens_per_sec") or 0,
                "input_info": meta.get("input_info") or {},
                "has_source": bool(raw_image_bytes),
            }
            _atomic_write_text(item_dir / "meta.json", json.dumps(stored_meta, ensure_ascii=False, indent=2))
        return stored_meta

    def _history_item_dir(self, item_id: str) -> Path:
        if not HISTORY_ID_RE.match(item_id or ""):
            raise ValueError(f"无效的历史记录 ID: {item_id!r}")
        target = (self.history_dir / item_id).resolve()
        if not target.is_relative_to(self.history_dir.resolve()):
            raise ValueError("非法历史记录路径")
        return target

    def list_history(self, limit: int = 100) -> list[dict]:
        items: list[dict] = []
        if not self.history_dir.is_dir():
            return items
        for entry in self.history_dir.iterdir():
            if not entry.is_dir() or not HISTORY_ID_RE.match(entry.name):
                continue
            meta_file = entry / "meta.json"
            if not meta_file.is_file():
                continue
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                meta["id"] = entry.name
                meta["has_source"] = (entry / "source.bin").is_file()
                items.append(meta)
            except (OSError, json.JSONDecodeError):
                continue
        items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return items[: max(1, min(limit, 500))]

    def get_history_item(self, item_id: str) -> dict | None:
        item_dir = self._history_item_dir(item_id)
        meta_file = item_dir / "meta.json"
        if not meta_file.is_file():
            return None
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        svg_file = item_dir / "output.svg"
        raw_file = item_dir / "raw.txt"
        meta["id"] = item_id
        meta["has_source"] = (item_dir / "source.bin").is_file()
        meta["svg"] = svg_file.read_text(encoding="utf-8") if svg_file.is_file() else ""
        meta["raw"] = raw_file.read_text(encoding="utf-8") if raw_file.is_file() else ""
        return meta

    def get_history_svg(self, item_id: str) -> bytes | None:
        item_dir = self._history_item_dir(item_id)
        svg_file = item_dir / "output.svg"
        return svg_file.read_bytes() if svg_file.is_file() else None

    def get_history_source(self, item_id: str) -> tuple[bytes, str] | None:
        item_dir = self._history_item_dir(item_id)
        src_file = item_dir / "source.bin"
        if not src_file.is_file():
            return None
        data = src_file.read_bytes()
        ctype = "image/png"
        if data.startswith(b"\xff\xd8\xff"):
            ctype = "image/jpeg"
        elif data.startswith(b"RIFF") and b"WEBP" in data[:16]:
            ctype = "image/webp"
        elif data.startswith(b"GIF8"):
            ctype = "image/gif"
        return data, ctype

    def delete_history(self, item_id: str) -> bool:
        item_dir = self._history_item_dir(item_id)
        if not item_dir.is_dir():
            return False
        shutil.rmtree(item_dir)
        return True

    def list_drive_images(self, inputs: list[str], *, recursive: bool = True) -> list[dict]:
        root = self.drive_root.resolve()
        results: list[dict] = []
        seen: set[Path] = set()
        for spec in inputs or ["."]:
            target = resolve_drive_path(spec, root)
            if not target.exists():
                raise ValueError(f"Drive 路径不存在: {spec}")
            candidates = (target.rglob("*") if recursive else target.iterdir()) if target.is_dir() else [target]
            for file in sorted(candidates):
                if not file.is_file() or file.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                    continue
                resolved = file.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                rel = str(resolved.relative_to(root))
                results.append(
                    {
                        "name": resolved.name,
                        "path": f"drive://{rel}",
                        "relative_path": rel,
                        "size": resolved.stat().st_size,
                    }
                )
        return results[:500]

    def proxy_v1_models(self) -> dict:
        healthy, upstream_ids = self.check_vllm_health(timeout=3.0)
        names = list(dict.fromkeys([*self.served_names, *upstream_ids]))
        if not names:
            names = [self.default_model]
        return {
            "object": "list",
            "data": [
                {"id": name, "object": "model", "owned_by": "baidu"}
                for name in names
            ],
            "vllm_ready": healthy,
        }

    def proxy_chat_completions(self, body_bytes: bytes, req_headers) -> tuple[int, dict[str, str], bytes | None, tuple | None]:
        """Forward OpenAI /v1/chat/completions to internal vLLM, preserving stream or JSON."""
        host, port, path = self._vllm_parts("/v1/chat/completions")
        conn = http.client.HTTPConnection(host, port, timeout=3600)
        headers = {
            "Content-Type": req_headers.get("Content-Type") or "application/json",
            "Accept": req_headers.get("Accept") or "*/*",
        }
        conn.request("POST", path, body=body_bytes, headers=headers)
        resp = conn.getresponse()
        ctype = resp.getheader("Content-Type") or "application/json"
        out_headers = {"Content-Type": ctype}
        if "text/event-stream" in ctype.lower():
            return resp.status, out_headers, None, (conn, resp)
        data = resp.read()
        conn.close()
        return resp.status, out_headers, data, None


def _parse_generation_params(fields: dict) -> dict:
    def _get(key, default):
        v = fields.get(key)
        if isinstance(v, list):
            v = v[0] if v else None
        return default if v is None or v == "" else v

    temperature = max(0.0, min(2.0, float(_get("temperature", 0.0))))
    top_p = max(0.01, min(1.0, float(_get("top_p", 1.0))))
    top_k = max(0, int(float(_get("top_k", 0))))
    repetition_penalty = max(0.5, min(2.0, float(_get("repetition_penalty", 1.0))))
    max_tokens = max(16, min(MAX_TOKENS_CAP, int(float(_get("max_tokens", DEFAULT_MAX_TOKENS)))))
    save_to_drive = _parse_bool(_get("save_to_drive", True), default=True)
    save_drive_path = _get("save_drive_path", None)
    return {
        "temperature": temperature,
        "top_p": top_p,
        "top_k": top_k,
        "repetition_penalty": repetition_penalty,
        "max_tokens": max_tokens,
        "save_to_drive": save_to_drive,
        "save_drive_path": str(save_drive_path).strip() if save_drive_path else None,
    }


def _decode_image_from_payload(
    *,
    engine: UnlimitedSVGEngine,
    fields: dict,
    files: dict,
) -> tuple[bytes, str, str]:
    if "file" in files and files["file"]:
        fn, _, data = files["file"][0]
        if not data:
            raise ValueError("上传的图像文件为空")
        return data, fn, ""

    drive_spec = fields.get("drive_path")
    if isinstance(drive_spec, list):
        drive_spec = drive_spec[0] if drive_spec else None
    if drive_spec:
        resolved = resolve_drive_path(str(drive_spec), engine.drive_root)
        if not resolved.is_file():
            raise ValueError(f"Drive 文件不存在: {drive_spec}")
        return resolved.read_bytes(), resolved.name, str(drive_spec)

    img_val = fields.get("image")
    if isinstance(img_val, list):
        img_val = img_val[0] if img_val else None
    if isinstance(img_val, str) and img_val.strip():
        s = img_val.strip()
        m = DATA_URI_RE.match(s)
        b64_data = m.group(2) if m else s
        try:
            raw = base64.b64decode(b64_data, validate=True)
        except Exception as exc:
            raise ValueError(f"无效的 base64 图像数据: {exc}") from None
        fn = fields.get("source_name")
        if isinstance(fn, list):
            fn = fn[0] if fn else None
        return raw, str(fn or "image.png"), ""

    raise ValueError("缺少输入图像: 请提供 multipart file、image (base64) 或 drive_path")


def make_handler(engine: UnlimitedSVGEngine):
    """Create the BaseHTTPRequestHandler bound to an UnlimitedSVGEngine."""

    class UnlimitedSVGHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            pass

        def _read_body(self) -> bytes:
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                raise ValueError("无效的 Content-Length") from None
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError(f"请求体超过大小限制 ({MAX_BODY_BYTES} bytes)")
            return self.rfile.read(length) if length else b""

        def _send_bytes(
            self,
            status: int,
            data: bytes,
            content_type: str,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, obj: dict | list) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, raw, "application/json; charset=utf-8")

        def _parse_convert_request(self) -> tuple[bytes, str, str, dict]:
            ctype = self.headers.get("Content-Type") or ""
            body = self._read_body()
            if "multipart/form-data" in ctype.lower():
                fields, files = parse_multipart(ctype, body)
            elif "application/json" in ctype.lower() or body.lstrip().startswith(b"{"):
                fields = json.loads(body.decode("utf-8")) if body else {}
                if not isinstance(fields, dict):
                    raise ValueError("JSON 请求体必须是对象")
                files = {}
            else:
                raise ValueError("仅支持 multipart/form-data 或 application/json")
            raw_img, src_name, dpath = _decode_image_from_payload(engine=engine, fields=fields, files=files)
            params = _parse_generation_params(fields)
            return raw_img, src_name, dpath, params

        def do_GET(self) -> None:
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path in ("/", "/demo"):
                nonce = secrets.token_urlsafe(16)
                vllm_ready, models = engine.check_vllm_health(timeout=1.5)
                bootstrap = {
                    "service": "unlimited-svg",
                    "vllm_ready": vllm_ready,
                    "models": models or engine.served_names,
                    "default_model": engine.default_model,
                    "gpu": engine.gpu_info,
                    "max_model_len": engine.max_model_len,
                    "drive_available": engine.drive_root.is_dir(),
                }
                html = render_ui_html(nonce, bootstrap).encode("utf-8")
                self._send_bytes(
                    200,
                    html,
                    "text/html; charset=utf-8",
                    {
                        "Content-Security-Policy": make_csp(nonce),
                        "Referrer-Policy": "no-referrer",
                    },
                )
                return

            if path == "/health":
                vllm_ready, models = engine.check_vllm_health(timeout=3.0)
                self._send_json(
                    200,
                    {
                        "ok": bool(vllm_ready),
                        "service": "unlimited-svg",
                        "vllm_ready": bool(vllm_ready),
                        "models": models or engine.served_names,
                        "default_model": engine.default_model,
                        "gpu": engine.gpu_info,
                        "max_model_len": engine.max_model_len,
                        "max_num_seqs": engine.max_num_seqs,
                        "drive_available": engine.drive_root.is_dir(),
                        "history_count": len(engine.list_history(limit=500)),
                    },
                )
                return

            if path == "/api/info":
                vllm_ready, models = engine.check_vllm_health(timeout=3.0)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "service": "unlimited-svg",
                        "model_repo": "baidu/Unlimited-SVG",
                        "vllm_ready": bool(vllm_ready),
                        "models": models or engine.served_names,
                        "default_model": engine.default_model,
                        "gpu": engine.gpu_info,
                        "max_model_len": engine.max_model_len,
                        "max_num_seqs": engine.max_num_seqs,
                        "default_max_tokens": DEFAULT_MAX_TOKENS,
                        "max_tokens_cap": MAX_TOKENS_CAP,
                        "presets": PRESETS,
                        "drive_available": engine.drive_root.is_dir(),
                    },
                )
                return

            if path == "/api/history":
                qs = urllib.parse.parse_qs(parsed.query)
                limit = int((qs.get("limit") or ["100"])[0])
                self._send_json(200, {"ok": True, "items": engine.list_history(limit=limit)})
                return

            if path.startswith("/api/history/"):
                rest = path[len("/api/history/"):]
                parts = [p for p in rest.split("/") if p]
                if not parts:
                    self._send_json(404, {"error": "Not found"})
                    return
                item_id = urllib.parse.unquote(parts[0])
                try:
                    if len(parts) == 1:
                        item = engine.get_history_item(item_id)
                        if item is None:
                            self._send_json(404, {"error": "记录不存在"})
                        else:
                            self._send_json(200, {"ok": True, **item})
                        return
                    if len(parts) == 2 and parts[1] == "svg":
                        svg_bytes = engine.get_history_svg(item_id)
                        if svg_bytes is None:
                            self._send_json(404, {"error": "SVG 不存在"})
                        else:
                            self._send_bytes(
                                200,
                                svg_bytes,
                                "image/svg+xml; charset=utf-8",
                                {"Content-Security-Policy": "sandbox; default-src 'none'"},
                            )
                        return
                    if len(parts) == 2 and parts[1] == "source":
                        res = engine.get_history_source(item_id)
                        if res is None:
                            self._send_json(404, {"error": "源图像不存在"})
                        else:
                            data, ctype = res
                            self._send_bytes(200, data, ctype)
                        return
                except ValueError as err:
                    self._send_json(400, {"error": str(err)})
                    return

            if path == "/v1/models":
                self._send_json(200, engine.proxy_v1_models())
                return

            if path.startswith("/v1/models/"):
                model_id = urllib.parse.unquote(path[len("/v1/models/"):])
                models_data = engine.proxy_v1_models()["data"]
                for entry in models_data:
                    if entry["id"] == model_id:
                        self._send_json(200, entry)
                        return
                self._send_json(404, {"error": {"message": f"Model {model_id!r} not found", "type": "invalid_request_error"}})
                return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:
            path = urllib.parse.urlsplit(self.path).path

            if path == "/api/convert":
                try:
                    raw_img, src_name, dpath, params = self._parse_convert_request()
                    result = engine.convert_sync(
                        raw_img,
                        source_name=src_name,
                        drive_path=dpath,
                        **params,
                    )
                    self._send_json(200, result)
                except ValueError as err:
                    self._send_json(400, {"ok": False, "error": str(err)})
                except Exception as err:
                    self._send_json(502, {"ok": False, "error": str(err)})
                return

            if path == "/api/convert/stream":
                try:
                    raw_img, src_name, dpath, params = self._parse_convert_request()
                except ValueError as err:
                    self._send_json(400, {"ok": False, "error": str(err)})
                    return
                except Exception as err:
                    self._send_json(500, {"ok": False, "error": str(err)})
                    return

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Accel-Buffering", "no")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True

                def emit(event_name: str, payload: dict) -> None:
                    frame = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(frame)
                    self.wfile.flush()

                try:
                    engine.stream_convert(
                        raw_img,
                        source_name=src_name,
                        drive_path=dpath,
                        **params,
                        emit_event=emit,
                    )
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception as err:
                    try:
                        emit("error", {"ok": False, "error": str(err)})
                    except OSError:
                        pass
                return

            if path == "/api/drive-list":
                try:
                    body = self._read_body()
                    req = json.loads(body.decode("utf-8")) if body else {}
                    inputs = req.get("inputs") or ["."]
                    if isinstance(inputs, str):
                        inputs = [inputs]
                    recursive = bool(req.get("recursive", True))
                    files = engine.list_drive_images(list(inputs), recursive=recursive)
                    self._send_json(200, {"ok": True, "files": files})
                except ValueError as err:
                    self._send_json(400, {"ok": False, "error": str(err)})
                except Exception as err:
                    self._send_json(500, {"ok": False, "error": str(err)})
                return

            if path == "/v1/chat/completions":
                try:
                    body = self._read_body()
                    status, hdrs, data, stream_pair = engine.proxy_chat_completions(body, self.headers)
                    if stream_pair is None:
                        self._send_bytes(status, data or b"", hdrs.get("Content-Type") or "application/json")
                        return
                    conn, resp = stream_pair
                    self.send_response(status)
                    self.send_header("Content-Type", hdrs.get("Content-Type") or "text/event-stream")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.close_connection = True
                    try:
                        while True:
                            line = resp.readline()
                            if not line:
                                break
                            self.wfile.write(line)
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                    finally:
                        conn.close()
                except ValueError as err:
                    self._send_json(400, {"error": {"message": str(err), "type": "invalid_request_error"}})
                except Exception as err:
                    self._send_json(502, {"error": {"message": str(err), "type": "upstream_error"}})
                return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_DELETE(self) -> None:
            path = urllib.parse.urlsplit(self.path).path
            if path.startswith("/api/history/"):
                item_id = urllib.parse.unquote(path[len("/api/history/"):].strip("/"))
                try:
                    deleted = engine.delete_history(item_id)
                except ValueError as err:
                    self._send_json(400, {"ok": False, "error": str(err)})
                    return
                if not deleted:
                    self._send_json(404, {"ok": False, "error": "记录不存在"})
                else:
                    self._send_json(200, {"ok": True, "deleted": item_id})
                return
            self._send_json(404, {"error": f"Unknown endpoint: {path}"})

    return UnlimitedSVGHandler


def create_server(host: str, port: int, *, engine: UnlimitedSVGEngine) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer serving the Unlimited-SVG app."""
    return ThreadingHTTPServer((host, port), make_handler(engine))


def main() -> None:
    host = os.environ.get("CT_UNLIMITED_SVG_HOST", "127.0.0.1")
    port = int(os.environ.get("CT_SERVICE_PORT", "8000"))
    vllm_url = os.environ.get("CT_UNLIMITED_SVG_VLLM_URL", "http://127.0.0.1:8090/v1")
    served_raw = os.environ.get("CT_UNLIMITED_SVG_SERVED_NAMES", "baidu/Unlimited-SVG,Unlimited-SVG,unlimited-svg")
    served_names = [s.strip() for s in served_raw.split(",") if s.strip()]
    default_model = os.environ.get("CT_UNLIMITED_SVG_ALIAS", "Unlimited-SVG").strip() or "Unlimited-SVG"
    data_dir = Path(os.environ.get("CT_DATA_DIR", "/content/data/unlimited-svg"))
    drive_root = Path(os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive"))
    max_model_len = int(os.environ.get("CT_UNLIMITED_SVG_MAX_MODEL_LEN", "32768"))
    max_num_seqs = int(os.environ.get("CT_UNLIMITED_SVG_MAX_NUM_SEQS", "1"))
    gpu_info = os.environ.get("CT_UNLIMITED_SVG_GPU_INFO", "")

    engine = UnlimitedSVGEngine(
        vllm_url=vllm_url,
        served_names=served_names,
        default_model=default_model,
        data_dir=data_dir,
        drive_root=drive_root,
        max_model_len=max_model_len,
        max_num_seqs=max_num_seqs,
        gpu_info=gpu_info,
    )
    server = create_server(host, port, engine=engine)
    print(f"Unlimited-SVG studio listening on http://{host}:{port} (vllm={vllm_url})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
