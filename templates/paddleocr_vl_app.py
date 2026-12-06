"""PaddleOCR-VL 1.8 HTTP/SSE Server, PP-DocLayoutV4 Pipeline Adapter, Exporters & vLLM Proxy."""
from __future__ import annotations

import base64
from collections import OrderedDict
import html as html_mod
from html.parser import HTMLParser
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
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from paddleocr_vl_ui import make_csp, render_paddleocr_vl_ui

try:
    from colab_asgi_common import resolve_drive_path as _common_resolve_drive_path
except ImportError:
    _common_resolve_drive_path = None

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
SUPPORTED_DOC_EXTS = SUPPORTED_IMAGE_EXTS | {".pdf"}
HISTORY_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
SESSION_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
DATA_URI_RE = re.compile(r"^data:([^;,]+)?;base64,(.+)$", re.DOTALL | re.IGNORECASE)

VALID_MODES = ("document", "element")
ELEMENT_TASKS = ("ocr", "table", "formula", "chart", "spotting", "seal")
TASK_PROMPTS: dict[str, str] = {
    "ocr": "OCR:",
    "table": "Table Recognition:",
    "formula": "Formula Recognition:",
    "chart": "Chart Recognition:",
    "spotting": "Spotting:",
    "seal": "Seal Recognition:",
}

DEFAULT_DPI = 144
MAX_PDF_PAGES = 50
DEFAULT_MAX_TOKENS = 4096
MAX_TOKENS_CAP = 16384
MAX_BODY_BYTES = 64 * 1024 * 1024

LOC_8_RE = re.compile(r"((?:<\|LOC_\d+\|>){8})")
LOC_VAL_RE = re.compile(r"<\|LOC_(\d+)\|>")

_TITLE_LABELS = {"doc_title", "paragraph_title", "title", "section_header", "heading"}
_TABLE_LABELS = {"table"}
_FORMULA_LABELS = {"display_formula", "inline_formula", "formula"}
_CHART_LABELS = {"chart"}
_IMAGE_LABELS = {"image", "figure"}
_SEAL_LABELS = {"seal"}
_FURNITURE_LABELS = {
    "header",
    "header_image",
    "footer",
    "footer_image",
    "footnote",
    "vision_footnote",
    "number",
    "aside_text",
    "page_header",
    "page_footer",
}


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


def strip_model_eos(text: str) -> str:
    """Strip trailing EOS/separator tokens from generated output."""
    cleaned = (text or "").strip()
    for suffix in ("<|end_of_sentence|>", "<|end_of_text|>", "<|eos|>", "</s>"):
        while cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].rstrip()
    return cleaned


def normalize_mode_and_task(mode: str | None, task: str | None) -> tuple[str, str, str]:
    """Validate execution mode and element task, returning (mode, task, prompt)."""
    norm_mode = (mode or "document").strip().lower()
    if norm_mode not in VALID_MODES:
        raise ValueError(f"不支持的解析模式 {mode!r}；可选: {', '.join(VALID_MODES)}")
    norm_task = (task or "ocr").strip().lower()
    if norm_task not in ELEMENT_TASKS:
        raise ValueError(f"不支持的专项任务 {task!r}；可选: {', '.join(ELEMENT_TASKS)}")
    return norm_mode, norm_task, TASK_PROMPTS[norm_task]


def parse_page_range(spec: str | None, total_pages: int) -> list[int]:
    """Parse 1-based page range spec ('1-3,5') into sorted 0-based page indices."""
    if total_pages < 1:
        raise ValueError("PDF 页数必须 >= 1")
    if not spec or not spec.strip():
        return list(range(min(total_pages, MAX_PDF_PAGES)))
    indices: list[int] = []
    seen: set[int] = set()
    for part in spec.split(","):
        tok = part.strip()
        if not tok:
            continue
        if "-" in tok:
            pieces = tok.split("-", 1)
            try:
                start = int(pieces[0].strip())
                end = int(pieces[1].strip())
            except ValueError:
                raise ValueError(f"无效页码范围 {tok!r}") from None
            if start < 1 or end < start or end > total_pages:
                raise ValueError(f"页码范围 {tok!r} 超出文档总页数 {total_pages}")
            for p in range(start - 1, end):
                if p not in seen:
                    seen.add(p)
                    indices.append(p)
        else:
            try:
                page = int(tok)
            except ValueError:
                raise ValueError(f"无效页码 {tok!r}") from None
            if page < 1 or page > total_pages:
                raise ValueError(f"页码 {page} 超出文档总页数 {total_pages}")
            if (page - 1) not in seen:
                seen.add(page - 1)
                indices.append(page - 1)
    if not indices:
        raise ValueError("未指定有效页码")
    if len(indices) > MAX_PDF_PAGES:
        raise ValueError(f"单次最多解析 {MAX_PDF_PAGES} 页，当前请求 {len(indices)} 页")
    return indices


def classify_label(label: str | None) -> str:
    """Map raw PP-DocLayoutV4 or VLM block label into a UI category group."""
    low = (label or "text").strip().lower()
    if low in _TITLE_LABELS:
        return "title"
    if low in _TABLE_LABELS:
        return "table"
    if low in _FORMULA_LABELS:
        return "formula"
    if low in _CHART_LABELS:
        return "chart"
    if low in _IMAGE_LABELS:
        return "image"
    if low in _SEAL_LABELS:
        return "seal"
    if low in _FURNITURE_LABELS:
        return "furniture"
    if low == "spotting":
        return "spotting"
    return "text"


def _clamp_coord(val: float, limit: int) -> int:
    return max(0, min(limit, int(round(val))))


def parse_spotting_output(text: str, width: int, height: int) -> list[dict]:
    """Parse PaddleOCR-VL-1.8 Spotting output containing 8 <|LOC_n|> coords per text region."""
    cleaned = strip_model_eos(text)
    if not cleaned:
        return []
    matches = list(LOC_8_RE.finditer(cleaned))
    if not matches:
        return [
            {
                "index": 1,
                "order": 1,
                "label": "spotting",
                "category_group": "spotting",
                "bbox": [0, 0, max(1, width), max(1, height)],
                "polygon": [[0, 0], [max(1, width), 0], [max(1, width), max(1, height)], [0, max(1, height)]],
                "content": cleaned,
            }
        ]

    blocks: list[dict] = []
    cursor = 0
    for idx, m in enumerate(matches, 1):
        snippet = cleaned[cursor : m.start()].strip()
        cursor = m.end()
        nums = [max(0, min(1000, int(v))) for v in LOC_VAL_RE.findall(m.group(1))]
        if len(nums) != 8:
            continue
        norm_pts = [[nums[i], nums[i + 1]] for i in range(0, 8, 2)]
        px_pts = [
            [_clamp_coord(nx * width / 1000.0, max(1, width)), _clamp_coord(ny * height / 1000.0, max(1, height))]
            for nx, ny in norm_pts
        ]
        xs = [p[0] for p in px_pts]
        ys = [p[1] for p in px_pts]
        nxs = [p[0] for p in norm_pts]
        nys = [p[1] for p in norm_pts]
        blocks.append(
            {
                "index": idx,
                "order": idx,
                "label": "spotting",
                "category_group": "spotting",
                "bbox": [min(xs), min(ys), max(xs), max(ys)],
                "polygon": px_pts,
                "norm_bbox": [min(nxs), min(nys), max(nxs), max(nys)],
                "norm_polygon": norm_pts,
                "content": snippet,
            }
        )
    tail = cleaned[cursor:].strip()
    if tail and not blocks:
        blocks.append(
            {
                "index": 1,
                "order": 1,
                "label": "spotting",
                "category_group": "spotting",
                "bbox": [0, 0, max(1, width), max(1, height)],
                "polygon": [[0, 0], [max(1, width), 0], [max(1, width), max(1, height)], [0, max(1, height)]],
                "content": tail,
            }
        )
    return blocks


class _SimpleHTMLTableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[list[dict]] = []
        self._cur_row: list[dict] | None = None
        self._cur_cell: dict | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        attr_map = dict(attrs)
        if t == "tr":
            self._cur_row = []
        elif t in ("td", "th") and self._cur_row is not None:
            try:
                cs = max(1, int(attr_map.get("colspan") or 1))
            except ValueError:
                cs = 1
            try:
                rs = max(1, int(attr_map.get("rowspan") or 1))
            except ValueError:
                rs = 1
            self._cur_cell = {"text": "", "colspan": cs, "rowspan": rs, "header": t == "th"}
            self._buf = []

    def handle_data(self, data):
        if self._cur_cell is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        t = tag.lower()
        if t in ("td", "th") and self._cur_cell is not None and self._cur_row is not None:
            self._cur_cell["text"] = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self._cur_row.append(self._cur_cell)
            self._cur_cell = None
            self._buf = []
        elif t == "tr" and self._cur_row is not None:
            if self._cur_row:
                self.rows.append(self._cur_row)
            self._cur_row = None


