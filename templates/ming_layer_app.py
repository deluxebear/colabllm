"""Ming-Image-0.2-Design-Layer HTTP/SSE Server, Prompt Builders, PSD/ZIP Exporter & vLLM-Omni Proxy."""
from __future__ import annotations

import base64
from collections import OrderedDict
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional in stdlib-only local test environments
    Image = None

from ming_layer_ui import make_csp, render_ming_layer_ui

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
HISTORY_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
DATA_URI_RE = re.compile(r"^data:([^;,]+)?;base64,(.+)$", re.DOTALL | re.IGNORECASE)

VALID_MODES = ("design", "rigging", "bbox")
RESOLUTION_BUCKETS = (512, 1024)
DEFAULT_RESOLUTION = 512
DEFAULT_STEPS = 12
DEFAULT_CFG = 2.0
DEFAULT_SEED = 42
MAX_BODY_BYTES = 64 * 1024 * 1024
MAX_HISTORY_ITEMS = 30

RIGGING_PRESETS: dict[str, list[str]] = {
    "standard-11": [
        "Front Hair. Brown front bangs and top hair covering the forehead and framing the upper face.",
        "Eyes. Expressive eyes with clear irises, highlights, sclera, and upper eyelids.",
        "Eyebrows. Clean curved eyebrows positioned above the eyes.",
        "Mouth. Distinct expression line centered on the lower face.",
        "Head (Source Base). Smooth skin base forming the face, ears, and neck.",
        "Topwear. Upper garment with collar, folds, and torso silhouette.",
        "Arms, Sleeves and Hands. Foreground arms, sleeves, cuffs, and hands.",
        "Bottomwear. Lower garment covering the waist and hip region.",
        "Legs and Footwear (Both). Visible legs, socks, and shoes.",
        "Back Hair. Hair volume extending behind the head and shoulders.",
        "Background. Plain, solid clean backdrop with no character marks.",
    ],
    "portrait-7": [
        "Front Hair. Bangs and hair strands overlapping the forehead and cheeks.",
        "Facial Features. Eyes, eyebrows, nose, and mouth above the face base.",
        "Head and Neck Base. Unoccluded face, ears, and neck skin tone.",
        "Collar and Upper Torso Garment. Jacket, shirt collar, or shoulder attire.",
        "Accessories. Glasses, earrings, hairpins, or scarf.",
        "Back Hair. Rear hair silhouette behind the head and neck.",
        "Background. Clean solid or softly lit studio backdrop.",
    ],
    "chibi-8": [
        "Headgear and Front Hair. Hat, hair clips, and stylized front bangs.",
        "Eyes and Mouth. Oversized stylized eyes and simple expression.",
        "Head Base. Chibi head and ear silhouette.",
        "Outfit Torso and Arms. Stylized jacket, dress, and small hands.",
        "Legs and Shoes. Short legs and simplified footwear.",
        "Back Hair or Tail. Rear hair volume or character tail.",
        "Props and Aura. Handheld object or floating effect graphics.",
        "Background. Clean flat pastel or solid backdrop.",
    ],
}

DEFAULT_DESIGN_LAYERS: list[str] = [
    "Headline typography stack centered near the top in high-contrast display lettering.",
    "Supporting subtitle and concise badge text positioned below the main headline.",
    "Text-supporting banner ribbon or geometric backing card directly behind the typography.",
    "Primary focal product or hero illustration positioned at the center of the layout.",
    "Decorative graphic accents, leaves, sparkles, or framing border elements.",
    "Clean gradient, textured paper, or studio environment background absorbing ground shadows.",
]


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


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
        cleaned = cleaned[len("drive://") :]
    elif cleaned.startswith("gdrive://"):
        cleaned = cleaned[len("gdrive://") :]
    if cleaned in ("", ".", "MyDrive"):
        cleaned = "."
    elif cleaned.startswith("MyDrive/"):
        cleaned = cleaned[len("MyDrive/") :]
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
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type, re.IGNORECASE)
    if not m:
        raise ValueError("multipart/form-data 缺少 boundary")
    boundary = (m.group(1) or m.group(2)).encode("latin-1")
    delimiter = b"--" + boundary
    fields: dict[str, list[str]] = {}
    files: dict[str, list[tuple[str, str, bytes]]] = {}

    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        sep = part.find(b"\r\n\r\n")
        if sep < 0:
            continue
        header_blob = part[:sep].decode("latin-1", errors="replace")
        content = part[sep + 4 :]
        if content.endswith(b"\r\n"):
            content = content[:-2]

        disp_line = ""
        part_ctype = "application/octet-stream"
        for hline in header_blob.split("\r\n"):
            low = hline.lower()
            if low.startswith("content-disposition:"):
                disp_line = hline
            elif low.startswith("content-type:"):
                part_ctype = hline.split(":", 1)[1].strip()
        nm = re.search(r'name="([^"]+)"', disp_line)
        if not nm:
            continue
        field_name = nm.group(1)
        fnm = re.search(r'filename="([^"]*)"', disp_line)
        if fnm is not None:
            filename = os.path.basename(fnm.group(1)) or "upload.png"
            files.setdefault(field_name, []).append((filename, part_ctype, content))
        else:
            fields.setdefault(field_name, []).append(content.decode("utf-8", errors="replace"))
    return fields, files


def parse_num_layers(text: str, fallback: int = 6) -> int:
    """Extract declared layer count from a Ming-Image specification prompt."""
    m = re.search(r"decompose this image into\s+(\d+)\s+layers?", (text or "").lower())
    if m:
        return max(1, min(20, int(m.group(1))))
    for line in (text or "").splitlines():
        s = line.strip().lower()
        if s.startswith("number of layers:"):
            try:
                return max(1, min(20, int(s.split(":", 1)[1].strip())))
            except ValueError:
                pass
    return max(1, min(20, int(fallback)))


def extract_layer_descriptions(prompt_text: str, expected_count: int) -> list[str]:
    """Extract clean per-layer labels/descriptions from a specification prompt."""
    by_idx: dict[int, str] = {}
    for line in (prompt_text or "").splitlines():
        m = re.match(r"^\s*Layer\s+(\d+)\s*:\s*(.+)$", line.strip(), re.IGNORECASE)
        if m:
            idx = int(m.group(1))
            by_idx[idx] = m.group(2).strip()
    return [by_idx.get(i + 1, f"Layer {i + 1}") for i in range(expected_count)]


