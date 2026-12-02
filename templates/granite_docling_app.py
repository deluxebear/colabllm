"""Granite Docling V2 HTTP/SSE Server, DocLang Parser, Exporter & vLLM Proxy."""
from __future__ import annotations

import base64
from collections import OrderedDict
import html as html_mod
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
import zlib

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from granite_docling_ui import make_csp, render_granite_docling_ui

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
SUPPORTED_DOC_EXTS = SUPPORTED_IMAGE_EXTS | {".pdf"}
HISTORY_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
SESSION_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
DATA_URI_RE = re.compile(r"^data:([^;,]+)?;base64,(.+)$", re.DOTALL | re.IGNORECASE)

VALID_TASKS = ("ocr", "table", "formula", "picture", "code", "layout", "detailed")
PRESETS: dict[str, dict] = {
    "full": {"label": "全文 DocLang", "prompt": "<doclang>", "tasks": []},
    "detailed": {"label": "图文详述", "prompt": "<doclang> [<detailed>]", "tasks": ["detailed"]},
    "tables": {"label": "仅表格", "prompt": "<doclang> [<table>]", "tasks": ["table"]},
    "formulas": {"label": "仅公式", "prompt": "<doclang> [<formula>]", "tasks": ["formula"]},
    "code": {"label": "仅代码", "prompt": "<doclang> [<code>]", "tasks": ["code"]},
    "pictures": {"label": "仅图片详述", "prompt": "<doclang> [<picture>, <detailed>]", "tasks": ["picture", "detailed"]},
    "ocr-layout": {"label": "纯文本+框", "prompt": "<doclang> [<ocr>, <layout>]", "tasks": ["ocr", "layout"]},
    "ocr": {"label": "纯文本", "prompt": "<doclang> [<ocr>]", "tasks": ["ocr"]},
}

DEFAULT_MAX_TOKENS = 16384
MAX_TOKENS_CAP = 32768
MAX_BODY_BYTES = 64 * 1024 * 1024
MAX_PDF_PAGES = 50
DEFAULT_DPI = 144

BLOCK_TAGS = (
    "heading",
    "text",
    "table",
    "formula",
    "code",
    "picture",
    "chart",
    "list",
    "caption",
    "footnote",
    "page_header",
    "page_footer",
    "form",
    "key_value",
    "handwriting",
    "watermark",
    "document_index",
    "title",
    "section_header",
)

LOC_RE = re.compile(r'<location\s+value="(\d+)"\s*/>')
CDATA_RE = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.DOTALL)
TAG_STRIP_RE = re.compile(r"<[^>]+>")

_LATEX_SYMBOLS = {
    "alpha": "\u03b1", "beta": "\u03b2", "gamma": "\u03b3", "delta": "\u03b4",
    "epsilon": "\u03b5", "varepsilon": "\u03b5", "zeta": "\u03b6", "eta": "\u03b7",
    "theta": "\u03b8", "vartheta": "\u03d1", "iota": "\u03b9", "kappa": "\u03ba",
    "lambda": "\u03bb", "mu": "\u03bc", "nu": "\u03bd", "xi": "\u03be",
    "pi": "\u03c0", "rho": "\u03c1", "sigma": "\u03c3", "tau": "\u03c4",
    "upsilon": "\u03c5", "phi": "\u03c6", "varphi": "\u03c6", "chi": "\u03c7",
    "psi": "\u03c8", "omega": "\u03c9",
    "Gamma": "\u0393", "Delta": "\u0394", "Theta": "\u0398", "Lambda": "\u039b",
    "Xi": "\u039e", "Pi": "\u03a0", "Sigma": "\u03a3", "Phi": "\u03a6",
    "Psi": "\u03a8", "Omega": "\u03a9",
    "cdot": "\u00b7", "times": "\u00d7", "div": "\u00f7", "pm": "\u00b1", "mp": "\u2213",
    "approx": "\u2248", "sim": "\u223c", "equiv": "\u2261", "le": "\u2264", "leq": "\u2264",
    "ge": "\u2265", "geq": "\u2265", "ne": "\u2260", "neq": "\u2260", "to": "\u2192",
    "rightarrow": "\u2192", "leftarrow": "\u2190", "Rightarrow": "\u21d2",
    "infty": "\u221e", "partial": "\u2202", "nabla": "\u2207", "forall": "\u2200",
    "exists": "\u2203", "in": "\u2208", "notin": "\u2209", "subset": "\u2282",
    "subseteq": "\u2286", "cup": "\u222a", "cap": "\u2229", "sum": "\u2211",
    "prod": "\u220f", "int": "\u222b", "oint": "\u222e", "ldots": "\u2026",
    "cdots": "\u22ef", "dots": "\u2026", "star": "\u22c6", "ast": "\u2217",
    "prime": "\u2032", "deg": "\u00b0", "quad": " ", "qquad": "  ", ",": " ", ";": " ",
}
_LATEX_FUNCS = ("ln", "log", "exp", "sin", "cos", "tan", "sec", "csc", "cot", "lim", "sup", "inf", "max", "min", "det", "arg", "dim", "ker")
_LATEX_OPS = set("+-=<>*/(),[]|:")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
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