def _structured_table_to_html_and_md(rows: list[list[dict]]) -> tuple[str, str]:
    if not rows:
        return "", ""
    html_lines = ["<table>"]
    md_lines: list[str] = []
    max_cols = max(sum(int(c.get("colspan") or 1) for c in row) for row in rows)
    has_explicit_head = any(c.get("header") for c in rows[0])

    for r_idx, row in enumerate(rows):
        if r_idx == 0 and has_explicit_head:
            html_lines.append("<thead>")
        elif (r_idx == 1 and has_explicit_head) or (r_idx == 0 and not has_explicit_head):
            html_lines.append("<tbody>")
        html_lines.append("<tr>")
        md_cells: list[str] = []
        for cell in row:
            tag = "th" if (r_idx == 0 and has_explicit_head) else "td"
            attrs = []
            cs = int(cell.get("colspan") or 1)
            rs = int(cell.get("rowspan") or 1)
            if cs > 1:
                attrs.append(f' colspan="{cs}"')
            if rs > 1:
                attrs.append(f' rowspan="{rs}"')
            txt = str(cell.get("text") or "").strip()
            html_lines.append(f"<{tag}{''.join(attrs)}>{html_mod.escape(txt)}</{tag}>")
            md_cells.append(txt.replace("|", "\\|").replace("\n", " "))
            for _ in range(cs - 1):
                md_cells.append("")
        html_lines.append("</tr>")
        if r_idx == 0 and has_explicit_head:
            html_lines.append("</thead>")
        while len(md_cells) < max_cols:
            md_cells.append("")
        md_lines.append("| " + " | ".join(md_cells[:max_cols]) + " |")
        if r_idx == 0:
            md_lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    html_lines.append("</tbody></table>")
    return "".join(html_lines), "\n".join(md_lines)


def otsl_to_html_and_markdown(text: str) -> tuple[str, str, dict | None]:
    """Convert OTSL table tags or raw HTML <table> markup into sanitized HTML, GFM Markdown, and structured table dict."""
    raw = strip_model_eos(text)
    if not raw:
        return "", "", None

    if "<table" in raw.lower():
        parser = _SimpleHTMLTableParser()
        parser.feed(raw)
        parser.close()
        if parser.rows:
            clean_html, md = _structured_table_to_html_and_md(parser.rows)
            return clean_html, md, {"rows": parser.rows}

    otsl_body = raw
    m = re.search(r"<otsl>(.*?)</otsl>", raw, re.DOTALL | re.IGNORECASE)
    if m:
        otsl_body = m.group(1)

    if not any(tok in otsl_body for tok in ("<fcel", "<ched", "<lcel", "<ucel", "<xcel", "<ecel", "<nl")):
        return "", raw, None

    tok_re = re.compile(r"(<(?:fcel|ched|lcel|ucel|xcel|ecel|nl)/?>)")
    tokens = tok_re.split(otsl_body)
    grid: list[list[dict]] = []
    cur_row: list[dict] = []
    idx = 0
    while idx < len(tokens):
        part = tokens[idx].replace("/>", ">")
        if part == "<nl>":
            if cur_row:
                grid.append(cur_row)
                cur_row = []
            idx += 1
            continue
        if part in ("<fcel>", "<ched>", "<lcel>", "<ucel>", "<xcel>", "<ecel>"):
            val = ""
            if idx + 1 < len(tokens) and not tok_re.fullmatch(tokens[idx + 1]):
                val = re.sub(r"\s+", " ", tokens[idx + 1]).strip()
                idx += 2
            else:
                idx += 1
            cur_row.append({"kind": part, "text": val, "colspan": 1, "rowspan": 1, "header": part == "<ched>"})
            continue
        idx += 1
    if cur_row:
        grid.append(cur_row)

    if not grid:
        return "", raw, None

    # Resolve <lcel> (left-cell colspan) and <ucel>/<xcel> (upper-cell rowspan)
    for r_idx, row in enumerate(grid):
        for c_idx, cell in enumerate(row):
            if cell["kind"] == "<lcel>":
                for prev_c in range(c_idx - 1, -1, -1):
                    if row[prev_c]["kind"] not in ("<lcel>", "<xcel>"):
                        row[prev_c]["colspan"] += 1
                        break
            elif cell["kind"] in ("<ucel>", "<xcel>"):
                for prev_r in range(r_idx - 1, -1, -1):
                    if c_idx < len(grid[prev_r]) and grid[prev_r][c_idx]["kind"] not in ("<ucel>", "<xcel>", "<lcel>"):
                        grid[prev_r][c_idx]["rowspan"] += 1
                        break

    clean_rows: list[list[dict]] = []
    for row in grid:
        filtered = [
            {
                "text": c["text"],
                "colspan": c["colspan"],
                "rowspan": c["rowspan"],
                "header": c["header"],
            }
            for c in row
            if c["kind"] not in ("<lcel>", "<ucel>", "<xcel>")
        ]
        if filtered:
            clean_rows.append(filtered)

    if not clean_rows:
        return "", raw, None
    clean_html, md = _structured_table_to_html_and_md(clean_rows)
    return clean_html, md, {"rows": clean_rows}


def _to_list(val: Any) -> Any:
    if hasattr(val, "tolist"):
        return val.tolist()
    return val


def _extract_json_dict(raw_result: Any) -> dict:
    data: Any = None
    if hasattr(raw_result, "json"):
        try:
            j = raw_result.json
            data = j() if callable(j) else j
        except Exception:
            data = None
    if not isinstance(data, dict) and isinstance(raw_result, dict):
        data = raw_result
    if isinstance(data, dict) and isinstance(data.get("res"), dict):
        return data["res"]
    return data if isinstance(data, dict) else {}


def _norm_polygon(pts: Any, bbox: list[int] | None) -> list[list[int]]:
    pts = _to_list(pts)
    if isinstance(pts, (list, tuple)) and len(pts) >= 3:
        out = []
        for p in pts:
            p = _to_list(p)
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                out.append([int(round(float(p[0]))), int(round(float(p[1])))])
        if len(out) >= 3:
            return out
    if bbox and len(bbox) == 4:
        x1, y1, x2, y2 = bbox
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    return []


def normalize_paddleocr_result(raw_result: Any, page_num: int, width: int, height: int) -> dict:
    """Normalize a PaddleOCR-VL-1.8 PaddleOCRVLResult or JSON dict into unified page elements."""
    res_dict = _extract_json_dict(raw_result)
    raw_list = res_dict.get("parsing_res_list") or res_dict.get("blocks") or []
    elements: list[dict] = []

    for idx, item in enumerate(raw_list, 1):
        if isinstance(item, dict):
            label = str(item.get("block_label") or item.get("label") or "text").strip()
            raw_bbox = _to_list(item.get("block_bbox") or item.get("bbox"))
            poly_src = item.get("block_polygon_points") or item.get("polygon_points") or item.get("block_quad") or item.get("quad") or item.get("polygon")
            raw_content = item.get("block_content") if item.get("block_content") is not None else item.get("content")
            raw_order = item.get("block_order") or item.get("order") or idx
        elif hasattr(item, "label") or hasattr(item, "content") or hasattr(item, "bbox"):
            label = str(getattr(item, "label", None) or getattr(item, "block_label", None) or "text").strip()
            raw_bbox = _to_list(getattr(item, "bbox", None) or getattr(item, "block_bbox", None))
            poly_src = (
                getattr(item, "polygon_points", None)
                or getattr(item, "block_polygon_points", None)
                or getattr(item, "quad", None)
                or getattr(item, "block_quad", None)
            )
            raw_content = getattr(item, "content", None)
            if raw_content is None:
                raw_content = getattr(item, "block_content", "")
            raw_order = getattr(item, "order", None) or getattr(item, "global_block_id", None) or idx
        else:
            continue

        cat_group = classify_label(label)
        bbox = [int(round(float(v))) for v in raw_bbox[:4]] if isinstance(raw_bbox, (list, tuple)) and len(raw_bbox) >= 4 else []
        polygon = _norm_polygon(poly_src, bbox)
        if not bbox and polygon:
            xs = [p[0] for p in polygon]
            ys = [p[1] for p in polygon]
            bbox = [min(xs), min(ys), max(xs), max(ys)]
        content = strip_model_eos(str(raw_content or ""))
        order = int(raw_order)

        tbl_data = None
        if cat_group == "table" or "<otsl>" in content or "<table" in content.lower():
            _thtml, md_tbl, tbl_data = otsl_to_html_and_markdown(content)
            if md_tbl and "<otsl>" in content:
                content = md_tbl

        elements.append(
            {
                "index": idx,
                "order": order,
                "label": label,
                "category_group": cat_group,
                "bbox": bbox,
                "polygon": polygon,
                "content": content,
                **({"table": tbl_data} if tbl_data else {}),
            }
        )

    elements.sort(key=lambda e: (e["order"], e["index"]))
    for i, el in enumerate(elements, 1):
        el["order"] = i

    md_obj = getattr(raw_result, "markdown", None)
    md_text = ""
    if isinstance(md_obj, dict):
        md_text = str(md_obj.get("markdown_texts") or "")
    elif isinstance(md_obj, str):
        md_text = md_obj

    return {
        "page": page_num,
        "width": int(width),
        "height": int(height),
        "elements": elements,
        "raw_markdown": md_text.strip(),
    }