def _format_spec_prompt(layer_specs: list[str]) -> str:
    n = len(layer_specs)
    lines = [
        f"Decompose this image into {n} layers with the following specifications:",
        "",
        f"Number of layers: {n}",
    ]
    for idx, desc in enumerate(layer_specs, 1):
        lines.append(f"Layer {idx}: {desc.strip()}")
    return "\n".join(lines)


def build_design_prompt(
    *,
    num_layers: int = 6,
    layer_specs: list[str] | None = None,
    raw_prompt: str | None = None,
) -> tuple[str, int]:
    """Build or normalize a general design decomposition prompt."""
    if raw_prompt and raw_prompt.strip():
        text = raw_prompt.strip()
        n = parse_num_layers(text, fallback=num_layers or 6)
        if "number of layers:" not in text.lower() and not re.search(r"^\s*Layer\s+1\s*:", text, re.M | re.I):
            specs = [f"{text} (layer {i + 1})" if i < n - 1 else "Clean background." for i in range(n)]
            return _format_spec_prompt(specs), n
        return text, n

    if layer_specs:
        cleaned = [str(s).strip() or f"Visual design element {i + 1}." for i, s in enumerate(layer_specs)]
        return _format_spec_prompt(cleaned), len(cleaned)

    n = max(1, min(16, int(num_layers or 6)))
    specs: list[str] = []
    for i in range(n):
        if i == n - 1:
            specs.append(DEFAULT_DESIGN_LAYERS[-1])
        elif i < len(DEFAULT_DESIGN_LAYERS) - 1:
            specs.append(DEFAULT_DESIGN_LAYERS[i])
        else:
            specs.append(f"Foreground graphic element {i + 1}.")
    return _format_spec_prompt(specs), n


def build_rigging_prompt(
    *,
    preset: str = "standard-11",
    layer_specs: list[str] | None = None,
    raw_prompt: str | None = None,
) -> tuple[str, int]:
    """Build a front-to-back 2D character rigging layer-decomposition prompt."""
    if raw_prompt and raw_prompt.strip():
        text = raw_prompt.strip()
        return text, parse_num_layers(text, fallback=11)
    if layer_specs:
        cleaned = [str(s).strip() or f"Character component {i + 1}." for i, s in enumerate(layer_specs)]
        return _format_spec_prompt(cleaned), len(cleaned)
    chosen = RIGGING_PRESETS.get((preset or "standard-11").strip().lower())
    if not chosen:
        raise ValueError(f"未知角色绑定预设: {preset!r}；可选: {', '.join(RIGGING_PRESETS)}")
    return _format_spec_prompt(list(chosen)), len(chosen)


def build_bbox_prompt(
    boxes: list[dict | list | tuple],
    *,
    background_desc: str = "The remaining background.",
) -> tuple[str, int]:
    """Build a normalized 0-999 xyxy bounding-box-guided decomposition prompt."""
    if not boxes:
        raise ValueError("bbox 模式至少需要 1 个目标框")
    layer_lines: list[str] = []
    for idx, item in enumerate(boxes, 1):
        label = f"Foreground object {idx}"
        if isinstance(item, dict):
            x1 = int(round(float(item["x1"])))
            y1 = int(round(float(item["y1"])))
            x2 = int(round(float(item["x2"])))
            y2 = int(round(float(item["y2"])))
            if item.get("label"):
                label = str(item["label"]).strip()
        elif isinstance(item, (list, tuple)) and len(item) >= 4:
            x1, y1, x2, y2 = (int(round(float(item[i]))) for i in range(4))
            if len(item) >= 5 and item[4]:
                label = str(item[4]).strip()
        else:
            raise ValueError(f"无效 bbox 项: {item!r}")

        x1 = max(0, min(998, x1))
        y1 = max(0, min(998, y1))
        x2 = max(x1 + 1, min(999, x2))
        y2 = max(y1 + 1, min(999, y2))
        layer_lines.append(
            f"The foreground element at bbox [{x1}, {y1}, {x2}, {y2}] "
            f"(normalized 0-999 coordinates on a 1000x1000 scale, xyxy); target: {label}."
        )
    bg = (background_desc or "The remaining background.").strip()
    layer_lines.append(bg)
    return _format_spec_prompt(layer_lines), len(layer_lines)


def resolve_working_size(orig_w: int, orig_h: int, bucket: int = DEFAULT_RESOLUTION) -> tuple[int, int]:
    """Snap working width and height to multiples of 16 while preserving aspect ratio."""
    bucket_val = 1024 if int(bucket or DEFAULT_RESOLUTION) >= 768 else 512
    if orig_w <= 0 or orig_h <= 0:
        return bucket_val, bucket_val
    scale = bucket_val / float(max(orig_w, orig_h))
    w = max(256, min(1536, int(round((orig_w * scale) / 16.0) * 16)))
    h = max(256, min(1536, int(round((orig_h * scale) / 16.0) * 16)))
    return w, h