def strip_doclang_eos(text: str) -> str:
    """Remove special role/EOS wrappers around generated DocLang output."""
    cleaned = (text or "").strip()
    for suffix in ("<|end_of_text|>", "<|eos|>", "</s>"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip()
    return cleaned


def normalize_doclang_prompt(
    *,
    prompt: str | None = None,
    tasks: list[str] | tuple[str, ...] | str | None = None,
    preset: str | None = None,
) -> str:
    """Validate and normalize a Granite Docling V2 prompt to ``<doclang>`` or ``<doclang> [<t1>, ...]``."""
    if tasks:
        if isinstance(tasks, str):
            raw_list = [p.strip() for p in re.split(r"[\s,;]+", tasks) if p.strip()]
        else:
            raw_list = [str(p).strip() for p in tasks if str(p).strip()]
        normalized_tasks = []
        for item in raw_list:
            t = item.strip("<>[] \t\r\n").lower()
            if t not in VALID_TASKS:
                raise ValueError(f"不支持的 DocLang 任务 {item!r}；可选: {', '.join(VALID_TASKS)}")
            if t not in normalized_tasks:
                normalized_tasks.append(t)
        if not normalized_tasks:
            return "<doclang>"
        return "<doclang> [" + ", ".join(f"<{t}>" for t in normalized_tasks) + "]"

    if prompt is not None and prompt.strip():
        p = prompt.strip()
        if p == "<doclang>":
            return "<doclang>"
        m = re.fullmatch(r"<doclang>\s*\[(.*)\]", p)
        if not m:
            raise ValueError("Granite Docling V2 仅支持 '<doclang>' 或 '<doclang> [<task1>, <task2>]' 格式提示词")
        inner = m.group(1).strip()
        if not inner:
            return "<doclang>"
        parts = [seg.strip() for seg in inner.split(",") if seg.strip()]
        normalized_tasks = []
        for part in parts:
            tm = re.fullmatch(r"<([a-z_]+)>", part)
            if not tm:
                raise ValueError(f"任务令牌必须形如 <task>: {part!r}")
            t = tm.group(1)
            if t not in VALID_TASKS:
                raise ValueError(f"不支持的 DocLang 任务 <{t}>；可选: {', '.join(VALID_TASKS)}")
            if t not in normalized_tasks:
                normalized_tasks.append(t)
        return "<doclang> [" + ", ".join(f"<{t}>" for t in normalized_tasks) + "]"

    if preset and preset.strip():
        key = preset.strip().lower()
        if key in PRESETS:
            return PRESETS[key]["prompt"]
        if key != "custom":
            raise ValueError(f"未知预设: {preset!r}")

    return "<doclang>"


def parse_page_range(spec: str | None, total_pages: int) -> list[int]:
    """Parse 1-based page specification like '1-3,5' into sorted 0-based page indices."""
    if total_pages < 1:
        return []
    if not spec or not spec.strip():
        count = min(total_pages, MAX_PDF_PAGES)
        return list(range(count))
    picked: set[int] = set()
    for part in spec.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            pieces = token.split("-", 1)
            try:
                start = int(pieces[0].strip()) if pieces[0].strip() else 1
                end = int(pieces[1].strip()) if pieces[1].strip() else total_pages
            except ValueError as exc:
                raise ValueError(f"无效页码范围: {token!r}") from exc
            if start < 1 or end < start:
                raise ValueError(f"无效页码范围: {token!r}")
            for p in range(start, min(end, total_pages) + 1):
                picked.add(p - 1)
        else:
            try:
                p = int(token)
            except ValueError as exc:
                raise ValueError(f"无效页码: {token!r}") from exc
            if p < 1:
                raise ValueError(f"页码必须 >= 1: {token!r}")
            if p <= total_pages:
                picked.add(p - 1)
    ordered = sorted(picked)
    if not ordered:
        raise ValueError(f"指定页码超出文档总页数 ({total_pages})")
    if len(ordered) > MAX_PDF_PAGES:
        raise ValueError(f"单次最多处理 {MAX_PDF_PAGES} 页，请分段指定页码范围")
    return ordered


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
        payload = part[idx + len(sep) :]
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
            filename = Path(fn_m.group(1)).name or "upload"
            files.setdefault(field_name, []).append((filename, part_ctype, payload))
        else:
            fields.setdefault(field_name, []).append(payload.decode("utf-8", errors="replace"))
    return fields, files


def _clean_doclang_text(raw: str) -> str:
    """Convert inline DocLang text fragments (including CDATA) to readable plain text."""
    if not raw:
        return ""
    text = CDATA_RE.sub(lambda m: m.group(1), raw)
    text = text.replace("<br/>", "\n").replace("<br>", "\n")
    text = LOC_RE.sub("", text)
    text = re.sub(r'<layer\s+value="[^"]*"\s*/>', "", text)
    text = text.replace("<bold>", "**").replace("</bold>", "**")
    text = text.replace("<italic>", "*").replace("</italic>", "*")
    text = text.replace('<checkbox selected="true">', "[x] ").replace('<checkbox class="selected"/>', "[x] ")
    text = text.replace('<checkbox selected="false">', "[ ] ").replace('<checkbox class="unselected"/>', "[ ] ")
    text = re.sub(r"<ldiv>\s*<marker>(.*?)</marker>\s*</ldiv>", lambda m: m.group(1).strip() + " ", text, flags=re.DOTALL)
    text = TAG_STRIP_RE.sub("", text)
    text = html_mod.unescape(text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln != "") if len(lines) > 1 else (lines[0] if lines else "")


def parse_otsl_table(otsl_xml: str) -> dict:
    """Parse OTSL cell stream (``<ched/>``, ``<fcel/>``, ``<ecel/>``, ``<lcel/>``, ``<ucel/>``, ``<xcel/>``, ``<nl/>``)."""
    body = re.sub(r"^.*?<otsl[^>]*>", "", otsl_xml or "", flags=re.DOTALL)
    body = re.sub(r"</otsl>.*$", "", body, flags=re.DOTALL)
    tokens = re.split(r"(<(?:ched|fcel|ecel|lcel|ucel|xcel|nl)\s*/>)", body)

    grid: list[list[dict]] = []
    cur_row: list[dict] = []
    cur_cell: dict | None = None

    def _flush_cell():
        nonlocal cur_cell
        if cur_cell is not None:
            cur_cell["text"] = _clean_doclang_text(cur_cell.pop("_raw"))
            cur_row.append(cur_cell)
            cur_cell = None

    def _flush_row():
        nonlocal cur_row
        _flush_cell()
        if cur_row:
            grid.append(cur_row)
            cur_row = []

    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("<") and tok.endswith("/>"):
            tag = tok[1:-2].strip()
            if tag == "nl":
                _flush_row()
                continue
            _flush_cell()
            if tag in ("ched", "fcel", "ecel"):
                cur_cell = {"header": tag == "ched", "colspan": 1, "rowspan": 1, "_raw": ""}
            elif tag == "lcel":
                if cur_row:
                    cur_row[-1]["colspan"] += 1
                cur_cell = None
            elif tag in ("ucel", "xcel"):
                col_idx = len(cur_row)
                if grid and col_idx < len(grid[-1]):
                    r = len(grid) - 1
                    while r >= 0 and col_idx < len(grid[r]) and grid[r][col_idx].get("_merged"):
                        r -= 1
                    if r >= 0 and col_idx < len(grid[r]):
                        grid[r][col_idx]["rowspan"] += 1
                cur_row.append({"_merged": True, "header": False, "colspan": 1, "rowspan": 1, "text": ""})
                cur_cell = None
        else:
            if cur_cell is not None:
                cur_cell["_raw"] += tok
    _flush_row()

    rows = [[c for c in r if not c.get("_merged")] for r in grid if r]
    md_lines: list[str] = []
    if rows:
        width = max(sum(c["colspan"] for c in r) for r in rows) or 1
        flat_rows: list[list[str]] = []
        for r in rows:
            vals: list[str] = []
            for c in r:
                txt = c["text"].replace("|", "\\|").replace("\n", " ")
                vals.append(txt)
                for _ in range(c["colspan"] - 1):
                    vals.append("")
            while len(vals) < width:
                vals.append("")
            flat_rows.append(vals[:width])
        md_lines.append("| " + " | ".join(flat_rows[0]) + " |")
        md_lines.append("| " + " | ".join(["---"] * width) + " |")
        for fr in flat_rows[1:]:
            md_lines.append("| " + " | ".join(fr) + " |")

    return {"rows": rows, "markdown": "\n".join(md_lines)}


def _normalize_category(tag: str) -> str:
    low = tag.lower()
    if low in ("heading", "title", "section_header"):
        return "heading"
    if low in ("table", "otsl"):
        return "table"
    if low in ("picture", "chart"):
        return "picture"
    if low in ("form", "key_value"):
        return "form"
    if low in ("text", "formula", "code", "list", "caption", "footnote", "page_header", "page_footer", "handwriting"):
        return low
    return "other"


def _parse_attrs(attr_str: str) -> dict:
    attrs: dict[str, str] = {}
    for m in re.finditer(r'([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*"([^"]*)"', attr_str or ""):
        attrs[m.group(1)] = m.group(2)
    return attrs


def parse_doclang_elements(doclang: str) -> list[dict]:
    """Extract ordered layout elements from complete or streaming partial DocLang XML."""
    text = strip_doclang_eos(doclang)
    text = re.sub(r"^.*?<doclang(?:\s+[^>]*)?>", "", text, flags=re.DOTALL)
    text = re.sub(r"</doclang>\s*$", "", text, flags=re.DOTALL)
    if not text.strip():
        return []

    tag_alt = "|".join(BLOCK_TAGS)
    open_re = re.compile(rf"<({tag_alt})((?:\s+[^>]*)?)>")
    elements: list[dict] = []
    pos = 0
    n = len(text)

    while pos < n:
        m = open_re.search(text, pos)
        if not m:
            break
        tag = m.group(1)
        attr_str = m.group(2) or ""
        inner_start = m.end()

        depth = 1
        scan = inner_start
        close_start = -1
        close_end = -1
        pair_re = re.compile(rf"<(/?){re.escape(tag)}(?:\s+[^>]*)?>")
        while depth > 0:
            pm = pair_re.search(text, scan)
            if not pm:
                break
            if pm.group(1) == "/":
                depth -= 1
                if depth == 0:
                    close_start = pm.start()
                    close_end = pm.end()
                    break
            else:
                if not pm.group(0).endswith("/>"):
                    depth += 1
            scan = pm.end()

        closed = close_start >= 0
        inner = text[inner_start:close_start] if closed else text[inner_start:]
        pos = close_end if closed else n

        attrs = _parse_attrs(attr_str)
        locs = [int(v) for v in LOC_RE.findall(inner[:240])]
        bbox = locs[:4] if len(locs) >= 4 else None
        is_furniture = '<layer value="furniture"/>' in inner[:120]
        if is_furniture:
            attrs["layer"] = "furniture"

        cat = _normalize_category(tag)
        caption = ""
        description = ""
        table_data = None

        cap_m = re.search(r"<caption>(.*?)</caption>", inner, re.DOTALL)
        if cap_m:
            caption = _clean_doclang_text(cap_m.group(1))
        desc_m = re.search(r"<description>(.*?)</description>", inner, re.DOTALL)
        if desc_m:
            description = _clean_doclang_text(desc_m.group(1))

        if cat == "table":
            otsl_m = re.search(r"<otsl>(.*?)(?:</otsl>|$)", inner, re.DOTALL)
            if otsl_m:
                table_data = parse_otsl_table(otsl_m.group(0))
                content = table_data["markdown"]
            else:
                content = _clean_doclang_text(inner)
        elif cat == "code":
            raw_code = CDATA_RE.sub(lambda cm: cm.group(1), inner)
            raw_code = LOC_RE.sub("", raw_code)
            raw_code = re.sub(r"<caption>.*?</caption>", "", raw_code, flags=re.DOTALL)
            raw_code = TAG_STRIP_RE.sub("", raw_code)
            content = html_mod.unescape(raw_code).strip("\r\n")
        elif cat == "list":
            item_lines: list[str] = []
            ordered = attrs.get("ordered") == "true"
            cleaned_list = re.sub(r"<ldiv>\s*<marker>(.*?)</marker>\s*</ldiv>", r"\n\1 ", inner, flags=re.DOTALL)
            for idx_lt, lt in enumerate(re.findall(r"<list_text>(.*?)</list_text>", cleaned_list, re.DOTALL), 1):
                txt_lt = _clean_doclang_text(lt)
                prefix = f"{idx_lt}. " if ordered else "- "
                item_lines.append(prefix + txt_lt)
            content = "\n".join(item_lines) if item_lines else _clean_doclang_text(inner)
        else:
            stripped = re.sub(r"<caption>.*?</caption>", "", inner, flags=re.DOTALL)
            stripped = re.sub(r"<description>.*?</description>", "", stripped, flags=re.DOTALL)
            content = _clean_doclang_text(stripped)

        elements.append(
            {
                "index": len(elements) + 1,
                "category": cat,
                "tag": tag,
                "attrs": attrs,
                "bbox": bbox,
                "content": content,
                "caption": caption,
                "description": description,
                "table": table_data,
                "closed": closed,
            }
        )

    return elements


def _encode_png_rgb(width: int, height: int, rows_bytes: bytes, *, color_type: int = 2) -> bytes:
    """Encode raw scanlines (already prefixed with filter bytes) into a valid PNG."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    idat = zlib.compress(rows_bytes, level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _crop_png_stdlib(png_bytes: bytes, bbox: list[int], pad_px: int = 2) -> bytes | None:
    """Crop an 8-bit RGB/RGBA PNG in pure stdlib using 512x512 DocLang coordinates."""
    if not png_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    pos = 8
    n = len(png_bytes)
    width = height = bit_depth = color_type = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= n:
        length, ctype = struct.unpack(">I4s", png_bytes[pos : pos + 8])
        data_start = pos + 8
        data_end = data_start + length
        if data_end + 4 > n:
            return None
        cdata = png_bytes[data_start:data_end]
        if ctype == b"IHDR" and len(cdata) == 13:
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", cdata)
            if interlace != 0 or bit_depth != 8 or color_type not in (2, 6):
                return None
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break
        pos = data_end + 4

    if not width or not height or not idat_parts:
        return None
    bpp = 3 if color_type == 2 else 4
    stride = width * bpp
    raw = zlib.decompress(b"".join(idat_parts))
    if len(raw) < (stride + 1) * height:
        return None

    # Reconstruct unfiltered pixel rows
    prev_row = bytearray(stride)
    rows: list[bytearray] = []
    offset = 0
    for _y in range(height):
        filt = raw[offset]
        offset += 1
        src = raw[offset : offset + stride]
        offset += stride
        cur = bytearray(stride)
        if filt == 0:
            cur[:] = src
        elif filt == 1:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + left) & 0xFF
        elif filt == 2:
            for i in range(stride):
                cur[i] = (src[i] + prev_row[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (src[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev_row[i]
                c = prev_row[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (src[i] + pr) & 0xFF
        else:
            return None
        rows.append(cur)
        prev_row = cur

    x0 = max(0, int(bbox[0] * width / 512.0) - pad_px)
    y0 = max(0, int(bbox[1] * height / 512.0) - pad_px)
    x1 = min(width, max(x0 + 1, int(bbox[2] * width / 512.0 + 0.999) + pad_px))
    y1 = min(height, max(y0 + 1, int(bbox[3] * height / 512.0 + 0.999) + pad_px))
    crop_w = x1 - x0
    crop_h = y1 - y0
    out_rows = bytearray()
    s0, s1 = x0 * bpp, x1 * bpp
    for ry in range(y0, y1):
        out_rows.append(0)
        out_rows.extend(rows[ry][s0:s1])
    return _encode_png_rgb(crop_w, crop_h, bytes(out_rows), color_type=color_type)


def crop_page_region(png_bytes: bytes, bbox: list[int] | None, *, pad_px: int = 2) -> bytes | None:
    """Crop a 512x512 DocLang bounding box out of page PNG bytes (PIL primary, pure-stdlib fallback)."""
    if not png_bytes or not bbox or len(bbox) != 4:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(png_bytes)) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            x0 = max(0, int(bbox[0] * w / 512.0) - pad_px)
            y0 = max(0, int(bbox[1] * h / 512.0) - pad_px)
            x1 = min(w, max(x0 + 1, int(bbox[2] * w / 512.0 + 0.999) + pad_px))
            y1 = min(h, max(y0 + 1, int(bbox[3] * h / 512.0 + 0.999) + pad_px))
            cropped = rgb.crop((x0, y0, x1, y1))
            buf = io.BytesIO()
            cropped.save(buf, format="PNG")
            return buf.getvalue()
    except ImportError:
        return _crop_png_stdlib(png_bytes, bbox, pad_px=pad_px)
    except Exception:
        return None


def _latex_stdlib_tokens(src: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "\\":
            i += 1
            if i >= n:
                break
            if src[i].isalpha():
                j = i
                while j < n and src[j].isalpha():
                    j += 1
                tokens.append("\\" + src[i:j])
                i = j
            else:
                tokens.append("\\" + src[i])
                i += 1
        elif ch.isdigit() or ch == ".":
            j = i
            while j < n and (src[j].isdigit() or src[j] == "."):
                j += 1
            tokens.append(src[i:j])
            i = j
        else:
            tokens.append(ch)
            i += 1
    return tokens


def _latex_to_mathml_stdlib(latex: str, *, display: bool = True) -> str:
    tokens = _latex_stdlib_tokens(latex or "")

    def read_group(idx: int) -> tuple[str, int]:
        if idx >= len(tokens):
            return ("<mi></mi>", idx)
        tok = tokens[idx]
        if tok == "{":
            idx += 1
            inner: list[str] = []
            while idx < len(tokens) and tokens[idx] != "}":
                node, idx = parse_atom_with_scripts(idx)
                inner.append(node)
            if idx < len(tokens) and tokens[idx] == "}":
                idx += 1
            return (f"<mrow>{''.join(inner)}</mrow>" if len(inner) != 1 else inner[0], idx)
        if tok == "\\left":
            delim = tokens[idx + 1] if idx + 1 < len(tokens) else "("
            idx += 2
            inner = []
            while idx < len(tokens) and tokens[idx] != "\\right":
                node, idx = parse_atom_with_scripts(idx)
                inner.append(node)
            rdelim = ")"
            if idx < len(tokens) and tokens[idx] == "\\right":
                rdelim = tokens[idx + 1] if idx + 1 < len(tokens) else ")"
                idx += 2
            d1 = html_mod.escape(delim.lstrip("\\")) if delim != "." else ""
            d2 = html_mod.escape(rdelim.lstrip("\\")) if rdelim != "." else ""
            return (
                f"<mrow><mo>{d1}</mo>{''.join(inner)}<mo>{d2}</mo></mrow>",
                idx,
            )
        if tok in ("\\frac", "\\dfrac", "\\tfrac"):
            num, idx = read_group(idx + 1)
            den, idx = read_group(idx)
            return (f"<mfrac>{num}{den}</mfrac>", idx)
        if tok == "\\sqrt":
            idx += 1
            if idx < len(tokens) and tokens[idx] == "[":
                idx += 1
                root_parts = []
                while idx < len(tokens) and tokens[idx] != "]":
                    node, idx = parse_atom_with_scripts(idx)
                    root_parts.append(node)
                if idx < len(tokens) and tokens[idx] == "]":
                    idx += 1
                base, idx = read_group(idx)
                return (f"<mroot>{base}<mrow>{''.join(root_parts)}</mrow></mroot>", idx)
            base, idx = read_group(idx)
            return (f"<msqrt>{base}</msqrt>", idx)
        if tok in ("\\text", "\\mathrm", "\\mathbf", "\\mathit", "\\operatorname"):
            idx += 1
            if idx < len(tokens) and tokens[idx] == "{":
                idx += 1
                words = []
                depth = 1
                while idx < len(tokens) and depth > 0:
                    t = tokens[idx]
                    idx += 1
                    if t == "{":
                        depth += 1
                    elif t == "}":
                        depth -= 1
                    else:
                        words.append(t)
                tag = "mi" if tok == "\\operatorname" else "mtext"
                return (f"<{tag}>{html_mod.escape(' '.join(words))}</{tag}>", idx)
            return ("<mtext></mtext>", idx)
        if tok.startswith("\\"):
            name = tok[1:]
            if name in _LATEX_SYMBOLS:
                sym = _LATEX_SYMBOLS[name]
                tag = "mo" if name in ("cdot", "times", "div", "pm", "mp", "approx", "sim", "equiv", "le", "leq", "ge", "geq", "ne", "neq", "to", "rightarrow", "leftarrow", "Rightarrow", "sum", "prod", "int", "oint") else "mi"
                return (f"<{tag}>{html_mod.escape(sym)}</{tag}>", idx + 1)
            if name in _LATEX_FUNCS:
                return (f"<mi>{html_mod.escape(name)}</mi><mo>\u2061</mo>", idx + 1)
            if name in ("{", "}", "%", "$", "&", "_"):
                return (f"<mo>{html_mod.escape(name)}</mo>", idx + 1)
            return (f"<mi>{html_mod.escape(name)}</mi>", idx + 1)
        if tok[0].isdigit():
            return (f"<mn>{html_mod.escape(tok)}</mn>", idx + 1)
        if tok in _LATEX_OPS:
            return (f"<mo>{html_mod.escape(tok)}</mo>", idx + 1)
        return (f"<mi>{html_mod.escape(tok)}</mi>", idx + 1)

    def parse_atom_with_scripts(idx: int) -> tuple[str, int]:
        base, idx = read_group(idx)
        sub = sup = None
        while idx < len(tokens) and tokens[idx] in ("_", "^"):
            op = tokens[idx]
            arg, idx = read_group(idx + 1)
            if op == "_":
                sub = arg
            else:
                sup = arg
        if sub is not None and sup is not None:
            return (f"<msubsup>{base}{sub}{sup}</msubsup>", idx)
        if sub is not None:
            return (f"<msub>{base}{sub}</msub>", idx)
        if sup is not None:
            return (f"<msup>{base}{sup}</msup>", idx)
        return (base, idx)

    items: list[str] = []
    cursor = 0
    while cursor < len(tokens):
        node, cursor = parse_atom_with_scripts(cursor)
        items.append(node)
    disp = "block" if display else "inline"
    return f'<math xmlns="http://www.w3.org/1998/Math/MathML" display="{disp}"><mrow>{"".join(items)}</mrow></math>'


def latex_to_mathml(latex: str, *, display: bool = True) -> str:
    """Convert LaTeX math to native MathML (uses ``latex2mathml`` when installed, stdlib fallback otherwise)."""
    cleaned = (latex or "").strip()
    if cleaned.startswith("$$") and cleaned.endswith("$$") and len(cleaned) >= 4:
        cleaned = cleaned[2:-2].strip()
    elif cleaned.startswith("$") and cleaned.endswith("$") and len(cleaned) >= 2:
        cleaned = cleaned[1:-1].strip()
    if not cleaned:
        return ""
    try:
        from latex2mathml.converter import convert as _l2m_convert

        out = _l2m_convert(cleaned)
        if display and 'display="block"' not in out:
            out = out.replace("<math ", '<math display="block" ', 1)
        elif not display and 'display="inline"' not in out:
            out = out.replace("<math ", '<math display="inline" ', 1)
        return out
    except Exception:
        return _latex_to_mathml_stdlib(cleaned, display=display)


def _replace_inline_math_html(raw_text: str) -> str:
    """Escape prose while turning inline ``$...$``, ``**bold**``, and ``*italic*`` spans into HTML/MathML."""
    pattern = re.compile(r"\\\((.+?)\\\)|\$([^$\n]+?)\$|\*\*([^*]+?)\*\*|\*([^*]+?)\*")
    out: list[str] = []
    pos = 0
    for m in pattern.finditer(raw_text or ""):
        if m.start() > pos:
            out.append(html_mod.escape(raw_text[pos : m.start()]))
        if m.group(1) is not None or m.group(2) is not None:
            expr = (m.group(1) if m.group(1) is not None else m.group(2)) or ""
            out.append(latex_to_mathml(expr, display=False))
        elif m.group(3) is not None:
            out.append(f"<strong>{html_mod.escape(m.group(3))}</strong>")
        elif m.group(4) is not None:
            out.append(f"<em>{html_mod.escape(m.group(4))}</em>")
        pos = m.end()
    if pos < len(raw_text or ""):
        out.append(html_mod.escape(raw_text[pos:]))
    return "".join(out)


def elements_to_markdown(elements: list[dict], *, crop_url_for=None) -> str:
    """Render parsed DocLang elements into clean Markdown with optional embedded cropped figure URLs."""
    blocks: list[str] = []
    for item in elements:
        cat = item.get("category")
        content = (item.get("content") or "").strip()
        caption = (item.get("caption") or "").strip()
        description = (item.get("description") or "").strip()
        if cat == "heading":
            lvl = 1
            try:
                lvl = max(1, min(6, int((item.get("attrs") or {}).get("level") or 2)))
            except ValueError:
                lvl = 2
            if content:
                blocks.append("#" * lvl + " " + content)
        elif cat == "formula":
            if content:
                blocks.append("$$\n" + content + "\n$$")
        elif cat == "code":
            lang = (item.get("attrs") or {}).get("class") or ""
            blocks.append(f"```{lang}\n{content}\n```")
        elif cat == "table":
            parts = []
            if caption:
                parts.append(f"*{caption}*")
            tbl_md = ((item.get("table") or {}).get("markdown") or content).strip()
            if tbl_md:
                parts.append(tbl_md)
            if parts:
                blocks.append("\n\n".join(parts))
        elif cat == "picture":
            alt = caption or f"Figure {item.get('index', 1)}"
            target_url = item.get("crop_url") or (crop_url_for(item) if crop_url_for else f"figure-{item.get('index', 1)}")
            lines = [f"![{alt}]({target_url})"]
            if caption:
                lines.append(f"*{caption}*")
            if description:
                lines.append(f"> {description}")
            if content and content not in (caption, description):
                lines.append(content)
            blocks.append("\n\n".join(lines))
        elif cat in ("page_header", "page_footer"):
            if content:
                blocks.append(f"<!-- {cat}: {content} -->")
        else:
            if content:
                blocks.append(content)
    return "\n\n".join(blocks).strip()


_HTML_PREVIEW_CSS = """
:root { color-scheme: light dark; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif; }
body { margin: 0; padding: 24px 28px; line-height: 1.65; color: #161b18; background: #ffffff; max-width: 880px; }
@media (prefers-color-scheme: dark) {
  body { color: #eef2ee; background: #141917; }
  blockquote, pre, .formula-block { background: #1d2421 !important; border-color: #2f3a35 !important; }
  th { background: #202824 !important; }
  td, th { border-color: #2f3a35 !important; }
  figure { background: #1a211e !important; border-color: #2f3a35 !important; }
}
h1, h2, h3, h4, h5, h6 { margin: 1.2em 0 0.5em; line-height: 1.3; }
h1 { font-size: 1.5rem; border-bottom: 2px solid #1d4ed8; padding-bottom: 6px; }
p { margin: 0.7em 0; }
.formula-block { margin: 14px 0; padding: 12px 16px; background: #f5f7f4; border: 1px solid #d5dcd5; border-radius: 6px; overflow-x: auto; text-align: center; }
pre { margin: 12px 0; padding: 12px 14px; background: #f5f7f4; border: 1px solid #d5dcd5; border-radius: 6px; overflow-x: auto; font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 0.875rem; }
table { width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 0.9rem; }
th, td { border: 1px solid #cfd6cf; padding: 7px 10px; text-align: left; vertical-align: top; }
th { background: #eef1ec; font-weight: 600; }
.table-caption { font-size: 0.875rem; font-weight: 600; color: #4e5953; margin: 12px 0 4px; }
figure { margin: 16px 0; padding: 12px; border: 1px solid #d5dcd5; border-radius: 8px; background: #fafbf9; text-align: center; }
figure img { max-width: 100%; height: auto; border-radius: 4px; border: 1px solid #cfd6cf; background: #ffffff; }
figcaption { margin-top: 8px; font-size: 0.875rem; color: #4e5953; text-align: left; }
.figure-desc { margin-top: 6px; font-size: 0.85rem; color: #4e5953; border-left: 3px solid #1d4ed8; padding-left: 10px; text-align: left; }
.page-meta { font-size: 0.8rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; border-bottom: 1px dashed #cfd6cf; padding-bottom: 4px; margin-bottom: 14px; }
section + section { margin-top: 32px; padding-top: 24px; border-top: 2px solid #cfd6cf; }
"""


def _elements_to_html(pages_elements: list[list[dict]], raw_crops_by_page: list[dict[int, bytes]] | None = None) -> str:
    parts = [
        "<!doctype html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Granite Docling Export</title>",
        f"<style>{_HTML_PREVIEW_CSS}</style>",
        "</head>",
        "<body>",
    ]
    for p_idx, elems in enumerate(pages_elements):
        crops = raw_crops_by_page[p_idx] if raw_crops_by_page and p_idx < len(raw_crops_by_page) else {}
        parts.append(f'<section data-page="{p_idx + 1}">')
        parts.append(f'<div class="page-meta">Page {p_idx + 1}</div>')
        for item in elems:
            cat = item.get("category")
            raw_content = item.get("content") or ""
            caption = item.get("caption") or ""
            desc = item.get("description") or ""
            if cat == "heading":
                lvl = max(1, min(6, int((item.get("attrs") or {}).get("level") or 2)))
                parts.append(f"<h{lvl}>{_replace_inline_math_html(raw_content)}</h{lvl}>")
            elif cat == "formula":
                parts.append(f'<div class="formula-block">{latex_to_mathml(raw_content, display=True)}</div>')
            elif cat == "code":
                lang = html_mod.escape((item.get("attrs") or {}).get("class") or "")
                cls = f' class="language-{lang}"' if lang else ""
                parts.append(f"<pre><code{cls}>{html_mod.escape(raw_content)}</code></pre>")
            elif cat == "table":
                if caption:
                    parts.append(f'<p class="table-caption">{_replace_inline_math_html(caption)}</p>')
                if (item.get("table") or {}).get("rows"):
                    parts.append("<table>")
                    for row in item["table"]["rows"]:
                        parts.append("<tr>")
                        for cell in row:
                            tname = "th" if cell.get("header") else "td"
                            attrs = ""
                            if cell.get("colspan", 1) > 1:
                                attrs += f' colspan="{int(cell["colspan"])}"'
                            if cell.get("rowspan", 1) > 1:
                                attrs += f' rowspan="{int(cell["rowspan"])}"'
                            parts.append(f"<{tname}{attrs}>{_replace_inline_math_html(cell.get('text') or '')}</{tname}>")
                        parts.append("</tr>")
                    parts.append("</table>")
                elif raw_content:
                    parts.append(f"<p>{_replace_inline_math_html(raw_content)}</p>")
            elif cat == "picture":
                crop_png = crops.get(item.get("index"))
                parts.append("<figure>")
                if crop_png:
                    b64 = base64.b64encode(crop_png).decode("ascii")
                    alt = html_mod.escape(caption or f"Figure {item.get('index', 1)}")
                    parts.append(f'<img src="data:image/png;base64,{b64}" alt="{alt}">')
                if caption:
                    parts.append(f"<figcaption>{_replace_inline_math_html(caption)}</figcaption>")
                if desc:
                    parts.append(f'<div class="figure-desc">{_replace_inline_math_html(desc)}</div>')
                parts.append("</figure>")
            elif cat in ("page_header", "page_footer"):
                if raw_content:
                    parts.append(f'<p class="page-meta">{html_mod.escape(raw_content)}</p>')
            elif cat == "list":
                ordered = (item.get("attrs") or {}).get("ordered") == "true"
                ltag = "ol" if ordered else "ul"
                parts.append(f"<{ltag}>")
                for ln in raw_content.splitlines():
                    cleaned_ln = re.sub(r"^(?:\d+\.\s+|-\s+)", "", ln.strip())
                    parts.append(f"<li>{_replace_inline_math_html(cleaned_ln)}</li>")
                parts.append(f"</{ltag}>")
            elif raw_content:
                parts.append(f"<p>{_replace_inline_math_html(raw_content)}</p>")
        parts.append("</section>")
    parts.extend(["</body>", "</html>"])
    return "\n".join(parts)


def _doclang_fragment(raw: str) -> str:
    cleaned = strip_doclang_eos(raw)
    if "<doclang" not in cleaned:
        return f"<doclang>{cleaned}</doclang>"
    if not cleaned.endswith("</doclang>"):
        cleaned = cleaned + "</doclang>"
    return cleaned


def _inject_markdown_figure_urls(md_text: str, pages_elements: list[list[dict]]) -> str:
    """Replace docling-core `<!-- image -->` comments sequentially with embedded figure Markdown."""
    pictures = [el for page_elems in pages_elements for el in page_elems if el.get("category") == "picture"]
    if not pictures or "<!-- image -->" not in md_text:
        return md_text
    cursor = 0

    def _repl(_match):
        nonlocal cursor
        if cursor >= len(pictures):
            return "<!-- image -->"
        pic = pictures[cursor]
        cursor += 1
        alt = pic.get("caption") or f"Figure {pic.get('index', cursor)}"
        url = pic.get("crop_url") or f"figure-{pic.get('index', cursor)}"
        out = [f"![{alt}]({url})"]
        if pic.get("description"):
            out.append(f"> {pic['description']}")
        return "\n\n".join(out)

    return re.sub(r"<!--\s*image\s*-->", _repl, md_text)


def convert_doclang_outputs(
    pages_doclang: list[str],
    page_pngs: list[bytes] | None = None,
    *,
    crop_url_builder=None,
) -> dict:
    """Convert DocLang pages to Markdown, standalone HTML (embedded figures + MathML), JSON, and cropped PNGs."""
    combined_doclang = "\n\n".join(strip_doclang_eos(d) for d in pages_doclang if d is not None)
    parsed_pages = [parse_doclang_elements(d) for d in pages_doclang]
    raw_crops_by_page: list[dict[int, bytes]] = []

    for p_idx, elems in enumerate(parsed_pages):
        page_png = page_pngs[p_idx] if page_pngs and p_idx < len(page_pngs) else None
        crops: dict[int, bytes] = {}
        for item in elems:
            if item.get("category") == "picture" and item.get("bbox") and page_png:
                cropped = crop_page_region(page_png, item["bbox"])
                if cropped:
                    crops[item["index"]] = cropped
                if crop_url_builder is not None:
                    item["crop_url"] = crop_url_builder(p_idx + 1, item["index"])
            elif item.get("category") == "picture" and crop_url_builder is not None and page_png:
                pass
        raw_crops_by_page.append(crops)

    try:
        from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer
        from docling_core.types.doc import DoclingDocument
        from docling_core.types.doc.base import ImageRefMode
        try:
            from docling_core.types.doc.common.reference import ImageRef
        except ImportError:
            from docling_core.types.doc import ImageRef
        from PIL import Image

        deserializer = DocLangDocDeserializer()
        docs = []
        for idx, raw_page in enumerate(pages_doclang):
            doc = deserializer.deserialize_str(_doclang_fragment(raw_page))
            if page_pngs and idx < len(page_pngs) and page_pngs[idx]:
                with Image.open(io.BytesIO(page_pngs[idx])) as im:
                    rgb = im.convert("RGB")
                ref = ImageRef.from_pil(rgb, dpi=DEFAULT_DPI)
                for p in doc.pages.values():
                    p.image = ref
            docs.append(doc)
        merged = docs[0] if len(docs) == 1 else DoclingDocument.concatenate(docs=docs)
        md_out = _inject_markdown_figure_urls(merged.export_to_markdown(), parsed_pages)
        html_out = merged.export_to_html(image_mode=ImageRefMode.EMBEDDED)
        json_out = merged.export_to_dict()
        return {
            "markdown": md_out,
            "html": html_out,
            "json_doc": json_out,
            "doclang": combined_doclang,
            "exporter": "docling-core",
            "parsed_pages": parsed_pages,
            "raw_crops_by_page": raw_crops_by_page,
        }
    except Exception:
        md_pages = [elements_to_markdown(elems) for elems in parsed_pages]
        return {
            "markdown": "\n\n---\n\n".join(m for m in md_pages if m),
            "html": _elements_to_html(parsed_pages, raw_crops_by_page=raw_crops_by_page),
            "json_doc": {
                "schema": "granite-docling-fallback/v1",
                "pages": [
                    {"page": idx + 1, "elements": elems}
                    for idx, elems in enumerate(parsed_pages)
                ],
            },
            "doclang": combined_doclang,
            "exporter": "stdlib-fallback",
            "parsed_pages": parsed_pages,
            "raw_crops_by_page": raw_crops_by_page,
        }


def _stdlib_png(width: int = 512, height: int = 512) -> bytes:
    """Create a rich RGB specimen PNG with header, text lines, formula box, table, and colorful bar chart without PIL."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        # Coordinates mapped neatly to SAMPLE_DOCLANG on 512x512 grid
        for x in range(width):
            r, g, b = 252, 252, 250  # paper background
            # Page header
            if 24 <= y <= 38 and 42 <= x <= 470:
                if y in (24, 38) or (29 <= y <= 33 and (x - 42) % 9 < 6):
                    r, g, b = 71, 85, 105
            # Heading 1
            elif 52 <= y <= 67 and 38 <= x <= 320:
                r, g, b = 22, 27, 24
            # Text paragraph lines
            elif 76 <= y <= 108 and 38 <= x <= 468 and (y - 76) % 10 < 4:
                r, g, b = 55, 65, 81
            # Formula box
            elif 120 <= y <= 150 and 48 <= x <= 464:
                if y in (120, 150) or x in (48, 464):
                    r, g, b = 124, 58, 237
                elif 131 <= y <= 139 and 110 <= x <= 400 and (x % 14 < 10):
                    r, g, b = 67, 56, 202
                else:
                    r, g, b = 248, 246, 255
            # Table box
            elif 170 <= y <= 270 and 38 <= x <= 472:
                if 170 <= y <= 194:
                    r, g, b = 226, 232, 240
                if y in (170, 194, 219, 244, 270) or x in (38, 220, 310, 395, 472):
                    r, g, b = 100, 116, 139
            # Figure / Chart block (y: 282..408) -> colorful bars + axes
            elif 284 <= y <= 406 and 38 <= x <= 472:
                r, g, b = 248, 250, 252
                if y in (284, 406) or x in (38, 472):
                    r, g, b = 148, 163, 184
                elif (x in (76, 77) and 298 <= y <= 386) or (y in (385, 386) and 76 <= x <= 445):
                    r, g, b = 51, 65, 85
                elif 308 <= y <= 384 and 104 <= x <= 160:
                    r, g, b = 29, 78, 216  # cobalt bar
                elif 318 <= y <= 384 and 194 <= x <= 250:
                    r, g, b = 5, 150, 105  # emerald bar
                elif 332 <= y <= 384 and 284 <= x <= 340:
                    r, g, b = 217, 119, 6  # amber bar
                elif 348 <= y <= 384 and 374 <= x <= 430:
                    r, g, b = 124, 58, 237  # violet bar
            # Code block
            elif 422 <= y <= 464 and 38 <= x <= 472:
                if y in (422, 464) or x in (38, 472):
                    r, g, b = 148, 163, 184
                elif 434 <= y <= 452 and 54 <= x <= 420 and ((y - 434) % 9 < 4):
                    r, g, b = 15, 23, 42
                else:
                    r, g, b = 241, 245, 249
            rows.extend((r, g, b))

    return _encode_png_rgb(width, height, bytes(rows), color_type=2)


def build_specimen_png() -> bytes:
    """Render a crisp single-page scientific specimen PNG (uses PIL when available, stdlib fallback otherwise)."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return _stdlib_png(512, 512)

    w, h = 840, 1080
    img = Image.new("RGB", (w, h), "#ffffff")
    draw = ImageDraw.Draw(img)

    draw.rectangle((48, 44, w - 48, 72), fill="#f1f5f9", outline="#cbd5e1")
    draw.text((64, 52), "Granite Docling V2  |  Benchmark Specimen Page 1", fill="#334155")

    draw.text((56, 108), "1. Spectral Thermal Budget & Table Synthesis", fill="#0f172a")
    draw.line((56, 134, w - 56, 134), fill="#1d4ed8", width=2)

    para1 = (
        "Phase curves probe global thermal emission across planetary longitudes.\n"
        "Using 4, 6 and 8 longitudinal slices recovers day-night contrast without\n"
        "overfitting degeneracies, achieving 95.8% page content 1-NED accuracy."
    )
    draw.multiline_text((56, 152), para1, fill="#1e293b", spacing=8)

    draw.rectangle((72, 248, w - 72, 322), fill="#f8fafc", outline="#94a3b8", width=1)
    draw.text((130, 278), "T_bright(lambda) = (h*c / (k*lambda)) / ln(1 + 2*h*c^2 / (lambda^5 * B_lambda))", fill="#312e81")

    draw.text((56, 356), "Table 1. ParseBench v2 throughput and 1-NED comparison (H100 80GB)", fill="#334155")
    tx0, ty0, tw, rh = 56, 386, w - 112, 42
    cols = [tx0, tx0 + 270, tx0 + 440, tx0 + 580, tx0 + tw]
    headers = ["Model", "Params", "1-NED (%)", "Pages/s"]
    rows_data = [
        ["Granite Docling V2 2B + MTP", "2.2B", "95.8", "10.1"],
        ["Granite Docling V2 500M + MTP", "0.54B", "94.0", "18.5"],
        ["Granite-Docling 258M", "0.26B", "76.7", "12.9"],
    ]
    draw.rectangle((tx0, ty0, tx0 + tw, ty0 + rh), fill="#e2e8f0", outline="#64748b")
    for ci, label in enumerate(headers):
        draw.text((cols[ci] + 10, ty0 + 13), label, fill="#0f172a")
    for ri, rvals in enumerate(rows_data, 1):
        ry = ty0 + ri * rh
        draw.rectangle((tx0, ry, tx0 + tw, ry + rh), outline="#94a3b8")
        for ci, val in enumerate(rvals):
            draw.text((cols[ci] + 10, ry + 13), val, fill="#1e293b")
    for cx in cols:
        draw.line((cx, ty0, cx, ty0 + (len(rows_data) + 1) * rh), fill="#94a3b8")

    # Picture block (chart with bars + curve)
    draw.rectangle((56, 592, w - 56, 860), fill="#f8fafc", outline="#cbd5e1", width=2)
    axes_x0, axes_y0, axes_x1, axes_y1 = 120, 628, w - 110, 815
    draw.line((axes_x0, axes_y0, axes_x0, axes_y1), fill="#334155", width=2)
    draw.line((axes_x0, axes_y1, axes_x1, axes_y1), fill="#334155", width=2)
    bar_specs = [(160, 650, "#1d4ed8"), (300, 670, "#059669"), (440, 725, "#d97706"), (580, 695, "#7c3aed")]
    for bx, by_top, color in bar_specs:
        draw.rectangle((bx, by_top, bx + 68, axes_y1 - 2), fill=color)
    draw.text((axes_x0 + 12, 825), "Figure 1. Accuracy vs throughput scaling curve with 3-token MTP decoding.", fill="#475569")

    draw.rectangle((56, 888, w - 56, 984), fill="#f1f5f9", outline="#cbd5e1")
    draw.text((72, 904), "from docling_core.transforms.deserializer.doclang import DocLangDocDeserializer", fill="#0f172a")
    draw.text((72, 932), "doc = DocLangDocDeserializer().deserialize_str(doclang_xml)", fill="#0f172a")
    draw.text((w // 2 - 20, 1020), "Page 1", fill="#64748b")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _png_dimensions(raw: bytes) -> tuple[int, int]:
    if raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) >= 24:
        w, h = struct.unpack(">II", raw[16:24])
        return int(w), int(h)
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as im:
            return im.size
    except Exception:
        return (0, 0)


def render_input_pages(
    raw_bytes: bytes,
    filename: str,
    *,
    dpi: int = DEFAULT_DPI,
    pages_spec: str | None = None,
) -> list[dict]:
    """Convert an uploaded image or PDF bytes into a list of PNG page dicts."""
    if not 72 <= dpi <= 300:
        raise ValueError("DPI 必须在 72 到 300 之间")
    ext = Path(filename or "").suffix.lower()
    is_pdf = ext == ".pdf" or raw_bytes[:5] == b"%PDF-"

    if is_pdf:
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise RuntimeError("当前环境未安装 pypdfium2，无法解析 PDF 文档") from exc
        doc = pdfium.PdfDocument(raw_bytes)
        try:
            total = len(doc)
            indices = parse_page_range(pages_spec, total)
            scale = dpi / 72.0
            rendered: list[dict] = []
            for p_idx in indices:
                page = doc[p_idx]
                bitmap = page.render(scale=scale)
                pil_img = bitmap.to_pil().convert("RGB")
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                png_bytes = buf.getvalue()
                rendered.append(
                    {
                        "page": p_idx + 1,
                        "width": pil_img.width,
                        "height": pil_img.height,
                        "png": png_bytes,
                    }
                )
            return rendered
        finally:
            doc.close()

    if ext and ext not in SUPPORTED_IMAGE_EXTS:
        raise ValueError(f"不支持的文件类型 {ext!r}；仅支持 PDF 与常见图像格式")
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(raw_bytes)) as im:
            fixed = ImageOps.exif_transpose(im).convert("RGB")
            buf = io.BytesIO()
            fixed.save(buf, format="PNG")
            png_bytes = buf.getvalue()
            w, h = fixed.width, fixed.height
    except ImportError:
        if raw_bytes[:8] != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("缺少 Pillow 库，无法转换非 PNG 图像") from None
        png_bytes = raw_bytes
        w, h = _png_dimensions(png_bytes)
    return [{"page": 1, "width": w, "height": h, "png": png_bytes}]


class SessionImageCache:
    """Bounded in-memory cache of rendered PNG pages, cropped figures, and HTML previews."""

    def __init__(self, max_sessions: int = 24):
        self.max_sessions = max_sessions
        self._lock = threading.Lock()
        self._data: OrderedDict[str, dict] = OrderedDict()

    def put(self, pages_png: list[bytes]) -> str:
        sid = secrets.token_hex(8)
        with self._lock:
            self._data[sid] = {
                "pages": list(pages_png),
                "crops": {},
                "preview_html": "",
            }
            self._data.move_to_end(sid)
            while len(self._data) > self.max_sessions:
                self._data.popitem(last=False)
        return sid

    def attach_outputs(self, sid: str, raw_crops_by_page: list[dict[int, bytes]], html: str):
        with self._lock:
            entry = self._data.get(sid)
            if not entry:
                return
            for p_idx, crops in enumerate(raw_crops_by_page, 1):
                for elem_idx, png in crops.items():
                    entry["crops"][(p_idx, elem_idx)] = png
            entry["preview_html"] = html or ""

    def get(self, sid: str, page_num: int) -> bytes | None:
        if not SESSION_ID_RE.match(sid) or page_num < 1:
            return None
        with self._lock:
            entry = self._data.get(sid)
            if not entry or page_num > len(entry["pages"]):
                return None
            return entry["pages"][page_num - 1]

    def get_crop(self, sid: str, page_num: int, elem_idx: int) -> bytes | None:
        if not SESSION_ID_RE.match(sid) or page_num < 1 or elem_idx < 1:
            return None
        with self._lock:
            entry = self._data.get(sid)
            if not entry:
                return None
            return entry["crops"].get((page_num, elem_idx))

    def get_preview_html(self, sid: str) -> str | None:
        if not SESSION_ID_RE.match(sid):
            return None
        with self._lock:
            entry = self._data.get(sid)
            return entry["preview_html"] if entry else None


class HistoryStore:
    """Atomic filesystem-backed parse history under CT_DATA_DIR/history."""

    def __init__(self, root: Path, limit: int = 40):
        self.root = root / "history"
        self.limit = limit
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)

    def _entry_dir(self, hid: str) -> Path:
        if not HISTORY_ID_RE.match(hid):
            raise ValueError("无效的历史记录 ID")
        d = (self.root / hid).resolve()
        if not d.is_relative_to(self.root.resolve()):
            raise ValueError("非法历史路径")
        return d

    def count(self) -> int:
        if not self.root.is_dir():
            return 0
        return sum(1 for p in self.root.iterdir() if p.is_dir() and (p / "meta.json").is_file())

    def save(self, meta: dict, pages_png: list[bytes], exports: dict, *, hid: str | None = None) -> str:
        hid = hid or secrets.token_hex(8)
        target = self._entry_dir(hid)
        tmp = self.root / f".tmp-{hid}"
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            for idx, png in enumerate(pages_png, 1):
                (tmp / f"page_{idx}.png").write_bytes(png)
            for p_idx, crops in enumerate(exports.get("raw_crops_by_page") or [], 1):
                for elem_idx, crop_png in (crops or {}).items():
                    (tmp / f"crop_p{p_idx}_{int(elem_idx)}.png").write_bytes(crop_png)
            (tmp / "result.md").write_text(exports.get("markdown") or "", encoding="utf-8")
            (tmp / "result.html").write_text(exports.get("html") or "", encoding="utf-8")
            (tmp / "result.doclang").write_text(exports.get("doclang") or "", encoding="utf-8")
            (tmp / "result.json").write_text(
                json.dumps(exports.get("json_doc") or {}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            full_meta = {**meta, "id": hid, "created_at": time.time()}
            (tmp / "meta.json").write_text(json.dumps(full_meta, ensure_ascii=False), encoding="utf-8")
            with self._lock:
                os.replace(tmp, target)
                self._prune()
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
        return hid

    def _prune(self):
        entries = []
        for p in self.root.iterdir():
            if not p.is_dir() or not (p / "meta.json").is_file():
                continue
            try:
                m = json.loads((p / "meta.json").read_text(encoding="utf-8"))
                entries.append((float(m.get("created_at") or 0), p))
            except Exception:
                entries.append((0.0, p))
        entries.sort(key=lambda pair: pair[0], reverse=True)
        for _, old in entries[self.limit :]:
            shutil.rmtree(old, ignore_errors=True)

    def list_items(self) -> list[dict]:
        items = []
        if not self.root.is_dir():
            return items
        for p in self.root.iterdir():
            meta_file = p / "meta.json"
            if not p.is_dir() or not meta_file.is_file():
                continue
            try:
                m = json.loads(meta_file.read_text(encoding="utf-8"))
                items.append(
                    {
                        "id": m.get("id") or p.name,
                        "filename": m.get("filename") or "document",
                        "prompt": m.get("prompt") or "<doclang>",
                        "pages_total": m.get("pages_total") or 1,
                        "elapsed_ms": m.get("elapsed_ms") or 0,
                        "tokens_per_sec": m.get("tokens_per_sec") or 0,
                        "created_at": m.get("created_at") or 0,
                    }
                )
            except Exception:
                continue
        items.sort(key=lambda x: x["created_at"], reverse=True)
        return items

    def get(self, hid: str) -> dict | None:
        d = self._entry_dir(hid)
        meta_file = d / "meta.json"
        if not meta_file.is_file():
            return None
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        pages = meta.get("pages") or []
        for idx, pg in enumerate(pages, 1):
            pg["image_url"] = f"/api/history/{hid}/page/{idx}.png"
            for item in pg.get("elements") or []:
                crop_file = d / f"crop_p{idx}_{int(item.get('index', 0))}.png"
                if crop_file.is_file():
                    item["crop_url"] = f"/api/history/{hid}/crop/{idx}/{int(item['index'])}.png"
        return {
            **meta,
            "preview_html_url": f"/api/history/{hid}/preview.html",
            "markdown": (d / "result.md").read_text(encoding="utf-8") if (d / "result.md").is_file() else "",
            "html": (d / "result.html").read_text(encoding="utf-8") if (d / "result.html").is_file() else "",
            "doclang": (d / "result.doclang").read_text(encoding="utf-8") if (d / "result.doclang").is_file() else "",
            "json_doc": json.loads((d / "result.json").read_text(encoding="utf-8")) if (d / "result.json").is_file() else {},
        }

    def page_png(self, hid: str, page_num: int) -> bytes | None:
        if page_num < 1:
            return None
        d = self._entry_dir(hid)
        f = d / f"page_{page_num}.png"
        return f.read_bytes() if f.is_file() else None

    def crop_png(self, hid: str, page_num: int, elem_idx: int) -> bytes | None:
        if page_num < 1 or elem_idx < 1:
            return None
        d = self._entry_dir(hid)
        f = d / f"crop_p{page_num}_{elem_idx}.png"
        return f.read_bytes() if f.is_file() else None

    def html_doc(self, hid: str) -> str | None:
        d = self._entry_dir(hid)
        f = d / "result.html"
        return f.read_text(encoding="utf-8") if f.is_file() else None

    def delete(self, hid: str) -> bool:
        d = self._entry_dir(hid)
        if not d.is_dir():
            return False
        shutil.rmtree(d, ignore_errors=True)
        return True


def create_server(host: str = "127.0.0.1", port: int = 8000):
    """Create configured ThreadingHTTPServer instance."""
    data_dir = Path(os.environ.get("CT_DATA_DIR", "/content/granite-docling/data")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    drive_root_str = os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive")
    vllm_url = (os.environ.get("CT_GRANITE_DOCLING_VLLM_URL") or "http://127.0.0.1:8090/v1").rstrip("/")
    served_names_raw = os.environ.get(
        "CT_GRANITE_DOCLING_SERVED_NAMES",
        "ibm-granite/granite-docling-v2-2b,Granite-Docling-V2-2B,granite-docling-v2-2b,granite-docling",
    )
    served_names = [s.strip() for s in served_names_raw.split(",") if s.strip()]
    primary_alias = os.environ.get("CT_GRANITE_DOCLING_ALIAS") or "Granite-Docling-V2-2B"
    mtp_tokens = _env_int("CT_GRANITE_DOCLING_MTP_TOKENS", 3)
    max_model_len = _env_int("CT_GRANITE_DOCLING_MAX_MODEL_LEN", 32768)
    max_num_seqs = _env_int("CT_GRANITE_DOCLING_MAX_NUM_SEQS", 16)
    gpu_info = os.environ.get("CT_GRANITE_DOCLING_GPU_INFO", "")

    history = HistoryStore(data_dir)
    sessions = SessionImageCache()
    specimen_cache = build_specimen_png()

    def _vllm_request(route: str, payload: dict | None = None, timeout: int = 120) -> tuple[int, dict]:
        req = urllib.request.Request(
            vllm_url + route,
            data=json.dumps(payload).encode("utf-8") if payload is not None else None,
            method="POST" if payload is not None else "GET",
            headers={"Content-Type": "application/json"} if payload is not None else {},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace")
            try:
                return err.code, json.loads(body)
            except Exception:
                return err.code, {"error": body}
        except Exception as err:
            return 503, {"error": f"vLLM 连接失败: {err}"}

    def _vllm_ready() -> tuple[bool, list[dict]]:
        code, data = _vllm_request("/models", timeout=5)
        if code == 200 and isinstance(data.get("data"), list) and data["data"]:
            return True, data["data"]
        return False, []

    def _runtime_info() -> dict:
        ready, models = _vllm_ready()
        drive_root = Path(drive_root_str)
        docling_core_ready = False
        pypdfium2_ready = False
        try:
            import docling_core  # noqa: F401
            docling_core_ready = True
        except ImportError:
            pass
        try:
            import pypdfium2  # noqa: F401
            pypdfium2_ready = True
        except ImportError:
            pass
        return {
            "ok": True,
            "service": "granite-docling",
            "model": primary_alias,
            "model_repo": "ibm-granite/granite-docling-v2-2b",
            "aliases": served_names,
            "vllm_ready": ready,
            "vllm_models": [m.get("id") for m in models if isinstance(m, dict)],
            "mtp_tokens": mtp_tokens,
            "max_model_len": max_model_len,
            "max_num_seqs": max_num_seqs,
            "gpu_info": gpu_info,
            "drive_available": drive_root.is_dir(),
            "docling_core_ready": docling_core_ready,
            "pypdfium2_ready": pypdfium2_ready,
            "history_count": history.count(),
            "presets": PRESETS,
            "tasks": list(VALID_TASKS),
        }

    def _build_vllm_chat_payload(png_bytes: bytes, prompt: str, max_tokens: int, stream: bool) -> dict:
        b64 = base64.b64encode(png_bytes).decode("ascii")
        model_id = served_names[0] if served_names else primary_alias
        return {
            "model": model_id,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "temperature": 0.0,
            "max_tokens": max(64, min(int(max_tokens), MAX_TOKENS_CAP)),
            "skip_special_tokens": False,
            "stream": stream,
            **({"stream_options": {"include_usage": True}} if stream else {}),
        }

    def _stream_single_page(png_bytes: bytes, prompt: str, max_tokens: int, on_delta):
        payload = _build_vllm_chat_payload(png_bytes, prompt, max_tokens, stream=True)
        parsed = urllib.parse.urlparse(vllm_url + "/chat/completions")
        conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=300)
        t0 = time.monotonic()
        chunks: list[str] = []
        usage: dict = {}
        approx_tokens = 0
        try:
            conn.request(
                "POST",
                parsed.path,
                body=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
            )
            resp = conn.getresponse()
            if resp.status != 200:
                err_body = resp.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"vLLM HTTP {resp.status}: {err_body[:400]}")

            last_emit_tok = 0
            while True:
                line_b = resp.readline()
                if not line_b:
                    break
                line = line_b.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                raw_data = line[5:].strip()
                if raw_data == "[DONE]":
                    break
                obj = json.loads(raw_data)
                if isinstance(obj.get("usage"), dict):
                    usage = obj["usage"]
                choices = obj.get("choices") or []
                if choices:
                    delta_txt = ((choices[0].get("delta") or {}).get("content")) or ""
                    if delta_txt:
                        chunks.append(delta_txt)
                        approx_tokens += 1
                        if on_delta and (approx_tokens - last_emit_tok >= 12 or "</" in delta_txt):
                            last_emit_tok = approx_tokens
                            on_delta("".join(chunks), approx_tokens, round((time.monotonic() - t0) * 1000))
        finally:
            conn.close()

        doclang_raw = strip_doclang_eos("".join(chunks))
        elapsed_ms = round((time.monotonic() - t0) * 1000)
        comp_tokens = int(usage.get("completion_tokens") or approx_tokens or max(1, len(doclang_raw) // 4))
        return doclang_raw, {"prompt_tokens": int(usage.get("prompt_tokens") or 0), "completion_tokens": comp_tokens}, elapsed_ms

    def _sync_single_page(png_bytes: bytes, prompt: str, max_tokens: int):
        t0 = time.monotonic()
        payload = _build_vllm_chat_payload(png_bytes, prompt, max_tokens, stream=False)
        code, obj = _vllm_request("/chat/completions", payload, timeout=300)
        if code != 200:
            raise RuntimeError(f"vLLM HTTP {code}: {obj.get('error') or obj}")
        choices = obj.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content")) if choices else ""
        doclang_raw = strip_doclang_eos(content or "")
        usage = obj.get("usage") or {}
        elapsed_ms = round((time.monotonic() - t0) * 1000)
        comp_tokens = int(usage.get("completion_tokens") or max(1, len(doclang_raw) // 4))
        return doclang_raw, {"prompt_tokens": int(usage.get("prompt_tokens") or 0), "completion_tokens": comp_tokens}, elapsed_ms

    def _save_exports_to_drive(filename: str, exports: dict, drive_out_spec: str | None) -> str:
        root = Path(drive_root_str).resolve()
        if not root.is_dir():
            raise ValueError("Drive 未挂载，无法写入输出")
        stem = Path(filename or "document").stem or "document"
        if drive_out_spec and drive_out_spec.strip():
            target_dir = resolve_drive_path(drive_out_spec, root)
        else:
            target_dir = (root / "colab-llm" / "granite-docling" / "outputs" / stem).resolve()
        if not target_dir.is_relative_to(root):
            raise ValueError("Drive 输出目录越界")
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / f"{stem}.md").write_text(exports.get("markdown") or "", encoding="utf-8")
        (target_dir / f"{stem}.html").write_text(exports.get("html") or "", encoding="utf-8")
        (target_dir / f"{stem}.doclang").write_text(exports.get("doclang") or "", encoding="utf-8")
        (target_dir / f"{stem}.json").write_text(
            json.dumps(exports.get("json_doc") or {}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        raw_crops = exports.get("raw_crops_by_page") or []
        if any(raw_crops):
            fig_dir = target_dir / "figures"
            fig_dir.mkdir(parents=True, exist_ok=True)
            for p_idx, crops in enumerate(raw_crops, 1):
                for elem_idx, png_bytes in (crops or {}).items():
                    (fig_dir / f"page_{p_idx}_fig_{int(elem_idx)}.png").write_bytes(png_bytes)
        return str(target_dir)

    def _finalize_document(
        *,
        hid: str,
        sid: str,
        rendered: list[dict],
        pages_meta: list[dict],
        doclangs: list[str],
        parsed_in: dict,
        total_prompt_toks: int,
        total_comp_toks: int,
        t0: float,
    ) -> dict:
        def _crop_url_for(page_num: int, elem_idx: int) -> str:
            return f"/api/history/{hid}/crop/{page_num}/{elem_idx}.png"

        exports = convert_doclang_outputs(
            doclangs,
            [p["png"] for p in rendered],
            crop_url_builder=_crop_url_for,
        )
        # Propagate crop_url back onto each page's elements
        for p_idx, p_rec in enumerate(pages_meta):
            if p_idx < len(exports["parsed_pages"]):
                p_rec["elements"] = exports["parsed_pages"][p_idx]
                p_rec["markdown"] = elements_to_markdown(p_rec["elements"])

        total_ms = round((time.monotonic() - t0) * 1000)
        tps = round(total_comp_toks / max(total_ms / 1000.0, 0.001), 1)
        saved_path = ""
        if parsed_in["save_to_drive"]:
            saved_path = _save_exports_to_drive(parsed_in["filename"], exports, parsed_in["save_drive_dir"])
        usage_sum = {"prompt_tokens": total_prompt_toks, "completion_tokens": total_comp_toks}
        meta = {
            "filename": parsed_in["filename"],
            "prompt": parsed_in["prompt"],
            "pages_total": len(pages_meta),
            "pages": pages_meta,
            "usage": usage_sum,
            "elapsed_ms": total_ms,
            "tokens_per_sec": tps,
            "saved_path": saved_path,
        }
        history.save(meta, [p["png"] for p in rendered], exports, hid=hid)
        sessions.attach_outputs(sid, exports["raw_crops_by_page"], exports["html"])
        return {
            "ok": True,
            "history_id": hid,
            "session_id": sid,
            "preview_html_url": f"/api/history/{hid}/preview.html",
            "filename": parsed_in["filename"],
            "prompt": parsed_in["prompt"],
            "pages_total": len(pages_meta),
            "pages": pages_meta,
            "markdown": exports["markdown"],
            "html": exports["html"],
            "json_doc": exports["json_doc"],
            "doclang": exports["doclang"],
            "exporter": exports["exporter"],
            "usage": usage_sum,
            "elapsed_ms": total_ms,
            "tokens_per_sec": tps,
            "saved_path": saved_path,
        }

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stderr.write(f"[granite-docling] {self.address_string()} - {fmt % args}\n")

        def _send_bytes(self, code: int, ctype: str, data: bytes, extra_headers: dict | None = None):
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
            self._send_bytes(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _send_sandboxed_html(self, html_str: str):
            self._send_bytes(
                200,
                "text/html; charset=utf-8",
                (html_str or "").encode("utf-8"),
                {
                    "Content-Security-Policy": (
                        "default-src 'none'; "
                        "style-src 'unsafe-inline'; "
                        "img-src 'self' data: blob:; "
                        "font-src 'self'; "
                        "script-src 'none'; "
                        "object-src 'none'"
                    ),
                    "X-Frame-Options": "SAMEORIGIN",
                    "Referrer-Policy": "no-referrer",
                },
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
                filename = "document.png"
                if upload is not None:
                    filename, _p_ctype, raw_bytes = upload
                elif _parse_bool(_f("use_sample"), False):
                    filename = "specimen.png"
                    raw_bytes = specimen_cache
                elif _f("drive_path"):
                    resolved = resolve_drive_path(_f("drive_path") or "", Path(drive_root_str))
                    if not resolved.is_file():
                        raise FileNotFoundError(f"Drive 文件不存在: {resolved.name}")
                    filename = resolved.name
                    raw_bytes = resolved.read_bytes()
                else:
                    raise ValueError("请上传文件、提供 drive_path 或启用 use_sample")

                return {
                    "raw_bytes": raw_bytes,
                    "filename": filename,
                    "prompt": normalize_doclang_prompt(prompt=_f("prompt"), tasks=_f("tasks"), preset=_f("preset")),
                    "dpi": int(_f("dpi") or DEFAULT_DPI),
                    "pages_spec": _f("pages"),
                    "max_tokens": int(_f("max_tokens") or DEFAULT_MAX_TOKENS),
                    "save_to_drive": _parse_bool(_f("save_to_drive"), False),
                    "save_drive_dir": _f("save_drive_dir"),
                }

            payload = json.loads(body.decode("utf-8")) if body else {}
            if not isinstance(payload, dict):
                raise ValueError("请求体必须是 JSON 对象")
            raw_bytes = None
            filename = payload.get("filename") or "document.png"
            if payload.get("use_sample"):
                raw_bytes = specimen_cache
                filename = "specimen.png"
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

            return {
                "raw_bytes": raw_bytes,
                "filename": filename,
                "prompt": normalize_doclang_prompt(
                    prompt=payload.get("prompt"),
                    tasks=payload.get("tasks"),
                    preset=payload.get("preset"),
                ),
                "dpi": int(payload.get("dpi") or DEFAULT_DPI),
                "pages_spec": payload.get("pages"),
                "max_tokens": int(payload.get("max_tokens") or DEFAULT_MAX_TOKENS),
                "save_to_drive": _parse_bool(payload.get("save_to_drive"), False),
                "save_drive_dir": payload.get("save_drive_dir"),
            }

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", "/demo"):
                nonce = secrets.token_urlsafe(16)
                html = render_granite_docling_ui(nonce, _runtime_info()).encode("utf-8")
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

            if path == "/health":
                ready, _ = _vllm_ready()
                self._send_json(200, {"ok": True, "vllm_ready": ready, "model": primary_alias})
                return

            if path == "/api/info":
                self._send_json(200, _runtime_info())
                return

            if path == "/api/sample":
                self._send_bytes(200, "image/png", specimen_cache)
                return

            if path == "/api/history":
                self._send_json(200, {"items": history.list_items()})
                return

            if path.startswith("/api/session/"):
                m_pg = re.fullmatch(r"/api/session/([a-f0-9]{12,32})/page/(\d+)\.png", path)
                if m_pg:
                    png = sessions.get(m_pg.group(1), int(m_pg.group(2)))
                    if png is not None:
                        self._send_bytes(200, "image/png", png)
                        return
                m_crop = re.fullmatch(r"/api/session/([a-f0-9]{12,32})/crop/(\d+)/(\d+)\.png", path)
                if m_crop:
                    png = sessions.get_crop(m_crop.group(1), int(m_crop.group(2)), int(m_crop.group(3)))
                    if png is not None:
                        self._send_bytes(200, "image/png", png)
                        return
                m_prev = re.fullmatch(r"/api/session/([a-f0-9]{12,32})/preview\.html", path)
                if m_prev:
                    html_str = sessions.get_preview_html(m_prev.group(1))
                    if html_str is not None:
                        self._send_sandboxed_html(html_str)
                        return
                self._send_json(404, {"error": "会话资源不存在"})
                return

            if path.startswith("/api/history/"):
                m_page = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/page/(\d+)\.png", path)
                if m_page:
                    try:
                        png = history.page_png(m_page.group(1), int(m_page.group(2)))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    if png is None:
                        self._send_json(404, {"error": "历史页面图像不存在"})
                    else:
                        self._send_bytes(200, "image/png", png)
                    return

                m_crop = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/crop/(\d+)/(\d+)\.png", path)
                if m_crop:
                    try:
                        png = history.crop_png(m_crop.group(1), int(m_crop.group(2)), int(m_crop.group(3)))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    if png is None:
                        self._send_json(404, {"error": "裁剪图像不存在"})
                    else:
                        self._send_bytes(200, "image/png", png)
                    return

                m_prev = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/preview\.html", path)
                if m_prev:
                    try:
                        html_str = history.html_doc(m_prev.group(1))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    if html_str is None:
                        self._send_json(404, {"error": "HTML 预览不存在"})
                    else:
                        self._send_sandboxed_html(html_str)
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
                if ready and upstream_models:
                    self._send_json(200, {"object": "list", "data": upstream_models})
                else:
                    now = int(time.time())
                    self._send_json(
                        200,
                        {
                            "object": "list",
                            "data": [{"id": name, "object": "model", "created": now, "owned_by": "ibm-granite"} for name in served_names],
                        },
                    )
                return

            if path.startswith("/v1/models/"):
                mid = urllib.parse.unquote(path[len("/v1/models/") :])
                if mid in served_names:
                    self._send_json(200, {"id": mid, "object": "model", "created": int(time.time()), "owned_by": "ibm-granite"})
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
                        if child.is_file() and child.suffix.lower() not in SUPPORTED_DOC_EXTS:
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

            if path == "/api/parse":
                try:
                    parsed_in = self._parse_input_payload()
                    rendered = render_input_pages(
                        parsed_in["raw_bytes"],
                        parsed_in["filename"],
                        dpi=parsed_in["dpi"],
                        pages_spec=parsed_in["pages_spec"],
                    )
                    sid = sessions.put([p["png"] for p in rendered])
                    hid = secrets.token_hex(8)
                    t0 = time.monotonic()
                    pages_out = []
                    doclangs = []
                    total_prompt_toks = 0
                    total_comp_toks = 0
                    for idx, pg in enumerate(rendered):
                        dl, usage, ms = _sync_single_page(pg["png"], parsed_in["prompt"], parsed_in["max_tokens"])
                        elems = parse_doclang_elements(dl)
                        doclangs.append(dl)
                        total_prompt_toks += usage["prompt_tokens"]
                        total_comp_toks += usage["completion_tokens"]
                        pages_out.append(
                            {
                                "page": pg["page"],
                                "width": pg["width"],
                                "height": pg["height"],
                                "image_url": f"/api/session/{sid}/page/{idx + 1}.png",
                                "doclang": dl,
                                "markdown": elements_to_markdown(elems),
                                "elements": elems,
                                "usage": usage,
                                "elapsed_ms": ms,
                            }
                        )
                    done_payload = _finalize_document(
                        hid=hid,
                        sid=sid,
                        rendered=rendered,
                        pages_meta=pages_out,
                        doclangs=doclangs,
                        parsed_in=parsed_in,
                        total_prompt_toks=total_prompt_toks,
                        total_comp_toks=total_comp_toks,
                        t0=t0,
                    )
                    self._send_json(200, done_payload)
                except FileNotFoundError as exc:
                    self._send_json(404, {"error": str(exc)})
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                except Exception as exc:
                    self._send_json(502, {"error": str(exc)})
                return

            if path == "/api/parse/stream":
                try:
                    parsed_in = self._parse_input_payload()
                    rendered = render_input_pages(
                        parsed_in["raw_bytes"],
                        parsed_in["filename"],
                        dpi=parsed_in["dpi"],
                        pages_spec=parsed_in["pages_spec"],
                    )
                    sid = sessions.put([p["png"] for p in rendered])
                    hid = secrets.token_hex(8)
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
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()

                def _emit(ev_name: str, payload: dict):
                    chunk = f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()

                try:
                    _emit("start", {"pages_total": len(rendered), "prompt": parsed_in["prompt"], "dpi": parsed_in["dpi"]})
                    t0 = time.monotonic()
                    pages_out = []
                    doclangs = []
                    total_prompt_toks = 0
                    total_comp_toks = 0
                    for idx, pg in enumerate(rendered):
                        img_url = f"/api/session/{sid}/page/{idx + 1}.png"
                        _emit(
                            "page_start",
                            {
                                "page": pg["page"],
                                "page_index": idx,
                                "pages_total": len(rendered),
                                "width": pg["width"],
                                "height": pg["height"],
                                "image_url": img_url,
                            },
                        )

                        def _on_delta(partial_txt: str, tok_count: int, elapsed_ms: int, _idx: int = idx, _pg: int = pg["page"]):
                            partial_elems = parse_doclang_elements(partial_txt)
                            _emit(
                                "delta",
                                {
                                    "page": _pg,
                                    "page_index": _idx,
                                    "tokens": tok_count,
                                    "elapsed_ms": elapsed_ms,
                                    "doclang_partial": partial_txt,
                                    "elements": partial_elems,
                                    "element_count": len(partial_elems),
                                },
                            )

                        dl, usage, ms = _stream_single_page(pg["png"], parsed_in["prompt"], parsed_in["max_tokens"], _on_delta)
                        elems = parse_doclang_elements(dl)
                        md_page = elements_to_markdown(elems)
                        doclangs.append(dl)
                        total_prompt_toks += usage["prompt_tokens"]
                        total_comp_toks += usage["completion_tokens"]
                        p_record = {
                            "page": pg["page"],
                            "width": pg["width"],
                            "height": pg["height"],
                            "image_url": img_url,
                            "doclang": dl,
                            "markdown": md_page,
                            "elements": elems,
                            "usage": usage,
                            "elapsed_ms": ms,
                        }
                        pages_out.append(p_record)
                        _emit("page_done", {"page_index": idx, **p_record})

                    done_payload = _finalize_document(
                        hid=hid,
                        sid=sid,
                        rendered=rendered,
                        pages_meta=pages_out,
                        doclangs=doclangs,
                        parsed_in=parsed_in,
                        total_prompt_toks=total_prompt_toks,
                        total_comp_toks=total_comp_toks,
                        t0=t0,
                    )
                    _emit("done", done_payload)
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
                    if "skip_special_tokens" not in payload:
                        payload["skip_special_tokens"] = False
                    if not payload.get("model") or payload["model"] in served_names:
                        payload["model"] = served_names[0] if served_names else primary_alias

                    if payload.get("stream"):
                        parsed_url = urllib.parse.urlparse(vllm_url + "/chat/completions")
                        conn = http.client.HTTPConnection(parsed_url.hostname, parsed_url.port or 80, timeout=300)
                        try:
                            conn.request(
                                "POST",
                                parsed_url.path,
                                body=json.dumps(payload).encode("utf-8"),
                                headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
                            )
                            resp = conn.getresponse()
                            self.send_response(resp.status)
                            for hk, hv in resp.getheaders():
                                if hk.lower() in ("content-type", "cache-control"):
                                    self.send_header(hk, hv)
                            self.end_headers()
                            while True:
                                chunk = resp.read(4096)
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                self.wfile.flush()
                        finally:
                            conn.close()
                        return

                    code, obj = _vllm_request("/chat/completions", payload, timeout=300)
                    self._send_json(code, obj)
                except ValueError as exc:
                    self._send_json(400, {"error": {"message": str(exc)}})
                except Exception as exc:
                    self._send_json(502, {"error": {"message": str(exc)}})
                return

            self._send_json(404, {"error": "Not found"})

    return ThreadingHTTPServer((host, port), Handler)


def main():
    host = os.environ.get("CT_GRANITE_DOCLING_HOST", "127.0.0.1")
    port = _env_int("CT_SERVICE_PORT", 8000)
    srv = create_server(host, port)
    sys.stderr.write(f"[granite-docling] listening on {host}:{port}\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