def _elements_to_markdown(elements: list[dict]) -> str:
    parts: list[str] = []
    for blk in elements:
        group = blk.get("category_group") or classify_label(blk.get("label"))
        content = (blk.get("content") or "").strip()
        if group == "title":
            if content:
                parts.append(f"## {content}")
        elif group == "formula":
            if content:
                if content.startswith("$$") or content.startswith("\\["):
                    parts.append(content)
                else:
                    parts.append(f"$$\n{content}\n$$")
        elif group == "table":
            if blk.get("table"):
                _, md_tbl = _structured_table_to_html_and_md(blk["table"]["rows"])
                parts.append(md_tbl or content)
            elif content:
                parts.append(content)
        elif group in ("image", "chart", "seal"):
            crop_url = blk.get("crop_url")
            label = blk.get("label") or group
            if crop_url:
                parts.append(f"![{label}]({crop_url})")
            if content:
                parts.append(content)
        else:
            if content:
                parts.append(content)
    return "\n\n".join(parts).strip()


def build_document_exports(
    pages_data: list[dict],
    *,
    title: str = "PaddleOCR-VL 1.8 Result",
    raw_crops_by_page: list[dict[int, bytes]] | None = None,
) -> dict:
    """Build combined Markdown, standalone zero-script HTML, plain text, and structured JSON exports."""
    md_pages: list[str] = []
    txt_pages: list[str] = []
    html_sections: list[str] = []
    crops_lookup = raw_crops_by_page or []

    for p_idx, pg in enumerate(pages_data, 1):
        elems = pg.get("elements") or []
        raw_md = (pg.get("raw_markdown") or "").strip()
        page_md = _elements_to_markdown(elems) or raw_md
        pg["markdown"] = page_md
        if page_md:
            md_pages.append(page_md)

        page_txt = "\n".join((b.get("content") or "").strip() for b in elems if (b.get("content") or "").strip())
        if page_txt:
            txt_pages.append(page_txt)

        sec_parts = [f'<section class="page" data-page="{p_idx}"><h2>第 {p_idx} 页</h2>']
        page_crops = crops_lookup[p_idx - 1] if p_idx - 1 < len(crops_lookup) else {}
        for blk in elems:
            grp = blk.get("category_group") or "text"
            content = (blk.get("content") or "").strip()
            b_idx = int(blk.get("index") or 0)
            crop_bytes = page_crops.get(b_idx)
            if crop_bytes:
                b64 = base64.b64encode(crop_bytes).decode("ascii")
                sec_parts.append(
                    f'<figure><img src="data:image/png;base64,{b64}" alt="{html_mod.escape(str(blk.get("label") or grp))}"></figure>'
                )
            if grp == "table" and blk.get("table"):
                tbl_html, _ = _structured_table_to_html_and_md(blk["table"]["rows"])
                sec_parts.append(tbl_html)
            elif grp == "title" and content:
                sec_parts.append(f"<h3>{html_mod.escape(content)}</h3>")
            elif grp == "formula" and content:
                sec_parts.append(f'<pre class="formula">{html_mod.escape(content)}</pre>')
            elif content:
                sec_parts.append(f"<p>{html_mod.escape(content)}</p>")
        sec_parts.append("</section>")
        html_sections.append("\n".join(sec_parts))

    combined_md = "\n\n---\n\n".join(md_pages) if len(md_pages) > 1 else (md_pages[0] if md_pages else "")
    combined_txt = "\n\n".join(txt_pages)
    standalone_html = (
        "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
        f"<title>{html_mod.escape(title)}</title>\n"
        "<style>"
        "body{font-family:system-ui,-apple-system,'PingFang SC',sans-serif;max-width:860px;margin:28px auto;padding:0 18px;line-height:1.65;color:#11161d;background:#fff}"
        "h2{border-bottom:1px solid #d0d7de;padding-bottom:6px;margin-top:28px}"
        "table{border-collapse:collapse;width:100%;margin:14px 0}th,td{border:1px solid #cbd5e1;padding:7px 10px;text-align:left}th{background:#f1f5f9}"
        "pre.formula{background:#f8fafc;border:1px solid #e2e8f0;padding:10px;border-radius:6px;overflow-x:auto}"
        "figure{margin:12px 0}figure img{max-width:100%;border:1px solid #e2e8f0;border-radius:6px}"
        "</style>\n</head>\n<body>\n"
        + "\n".join(html_sections)
        + "\n</body>\n</html>\n"
    )
    json_doc = {
        "title": title,
        "pages_total": len(pages_data),
        "pages": [
            {
                "page": pg.get("page"),
                "width": pg.get("width"),
                "height": pg.get("height"),
                "elements": pg.get("elements") or [],
            }
            for pg in pages_data
        ],
    }
    return {
        "markdown": combined_md,
        "html": standalone_html,
        "plain_text": combined_txt,
        "json_doc": json_doc,
    }


def _encode_png_rgb(width: int, height: int, rgb_bytes: bytes) -> bytes:
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(rgb_bytes[y * stride : (y + 1) * stride])
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _chunk(b"IEND", b"")


def _stdlib_png(width: int = 512, height: int = 512) -> bytes:
    rows = bytearray()
    for y in range(height):
        for x in range(width):
            r, g, b = 250, 250, 248
            if 32 <= y <= 64 and 32 <= x <= width - 32:
                r, g, b = 230, 234, 240
            elif 96 <= y <= 140 and 40 <= x <= 320:
                r, g, b = 17, 22, 29
            elif 170 <= y <= 290 and 40 <= x <= width - 40:
                if y in (170, 210, 250, 290) or x in (40, 200, 350, width - 40):
                    r, g, b = 100, 116, 139
                elif y < 210:
                    r, g, b = 226, 232, 240
            elif (x - 410) ** 2 + (y - 390) ** 2 <= 42 ** 2:
                if (x - 410) ** 2 + (y - 390) ** 2 >= 34 ** 2 or (382 <= y <= 398 and 385 <= x <= 435):
                    r, g, b = 200, 55, 45
            rows.extend((r, g, b))
    return _encode_png_rgb(width, height, bytes(rows))