def encode_png_rgba(width: int, height: int, rgba_bytes: bytes) -> bytes:
    """Encode raw width*height*4 RGBA bytes into a PNG byte string (stdlib)."""
    if len(rgba_bytes) != width * height * 4:
        raise ValueError("RGBA 字节长度与尺寸不匹配")
    if Image is not None:
        im = Image.frombytes("RGBA", (width, height), rgba_bytes)
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()

    def _chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    stride = width * 4
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        start = y * stride
        rows.extend(rgba_bytes[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def decode_image_rgba(raw_bytes: bytes) -> tuple[int, int, bytes]:
    """Decode any supported image (or 8-bit PNG in stdlib fallback) to (width, height, rgba_bytes)."""
    if Image is not None:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            rgba = im.convert("RGBA")
            return rgba.width, rgba.height, rgba.tobytes()

    if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("无 Pillow 时仅支持 8 位 RGB/RGBA PNG")
    pos = 8
    n = len(raw_bytes)
    width = height = bit_depth = color_type = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= n:
        length, ctype = struct.unpack(">I4s", raw_bytes[pos : pos + 8])
        d0 = pos + 8
        d1 = d0 + length
        if d1 + 4 > n:
            raise ValueError("PNG 数据截断")
        cdata = raw_bytes[d0:d1]
        if ctype == b"IHDR" and len(cdata) == 13:
            width, height, bit_depth, color_type, _c, _f, interlace = struct.unpack(">IIBBBBB", cdata)
            if interlace != 0 or bit_depth != 8 or color_type not in (2, 6):
                raise ValueError("不支持的 PNG 像素格式")
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break
        pos = d1 + 4
    if not width or not height or not idat_parts:
        raise ValueError("无效 PNG 文件")
    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat_parts))
    prev = bytearray(stride)
    out = bytearray(width * height * 4)
    offset = 0
    for y in range(height):
        filt = raw[offset]
        offset += 1
        src = raw[offset : offset + stride]
        offset += stride
        cur = bytearray(stride)
        if filt == 0:
            cur[:] = src
        elif filt == 1:
            for i in range(stride):
                cur[i] = (src[i] + (cur[i - bpp] if i >= bpp else 0)) & 0xFF
        elif filt == 2:
            for i in range(stride):
                cur[i] = (src[i] + prev[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (src[i] + pr) & 0xFF
        else:
            raise ValueError("未知 PNG 行滤波器")
        prev = cur
        row_out = y * width * 4
        if bpp == 4:
            out[row_out : row_out + width * 4] = cur
        else:
            for x in range(width):
                out[row_out + x * 4 : row_out + x * 4 + 4] = bytes((cur[x * 3], cur[x * 3 + 1], cur[x * 3 + 2], 255))
    return width, height, bytes(out)


def alpha_coverage_pct(rgba_bytes: bytes) -> float:
    """Compute percentage of pixels with alpha > 16."""
    if not rgba_bytes:
        return 0.0
    alphas = rgba_bytes[3::4]
    total = len(alphas)
    if total == 0:
        return 0.0
    non_empty = sum(1 for a in alphas if a > 16)
    return round(100.0 * non_empty / total, 1)


def build_psd_bytes(
    width: int,
    height: int,
    layers: list[tuple[str, bytes]],
    *,
    composite_rgba: bytes | None = None,
) -> bytes:
    """Build an uncompressed 8-bit RGBA Adobe Photoshop (.psd) v1 binary file.

    ``layers`` must be ordered front-to-back (Layer 1 first, Background last);
    inside PSD Layer Info records they are stored bottom-to-top per spec.
    """
    if not layers:
        raise ValueError("至少需要 1 个图层才可生成 PSD")
    plane_len = width * height
    expected_len = plane_len * 4
    for name, rgba in layers:
        if len(rgba) != expected_len:
            raise ValueError(f"图层 {name!r} 尺寸与画布 {width}x{height} 不匹配")

    out = io.BytesIO()
    # 1. File Header (26 bytes): 8BPS v1 RGBA
    out.write(b"8BPS")
    out.write(struct.pack(">H6sHIIHH", 1, b"\x00" * 6, 4, height, width, 8, 3))
    # 2. Color Mode Data + Image Resources (empty)
    out.write(struct.pack(">II", 0, 0))

    # 3. Layer and Mask Information Section
    bottom_up = list(reversed(layers))
    layer_info = io.BytesIO()
    layer_info.write(struct.pack(">h", len(bottom_up)))

    channel_len_field = 2 + plane_len  # 2-byte compression=0 + raw pixel plane
    for name, _rgba in bottom_up:
        layer_info.write(struct.pack(">iiii", 0, 0, height, width))
        layer_info.write(struct.pack(">H", 4))
        for ch_id in (-1, 0, 1, 2):  # Alpha, R, G, B
            layer_info.write(struct.pack(">hI", ch_id, channel_len_field))
        layer_info.write(b"8BIMnorm")
        layer_info.write(struct.pack(">BBBB", 255, 0, 0, 0))  # opacity, clipping, flags, filler

        raw_name = name.encode("ascii", errors="replace")[:63] or b"Layer"
        pascal_len = 1 + len(raw_name)
        pad = (4 - (pascal_len % 4)) % 4
        extra = io.BytesIO()
        extra.write(struct.pack(">II", 0, 0))  # mask data len + blending ranges len
        extra.write(struct.pack("B", len(raw_name)) + raw_name + (b"\x00" * pad))
        extra_bytes = extra.getvalue()
        layer_info.write(struct.pack(">I", len(extra_bytes)))
        layer_info.write(extra_bytes)

    # Planar channel image data for each layer in bottom-to-top order
    for _name, rgba in bottom_up:
        a_plane = rgba[3::4]
        r_plane = rgba[0::4]
        g_plane = rgba[1::4]
        b_plane = rgba[2::4]
        for plane in (a_plane, r_plane, g_plane, b_plane):
            layer_info.write(struct.pack(">H", 0))  # Raw uncompressed
            layer_info.write(plane)

    layer_info_bytes = layer_info.getvalue()
    if len(layer_info_bytes) % 2:
        layer_info_bytes += b"\x00"

    layer_section = io.BytesIO()
    layer_section.write(struct.pack(">I", len(layer_info_bytes)))
    layer_section.write(layer_info_bytes)
    layer_section.write(struct.pack(">I", 0))  # Global layer mask info
    section_bytes = layer_section.getvalue()

    out.write(struct.pack(">I", len(section_bytes)))
    out.write(section_bytes)

    # 4. Merged Composite Image Data (planar R, G, B, A)
    if composite_rgba is not None and len(composite_rgba) == expected_len:
        flat = composite_rgba
    else:
        flat = bottom_up[0][1]
    out.write(struct.pack(">H", 0))  # Raw compression
    out.write(flat[0::4])
    out.write(flat[1::4])
    out.write(flat[2::4])
    out.write(flat[3::4])
    return out.getvalue()


def make_sample_poster_png(width: int = 512, height: int = 512) -> bytes:
    """Create a multi-element RGBA design specimen poster completely offline."""
    buf = bytearray(width * height * 4)

    def _fill_rect(x0: int, y0: int, x1: int, y1: int, r: int, g: int, b: int, a: int = 255):
        x0c, x1c = max(0, x0), min(width, x1)
        y0c, y1c = max(0, y0), min(height, y1)
        if x1c <= x0c or y1c <= y0c:
            return
        span = bytes((r, g, b, a)) * (x1c - x0c)
        for yy in range(y0c, y1c):
            base = (yy * width + x0c) * 4
            buf[base : base + len(span)] = span

    # Soft studio background gradient
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(236 - 24 * t)
        g = int(240 - 20 * t)
        b = int(235 - 12 * t)
        row = bytes((r, g, b, 255)) * width
        buf[y * width * 4 : (y + 1) * width * 4] = row

    pad_x = max(4, width // 9)
    hdr_y0 = max(4, height // 14)
    hdr_y1 = max(hdr_y0 + 8, height // 4)
    _fill_rect(pad_x, hdr_y0, width - pad_x, hdr_y1, 22, 24, 26, 255)
    bar_x0 = pad_x + max(4, width // 18)
    _fill_rect(bar_x0, hdr_y0 + (hdr_y1 - hdr_y0) // 4, width - pad_x * 3, hdr_y0 + (hdr_y1 - hdr_y0) // 2, 244, 245, 243, 255)
    _fill_rect(bar_x0, hdr_y0 + (hdr_y1 - hdr_y0) * 5 // 8, width - pad_x * 4, hdr_y0 + (hdr_y1 - hdr_y0) * 3 // 4, 96, 165, 250, 255)

    card_x0 = max(6, width // 5)
    card_y0 = hdr_y1 + max(6, height // 16)
    card_y1 = height - max(8, height // 5)
    _fill_rect(card_x0, card_y0, width - card_x0, card_y1, 255, 255, 255, 255)

    cx, cy = width // 2, (card_y0 + card_y1) // 2
    rad = max(6, min(width, height) // 6)
    inner_rad = max(3, rad * 2 // 3)
    for y in range(max(0, cy - rad), min(height, cy + rad + 1)):
        dy = y - cy
        for x in range(max(0, cx - rad), min(width, cx + rad + 1)):
            dx = x - cx
            dist2 = dx * dx + dy * dy
            if dist2 <= rad * rad:
                idx = (y * width + x) * 4
                buf[idx : idx + 4] = b"\xe1\x1d\x48\xff" if dist2 <= inner_rad * inner_rad else b"\x25\x63\xeb\xff"

    foot_y0 = height - max(6, height // 8)
    foot_y1 = height - max(3, height // 14)
    _fill_rect(max(8, width // 4), foot_y0, width - max(8, width // 4), foot_y1, 37, 99, 235, 255)
    return encode_png_rgba(width, height, bytes(buf))


def _save_to_drive(
    *,
    hid: str,
    drive_root: Path,
    save_drive_dir: str | None,
    source_png: bytes,
    composite_png: bytes,
    layer_items: list[tuple[str, bytes]],
    psd_bytes: bytes,
    manifest: dict,
) -> str:
    rel = save_drive_dir.strip() if save_drive_dir and save_drive_dir.strip() else f"colab-llm/ming-layer/outputs/{hid}"
    out_dir = resolve_drive_path(rel, drive_root)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "source.png").write_bytes(source_png)
    (out_dir / "composite.png").write_bytes(composite_png)
    for idx, (_desc, lpng) in enumerate(layer_items, 1):
        (out_dir / f"layer_{idx:02d}.png").write_bytes(lpng)
    (out_dir / "layers.psd").write_bytes(psd_bytes)
    (out_dir / "layers.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(out_dir)


class HistoryStore:
    """Thread-safe local disk + in-memory index for decomposition jobs."""

    def __init__(self, root_dir: Path, max_items: int = MAX_HISTORY_ITEMS) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.max_items = max_items
        self._lock = threading.Lock()
        self._items: OrderedDict[str, dict] = OrderedDict()
        self._load_existing()

    def _load_existing(self) -> None:
        candidates = []
        for entry in self.root_dir.iterdir():
            if not entry.is_dir() or not HISTORY_ID_RE.fullmatch(entry.name):
                continue
            meta_file = entry / "manifest.json"
            if meta_file.is_file():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    candidates.append((float(meta.get("created_ts", 0)), entry.name, meta))
                except (OSError, ValueError):
                    continue
        for _ts, hid, meta in sorted(candidates, key=lambda x: x[0]):
            self._items[hid] = meta

    def save_result(
        self,
        *,
        hid: str,
        summary: dict,
        source_png: bytes,
        composite_png: bytes,
        layer_pngs: list[bytes],
        psd_bytes: bytes,
    ) -> dict:
        if not HISTORY_ID_RE.fullmatch(hid):
            raise ValueError("无效历史记录 ID")
        with self._lock:
            hdir = self.root_dir / hid
            hdir.mkdir(parents=True, exist_ok=True)
            (hdir / "source.png").write_bytes(source_png)
            (hdir / "composite.png").write_bytes(composite_png)
            for idx, lbytes in enumerate(layer_pngs, 1):
                (hdir / f"layer_{idx:02d}.png").write_bytes(lbytes)
            (hdir / "layers.psd").write_bytes(psd_bytes)
            (hdir / "manifest.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self._items[hid] = summary
            self._items.move_to_end(hid)
            while len(self._items) > self.max_items:
                old_id, _ = self._items.popitem(last=False)
                shutil.rmtree(self.root_dir / old_id, ignore_errors=True)
            return dict(summary)

    def list_items(self) -> list[dict]:
        with self._lock:
            out = []
            for hid in reversed(list(self._items.keys())):
                m = self._items[hid]
                out.append(
                    {
                        "id": hid,
                        "created_at": m.get("created_at", ""),
                        "filename": m.get("filename", "input.png"),
                        "mode": m.get("mode", "design"),
                        "num_layers": m.get("num_layers", 0),
                        "width": m.get("width", 0),
                        "height": m.get("height", 0),
                        "elapsed_ms": m.get("elapsed_ms", 0),
                        "saved_path": m.get("saved_path", ""),
                    }
                )
            return out

    def get(self, hid: str) -> dict | None:
        if not HISTORY_ID_RE.fullmatch(hid):
            raise ValueError("无效历史记录 ID")
        with self._lock:
            m = self._items.get(hid)
            return dict(m) if m is not None else None

    def read_asset(self, hid: str, rel_name: str) -> bytes | None:
        if not HISTORY_ID_RE.fullmatch(hid):
            raise ValueError("无效历史记录 ID")
        with self._lock:
            if hid not in self._items:
                return None
            target = (self.root_dir / hid / rel_name).resolve()
            if not target.is_relative_to((self.root_dir / hid).resolve()) or not target.is_file():
                return None
            return target.read_bytes()

    def build_zip(self, hid: str) -> bytes | None:
        meta = self.get(hid)
        if meta is None:
            return None
        hdir = self.root_dir / hid
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for fname in ("source.png", "composite.png", "layers.psd"):
                p = hdir / fname
                if p.is_file():
                    zf.write(p, arcname=fname)
            for idx in range(1, len(meta.get("layers", [])) + 1):
                lp = hdir / f"layer_{idx:02d}.png"
                if lp.is_file():
                    zf.write(lp, arcname=lp.name)
            zf.writestr("layers.json", json.dumps(meta, ensure_ascii=False, indent=2))
        return buf.getvalue()

    def delete(self, hid: str) -> bool:
        if not HISTORY_ID_RE.fullmatch(hid):
            raise ValueError("无效历史记录 ID")
        with self._lock:
            existed = self._items.pop(hid, None) is not None
            hdir = self.root_dir / hid
            if hdir.is_dir():
                shutil.rmtree(hdir, ignore_errors=True)
                existed = True
            return existed


def _extract_images_from_completion(obj: dict) -> list[bytes]:
    """Extract PNG/image bytes list from an OpenAI vLLM-Omni chat completion response."""
    choices = obj.get("choices") or []
    if not choices:
        raise RuntimeError("上游推理未返回 choices 结果")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    parts: list[str] = []
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "image_url":
                url = (item.get("image_url") or {}).get("url") or ""
                if url:
                    parts.append(url)
    elif isinstance(content, str) and "base64," in content:
        parts.append(content)

    images: list[bytes] = []
    for url in parts:
        dm = DATA_URI_RE.match(url.strip())
        b64_payload = dm.group(2) if dm else url.strip()
        images.append(base64.b64decode(b64_payload))
    if not images:
        raise RuntimeError("上游响应中未包含图像数据")
    return images


def create_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    *,
    vllm_url: str | None = None,
    work_dir: Path | None = None,
    drive_root: Path | None = None,
) -> ThreadingHTTPServer:
    """Create the Ming-Layer Studio & Proxy ThreadingHTTPServer."""
    upstream_base = (vllm_url or os.environ.get("CT_MING_LAYER_VLLM_URL") or "http://127.0.0.1:8090/v1").rstrip("/")
    model_repo = os.environ.get("CT_MING_LAYER_MODEL", "inclusionAI/Ming-Image-0.2-Design-Layer").strip()
    primary_alias = os.environ.get("CT_MING_LAYER_ALIAS", "Ming-Image-0.2-Design-Layer").strip() or "Ming-Image-0.2-Design-Layer"
    served_names = list(
        dict.fromkeys([m for m in (model_repo, primary_alias, "ming-layer", "ming-image-0.2-design-layer") if m])
    )
    app_work = Path(work_dir or os.environ.get("CT_MING_LAYER_WORK", "/content/ming-layer"))
    drive_root_str = str(drive_root or os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive"))

    history = HistoryStore(app_work / "history")
    specimen_cache = make_sample_poster_png(512, 512)
    infer_lock = threading.Lock()

    def _vllm_request(route: str, payload: dict | None = None, timeout: int = 900) -> tuple[int, dict]:
        url = f"{upstream_base}{route}"
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if payload is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8", errors="replace")
            try:
                return err.code, json.loads(raw)
            except ValueError:
                return err.code, {"error": raw}

    def _vllm_ready() -> tuple[bool, list[dict]]:
        try:
            code, obj = _vllm_request("/models", timeout=3)
            if code == 200 and isinstance(obj, dict):
                return True, list(obj.get("data") or [])
        except Exception:
            pass
        return False, []

    def _runtime_info() -> dict:
        ready, _models = _vllm_ready()
        return {
            "ok": True,
            "service": "ming-layer",
            "model_repo": model_repo,
            "default_model": primary_alias,
            "models": served_names,
            "vllm_ready": ready,
            "gpu": os.environ.get("CT_GPU_DESC", "CUDA GPU"),
            "default_resolution": DEFAULT_RESOLUTION,
            "resolution_buckets": list(RESOLUTION_BUCKETS),
            "default_steps": DEFAULT_STEPS,
            "default_cfg": DEFAULT_CFG,
            "rigging_presets": list(RIGGING_PRESETS.keys()),
            "drive_available": Path(drive_root_str).is_dir(),
        }

    def _run_decompose_job(parsed: dict, progress_cb=None) -> dict:
        hid = secrets.token_hex(8)
        t0 = time.monotonic()

        src_w, src_h, src_rgba = decode_image_rgba(parsed["raw_bytes"])
        source_png = encode_png_rgba(src_w, src_h, src_rgba)
        work_w, work_h = resolve_working_size(src_w, src_h, parsed["resolution"])

        mode = parsed["mode"]
        if mode == "rigging":
            prompt, num_layers = build_rigging_prompt(
                preset=parsed.get("rigging_preset") or "standard-11",
                layer_specs=parsed.get("layer_specs"),
                raw_prompt=parsed.get("prompt"),
            )
        elif mode == "bbox":
            prompt, num_layers = build_bbox_prompt(
                parsed.get("boxes") or [],
                background_desc=parsed.get("background_desc") or "The remaining background.",
            )
        else:
            prompt, num_layers = build_design_prompt(
                num_layers=parsed.get("num_layers") or 6,
                layer_specs=parsed.get("layer_specs"),
                raw_prompt=parsed.get("prompt"),
            )

        if progress_cb:
            progress_cb("start", {"width": work_w, "height": work_h, "num_layers": num_layers, "mode": mode})
            progress_cb("stage", {"message": "正在执行 MLLM 条件编码与 DiT 多帧拆层...", "progress": 32})

        b64_src = base64.b64encode(source_png).decode("ascii")
        vllm_payload = {
            "model": model_repo,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_src}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "modalities": ["image"],
            "extra_body": {
                "num_layers": num_layers,
                "width": work_w,
                "height": work_h,
                "num_inference_steps": parsed["steps"],
                "guidance_scale": parsed["cfg"],
                "seed": parsed["seed"],
            },
        }

        stop_hb = threading.Event()
        if progress_cb:
            def _hb():
                while not stop_hb.wait(2.0):
                    progress_cb("heartbeat", {"elapsed_s": int(time.monotonic() - t0)})
            hb_thread = threading.Thread(target=_hb, daemon=True)
            hb_thread.start()

        try:
            with infer_lock:
                code, resp_obj = _vllm_request("/chat/completions", vllm_payload, timeout=900)
        finally:
            stop_hb.set()

        if code >= 400:
            raise RuntimeError(f"vLLM-Omni 返回错误 HTTP {code}: {json.dumps(resp_obj, ensure_ascii=False)[:400]}")

        raw_images = _extract_images_from_completion(resp_obj)
        composite_raw = raw_images[0]
        layer_raws = raw_images[1:] if len(raw_images) > 1 else [raw_images[0]]

        cw, ch, comp_rgba = decode_image_rgba(composite_raw)
        composite_png = encode_png_rgba(cw, ch, comp_rgba)

        descs = extract_layer_descriptions(prompt, len(layer_raws))
        layer_pngs: list[bytes] = []
        psd_inputs: list[tuple[str, bytes]] = []
        layer_metas: list[dict] = []

        for idx, lraw in enumerate(layer_raws, 1):
            lw, lh, lrgba = decode_image_rgba(lraw)
            lpng = encode_png_rgba(lw, lh, lrgba)
            layer_pngs.append(lpng)
            desc = descs[idx - 1] if idx - 1 < len(descs) else f"Layer {idx}"
            psd_name = f"L{idx:02d}_{desc[:28].strip() or 'layer'}"
            psd_inputs.append((psd_name, lrgba))
            layer_metas.append(
                {
                    "index": idx,
                    "name": f"Layer {idx}",
                    "description": desc,
                    "width": lw,
                    "height": lh,
                    "coverage_pct": alpha_coverage_pct(lrgba),
                    "url": f"/api/history/{hid}/layer/{idx}.png",
                }
            )

        psd_bytes = build_psd_bytes(cw, ch, psd_inputs, composite_rgba=comp_rgba)
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        saved_path = ""
        manifest_base = {
            "history_id": hid,
            "created_ts": time.time(),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "filename": parsed["filename"],
            "mode": mode,
            "prompt": prompt,
            "num_layers": len(layer_metas),
            "width": cw,
            "height": ch,
            "steps": parsed["steps"],
            "cfg": parsed["cfg"],
            "seed": parsed["seed"],
            "elapsed_ms": elapsed_ms,
            "source_url": f"/api/history/{hid}/source.png",
            "composite_url": f"/api/history/{hid}/composite.png",
            "psd_url": f"/api/history/{hid}/export.psd",
            "zip_url": f"/api/history/{hid}/export.zip",
            "layers": layer_metas,
        }

        if parsed.get("save_to_drive"):
            saved_path = _save_to_drive(
                hid=hid,
                drive_root=Path(drive_root_str),
                save_drive_dir=parsed.get("save_drive_dir"),
                source_png=source_png,
                composite_png=composite_png,
                layer_items=[(m["description"], lp) for m, lp in zip(layer_metas, layer_pngs)],
                psd_bytes=psd_bytes,
                manifest=manifest_base,
            )
        manifest_base["saved_path"] = saved_path

        return history.save_result(
            hid=hid,
            summary=manifest_base,
            source_png=source_png,
            composite_png=composite_png,
            layer_pngs=layer_pngs,
            psd_bytes=psd_bytes,
        )

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args) -> None:
            sys.stderr.write(f"[ming-layer] {self.address_string()} - {fmt % args}\n")

        def _send_bytes(self, code: int, ctype: str, data: bytes, extra_headers: dict[str, str] | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, code: int, obj: dict | list):
            self._send_bytes(
                code,
                "application/json; charset=utf-8",
                json.dumps(obj, ensure_ascii=False).encode("utf-8"),
            )

        def _read_body(self) -> bytes:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                return b""
            try:
                length = int(raw_len)
            except ValueError:
                raise ValueError("无效的 Content-Length") from None
            if length < 0 or length > MAX_BODY_BYTES:
                raise ValueError(f"请求体过大 ({length} bytes > {MAX_BODY_BYTES})")
            return self.rfile.read(length) if length else b""

        def _parse_input_payload(self) -> dict:
            body = self._read_body()
            ctype = (self.headers.get("Content-Type") or "").strip()
            if ctype.lower().startswith("multipart/form-data"):
                fields, files = parse_multipart(ctype, body)
                def _f(name: str, default: str | None = None) -> str | None:
                    vals = fields.get(name)
                    return vals[-1] if vals else default

                upload = (files.get("file") or [None])[0]
                raw_bytes: bytes | None = None
                filename = _f("filename") or "input.png"
                if upload is not None:
                    filename, _p_ctype, raw_bytes = upload
                elif _parse_bool(_f("use_sample"), False):
                    filename = "specimen_poster.png"
                    raw_bytes = specimen_cache
                elif _f("drive_path"):
                    resolved = resolve_drive_path(_f("drive_path") or "", Path(drive_root_str))
                    if not resolved.is_file():
                        raise FileNotFoundError(f"Drive 文件不存在: {resolved.name}")
                    filename = resolved.name
                    raw_bytes = resolved.read_bytes()
                else:
                    raise ValueError("请上传图像、指定 drive_path 或启用 use_sample")

                mode = (_f("mode") or "design").strip().lower()
                if mode not in VALID_MODES:
                    raise ValueError(f"未知拆层模式 {mode!r}")

                boxes = json.loads(_f("boxes_json") or "[]") if _f("boxes_json") else []
                layer_specs = json.loads(_f("layer_specs_json") or "[]") if _f("layer_specs_json") else None
                return {
                    "raw_bytes": raw_bytes,
                    "filename": filename,
                    "mode": mode,
                    "prompt": _f("prompt"),
                    "num_layers": int(_f("num_layers") or 6),
                    "rigging_preset": _f("rigging_preset") or "standard-11",
                    "layer_specs": layer_specs,
                    "boxes": boxes,
                    "background_desc": _f("background_desc") or "The remaining background.",
                    "resolution": int(_f("resolution") or DEFAULT_RESOLUTION),
                    "steps": int(_f("steps") or DEFAULT_STEPS),
                    "cfg": float(_f("cfg") or DEFAULT_CFG),
                    "seed": int(_f("seed") or DEFAULT_SEED),
                    "save_to_drive": _parse_bool(_f("save_to_drive"), False),
                    "save_drive_dir": _f("save_drive_dir"),
                }

            payload = json.loads(body.decode("utf-8")) if body else {}
            if not isinstance(payload, dict):
                raise ValueError("请求体必须是 JSON 对象")

            raw_bytes = None
            filename = str(payload.get("filename") or "input.png")
            if payload.get("use_sample"):
                raw_bytes = specimen_cache
                filename = "specimen_poster.png"
            elif payload.get("drive_path"):
                resolved = resolve_drive_path(str(payload["drive_path"]), Path(drive_root_str))
                if not resolved.is_file():
                    raise FileNotFoundError(f"Drive 文件不存在: {resolved.name}")
                filename = resolved.name
                raw_bytes = resolved.read_bytes()
            elif payload.get("image"):
                img_str = str(payload["image"])
                dm = DATA_URI_RE.match(img_str)
                raw_bytes = base64.b64decode(dm.group(2) if dm else img_str, validate=True)
            else:
                raise ValueError("JSON 请求需要提供 image、drive_path 或 use_sample")

            mode = str(payload.get("mode") or "design").strip().lower()
            if mode not in VALID_MODES:
                raise ValueError(f"未知拆层模式 {mode!r}")

            return {
                "raw_bytes": raw_bytes,
                "filename": filename,
                "mode": mode,
                "prompt": payload.get("prompt"),
                "num_layers": int(payload.get("num_layers") or 6),
                "rigging_preset": str(payload.get("rigging_preset") or "standard-11"),
                "layer_specs": payload.get("layer_specs"),
                "boxes": payload.get("boxes") or [],
                "background_desc": str(payload.get("background_desc") or "The remaining background."),
                "resolution": int(payload.get("resolution") or DEFAULT_RESOLUTION),
                "steps": int(payload.get("steps") or DEFAULT_STEPS),
                "cfg": float(payload.get("cfg") or DEFAULT_CFG),
                "seed": int(payload.get("seed") if payload.get("seed") is not None else DEFAULT_SEED),
                "save_to_drive": _parse_bool(payload.get("save_to_drive"), False),
                "save_drive_dir": payload.get("save_drive_dir"),
            }

        def do_GET(self):
            parsed_url = urllib.parse.urlparse(self.path)
            path = parsed_url.path

            if path in ("/", "/studio"):
                nonce = secrets.token_urlsafe(16)
                html = render_ming_layer_ui(nonce, model_repo).encode("utf-8")
                self._send_bytes(
                    200,
                    "text/html; charset=utf-8",
                    html,
                    {
                        "Content-Security-Policy": make_csp(nonce),
                        "Referrer-Policy": "no-referrer",
                        "X-Frame-Options": "DENY",
                    },
                )
                return

            if path == "/favicon.ico":
                icon_svg = (
                    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
                    b'stroke="#2563eb" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                    b'<polygon points="12 2 2 7 12 12 22 7 12 2"/>'
                    b'<polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/></svg>'
                )
                self._send_bytes(200, "image/svg+xml; charset=utf-8", icon_svg)
                return

            if path == "/health":
                ready, _ = _vllm_ready()
                self._send_json(
                    200 if ready else 503,
                    {"ok": bool(ready), "vllm_ready": bool(ready), "model": primary_alias},
                )
                return

            if path == "/api/info":
                self._send_json(200, _runtime_info())
                return

            if path == "/api/sample":
                self._send_bytes(200, "image/png", specimen_cache)
                return

            if path == "/api/drive-preview":
                qs = urllib.parse.parse_qs(parsed_url.query)
                rel = (qs.get("path") or [""])[0]
                try:
                    resolved = resolve_drive_path(rel, Path(drive_root_str))
                    if not resolved.is_file() or resolved.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                        self._send_json(404, {"error": "Drive 图像不存在"})
                        return
                    ctype = "image/png"
                    ext = resolved.suffix.lower()
                    if ext in (".jpg", ".jpeg"):
                        ctype = "image/jpeg"
                    elif ext == ".webp":
                        ctype = "image/webp"
                    elif ext == ".gif":
                        ctype = "image/gif"
                    self._send_bytes(200, ctype, resolved.read_bytes())
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if path == "/api/history":
                self._send_json(200, {"items": history.list_items()})
                return

            if path.startswith("/api/history/"):
                m_src = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/source\.png", path)
                if m_src:
                    data = history.read_asset(m_src.group(1), "source.png")
                    if data is None:
                        self._send_json(404, {"error": "原图不存在"})
                    else:
                        self._send_bytes(200, "image/png", data)
                    return

                m_comp = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/composite\.png", path)
                if m_comp:
                    data = history.read_asset(m_comp.group(1), "composite.png")
                    if data is None:
                        self._send_json(404, {"error": "合成图不存在"})
                    else:
                        self._send_bytes(200, "image/png", data)
                    return

                m_layer = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/layer/(\d+)\.png", path)
                if m_layer:
                    idx = int(m_layer.group(2))
                    data = history.read_asset(m_layer.group(1), f"layer_{idx:02d}.png")
                    if data is None:
                        self._send_json(404, {"error": "图层不存在"})
                    else:
                        self._send_bytes(200, "image/png", data)
                    return

                m_psd = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/export\.psd", path)
                if m_psd:
                    hid = m_psd.group(1)
                    data = history.read_asset(hid, "layers.psd")
                    if data is None:
                        self._send_json(404, {"error": "PSD 不存在"})
                    else:
                        self._send_bytes(
                            200,
                            "application/octet-stream",
                            data,
                            {"Content-Disposition": f'attachment; filename="{hid}_layers.psd"'},
                        )
                    return

                m_zip = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/export\.zip", path)
                if m_zip:
                    hid = m_zip.group(1)
                    data = history.build_zip(hid)
                    if data is None:
                        self._send_json(404, {"error": "ZIP 不存在"})
                    else:
                        self._send_bytes(
                            200,
                            "application/zip",
                            data,
                            {"Content-Disposition": f'attachment; filename="{hid}_layers.zip"'},
                        )
                    return

                hid = path[len("/api/history/") :].strip("/")
                try:
                    item = history.get(hid)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                if item is None:
                    self._send_json(404, {"error": "历史记录不存在"})
                else:
                    self._send_json(200, item)
                return

            if path == "/v1/models":
                ready, upstream_models = _vllm_ready()
                now = int(time.time())
                base_list = [{"id": name, "object": "model", "created": now, "owned_by": "inclusionAI"} for name in served_names]
                if ready and upstream_models:
                    existing_ids = {m.get("id") for m in upstream_models if isinstance(m, dict)}
                    merged = list(upstream_models) + [item for item in base_list if item["id"] not in existing_ids]
                    self._send_json(200, {"object": "list", "data": merged})
                else:
                    self._send_json(200, {"object": "list", "data": base_list})
                return

            if path.startswith("/v1/models/"):
                mid = urllib.parse.unquote(path[len("/v1/models/") :])
                if mid in served_names:
                    self._send_json(200, {"id": mid, "object": "model", "created": int(time.time()), "owned_by": "inclusionAI"})
                else:
                    self._send_json(404, {"error": {"message": f"Model {mid!r} not found"}})
                return

            self._send_json(404, {"error": "Not found"})

        def do_DELETE(self):
            path = urllib.parse.urlparse(self.path).path
            if path.startswith("/api/history/"):
                hid = path[len("/api/history/") :].strip("/")
                try:
                    deleted = history.delete(hid)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                if not deleted:
                    self._send_json(404, {"error": "历史记录不存在"})
                else:
                    self._send_json(200, {"ok": True, "deleted": hid})
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path

            if path == "/api/drive-list":
                try:
                    body = self._read_body()
                    req = json.loads(body.decode("utf-8")) if body else {}
                    rel = str(req.get("path") or "").strip()
                    root = Path(drive_root_str).resolve()
                    if not root.is_dir():
                        self._send_json(400, {"error": "Google Drive 目录当前不可用"})
                        return
                    target = resolve_drive_path(rel or ".", root)
                    if not target.is_dir():
                        self._send_json(404, {"error": f"目录不存在: {rel}"})
                        return
                    entries = []
                    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                        if child.name.startswith("."):
                            continue
                        if child.is_file() and child.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
                            continue
                        rel_p = str(child.relative_to(root))
                        entries.append(
                            {
                                "name": child.name,
                                "rel_path": rel_p,
                                "is_dir": child.is_dir(),
                                "size_kb": round(child.stat().st_size / 1024, 1) if child.is_file() else 0,
                            }
                        )
                    cur_rel = "" if target == root else str(target.relative_to(root))
                    self._send_json(200, {"ok": True, "path": cur_rel, "entries": entries})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if path == "/api/decompose":
                try:
                    parsed_in = self._parse_input_payload()
                    done = _run_decompose_job(parsed_in)
                    self._send_json(200, done)
                except FileNotFoundError as exc:
                    self._send_json(404, {"error": str(exc)})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if path == "/api/decompose/stream":
                try:
                    parsed_in = self._parse_input_payload()
                except FileNotFoundError as exc:
                    self._send_json(404, {"error": str(exc)})
                    return
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                except Exception as exc:
                    self._send_json(500, {"error": str(exc)})
                    return

                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                self.close_connection = True

                emit_lock = threading.Lock()
                def _emit(ev_name: str, ev_payload: dict):
                    chunk = f"event: {ev_name}\ndata: {json.dumps(ev_payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    with emit_lock:
                        self.wfile.write(chunk)
                        self.wfile.flush()

                try:
                    done = _run_decompose_job(parsed_in, progress_cb=_emit)
                    _emit("done", done)
                except (BrokenPipeError, ConnectionResetError):
                    return
                except Exception as exc:
                    try:
                        _emit("error", {"error": str(exc)})
                    except Exception:
                        pass
                return

            if path == "/v1/chat/completions":
                try:
                    body = self._read_body()
                    payload = json.loads(body.decode("utf-8")) if body else {}
                    if not isinstance(payload, dict):
                        self._send_json(400, {"error": {"message": "Request body must be a JSON object"}})
                        return
                    for forbidden in ("save_to_drive", "save_drive_dir", "save_drive_path", "drive_only", "drive_path"):
                        if forbidden in payload:
                            self._send_json(400, {"error": {"message": f"Field {forbidden!r} is not allowed on /v1/chat/completions"}})
                            return
                    if not payload.get("model") or payload["model"] in served_names:
                        payload["model"] = model_repo
                    payload.setdefault("modalities", ["image"])
                    with infer_lock:
                        code, obj = _vllm_request("/chat/completions", payload, timeout=900)
                    self._send_json(code, obj)
                except ValueError as exc:
                    self._send_json(400, {"error": {"message": str(exc)}})
                except Exception as exc:
                    self._send_json(502, {"error": {"message": str(exc)}})
                return

            self._send_json(404, {"error": "Not found"})

    return ThreadingHTTPServer((host, port), Handler)


def main():
    host = os.environ.get("CT_MING_LAYER_HOST", "127.0.0.1")
    port = _env_int("CT_SERVICE_PORT", 8000)
    srv = create_server(host, port)
    sys.stderr.write(f"[ming-layer] listening on {host}:{port}\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