def build_specimen_png() -> bytes:
    """Render an offline bilingual test specimen PNG with heading, formula, table, and seal stamp."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return _stdlib_png(512, 512)

    w, h = 840, 1040
    img = Image.new("RGB", (w, h), "#ffffff")
    draw = ImageDraw.Draw(img)

    draw.rectangle((44, 40, w - 44, 72), fill="#e6eaef", outline="#ccd4de")
    draw.text((60, 50), "PaddleOCR-VL-1.8  |  Document & Layout Specimen Page 1", fill="#11161d")

    draw.text((52, 104), "1. Multimodal Document Parsing & PP-DocLayoutV4", fill="#11161d")
    draw.line((52, 130, w - 52, 130), fill="#c8372d", width=2)

    para = (
        "PP-DocLayoutV4 predicts quadrilateral boxes, estimates page roll/shear/perspective\n"
        "for geometric rectification, and models D2RO reading order across complex layouts.\n"
        "OmniDocBench v1.6 Overall: 97.44 | Real5-OmniDocBench: 94.67 | A100: 4.34 pages/s."
    )
    draw.multiline_text((52, 150), para, fill="#1e293b", spacing=8)

    draw.rectangle((68, 244, w - 68, 316), fill="#f8fafc", outline="#94a3b8", width=1)
    draw.text((135, 274), "L_total = lambda_det * L_quad + lambda_ord * L_D2RO + L_VLM", fill="#312e81")

    draw.text((52, 352), "Table 1. Benchmark Comparison on Document Parsing Suites", fill="#11161d")
    tx0, ty0, tw, rh = 52, 382, w - 104, 42
    cols = [tx0, tx0 + 260, tx0 + 440, tx0 + 590, tx0 + tw]
    headers = ["System", "OmniDoc v1.6", "Real5", "MDPBench"]
    rows_data = [
        ["PaddleOCR-VL-1.8", "97.44", "94.67", "91.02"],
        ["PaddleOCR-VL-1.6", "95.90", "92.55", "84.10"],
        ["Baseline OCR", "89.20", "85.10", "77.72"],
    ]
    draw.rectangle((tx0, ty0, tx0 + tw, ty0 + rh), fill="#e6eaef", outline="#64748b")
    for ci, label in enumerate(headers):
        draw.text((cols[ci] + 10, ty0 + 13), label, fill="#11161d")
    for ri, rvals in enumerate(rows_data, 1):
        ry = ty0 + ri * rh
        draw.rectangle((tx0, ry, tx0 + tw, ry + rh), outline="#94a3b8")
        for ci, val in enumerate(rvals):
            draw.text((cols[ci] + 10, ry + 13), val, fill="#1e293b")
    for cx in cols:
        draw.line((cx, ty0, cx, ty0 + (len(rows_data) + 1) * rh), fill="#94a3b8")

    # Chart block
    draw.rectangle((52, 588, 520, 860), fill="#f8fafc", outline="#cbd5e1", width=2)
    draw.line((96, 620, 96, 810), fill="#334155", width=2)
    draw.line((96, 810, 480, 810), fill="#334155", width=2)
    for bx, by_top, color in [(135, 645, "#c8372d"), (225, 670, "#0d9488"), (315, 705, "#2563eb"), (405, 735, "#d97706")]:
        draw.rectangle((bx, by_top, bx + 52, 808), fill=color)
    draw.text((100, 824), "Figure 1. Multi-script & table throughput scaling.", fill="#475569")

    # Seal stamp block
    draw.ellipse((595, 635, 755, 795), outline="#c8372d", width=5)
    draw.ellipse((605, 645, 745, 785), outline="#c8372d", width=2)
    draw.text((632, 705), "VERIFIED SEAL", fill="#c8372d")

    draw.text((52, 930), "PaddlePaddle/PaddleOCR-VL-1.8 (Apache-2.0)", fill="#485463")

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


def _crop_png_rgb_stdlib(png_bytes: bytes, bbox: list[int]) -> bytes | None:
    if png_bytes[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos + 8 <= len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        tag = png_bytes[pos + 4 : pos + 8]
        data = png_bytes[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR" and len(data) >= 13:
            w, h, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
        elif tag == b"IDAT":
            idat.extend(data)
        elif tag == b"IEND":
            break
    if bit_depth != 8 or color_type != 2 or w < 1 or h < 1 or not idat:
        return None
    raw = zlib.decompress(bytes(idat))
    stride = w * 3
    if len(raw) < h * (stride + 1):
        return None
    x1 = max(0, min(w - 1, int(bbox[0])))
    y1 = max(0, min(h - 1, int(bbox[1])))
    x2 = max(x1 + 1, min(w, int(bbox[2])))
    y2 = max(y1 + 1, min(h, int(bbox[3])))
    if x2 - x1 < 4 or y2 - y1 < 4:
        return None
    out = bytearray()
    prev_row = bytes(stride)
    for y in range(h):
        row_start = y * (stride + 1)
        ftype = raw[row_start]
        scan = bytearray(raw[row_start + 1 : row_start + 1 + stride])
        if ftype == 1:
            for i in range(3, stride):
                scan[i] = (scan[i] + scan[i - 3]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                scan[i] = (scan[i] + prev_row[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = scan[i - 3] if i >= 3 else 0
                scan[i] = (scan[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = scan[i - 3] if i >= 3 else 0
                b = prev_row[i]
                c = prev_row[i - 3] if i >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                scan[i] = (scan[i] + pr) & 0xFF
        prev_row = bytes(scan)
        if y1 <= y < y2:
            out.extend(scan[x1 * 3 : x2 * 3])
    return _encode_png_rgb(x2 - x1, y2 - y1, bytes(out))


def _crop_png_by_bbox(png_bytes: bytes, bbox: list[int]) -> bytes | None:
    if not bbox or len(bbox) != 4:
        return None
    try:
        from PIL import Image
    except ImportError:
        return _crop_png_rgb_stdlib(png_bytes, bbox)
    try:
        with Image.open(io.BytesIO(png_bytes)) as im:
            w, h = im.size
            x1 = max(0, min(w - 1, int(bbox[0])))
            y1 = max(0, min(h - 1, int(bbox[1])))
            x2 = max(x1 + 1, min(w, int(bbox[2])))
            y2 = max(y1 + 1, min(h, int(bbox[3])))
            if x2 - x1 < 4 or y2 - y1 < 4:
                return None
            cropped = im.crop((x1, y1, x2, y2))
            buf = io.BytesIO()
            cropped.save(buf, format="PNG")
            return buf.getvalue()
    except Exception:
        return None


def _prepare_element_image_bytes(png_bytes: bytes, task: str) -> bytes:
    """Apply PaddleOCR-VL-1.8 official element-mode Spotting upscale and max_pixels bounds."""
    try:
        from PIL import Image
    except ImportError:
        return png_bytes
    with Image.open(io.BytesIO(png_bytes)) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        changed = False
        if task == "spotting" and w < 1500 and h < 1500:
            rgb = rgb.resize((w * 2, h * 2), Image.Resampling.LANCZOS)
            w, h = rgb.size
            changed = True
        max_pixels = (2048 if task == "spotting" else 1280) * 28 * 28
        if w * h > max_pixels:
            scale = (max_pixels / float(w * h)) ** 0.5
            nw = max(28, int(w * scale))
            nh = max(28, int(h * scale))
            rgb = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
            changed = True
        if not changed:
            return png_bytes
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()


def render_input_pages(
    raw_bytes: bytes,
    filename: str,
    *,
    dpi: int = DEFAULT_DPI,
    pages_spec: str | None = None,
) -> list[dict]:
    """Convert uploaded image or PDF bytes into rendered PNG page dicts."""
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
                bitmap = doc[p_idx].render(scale=scale)
                pil_img = bitmap.to_pil().convert("RGB")
                buf = io.BytesIO()
                pil_img.save(buf, format="PNG")
                rendered.append(
                    {
                        "page": p_idx + 1,
                        "width": pil_img.width,
                        "height": pil_img.height,
                        "png": buf.getvalue(),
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


def resolve_confined_drive_path(raw_spec: str, drive_root: Path, data_dir: Path | None = None) -> Path:
    """Resolve user-supplied Drive path strictly inside MyDrive (or data_dir)."""
    if _common_resolve_drive_path is not None and data_dir is not None:
        return _common_resolve_drive_path(raw_spec, data_dir=data_dir, mydrive_root=drive_root)
    spec = (raw_spec or "").strip()
    if not spec:
        raise ValueError("Drive 路径不能为空")
    for prefix in ("drive://", "gdrive://"):
        if spec.startswith(prefix):
            spec = spec[len(prefix) :].lstrip("/")
            break
    if spec.startswith("MyDrive/"):
        spec = spec[len("MyDrive/") :]
    elif spec == "MyDrive":
        spec = "."
    root = drive_root.resolve()
    p = Path(spec)
    candidate = p.resolve() if p.is_absolute() else (root / p).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError(f"路径 {raw_spec!r} 越出允许的 Google Drive 目录")
    return candidate


def parse_multipart(content_type: str, body: bytes) -> tuple[dict[str, list[str]], dict[str, list[tuple[str, str, bytes]]]]:
    """Minimal RFC-7578 multipart/form-data parser using Python stdlib."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type or "", re.IGNORECASE)
    if not m:
        raise ValueError("multipart/form-data 缺少 boundary")
    boundary = (m.group(1) or m.group(2)).encode("latin-1")
    delim = b"--" + boundary
    fields: dict[str, list[str]] = {}
    files: dict[str, list[tuple[str, str, bytes]]] = {}

    for part in body.split(delim)[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        elif part.startswith(b"\n"):
            part = part[1:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        elif part.endswith(b"\n"):
            part = part[:-1]
        sep = b"\r\n\r\n" if b"\r\n\r\n" in part else b"\n\n"
        if sep not in part:
            continue
        hdr_raw, payload = part.split(sep, 1)
        hdr_lines = hdr_raw.decode("utf-8", errors="replace").splitlines()
        disp = ""
        part_ct = "application/octet-stream"
        for line in hdr_lines:
            low = line.lower()
            if low.startswith("content-disposition:"):
                disp = line
            elif low.startswith("content-type:"):
                part_ct = line.split(":", 1)[1].strip()
        name_m = re.search(r'name="([^"]+)"', disp)
        if not name_m:
            continue
        field_name = name_m.group(1)
        fn_m = re.search(r'filename="([^"]*)"', disp)
        if fn_m:
            files.setdefault(field_name, []).append((Path(fn_m.group(1)).name or "upload.bin", part_ct, payload))
        else:
            fields.setdefault(field_name, []).append(payload.decode("utf-8", errors="replace"))
    return fields, files


class SessionImageCache:
    """Bounded in-memory cache of rendered PNG pages, rectified pages, cropped figures, and HTML previews."""

    def __init__(self, max_sessions: int = 24):
        self.max_sessions = max_sessions
        self._lock = threading.Lock()
        self._data: OrderedDict[str, dict] = OrderedDict()

    def put(self, pages_png: list[bytes]) -> str:
        sid = secrets.token_hex(8)
        with self._lock:
            self._data[sid] = {"pages": list(pages_png), "rectified": {}, "crops": {}, "preview_html": ""}
            self._data.move_to_end(sid)
            while len(self._data) > self.max_sessions:
                self._data.popitem(last=False)
        return sid

    def attach_outputs(
        self,
        sid: str,
        raw_crops_by_page: list[dict[int, bytes]],
        html: str,
        rectified_by_page: dict[int, bytes] | None = None,
    ):
        with self._lock:
            entry = self._data.get(sid)
            if not entry:
                return
            for p_idx, crops in enumerate(raw_crops_by_page, 1):
                for elem_idx, png in (crops or {}).items():
                    entry["crops"][(p_idx, elem_idx)] = png
            for p_idx, rpng in (rectified_by_page or {}).items():
                entry["rectified"][p_idx] = rpng
            entry["preview_html"] = html or ""

    def get(self, sid: str, page_num: int) -> bytes | None:
        if not SESSION_ID_RE.match(sid) or page_num < 1:
            return None
        with self._lock:
            entry = self._data.get(sid)
            if not entry or page_num > len(entry["pages"]):
                return None
            return entry["pages"][page_num - 1]

    def get_rectified(self, sid: str, page_num: int) -> bytes | None:
        if not SESSION_ID_RE.match(sid) or page_num < 1:
            return None
        with self._lock:
            entry = self._data.get(sid)
            return entry["rectified"].get(page_num) if entry else None

    def get_crop(self, sid: str, page_num: int, elem_idx: int) -> bytes | None:
        if not SESSION_ID_RE.match(sid) or page_num < 1 or elem_idx < 1:
            return None
        with self._lock:
            entry = self._data.get(sid)
            return entry["crops"].get((page_num, elem_idx)) if entry else None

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

    def save(
        self,
        meta: dict,
        pages_png: list[bytes],
        exports: dict,
        *,
        hid: str | None = None,
        rectified_by_page: dict[int, bytes] | None = None,
    ) -> str:
        hid = hid or secrets.token_hex(8)
        target = self._entry_dir(hid)
        tmp = self.root / f".tmp-{hid}"
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            for idx, png in enumerate(pages_png, 1):
                (tmp / f"page_{idx}.png").write_bytes(png)
            for p_idx, rpng in (rectified_by_page or {}).items():
                (tmp / f"rectified_{int(p_idx)}.png").write_bytes(rpng)
            for p_idx, crops in enumerate(exports.get("raw_crops_by_page") or [], 1):
                for elem_idx, crop_png in (crops or {}).items():
                    (tmp / f"crop_p{p_idx}_{int(elem_idx)}.png").write_bytes(crop_png)
            (tmp / "result.md").write_text(exports.get("markdown") or "", encoding="utf-8")
            (tmp / "result.html").write_text(exports.get("html") or "", encoding="utf-8")
            (tmp / "result.txt").write_text(exports.get("plain_text") or "", encoding="utf-8")
            (tmp / "result.json").write_text(
                json.dumps(exports.get("json_doc") or {}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            full_meta = {**meta, "history_id": hid, "id": hid, "created_at_ts": time.time()}
            if "created_at" not in full_meta:
                full_meta["created_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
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
                entries.append((float(m.get("created_at_ts") or 0), p))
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
                hid = m.get("history_id") or m.get("id") or p.name
                src = m.get("source_name") or m.get("filename") or "document"
                items.append(
                    {
                        "history_id": hid,
                        "id": hid,
                        "source_name": src,
                        "filename": src,
                        "mode": m.get("mode") or "document",
                        "task": m.get("task") or "ocr",
                        "pages_total": m.get("pages_total") or 1,
                        "elapsed_ms": m.get("elapsed_ms") or 0,
                        "created_at": m.get("created_at") or "",
                        "created_at_ts": m.get("created_at_ts") or 0,
                    }
                )
            except Exception:
                continue
        items.sort(key=lambda x: x["created_at_ts"], reverse=True)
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
            if (d / f"rectified_{idx}.png").is_file():
                pg["rectified_image_url"] = f"/api/history/{hid}/rectified/{idx}.png"
            for item in pg.get("elements") or []:
                crop_file = d / f"crop_p{idx}_{int(item.get('index', 0))}.png"
                if crop_file.is_file():
                    item["crop_url"] = f"/api/history/{hid}/crop/{idx}/{int(item['index'])}.png"
        return {
            **meta,
            "history_id": hid,
            "source_name": meta.get("source_name") or meta.get("filename") or "document",
            "preview_html_url": f"/api/history/{hid}/preview.html",
            "markdown": (d / "result.md").read_text(encoding="utf-8") if (d / "result.md").is_file() else "",
            "html": (d / "result.html").read_text(encoding="utf-8") if (d / "result.html").is_file() else "",
            "plain_text": (d / "result.txt").read_text(encoding="utf-8") if (d / "result.txt").is_file() else "",
            "json_doc": json.loads((d / "result.json").read_text(encoding="utf-8")) if (d / "result.json").is_file() else {},
        }

    def page_png(self, hid: str, page_num: int) -> bytes | None:
        if page_num < 1:
            return None
        f = self._entry_dir(hid) / f"page_{page_num}.png"
        return f.read_bytes() if f.is_file() else None

    def rectified_png(self, hid: str, page_num: int) -> bytes | None:
        if page_num < 1:
            return None
        f = self._entry_dir(hid) / f"rectified_{page_num}.png"
        return f.read_bytes() if f.is_file() else None

    def crop_png(self, hid: str, page_num: int, elem_idx: int) -> bytes | None:
        if page_num < 1 or elem_idx < 1:
            return None
        f = self._entry_dir(hid) / f"crop_p{page_num}_{elem_idx}.png"
        return f.read_bytes() if f.is_file() else None

    def html_doc(self, hid: str) -> str | None:
        f = self._entry_dir(hid) / "result.html"
        return f.read_text(encoding="utf-8") if f.is_file() else None

    def delete(self, hid: str) -> bool:
        d = self._entry_dir(hid)
        if not d.is_dir():
            return False
        shutil.rmtree(d, ignore_errors=True)
        return True


class PaddleOCRVLEngine:
    """Thread-safe lazy adapter around PaddleOCR(pipeline_version='v1.8', vl_rec_backend='vllm-server')."""

    def __init__(self, vllm_url: str, vllm_model_name: str, layout_device: str = "gpu", vlm_only: bool = False):
        self.vllm_url = vllm_url
        self.vllm_model_name = vllm_model_name
        self.layout_device = layout_device
        self.vlm_only = vlm_only
        self._lock = threading.Lock()
        self._pipeline = None

    def is_available(self) -> bool:
        if self.vlm_only:
            return False
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    def is_loaded(self) -> bool:
        return self._pipeline is not None

    def _get_pipeline(self):
        if self._pipeline is not None:
            return self._pipeline
        from paddleocr import PaddleOCRVL

        device_spec = "cpu" if self.layout_device == "cpu" else "gpu:0"
        self._pipeline = PaddleOCRVL(
            pipeline_version="v1.8",
            vl_rec_backend="vllm-server",
            vl_rec_server_url=self.vllm_url,
            vl_rec_api_model_name=self.vllm_model_name,
            device=device_spec,
        )
        return self._pipeline

    @staticmethod
    def _extract_rectified_png(raw_res: Any) -> bytes | None:
        try:
            img_dict = getattr(raw_res, "img", None) or {}
            cand = None
            if isinstance(img_dict, dict):
                cand = img_dict.get("layout_deform_res_img") or img_dict.get("doc_preprocessor_res_img")
            if cand is None:
                return None
            from PIL import Image
            import numpy as np

            if isinstance(cand, np.ndarray):
                # OpenCV BGR -> RGB
                if cand.ndim == 3 and cand.shape[2] == 3:
                    cand = cand[:, :, ::-1]
                pil = Image.fromarray(cand)
            elif isinstance(cand, Image.Image):
                pil = cand.convert("RGB")
            else:
                return None
            buf = io.BytesIO()
            pil.save(buf, format="PNG")
            return buf.getvalue()
        except Exception:
            return None

    def run_document(
        self,
        rendered_pages: list[dict],
        *,
        use_layout_deform: bool = False,
        use_chart_recognition: bool = False,
        use_seal_recognition: bool = False,
        restructure_pages: bool = True,
        on_stage=None,
    ) -> tuple[list[dict], dict[int, bytes]]:
        if self.vlm_only:
            raise RuntimeError("当前服务以 --vlm-only 启动，请使用单区域专项 (element) 模式")
        with self._lock:
            pipeline = self._get_pipeline()
            with tempfile.TemporaryDirectory(prefix="paddleocr-vl-") as tmpdir:
                tmp_paths: list[str] = []
                for idx, pg in enumerate(rendered_pages, 1):
                    p = Path(tmpdir) / f"page_{idx}.png"
                    p.write_bytes(pg["png"])
                    tmp_paths.append(str(p))

                if on_stage:
                    on_stage("layout", "正在执行 PP-DocLayoutV4 版面检测与识别...")
                raw_results = pipeline.predict(
                    tmp_paths,
                    use_layout_deform=use_layout_deform,
                    use_chart_recognition=use_chart_recognition,
                    use_seal_recognition=use_seal_recognition,
                )
                if restructure_pages and len(raw_results) > 1:
                    if on_stage:
                        on_stage("restructure", "正在执行跨页表格合并与标题层级重组...")
                    raw_results = pipeline.restructure_pages(
                        raw_results,
                        merge_tables=True,
                        relevel_titles=True,
                    )

                pages_norm: list[dict] = []
                rectified_by_page: dict[int, bytes] = {}
                for idx, (pg, raw_res) in enumerate(zip(rendered_pages, raw_results), 1):
                    norm = normalize_paddleocr_result(raw_res, pg["page"], pg["width"], pg["height"])
                    rpng = self._extract_rectified_png(raw_res) if use_layout_deform else None
                    if rpng:
                        rectified_by_page[idx] = rpng
                    pages_norm.append(norm)
                return pages_norm, rectified_by_page


def create_server(host: str = "127.0.0.1", port: int = 8000, *, document_runner=None):
    """Create configured ThreadingHTTPServer instance."""
    data_dir = Path(os.environ.get("CT_DATA_DIR", "/content/paddleocr-vl/data")).resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    drive_root_str = os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive")
    vllm_url = (os.environ.get("CT_PADDLEOCR_VL_VLLM_URL") or "http://127.0.0.1:8090/v1").rstrip("/")
    served_names_raw = os.environ.get(
        "CT_PADDLEOCR_VL_SERVED_NAMES",
        "PaddlePaddle/PaddleOCR-VL-1.8,PaddleOCR-VL-1.8-0.9B,PaddleOCR-VL-1.8,paddleocr-vl",
    )
    served_names = [s.strip() for s in served_names_raw.split(",") if s.strip()]
    primary_alias = os.environ.get("CT_PADDLEOCR_VL_ALIAS") or "PaddleOCR-VL-1.8-0.9B"
    layout_device = (os.environ.get("CT_PADDLEOCR_VL_LAYOUT_DEVICE") or "gpu").strip().lower()
    vlm_only = _parse_bool(os.environ.get("CT_PADDLEOCR_VL_VLM_ONLY"), False)
    max_model_len = _env_int("CT_PADDLEOCR_VL_MAX_MODEL_LEN", 16384)
    max_num_seqs = _env_int("CT_PADDLEOCR_VL_MAX_NUM_SEQS", 16)
    gpu_info = os.environ.get("CT_PADDLEOCR_VL_GPU_INFO", "")

    history = HistoryStore(data_dir)
    sessions = SessionImageCache()
    specimen_cache = build_specimen_png()
    engine = PaddleOCRVLEngine(vllm_url, served_names[0] if served_names else primary_alias, layout_device, vlm_only)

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

    def _layout_available() -> bool:
        return True if document_runner is not None else engine.is_available()

    def _runtime_info() -> dict:
        ready, models = _vllm_ready()
        drive_root = Path(drive_root_str)
        return {
            "ok": ready,
            "service": "paddleocr-vl",
            "model": primary_alias,
            "model_repo": "PaddlePaddle/PaddleOCR-VL-1.8",
            "aliases": served_names,
            "vllm_ready": ready,
            "vllm_models": [m.get("id") for m in models if isinstance(m, dict)],
            "layout_engine_available": _layout_available(),
            "layout_engine_loaded": engine.is_loaded(),
            "layout_device": layout_device,
            "vlm_only": vlm_only,
            "max_model_len": max_model_len,
            "max_num_seqs": max_num_seqs,
            "gpu": gpu_info,
            "drive_available": drive_root.is_dir(),
            "default_dpi": DEFAULT_DPI,
            "max_pdf_pages": MAX_PDF_PAGES,
            "modes": list(VALID_MODES),
            "element_tasks": list(ELEMENT_TASKS),
            "task_prompts": TASK_PROMPTS,
            "history_count": history.count(),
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
            "stream": stream,
            **({"stream_options": {"include_usage": True}} if stream else {}),
        }

    def _stream_vlm_element(png_bytes: bytes, task: str, prompt: str, max_tokens: int, on_delta):
        prepared = _prepare_element_image_bytes(png_bytes, task)
        payload = _build_vllm_chat_payload(prepared, prompt, max_tokens, stream=True)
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
            last_emit = 0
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
                        if on_delta and (approx_tokens - last_emit >= 8 or "\n" in delta_txt):
                            last_emit = approx_tokens
                            on_delta("".join(chunks), approx_tokens, round((time.monotonic() - t0) * 1000))
        finally:
            conn.close()

        raw_txt = strip_model_eos("".join(chunks))
        elapsed_ms = round((time.monotonic() - t0) * 1000)
        comp_tokens = int(usage.get("completion_tokens") or approx_tokens or max(1, len(raw_txt) // 4))
        return raw_txt, {"prompt_tokens": int(usage.get("prompt_tokens") or 0), "completion_tokens": comp_tokens}, elapsed_ms

    def _sync_vlm_element(png_bytes: bytes, task: str, prompt: str, max_tokens: int):
        t0 = time.monotonic()
        prepared = _prepare_element_image_bytes(png_bytes, task)
        payload = _build_vllm_chat_payload(prepared, prompt, max_tokens, stream=False)
        code, obj = _vllm_request("/chat/completions", payload, timeout=300)
        if code != 200:
            raise RuntimeError(f"vLLM HTTP {code}: {obj.get('error') or obj}")
        choices = obj.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content")) if choices else ""
        raw_txt = strip_model_eos(content or "")
        usage = obj.get("usage") or {}
        elapsed_ms = round((time.monotonic() - t0) * 1000)
        comp_tokens = int(usage.get("completion_tokens") or max(1, len(raw_txt) // 4))
        return raw_txt, {"prompt_tokens": int(usage.get("prompt_tokens") or 0), "completion_tokens": comp_tokens}, elapsed_ms

    def _element_text_to_blocks(raw_txt: str, task: str, width: int, height: int) -> list[dict]:
        if task == "spotting" or (task == "seal" and LOC_VAL_RE.search(raw_txt)):
            return parse_spotting_output(raw_txt, width, height)
        if task == "table":
            _thtml, md_tbl, tbl_data = otsl_to_html_and_markdown(raw_txt)
            return [
                {
                    "index": 1,
                    "order": 1,
                    "label": "table",
                    "category_group": "table",
                    "bbox": [0, 0, width, height],
                    "polygon": [[0, 0], [width, 0], [width, height], [0, height]],
                    "content": md_tbl or raw_txt,
                    **({"table": tbl_data} if tbl_data else {}),
                }
            ]
        grp = "formula" if task == "formula" else "chart" if task == "chart" else "seal" if task == "seal" else "text"
        return [
            {
                "index": 1,
                "order": 1,
                "label": task,
                "category_group": grp,
                "bbox": [0, 0, width, height],
                "polygon": [[0, 0], [width, 0], [width, height], [0, height]],
                "content": raw_txt,
            }
        ]

    def _save_exports_to_drive(filename: str, exports: dict, drive_out_spec: str | None) -> str:
        root = Path(drive_root_str).resolve()
        if not root.is_dir():
            raise ValueError("Drive 未挂载，无法写入输出")
        stem = Path(filename or "document").stem or "document"
        if drive_out_spec and drive_out_spec.strip():
            target_dir = resolve_confined_drive_path(drive_out_spec, root, data_dir)
        else:
            target_dir = (root / "colab-llm" / "paddleocr-vl" / "outputs" / stem).resolve()
        if not target_dir.is_relative_to(root):
            raise ValueError("Drive 输出目录越界")
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / f"{stem}.md").write_text(exports.get("markdown") or "", encoding="utf-8")
        (target_dir / f"{stem}.html").write_text(exports.get("html") or "", encoding="utf-8")
        (target_dir / f"{stem}.txt").write_text(exports.get("plain_text") or "", encoding="utf-8")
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
        rectified_by_page: dict[int, bytes],
        parsed_in: dict,
        total_prompt_toks: int,
        total_comp_toks: int,
        t0: float,
    ) -> dict:
        raw_crops_by_page: list[dict[int, bytes]] = []
        for idx, pg_rec in enumerate(pages_meta, 1):
            src_png = rectified_by_page.get(idx) or rendered[idx - 1]["png"]
            page_crops: dict[int, bytes] = {}
            for blk in pg_rec.get("elements") or []:
                if blk.get("category_group") in ("image", "chart", "seal"):
                    crop = _crop_png_by_bbox(src_png, blk.get("bbox") or [])
                    if crop:
                        b_idx = int(blk["index"])
                        page_crops[b_idx] = crop
                        blk["crop_url"] = f"/api/history/{hid}/crop/{idx}/{b_idx}.png"
            raw_crops_by_page.append(page_crops)
            if idx in rectified_by_page:
                pg_rec["rectified_image_url"] = f"/api/history/{hid}/rectified/{idx}.png"

        exports = build_document_exports(pages_meta, title=parsed_in["filename"], raw_crops_by_page=raw_crops_by_page)
        exports["raw_crops_by_page"] = raw_crops_by_page

        total_ms = round((time.monotonic() - t0) * 1000)
        saved_path = ""
        if parsed_in["save_to_drive"]:
            saved_path = _save_exports_to_drive(parsed_in["filename"], exports, parsed_in["save_drive_dir"])

        usage_sum = {"prompt_tokens": total_prompt_toks, "completion_tokens": total_comp_toks}
        meta = {
            "source_name": parsed_in["filename"],
            "filename": parsed_in["filename"],
            "mode": parsed_in["mode"],
            "task": parsed_in["task"],
            "prompt": parsed_in["prompt"],
            "pages_total": len(pages_meta),
            "pages": pages_meta,
            "usage": usage_sum,
            "elapsed_ms": total_ms,
            "saved_path": saved_path,
        }
        history.save(meta, [p["png"] for p in rendered], exports, hid=hid, rectified_by_page=rectified_by_page)
        sessions.attach_outputs(sid, raw_crops_by_page, exports["html"], rectified_by_page=rectified_by_page)
        return {
            "ok": True,
            "history_id": hid,
            "session_id": sid,
            "preview_html_url": f"/api/history/{hid}/preview.html",
            "source_name": parsed_in["filename"],
            "filename": parsed_in["filename"],
            "mode": parsed_in["mode"],
            "task": parsed_in["task"],
            "prompt": parsed_in["prompt"],
            "pages_total": len(pages_meta),
            "pages": pages_meta,
            "markdown": exports["markdown"],
            "html": exports["html"],
            "plain_text": exports["plain_text"],
            "json_doc": exports["json_doc"],
            "usage": usage_sum,
            "elapsed_ms": total_ms,
            "saved_path": saved_path,
        }

    def _run_doc_pipeline(rendered: list[dict], parsed_in: dict, on_stage=None):
        if document_runner is not None:
            return document_runner(rendered, parsed_in, on_stage)
        return engine.run_document(
            rendered,
            use_layout_deform=parsed_in["use_layout_deform"],
            use_chart_recognition=parsed_in["use_chart_recognition"],
            use_seal_recognition=parsed_in["use_seal_recognition"],
            restructure_pages=parsed_in["restructure_pages"],
            on_stage=on_stage,
        )

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            sys.stderr.write(f"[paddleocr-vl] {self.address_string()} - {fmt % args}\n")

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
                    resolved = resolve_confined_drive_path(_f("drive_path") or "", Path(drive_root_str), data_dir)
                    if not resolved.is_file():
                        raise FileNotFoundError(f"Drive 文件不存在: {resolved.name}")
                    filename = resolved.name
                    raw_bytes = resolved.read_bytes()
                else:
                    raise ValueError("请上传文件、提供 drive_path 或启用 use_sample")

                mode, task, prompt = normalize_mode_and_task(_f("mode"), _f("task"))
                return {
                    "raw_bytes": raw_bytes,
                    "filename": filename,
                    "mode": mode,
                    "task": task,
                    "prompt": prompt,
                    "use_layout_deform": _parse_bool(_f("use_layout_deform"), False),
                    "use_chart_recognition": _parse_bool(_f("use_chart_recognition"), False),
                    "use_seal_recognition": _parse_bool(_f("use_seal_recognition"), False),
                    "restructure_pages": _parse_bool(_f("restructure_pages"), True),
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
                resolved = resolve_confined_drive_path(str(payload["drive_path"]), Path(drive_root_str), data_dir)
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

            mode, task, prompt = normalize_mode_and_task(payload.get("mode"), payload.get("task"))
            return {
                "raw_bytes": raw_bytes,
                "filename": filename,
                "mode": mode,
                "task": task,
                "prompt": prompt,
                "use_layout_deform": _parse_bool(payload.get("use_layout_deform"), False),
                "use_chart_recognition": _parse_bool(payload.get("use_chart_recognition"), False),
                "use_seal_recognition": _parse_bool(payload.get("use_seal_recognition"), False),
                "restructure_pages": _parse_bool(payload.get("restructure_pages"), True),
                "dpi": int(payload.get("dpi") or DEFAULT_DPI),
                "pages_spec": payload.get("pages"),
                "max_tokens": int(payload.get("max_tokens") or DEFAULT_MAX_TOKENS),
                "save_to_drive": _parse_bool(payload.get("save_to_drive"), False),
                "save_drive_dir": payload.get("save_drive_dir"),
            }

        def do_GET(self):
            parsed_req = urllib.parse.urlparse(self.path)
            path = parsed_req.path
            if path in ("/", "/demo"):
                nonce = secrets.token_urlsafe(16)
                boot = _runtime_info()
                hid_q = (urllib.parse.parse_qs(parsed_req.query).get("hid") or [""])[0].strip()
                if HISTORY_ID_RE.match(hid_q) and history.get(hid_q) is not None:
                    boot["initial_history_id"] = hid_q
                html = render_paddleocr_vl_ui(nonce, boot).encode("utf-8")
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
                self._send_json(
                    200 if ready else 503,
                    {
                        "ok": ready,
                        "vllm_ready": ready,
                        "layout_engine_available": _layout_available(),
                        "layout_engine_loaded": engine.is_loaded(),
                        "model": primary_alias,
                        "gpu": gpu_info,
                    },
                )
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
                m_rect = re.fullmatch(r"/api/session/([a-f0-9]{12,32})/rectified/(\d+)\.png", path)
                if m_rect:
                    png = sessions.get_rectified(m_rect.group(1), int(m_rect.group(2)))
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
                    self._send_bytes(200, "image/png", png) if png is not None else self._send_json(404, {"error": "历史页面图像不存在"})
                    return

                m_rect = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/rectified/(\d+)\.png", path)
                if m_rect:
                    try:
                        png = history.rectified_png(m_rect.group(1), int(m_rect.group(2)))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_bytes(200, "image/png", png) if png is not None else self._send_json(404, {"error": "矫正图像不存在"})
                    return

                m_crop = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/crop/(\d+)/(\d+)\.png", path)
                if m_crop:
                    try:
                        png = history.crop_png(m_crop.group(1), int(m_crop.group(2)), int(m_crop.group(3)))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_bytes(200, "image/png", png) if png is not None else self._send_json(404, {"error": "裁剪图像不存在"})
                    return

                m_prev = re.fullmatch(r"/api/history/([a-f0-9]{12,32})/preview\.html", path)
                if m_prev:
                    try:
                        html_str = history.html_doc(m_prev.group(1))
                    except ValueError as exc:
                        self._send_json(400, {"error": str(exc)})
                        return
                    self._send_sandboxed_html(html_str) if html_str is not None else self._send_json(404, {"error": "HTML 预览不存在"})
                    return

                hid = path[len("/api/history/") :].strip("/")
                try:
                    item = history.get(hid)
                except ValueError as exc:
                    self._send_json(400, {"error": str(exc)})
                    return
                self._send_json(200, item) if item is not None else self._send_json(404, {"error": "历史记录不存在"})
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
                            "data": [{"id": name, "object": "model", "created": now, "owned_by": "PaddlePaddle"} for name in served_names],
                        },
                    )
                return

            if path.startswith("/v1/models/"):
                mid = urllib.parse.unquote(path[len("/v1/models/") :])
                if mid in served_names:
                    self._send_json(200, {"id": mid, "object": "model", "created": int(time.time()), "owned_by": "PaddlePaddle"})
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
                self._send_json(200, {"ok": True, "deleted": hid}) if deleted else self._send_json(404, {"error": "历史记录不存在"})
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
                    target = resolve_confined_drive_path(rel or ".", root, data_dir)
                    if not target.is_dir():
                        self._send_json(404, {"error": f"目录不存在: {rel}"})
                        return
                    files = []
                    entries = []
                    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                        if child.name.startswith("."):
                            continue
                        if child.is_file() and child.suffix.lower() not in SUPPORTED_DOC_EXTS:
                            continue
                        rel_p = str(child.relative_to(root))
                        sz = child.stat().st_size if child.is_file() else 0
                        entries.append(
                            {
                                "name": child.name,
                                "rel_path": rel_p,
                                "is_dir": child.is_dir(),
                                "size_kb": round(sz / 1024, 1),
                            }
                        )
                        if child.is_file():
                            files.append(
                                {
                                    "name": child.name,
                                    "drive_path": f"drive://{rel_p}",
                                    "size": sz,
                                }
                            )
                    cur_rel = "" if target == root else str(target.relative_to(root))
                    self._send_json(200, {"ok": True, "path": cur_rel, "files": files, "entries": entries})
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
                    pages_out: list[dict] = []
                    rectified_by_page: dict[int, bytes] = {}
                    total_prompt_toks = 0
                    total_comp_toks = 0

                    if parsed_in["mode"] == "document":
                        if not _layout_available():
                            self._send_json(503, {"error": "PP-DocLayoutV4 文档解析引擎当前不可用"})
                            return
                        pages_norm, rectified_by_page = _run_doc_pipeline(rendered, parsed_in)
                        for idx, (pg, norm) in enumerate(zip(rendered, pages_norm)):
                            pages_out.append(
                                {
                                    **norm,
                                    "image_url": f"/api/session/{sid}/page/{idx + 1}.png",
                                    **({"rectified_image_url": f"/api/session/{sid}/rectified/{idx + 1}.png"} if (idx + 1) in rectified_by_page else {}),
                                }
                            )
                    else:
                        for idx, pg in enumerate(rendered):
                            raw_txt, usage, ms = _sync_vlm_element(
                                pg["png"],
                                parsed_in["task"],
                                parsed_in["prompt"],
                                parsed_in["max_tokens"],
                            )
                            elems = _element_text_to_blocks(raw_txt, parsed_in["task"], pg["width"], pg["height"])
                            total_prompt_toks += usage["prompt_tokens"]
                            total_comp_toks += usage["completion_tokens"]
                            pages_out.append(
                                {
                                    "page": pg["page"],
                                    "width": pg["width"],
                                    "height": pg["height"],
                                    "image_url": f"/api/session/{sid}/page/{idx + 1}.png",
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
                        rectified_by_page=rectified_by_page,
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
                    if parsed_in["mode"] == "document" and not _layout_available():
                        self._send_json(503, {"error": "PP-DocLayoutV4 文档解析引擎当前不可用"})
                        return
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
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()

                def _emit(ev_name: str, payload: dict):
                    chunk = f"event: {ev_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()

                try:
                    _emit("start", {"pages_total": len(rendered), "mode": parsed_in["mode"], "prompt": parsed_in["prompt"], "dpi": parsed_in["dpi"]})
                    t0 = time.monotonic()
                    pages_out: list[dict] = []
                    rectified_by_page: dict[int, bytes] = {}
                    total_prompt_toks = 0
                    total_comp_toks = 0

                    if parsed_in["mode"] == "document":
                        for idx, pg in enumerate(rendered):
                            _emit(
                                "page_start",
                                {
                                    "page": pg["page"],
                                    "page_index": idx,
                                    "pages_total": len(rendered),
                                    "width": pg["width"],
                                    "height": pg["height"],
                                    "image_url": f"/api/session/{sid}/page/{idx + 1}.png",
                                },
                            )
                        pages_norm, rectified_by_page = _run_doc_pipeline(
                            rendered,
                            parsed_in,
                            on_stage=lambda stg, msg: _emit("stage", {"stage": stg, "message": msg}),
                        )
                        for idx, (pg, norm) in enumerate(zip(rendered, pages_norm)):
                            p_rec = {
                                **norm,
                                "image_url": f"/api/session/{sid}/page/{idx + 1}.png",
                                **({"rectified_image_url": f"/api/session/{sid}/rectified/{idx + 1}.png"} if (idx + 1) in rectified_by_page else {}),
                            }
                            pages_out.append(p_rec)
                            _emit("page_done", {"page_index": idx, **p_rec})
                    else:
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
                                _emit(
                                    "delta",
                                    {
                                        "page": _pg,
                                        "page_index": _idx,
                                        "tokens": tok_count,
                                        "elapsed_ms": elapsed_ms,
                                        "partial_text": partial_txt,
                                    },
                                )

                            raw_txt, usage, ms = _stream_vlm_element(
                                pg["png"],
                                parsed_in["task"],
                                parsed_in["prompt"],
                                parsed_in["max_tokens"],
                                _on_delta,
                            )
                            elems = _element_text_to_blocks(raw_txt, parsed_in["task"], pg["width"], pg["height"])
                            total_prompt_toks += usage["prompt_tokens"]
                            total_comp_toks += usage["completion_tokens"]
                            p_rec = {
                                "page": pg["page"],
                                "width": pg["width"],
                                "height": pg["height"],
                                "image_url": img_url,
                                "elements": elems,
                                "usage": usage,
                                "elapsed_ms": ms,
                            }
                            pages_out.append(p_rec)
                            _emit("page_done", {"page_index": idx, **p_rec})

                    done_payload = _finalize_document(
                        hid=hid,
                        sid=sid,
                        rendered=rendered,
                        pages_meta=pages_out,
                        rectified_by_page=rectified_by_page,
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
                    payload.pop("mm_processor_kwargs", None)
                    if isinstance(payload.get("extra_body"), dict):
                        payload["extra_body"].pop("mm_processor_kwargs", None)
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
                            self.send_header("Connection", "close")
                            self.close_connection = True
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
    host = os.environ.get("CT_PADDLEOCR_VL_HOST", "127.0.0.1")
    port = _env_int("CT_SERVICE_PORT", 8000)
    srv = create_server(host, port)
    sys.stderr.write(f"[paddleocr-vl] listening on {host}:{port}\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
