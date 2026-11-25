"""LiteParse document parsing API & Web UI server (OCRia-nano-1 + OCRia-1 via vLLM)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import inspect
import io
import json
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from liteparse_ui import make_csp, render_ui_html

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif", ".svg"}
SUPPORTED_OFFICE_EXTS = {
    ".doc", ".docx", ".docm", ".odt", ".rtf",
    ".ppt", ".pptx", ".pptm", ".odp",
    ".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".tsv",
}
SUPPORTED_EXTS = {".pdf"} | SUPPORTED_IMAGE_EXTS | SUPPORTED_OFFICE_EXTS

JOB_ID_RE = re.compile(r"^[a-f0-9]{12,32}$")
PAGE_SPEC_RE = re.compile(r"^\s*\d+(?:\s*-\s*\d+)?(?:\s*,\s*\d+(?:\s*-\s*\d+)?)*\s*$")
FENCE_RE = re.compile(r"```markdown\n(.*?)(?:\n```|$)", re.S)
HEADER_FOOTER_RE = re.compile(r"<page_(?:header|footer)>.*?</page_(?:header|footer)>", re.S | re.I)

DEFAULT_OCRIA1_PROMPT = (
    "Transcribe this Page in markdown, be as accurate as possible in your transcription, do not describe/summarize.\n\n"
    "Formatting:\n"
    "- Use ** for bold text and * for italic text.\n"
    "- Use ~~ text ~~ for strikethrough text. Only use this for text that is visually stricken through.\n"
    "- Use <mark> and </mark> tags for highlighted text, aka text to wich a stabilo hilight was applied Only use to hilight sentence or words, not full block of text/tables. Use HTML color names for different colors of highlight, e.g. <mark style=\"background-color: blue\">text</mark>. Do not use mark for first cell of a table, as it is often used for the header and should not be highlighted.\n"
    "- Use <u> and </u> tags for underlined text.\n"
    "- Use \\* for bullet points and - for sub-bullets.\n"
    "- Use > for blockquotes.\n"
    "- Use ` for inline code.\n"
    "- Use ``` for code blocks.\n"
    "- Use [ ] for empty checkboxes.\n"
    "- Use [x] for checked checkboxes.\n"
    "- Use <sub> and </sub> for subscript text.\n"
    "- Use <sup> and </sup> for superscript text.\n"
    "- Use [___] for empty fields to fill, if the field is already filled, represent them as field content in markdown.\n"
    "- Use $...$ for inline equations and $$...$$ for display equations. Do NOT use \\(...\\) or \\[...\\] — the corpus uses dollar delimiters (43,604 inline occurrences against 35 in the parenthesis form).\n"
    "- Chemical formulas are NOT LaTeX: write them as plain text with <sub> and <sup>, e.g. K<sub>3</sub>Fe(CN)<sub>6</sub> and 2H<sub>2</sub>O, never $K_3Fe(CN)_6$. Reserve $...$ for real mathematics.\n\n"
    "Tables:\n"
    "- Output tables in HTML when possible.\n"
    "- Table should not be use for page formatting (column or grid like layout), but only for tabular data.\n"
    "- Some table may be irregular, with merged cells, missing cells, or inconsistent formatting, or have an exotic structure (like a triangular table). Do your best to represent the table accurately with correct reading order.\n\n"
    "Charts, Graphs, and Figures:\n"
    "- IMPORTANT: Every chart or graph MUST be converted into an HTML <table>. This is non-negotiable. The table represent the chart data, not the chart layout. Focus on accurately capturing the underlying data and relationships in the table format.\n"
    "- FORBIDDEN outputs for charts: <iframe>, <embed>, <canvas>, <img>, <object>, links, URLs, or plain-text descriptions. Using any of these for a chart is an automatic FAIL.\n"
    "- MERMAID FALLBACK: For diagrams, figures and flowcharts that are better represented as a graph than as a table (architecture diagrams, flowcharts, org charts, entity relationships), use Mermaid syntax INSTEAD of an HTML table and output it between ```mermaid and ``` tags. This exception applies ONLY to diagrams; a chart or graph plotting data values is still an HTML <table>.\n\n"
    "Images:\n"
    "- Transcribe any text printed inside the image as markdown.\n"
    "- Reference the image itself as ![label: description], where label is exactly one of: logo, icon, photo, illustration, screenshot, map, signature, seal, code, drawing, image. Use the caption or wording the page itself prints for the description; do not invent one, and do not describe an image the page says nothing about.\n\n"
    "Page furniture:\n"
    "- Output the page header (if any) between <page_header> and </page_header> tags.\n"
    "- Output the page footer (if any) between <page_footer> and </page_footer> tags.\n"
    "- Output the printed page number (if any) between <page_number> and </page_number> tags, nested inside the header or footer band it sits in.\n\n"
    "Watermarks:\n"
    "- Output a watermark stamped across the page (DRAFT, OBSOLETE, CONFIDENTIAL) between <watermark> and </watermark> tags, not as body text.\n\n"
    "Multi-column Text:\n"
    "- Unroll multi-column text into a single column format.\n\n"
    "Completeness:\n"
    "- Ensure ALL content from the page is transcribed without omissions.\n"
    "- As this is a transcription task, fidelity is of upmost importance. You should NEVER truncate or shorten tabular data. Any instance of table data that looks like \"[...table data continues in rows n - m ...]\" or omits rows or columns will result in an automatic FAIL.\n\n"
    "Accuracy:\n"
    "- Maintain text and formatting as close to the original as possible within the constraints of Markdown syntax.\n\n"
    "Handwriting / Cursive Text:\n"
    "- If the page contains handwriting or cursive text, ignore the OCR output for those sections and rely solely on the screenshot to transcribe that content.\n\n"
    "Output result between ```markdown and ```\n"
)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def _parse_bool_flag(value, default: bool = False) -> bool:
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
    """Pure-stdlib multipart/form-data parser (Python 3.10–3.14 compatible, no ``cgi``)."""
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
            filename = Path(fn_m.group(1)).name or "upload.bin"
            files.setdefault(field_name, []).append((filename, part_ctype, payload))
        else:
            fields.setdefault(field_name, []).append(payload.decode("utf-8", errors="replace"))
    return fields, files


def parse_page_spec(spec: str | None, total_pages: int) -> list[int]:
    """Parse 1-based page range spec like ``'1-3,5'`` into sorted unique page numbers."""
    if total_pages < 1:
        return []
    if spec is None or not str(spec).strip():
        return list(range(1, total_pages + 1))
    text = str(spec).strip()
    if not PAGE_SPEC_RE.match(text):
        raise ValueError(f"无效的页码范围: {spec!r}（示例: 1-5,8）")
    selected: set[int] = set()
    for token in text.split(","):
        token = token.strip()
        if "-" in token:
            lo_s, hi_s = token.split("-", 1)
            lo, hi = int(lo_s.strip()), int(hi_s.strip())
            if lo < 1 or hi < lo:
                raise ValueError(f"无效的页码区间: {token!r}")
            for p in range(lo, min(hi, total_pages) + 1):
                selected.add(p)
        else:
            p = int(token)
            if p < 1:
                raise ValueError(f"页码必须 >= 1: {token!r}")
            if p <= total_pages:
                selected.add(p)
    return sorted(selected)


def strip_markdown_fence(text: str, *, keep_headers_footers: bool = True) -> str:
    """Extract the inner Markdown from OCRia-1's `````markdown`` fence."""
    raw = str(text or "")
    match = FENCE_RE.search(raw)
    body = match.group(1) if match else raw.strip()
    if not keep_headers_footers:
        body = HEADER_FOOTER_RE.sub("", body)
        body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def extract_ocria1_text(payload: dict) -> tuple[str, dict]:
    """Extract assistant content and token usage from an OpenAI chat completion response."""
    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("OCRia-1 返回空 choices")
    msg = (choices[0] or {}).get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not isinstance(content, str):
        raise RuntimeError("OCRia-1 返回非文本内容")
    return content, (payload.get("usage") or {})


def downscale_image_bytes(png_bytes: bytes, max_pixels: int = 4_100_000) -> tuple[bytes, int, int]:
    """Resize PNG bytes proportionally when pixel area exceeds ``max_pixels``."""
    from PIL import Image

    with Image.open(io.BytesIO(png_bytes)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        if max_pixels > 0 and w * h > max_pixels:
            scale = (max_pixels / float(w * h)) ** 0.5
            nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
            resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS", Image.LANCZOS)
            rgb = rgb.resize((nw, nh), resampling)
            w, h = rgb.size
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue(), w, h


def page_needs_ocria1(entry: dict) -> bool:
    """Return True when LiteParse complexity signals indicate OCRia-1 should handle the page."""
    if bool(entry.get("needs_ocr")):
        return True
    if entry.get("reasons"):
        return True
    layout = entry.get("layout") or {}
    return bool(layout.get("is_complex"))


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _serialize_rect(rect) -> dict | None:
    if rect is None:
        return None
    if isinstance(rect, dict):
        return {
            "x": float(rect.get("x", 0)),
            "y": float(rect.get("y", 0)),
            "width": float(rect.get("width", 0)),
            "height": float(rect.get("height", 0)),
        }
    return {
        "x": float(getattr(rect, "x", 0)),
        "y": float(getattr(rect, "y", 0)),
        "width": float(getattr(rect, "width", 0)),
        "height": float(getattr(rect, "height", 0)),
    }


def _serialize_block(blk) -> dict:
    if isinstance(blk, dict):
        return blk
    item = {
        "kind": getattr(blk, "kind", "block"),
        "text": getattr(blk, "text", None),
        "level": getattr(blk, "level", None),
        "bbox": _serialize_rect(getattr(blk, "bbox", None)),
    }
    lines = getattr(blk, "lines", None)
    if lines is not None:
        item["lines"] = list(lines)
    return item


class LiteParseEngine:
    """Adapter around ``liteparse.LiteParse`` and the local OCRia-1 vLLM OpenAI endpoint."""

    def __init__(
        self,
        *,
        enable_nano: bool = True,
        enable_ocria1: bool = True,
        vllm_url: str = "http://127.0.0.1:8090/v1",
        vllm_model: str = "ocria-1",
        prompt_text: str | None = None,
        workers: int = 4,
    ) -> None:
        self.enable_nano = enable_nano
        self.enable_ocria1 = enable_ocria1
        self.vllm_url = vllm_url.rstrip("/")
        self.vllm_model = vllm_model
        self.prompt_text = prompt_text if prompt_text is not None else self._load_prompt()
        self.workers = max(1, int(workers))

    @staticmethod
    def _load_prompt() -> str:
        pfile = Path(os.environ.get("CT_LITEPARSE_PROMPT_FILE", "/content/liteparse/models/ocria-1/prompt.txt"))
        if pfile.is_file():
            txt = pfile.read_text(encoding="utf-8", errors="replace").strip()
            if txt:
                return txt
        return DEFAULT_OCRIA1_PROMPT

    @staticmethod
    def _build_parser(**kwargs):
        from liteparse import LiteParse

        sig = inspect.signature(LiteParse.__init__)
        accepted = set(sig.parameters.keys()) - {"self"}
        filtered = {k: v for k, v in kwargs.items() if k in accepted and v is not None}
        return LiteParse(**filtered)

    def check_vllm_health(self, timeout: float = 5.0) -> tuple[bool, str]:
        if not self.enable_ocria1:
            return False, "disabled"
        req = urllib.request.Request(f"{self.vllm_url}/models", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    return False, f"HTTP {resp.status}"
                data = json.loads(resp.read().decode("utf-8"))
                ids = [m.get("id") for m in (data.get("data") or []) if isinstance(m, dict)]
                if self.vllm_model in ids or ids:
                    return True, "ready"
                return False, "no_models"
        except Exception as exc:
            return False, str(exc)

    def is_complex(self, file_path: Path) -> list[dict]:
        parser = self._build_parser(quiet=True)
        stats = parser.is_complex(str(file_path))
        out = []
        for s in stats:
            layout = getattr(s, "layout", None)
            out.append({
                "page_number": int(getattr(s, "page_number", 0)),
                "text_length": int(getattr(s, "text_length", 0)),
                "text_coverage": float(getattr(s, "text_coverage", 0.0)),
                "needs_ocr": bool(getattr(s, "needs_ocr", False)),
                "reasons": list(getattr(s, "reasons", []) or []),
                "layout": (
                    {
                        "column_count": int(getattr(layout, "column_count", 1)),
                        "ruled_table_count": int(getattr(layout, "ruled_table_count", 0)),
                        "figure_count": int(getattr(layout, "figure_count", 0)),
                        "is_complex": bool(getattr(layout, "is_complex", False)),
                        "reasons": list(getattr(layout, "reasons", []) or []),
                    }
                    if layout is not None
                    else None
                ),
            })
        return out

    def screenshot_pages(
        self, file_path: Path, page_numbers: list[int] | None = None, dpi: int = 300
    ) -> list[dict]:
        parser = self._build_parser(dpi=float(dpi), quiet=True)
        shots = parser.screenshot(str(file_path), page_numbers=page_numbers)
        return [
            {
                "page_num": int(getattr(s, "page_num", idx + 1)),
                "width": int(getattr(s, "width", 0)),
                "height": int(getattr(s, "height", 0)),
                "image_bytes": bytes(getattr(s, "image_bytes", b"")),
            }
            for idx, s in enumerate(shots)
        ]

    def parse_with_nano(
        self,
        file_path: Path,
        *,
        target_pages: str | None = None,
        dpi: int | None = None,
        ocr_backend: str = "ocria-nano",
        keep_headers_footers: bool = False,
        extract_blocks: bool = True,
    ) -> dict:
        if not self.enable_nano:
            raise RuntimeError("当前实例未启用 ocria-nano 模型")
        t0 = time.monotonic()
        ocr_enabled = ocr_backend != "none"
        parser_kwargs = dict(
            ocr_enabled=ocr_enabled,
            ocr_backend=(ocr_backend if ocr_enabled else None),
            target_pages=target_pages,
            dpi=float(dpi if dpi is not None else 250),
            output_format="markdown",
            keep_headers_footers=keep_headers_footers,
            extract_blocks=extract_blocks,
            num_workers=self.workers,
            quiet=True,
        )
        parser = self._build_parser(**parser_kwargs)
        result = parser.parse(str(file_path))
        elapsed_ms = round((time.monotonic() - t0) * 1000)
        pages = []
        for p in getattr(result, "pages", []) or []:
            md = getattr(p, "markdown", None) or getattr(p, "text", "") or ""
            txt = getattr(p, "text", None) or md
            raw_blocks = getattr(p, "blocks", None)
            blocks = [_serialize_block(b) for b in raw_blocks] if raw_blocks else []
            pages.append({
                "page_num": int(getattr(p, "page_num", len(pages) + 1)),
                "width": float(getattr(p, "width", 0.0)),
                "height": float(getattr(p, "height", 0.0)),
                "markdown": md,
                "text": txt,
                "blocks": blocks,
                "model_used": "ocria-nano",
                "elapsed_ms": round(elapsed_ms / max(1, len(getattr(result, "pages", []) or [1]))),
            })
        full_md = "\n\n---\n\n".join(p["markdown"] for p in pages if p["markdown"].strip()) or (getattr(result, "text", "") or "")
        full_txt = "\n\n".join(p["text"] for p in pages if p["text"].strip()) or (getattr(result, "text", "") or "")
        return {
            "total_pages": int(getattr(result, "total_pages", len(pages)) or len(pages)),
            "markdown": full_md,
            "text": full_txt,
            "pages": pages,
            "elapsed_ms": elapsed_ms,
        }

    def parse_page_with_ocria1(
        self,
        png_bytes: bytes,
        *,
        max_pixels: int = 4_100_000,
        max_tokens: int = 24576,
        keep_headers_footers: bool = False,
        timeout: float = 600.0,
    ) -> dict:
        if not self.enable_ocria1:
            raise RuntimeError("当前实例未启用 OCRia-1 模型")
        import base64

        t0 = time.monotonic()
        scaled_bytes, w, h = downscale_image_bytes(png_bytes, max_pixels=max_pixels)
        b64 = base64.b64encode(scaled_bytes).decode("ascii")
        body = json.dumps({
            "model": self.vllm_model,
            "messages": [
                {"role": "system", "content": self.prompt_text},
                {
                    "role": "user",
                    "content": [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}],
                },
            ],
            "temperature": 0.0,
            "max_tokens": int(max_tokens),
            "chat_template_kwargs": {"enable_thinking": False},
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{self.vllm_url}/chat/completions",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"OCRia-1 vLLM 请求失败 HTTP {err.code}: {detail}") from None
        raw_text, usage = extract_ocria1_text(payload)
        md = strip_markdown_fence(raw_text, keep_headers_footers=keep_headers_footers)
        return {
            "markdown": md,
            "raw_markdown": raw_text,
            "usage": usage,
            "width": w,
            "height": h,
            "elapsed_ms": round((time.monotonic() - t0) * 1000),
        }


class LiteParseService:
    """Orchestrates document ingestion, model routing, async jobs, and previews."""

    def __init__(
        self,
        *,
        engine: LiteParseEngine,
        data_dir: Path,
        drive_root: Path,
        concurrency: int = 8,
        office_enabled: bool = True,
        gpu_info: str = "",
        max_upload_bytes: int = 200 * 1024 * 1024,
    ) -> None:
        self.engine = engine
        self.data_dir = data_dir
        self.jobs_dir = data_dir / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.drive_root = drive_root.resolve()
        self.concurrency = max(1, int(concurrency))
        self.office_enabled = office_enabled
        self.gpu_info = gpu_info
        self.max_upload_bytes = max_upload_bytes
        self._queue: queue.Queue[tuple[str, dict]] = queue.Queue()
        self._lock = threading.Lock()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

    def models_payload(self) -> dict:
        vlm_ok, vlm_detail = self.engine.check_vllm_health() if self.engine.enable_ocria1 else (False, "disabled")
        nano_ok = bool(self.engine.enable_nano)
        return {
            "models": {
                "ocria-nano": {
                    "id": "ocria-nano",
                    "name": "OCRia-nano-1",
                    "enabled": nano_ok,
                    "available": nano_ok,
                    "hardware": "cpu",
                    "default_dpi": 250,
                    "supports_blocks": True,
                    "supports_charts": False,
                    "description": "8.1M CPU ONNX + LayoutNet；极速，输出精准 72-DPI 版面框",
                },
                "ocria-1": {
                    "id": "ocria-1",
                    "name": "OCRia-1 (4B VLM)",
                    "enabled": self.engine.enable_ocria1,
                    "available": vlm_ok,
                    "detail": vlm_detail,
                    "hardware": "gpu-vllm",
                    "default_dpi": 300,
                    "supports_blocks": False,
                    "supports_charts": True,
                    "description": "4B 视觉语言模型；擅长复杂跨页/合并表、图表转数据表、手写与公式",
                },
                "auto": {
                    "id": "auto",
                    "name": "Auto 智能路由",
                    "enabled": nano_ok or self.engine.enable_ocria1,
                    "available": nano_ok or vlm_ok,
                    "description": "按页检测复杂度：原生数字页走 OCRia-nano-1，复杂/扫描页走 OCRia-1",
                },
                "compare": {
                    "id": "compare",
                    "name": "双模型对比",
                    "enabled": nano_ok and self.engine.enable_ocria1,
                    "available": nano_ok and vlm_ok,
                    "description": "对同一页同时运行 OCRia-nano-1 与 OCRia-1 并排展示",
                },
            }
        }

    def health_payload(self) -> tuple[int, dict]:
        mp = self.models_payload()["models"]
        nano_ready = (not self.engine.enable_nano) or mp["ocria-nano"]["available"]
        vlm_ready = (not self.engine.enable_ocria1) or mp["ocria-1"]["available"]
        ok = nano_ready and vlm_ready and (self.engine.enable_nano or self.engine.enable_ocria1)
        return (200 if ok else 503), {
            "ok": ok,
            "service": "liteparse",
            "models": mp,
            "office_enabled": self.office_enabled,
            "gpu": self.gpu_info,
        }

    def _validate_model_choice(self, model: str) -> str:
        choice = (model or "auto").strip().lower()
        if choice not in ("auto", "ocria-nano", "ocria-1"):
            raise ValueError(f"不支持的模型 {model!r}；可选 auto, ocria-nano, ocria-1")
        if choice == "ocria-nano" and not self.engine.enable_nano:
            raise RuntimeError("当前实例未启用 ocria-nano 模型")
        if choice == "ocria-1":
            if not self.engine.enable_ocria1:
                raise RuntimeError("当前实例未启用 OCRia-1 模型（请使用 --model both 或 ocria-1 启动 GPU 实例）")
            ok, detail = self.engine.check_vllm_health()
            if not ok:
                raise RuntimeError(f"OCRia-1 vLLM 引擎暂未就绪: {detail}")
        if choice == "auto":
            if not self.engine.enable_nano and not self.engine.enable_ocria1:
                raise RuntimeError("当前实例未启用任何可用模型")
        return choice

    def inspect_complexity(self, file_path: Path, filename: str) -> dict:
        pages = self.engine.is_complex(file_path)
        complex_count = sum(1 for p in pages if page_needs_ocria1(p))
        return {
            "ok": True,
            "filename": filename,
            "total_pages": len(pages),
            "complex_pages": complex_count,
            "recommended_model": "ocria-1" if complex_count > 0 else "ocria-nano",
            "pages": pages,
        }

    def parse_document(
        self,
        file_path: Path,
        filename: str,
        *,
        model: str = "auto",
        target_pages: str | None = None,
        dpi: int | None = None,
        ocr_backend: str = "ocria-nano",
        keep_headers_footers: bool = False,
        extract_blocks: bool = True,
        max_pixels: int = 4_100_000,
        max_tokens: int = 24576,
        preview_dir: Path | None = None,
        progress_cb=None,
    ) -> dict:
        t0 = time.monotonic()
        mode = self._validate_model_choice(model)

        # Determine page complexity & total page list
        complexity = self.engine.is_complex(file_path)
        total_pages = len(complexity)
        selected_pages = parse_page_spec(target_pages, total_pages) if total_pages else []

        if mode == "auto":
            vlm_ok = self.engine.enable_ocria1 and self.engine.check_vllm_health()[0]
            if not self.engine.enable_nano and vlm_ok:
                mode = "ocria-1"
            elif self.engine.enable_nano and not vlm_ok:
                mode = "ocria-nano"

        if mode == "ocria-nano":
            nano_res = self.engine.parse_with_nano(
                file_path,
                target_pages=target_pages,
                dpi=dpi or 250,
                ocr_backend=ocr_backend,
                keep_headers_footers=keep_headers_footers,
                extract_blocks=extract_blocks,
            )
            comp_map = {c["page_number"]: c for c in complexity}
            for p in nano_res["pages"]:
                c = comp_map.get(p["page_num"], {})
                p["complexity_reasons"] = list(c.get("reasons") or [])
            if preview_dir is not None:
                pnums = [p["page_num"] for p in nano_res["pages"]] or (selected_pages or None)
                shots = self.engine.screenshot_pages(file_path, page_numbers=pnums, dpi=min(dpi or 150, 200))
                self._write_previews(preview_dir, shots)
            if progress_cb:
                progress_cb(len(nano_res["pages"]), len(nano_res["pages"]))
            return {
                "ok": True,
                "model": "ocria-nano",
                "filename": filename,
                "total_pages": nano_res["total_pages"],
                "elapsed_ms": round((time.monotonic() - t0) * 1000),
                "markdown": nano_res["markdown"],
                "text": nano_res["text"],
                "pages": nano_res["pages"],
                "routing_summary": {"ocria-nano": len(nano_res["pages"]), "ocria-1": 0},
            }

        if mode == "ocria-1":
            render_dpi = dpi or 300
            shots = self.engine.screenshot_pages(file_path, page_numbers=selected_pages or None, dpi=render_dpi)
            if preview_dir is not None:
                self._write_previews(preview_dir, shots)
            comp_map = {c["page_number"]: c for c in complexity}
            pages_out = self._run_ocria1_batch(
                shots,
                comp_map=comp_map,
                max_pixels=max_pixels,
                max_tokens=max_tokens,
                keep_headers_footers=keep_headers_footers,
                progress_cb=progress_cb,
                total_target=len(shots),
            )
            full_md = "\n\n---\n\n".join(p["markdown"] for p in pages_out if p["markdown"].strip())
            return {
                "ok": True,
                "model": "ocria-1",
                "filename": filename,
                "total_pages": total_pages or len(pages_out),
                "elapsed_ms": round((time.monotonic() - t0) * 1000),
                "markdown": full_md,
                "text": full_md,
                "pages": pages_out,
                "routing_summary": {"ocria-nano": 0, "ocria-1": len(pages_out)},
            }

        # mode == "auto" with both engines available: partition pages by complexity
        comp_map = {c["page_number"]: c for c in complexity}
        nano_nums: list[int] = []
        vlm_nums: list[int] = []
        for pnum in selected_pages:
            entry = comp_map.get(pnum, {})
            if page_needs_ocria1(entry):
                vlm_nums.append(pnum)
            else:
                nano_nums.append(pnum)

        page_results: dict[int, dict] = {}
        done_count = 0
        total_target = len(selected_pages)

        if nano_nums:
            spec = ",".join(str(n) for n in nano_nums)
            nano_res = self.engine.parse_with_nano(
                file_path,
                target_pages=spec,
                dpi=dpi or 250,
                ocr_backend=ocr_backend,
                keep_headers_footers=keep_headers_footers,
                extract_blocks=extract_blocks,
            )
            for p in nano_res["pages"]:
                p["complexity_reasons"] = list((comp_map.get(p["page_num"]) or {}).get("reasons") or [])
                page_results[p["page_num"]] = p
            if preview_dir is not None:
                shots_nano = self.engine.screenshot_pages(file_path, page_numbers=nano_nums, dpi=min(dpi or 150, 200))
                self._write_previews(preview_dir, shots_nano)
            done_count += len(nano_nums)
            if progress_cb:
                progress_cb(done_count, total_target)

        if vlm_nums:
            shots_vlm = self.engine.screenshot_pages(file_path, page_numbers=vlm_nums, dpi=dpi or 300)
            if preview_dir is not None:
                self._write_previews(preview_dir, shots_vlm)
            vlm_pages = self._run_ocria1_batch(
                shots_vlm,
                comp_map=comp_map,
                max_pixels=max_pixels,
                max_tokens=max_tokens,
                keep_headers_footers=keep_headers_footers,
                progress_cb=(lambda d, _: progress_cb(done_count + d, total_target)) if progress_cb else None,
                total_target=len(shots_vlm),
            )
            for p in vlm_pages:
                page_results[p["page_num"]] = p

        ordered_pages = [page_results[pnum] for pnum in sorted(page_results)]
        full_md = "\n\n---\n\n".join(p["markdown"] for p in ordered_pages if p.get("markdown", "").strip())
        full_txt = "\n\n".join((p.get("text") or p.get("markdown") or "") for p in ordered_pages).strip()
        return {
            "ok": True,
            "model": "auto",
            "filename": filename,
            "total_pages": total_pages or len(ordered_pages),
            "elapsed_ms": round((time.monotonic() - t0) * 1000),
            "markdown": full_md,
            "text": full_txt,
            "pages": ordered_pages,
            "routing_summary": {"ocria-nano": len(nano_nums), "ocria-1": len(vlm_nums)},
        }

    def _run_ocria1_batch(
        self,
        shots: list[dict],
        *,
        comp_map: dict,
        max_pixels: int,
        max_tokens: int,
        keep_headers_footers: bool,
        progress_cb=None,
        total_target: int = 0,
    ) -> list[dict]:
        results: dict[int, dict] = {}
        done = 0
        lock = threading.Lock()

        def _one(shot: dict) -> tuple[int, dict]:
            nonlocal done
            pnum = shot["page_num"]
            out = self.engine.parse_page_with_ocria1(
                shot["image_bytes"],
                max_pixels=max_pixels,
                max_tokens=max_tokens,
                keep_headers_footers=keep_headers_footers,
            )
            c = comp_map.get(pnum, {})
            page_entry = {
                "page_num": pnum,
                "width": float(out["width"]),
                "height": float(out["height"]),
                "markdown": out["markdown"],
                "text": out["markdown"],
                "raw_markdown": out["raw_markdown"],
                "usage": out["usage"],
                "blocks": [],
                "model_used": "ocria-1",
                "complexity_reasons": list(c.get("reasons") or []),
                "elapsed_ms": out["elapsed_ms"],
            }
            with lock:
                done += 1
                if progress_cb:
                    progress_cb(done, total_target)
            return pnum, page_entry

        workers = min(self.concurrency, max(1, len(shots)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for pnum, entry in pool.map(_one, shots):
                results[pnum] = entry
        return [results[k] for k in sorted(results)]

    @staticmethod
    def _write_previews(preview_dir: Path, shots: list[dict]) -> None:
        preview_dir.mkdir(parents=True, exist_ok=True)
        for shot in shots:
            (preview_dir / f"page_{shot['page_num']}.png").write_bytes(shot["image_bytes"])

    def compare_page(
        self,
        file_path: Path,
        filename: str,
        *,
        page: int = 1,
        dpi: int | None = None,
        ocr_backend: str = "ocria-nano",
        keep_headers_footers: bool = False,
        extract_blocks: bool = True,
        max_pixels: int = 4_100_000,
        max_tokens: int = 24576,
    ) -> dict:
        if not (self.engine.enable_nano and self.engine.enable_ocria1):
            raise RuntimeError("双模型对比需要同时启用 ocria-nano 和 OCRia-1")
        ok, detail = self.engine.check_vllm_health()
        if not ok:
            raise RuntimeError(f"OCRia-1 vLLM 引擎暂未就绪: {detail}")
        if page < 1:
            raise ValueError("对比页码必须 >= 1")

        complexity = self.engine.is_complex(file_path)
        comp_map = {c["page_number"]: c for c in complexity}
        if complexity and page > len(complexity):
            raise ValueError(f"请求对比第 {page} 页，但文档仅 {len(complexity)} 页")

        shots = self.engine.screenshot_pages(file_path, page_numbers=[page], dpi=dpi or 300)
        if not shots:
            raise RuntimeError(f"无法渲染第 {page} 页")
        shot = shots[0]

        job_id = uuid.uuid4().hex[:16]
        job_dir = self.jobs_dir / job_id
        self._write_previews(job_dir / "pages", [shot])

        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_nano = pool.submit(
                self.engine.parse_with_nano,
                file_path,
                target_pages=str(page),
                dpi=dpi or 250,
                ocr_backend=ocr_backend,
                keep_headers_footers=keep_headers_footers,
                extract_blocks=extract_blocks,
            )
            fut_vlm = pool.submit(
                self.engine.parse_page_with_ocria1,
                shot["image_bytes"],
                max_pixels=max_pixels,
                max_tokens=max_tokens,
                keep_headers_footers=keep_headers_footers,
            )
            nano_res = fut_nano.result()
            vlm_res = fut_vlm.result()

        nano_page = (nano_res.get("pages") or [{}])[0]
        comp_entry = comp_map.get(page, {})
        payload = {
            "ok": True,
            "job_id": job_id,
            "filename": filename,
            "page": page,
            "image_url": f"/api/jobs/{job_id}/pages/{page}/image",
            "complexity": comp_entry,
            "nano": {
                "markdown": nano_page.get("markdown", nano_res.get("markdown", "")),
                "text": nano_page.get("text", nano_res.get("text", "")),
                "blocks": nano_page.get("blocks", []),
                "elapsed_ms": nano_res.get("elapsed_ms", 0),
            },
            "ocria1": {
                "markdown": vlm_res["markdown"],
                "raw_markdown": vlm_res["raw_markdown"],
                "usage": vlm_res["usage"],
                "elapsed_ms": vlm_res["elapsed_ms"],
            },
        }
        _atomic_write_json(job_dir / "compare.json", payload)
        return payload

    def submit_job(self, file_bytes: bytes | None, drive_path: str | None, filename: str, options: dict) -> dict:
        job_id = uuid.uuid4().hex[:16]
        job_dir = self.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        if drive_path:
            src = resolve_drive_path(drive_path, self.drive_root)
            if not src.is_file():
                raise ValueError(f"Drive 文件不存在: {drive_path}")
            source_path = src
            filename = src.name
        elif file_bytes is not None:
            safe_name = Path(filename or "document.pdf").name
            if Path(safe_name).suffix.lower() not in SUPPORTED_EXTS:
                raise ValueError(f"不支持的文件类型: {safe_name}")
            source_path = job_dir / f"input{Path(safe_name).suffix.lower()}"
            source_path.write_bytes(file_bytes)
            filename = safe_name
        else:
            raise ValueError("必须提供文件上传或 drive_path")

        record = {
            "job_id": job_id,
            "filename": filename,
            "source_path": str(source_path),
            "model": options.get("model", "auto"),
            "status": "queued",
            "done_pages": 0,
            "total_pages": None,
            "elapsed_ms": None,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "created_ts": time.time(),
            "error": None,
            "result": None,
        }
        _atomic_write_json(job_dir / "job.json", record)
        self._queue.put((job_id, options))
        return self._public_job(record, include_result=False)

    @staticmethod
    def _public_job(record: dict, *, include_result: bool) -> dict:
        out = {
            "job_id": record["job_id"],
            "filename": record.get("filename"),
            "model": record.get("model"),
            "status": record.get("status"),
            "done_pages": record.get("done_pages", 0),
            "total_pages": record.get("total_pages"),
            "elapsed_ms": record.get("elapsed_ms"),
            "created_at": record.get("created_at"),
            "error": record.get("error"),
        }
        if include_result:
            out["result"] = record.get("result")
        return out

    def _worker_loop(self) -> None:
        while True:
            job_id, options = self._queue.get()
            try:
                self._execute_job(job_id, options)
            except Exception:
                pass
            finally:
                self._queue.task_done()

    def _execute_job(self, job_id: str, options: dict) -> None:
        job_dir = self.jobs_dir / job_id
        job_file = job_dir / "job.json"
        if not job_file.is_file():
            return
        record = json.loads(job_file.read_text(encoding="utf-8"))
        record["status"] = "running"
        _atomic_write_json(job_file, record)

        def on_progress(done: int, total: int) -> None:
            with self._lock:
                cur = json.loads(job_file.read_text(encoding="utf-8"))
                cur["done_pages"] = done
                cur["total_pages"] = total
                _atomic_write_json(job_file, cur)

        try:
            res = self.parse_document(
                Path(record["source_path"]),
                record["filename"],
                model=options.get("model", "auto"),
                target_pages=options.get("target_pages"),
                dpi=options.get("dpi"),
                ocr_backend=options.get("ocr_backend", "ocria-nano"),
                keep_headers_footers=bool(options.get("keep_headers_footers", False)),
                extract_blocks=bool(options.get("extract_blocks", True)),
                max_pixels=int(options.get("max_pixels", 4_100_000)),
                max_tokens=int(options.get("max_tokens", 24576)),
                preview_dir=job_dir / "pages",
                progress_cb=on_progress,
            )
            with self._lock:
                record = json.loads(job_file.read_text(encoding="utf-8"))
                record["status"] = "completed"
                record["done_pages"] = len(res.get("pages") or [])
                record["total_pages"] = res.get("total_pages")
                record["elapsed_ms"] = res.get("elapsed_ms")
                record["result"] = res
                _atomic_write_json(job_file, record)
        except Exception as exc:
            with self._lock:
                record = json.loads(job_file.read_text(encoding="utf-8"))
                record["status"] = "failed"
                record["error"] = str(exc)
                _atomic_write_json(job_file, record)

    def list_jobs(self, limit: int = 50) -> list[dict]:
        items = []
        for jfile in self.jobs_dir.glob("*/job.json"):
            try:
                rec = json.loads(jfile.read_text(encoding="utf-8"))
                items.append((float(rec.get("created_ts", 0)), self._public_job(rec, include_result=False)))
            except Exception:
                continue
        items.sort(key=lambda pair: pair[0], reverse=True)
        return [entry for _, entry in items[:limit]]

    def get_job(self, job_id: str) -> dict | None:
        if not JOB_ID_RE.match(job_id):
            raise ValueError("无效的 job_id")
        jfile = self.jobs_dir / job_id / "job.json"
        if not jfile.is_file():
            return None
        rec = json.loads(jfile.read_text(encoding="utf-8"))
        return self._public_job(rec, include_result=True)

    def get_page_image(self, job_id: str, page_num: int) -> bytes | None:
        if not JOB_ID_RE.match(job_id) or page_num < 1:
            raise ValueError("无效的页码或 job_id")
        img = self.jobs_dir / job_id / "pages" / f"page_{page_num}.png"
        return img.read_bytes() if img.is_file() else None

    def delete_job(self, job_id: str) -> bool:
        if not JOB_ID_RE.match(job_id):
            raise ValueError("无效的 job_id")
        jdir = (self.jobs_dir / job_id).resolve()
        if not jdir.is_relative_to(self.jobs_dir.resolve()) or not jdir.exists():
            return False
        shutil.rmtree(jdir)
        return True


def create_server(host: str = "127.0.0.1", port: int = 8000, service: LiteParseService | None = None) -> ThreadingHTTPServer:
    """Create the loopback LiteParse HTTP server."""
    if service is None:
        drive_root = Path(os.environ.get("CT_DRIVE_ROOT", "/content/drive/MyDrive")).resolve()
        data_dir = Path(os.environ.get("CT_DATA_DIR", "/content/data/liteparse")).resolve()
        engine = LiteParseEngine(
            enable_nano=_env_bool("CT_LITEPARSE_ENABLE_NANO", True),
            enable_ocria1=_env_bool("CT_LITEPARSE_ENABLE_OCRIA1", True),
            vllm_url=os.environ.get("CT_LITEPARSE_VLLM_URL", "http://127.0.0.1:8090/v1"),
            vllm_model=os.environ.get("CT_LITEPARSE_VLLM_MODEL", "ocria-1"),
            workers=int(os.environ.get("CT_LITEPARSE_WORKERS", "4") or "4"),
        )
        service = LiteParseService(
            engine=engine,
            data_dir=data_dir,
            drive_root=drive_root,
            concurrency=int(os.environ.get("CT_LITEPARSE_CONCURRENCY", "8") or "8"),
            office_enabled=_env_bool("CT_LITEPARSE_OFFICE", True) and bool(shutil.which("soffice")),
            gpu_info=os.environ.get("CT_LITEPARSE_GPU_INFO", ""),
        )

    class Handler(BaseHTTPRequestHandler):
        server_version = "LiteParseServer/1.0"

        def log_message(self, fmt, *args) -> None:
            pass

        def _send_json(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, status: int, ctype: str, data: bytes, extra_headers: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _read_body(self) -> bytes:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise ValueError("无效的 Content-Length") from None
            if length < 0 or length > service.max_upload_bytes:
                raise ValueError(f"请求体过大（上限 {service.max_upload_bytes} bytes）")
            return self.rfile.read(length) if length > 0 else b""

        def _extract_input_and_options(self) -> tuple[bytes | None, str | None, str, dict]:
            ctype = self.headers.get("Content-Type", "")
            raw = self._read_body()
            if "multipart/form-data" in ctype.lower():
                fields, files = parse_multipart(ctype, raw)
                f_list = files.get("file") or []
                file_bytes = f_list[0][2] if f_list else None
                filename = f_list[0][0] if f_list else ""
                drive_path = (fields.get("drive_path") or [""])[0].strip() or None

                def get_s(k, d=None):
                    return fields[k][0] if k in fields and fields[k] else d

                opts = {
                    "model": get_s("model", "auto"),
                    "format": get_s("format", "json"),
                    "raw": _parse_bool_flag(get_s("raw"), False),
                    "target_pages": get_s("target_pages"),
                    "dpi": int(get_s("dpi")) if get_s("dpi") else None,
                    "ocr_backend": get_s("ocr_backend", "ocria-nano"),
                    "keep_headers_footers": _parse_bool_flag(get_s("keep_headers_footers"), False),
                    "extract_blocks": _parse_bool_flag(get_s("extract_blocks"), True),
                    "max_pixels": int(get_s("max_pixels") or 4_100_000),
                    "max_tokens": int(get_s("max_tokens") or 24576),
                    "page": int(get_s("page") or 1),
                    "pages": get_s("pages"),
                }
                return file_bytes, drive_path, filename, opts

            data = json.loads(raw.decode("utf-8") or "{}") if raw else {}
            if not isinstance(data, dict):
                raise ValueError("JSON 请求体必须是对象")
            opts = {
                "model": data.get("model", "auto"),
                "format": data.get("format", "json"),
                "raw": bool(data.get("raw", False)),
                "target_pages": data.get("target_pages"),
                "dpi": int(data["dpi"]) if data.get("dpi") is not None else None,
                "ocr_backend": data.get("ocr_backend", "ocria-nano"),
                "keep_headers_footers": bool(data.get("keep_headers_footers", False)),
                "extract_blocks": bool(data.get("extract_blocks", True)),
                "max_pixels": int(data.get("max_pixels", 4_100_000)),
                "max_tokens": int(data.get("max_tokens", 24576)),
                "page": int(data.get("page", 1)),
                "pages": data.get("pages"),
            }
            return None, data.get("drive_path"), "", opts

        def _with_temp_input(self, file_bytes: bytes | None, drive_path: str | None, filename: str):
            if drive_path:
                p = resolve_drive_path(drive_path, service.drive_root)
                if not p.is_file():
                    raise ValueError(f"Drive 文件不存在: {drive_path}")
                return p, p.name, None
            if file_bytes is None:
                raise ValueError("请上传 file 或提供 drive_path")
            safe_name = Path(filename or "document.pdf").name
            ext = Path(safe_name).suffix.lower()
            if ext not in SUPPORTED_EXTS:
                raise ValueError(f"不支持的文件类型: {safe_name}")
            tmp_dir = tempfile.TemporaryDirectory(prefix="ct-lp-")
            tmp_path = Path(tmp_dir.name) / f"input{ext}"
            tmp_path.write_bytes(file_bytes)
            return tmp_path, safe_name, tmp_dir

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if path in ("/", "/demo"):
                nonce = secrets.token_urlsafe(16)
                _, health = service.health_payload()
                html_bytes = render_ui_html(nonce, health).encode("utf-8")
                self._send_bytes(
                    200,
                    "text/html; charset=utf-8",
                    html_bytes,
                    {
                        "Content-Security-Policy": make_csp(nonce),
                        "Cache-Control": "no-store",
                    },
                )
                return
            if path == "/health":
                code, payload = service.health_payload()
                self._send_json(code, payload)
                return
            if path == "/api/models":
                self._send_json(200, service.models_payload())
                return
            if path == "/api/jobs":
                self._send_json(200, {"jobs": service.list_jobs()})
                return

            m_img = re.fullmatch(r"/api/jobs/([^/]+)/pages/(\d+)/image", path)
            if m_img:
                try:
                    data = service.get_page_image(m_img.group(1), int(m_img.group(2)))
                except ValueError as err:
                    self._send_json(400, {"error": str(err)})
                    return
                if data is None:
                    self._send_json(404, {"error": "页面图像不存在"})
                    return
                self._send_bytes(200, "image/png", data, {"Cache-Control": "private, max-age=3600"})
                return

            m_dl = re.fullmatch(r"/api/jobs/([^/]+)/download", path)
            if m_dl:
                try:
                    job = service.get_job(m_dl.group(1))
                except ValueError as err:
                    self._send_json(400, {"error": str(err)})
                    return
                if not job or not job.get("result"):
                    self._send_json(404, {"error": "任务结果尚不可用"})
                    return
                qs = urllib.parse.parse_qs(parsed.query)
                fmt = (qs.get("format") or ["md"])[0].lower()
                stem = Path(job.get("filename") or job["job_id"]).stem
                res = job["result"]
                if fmt in ("md", "markdown"):
                    body = (res.get("markdown") or "").encode("utf-8")
                    self._send_bytes(200, "text/markdown; charset=utf-8", body, {
                        "Content-Disposition": f'attachment; filename="{stem}.md"',
                    })
                elif fmt == "text":
                    body = (res.get("text") or "").encode("utf-8")
                    self._send_bytes(200, "text/plain; charset=utf-8", body, {
                        "Content-Disposition": f'attachment; filename="{stem}.txt"',
                    })
                else:
                    body = json.dumps(res, ensure_ascii=False, indent=2).encode("utf-8")
                    self._send_bytes(200, "application/json; charset=utf-8", body, {
                        "Content-Disposition": f'attachment; filename="{stem}.json"',
                    })
                return

            m_job = re.fullmatch(r"/api/jobs/([^/]+)", path)
            if m_job:
                try:
                    job = service.get_job(m_job.group(1))
                except ValueError as err:
                    self._send_json(400, {"error": str(err)})
                    return
                if job is None:
                    self._send_json(404, {"error": "任务不存在"})
                    return
                self._send_json(200, job)
                return

            self._send_json(404, {"error": "not found"})

        def do_DELETE(self) -> None:  # noqa: N802
            path = urllib.parse.urlsplit(self.path).path
            m_job = re.fullmatch(r"/api/jobs/([^/]+)", path)
            if not m_job:
                self._send_json(404, {"error": "not found"})
                return
            try:
                deleted = service.delete_job(m_job.group(1))
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
                return
            if not deleted:
                self._send_json(404, {"error": "任务不存在"})
                return
            self._send_json(200, {"deleted": True, "job_id": m_job.group(1)})

        def do_POST(self) -> None:  # noqa: N802
            path = urllib.parse.urlsplit(self.path).path
            try:
                if path == "/api/jobs":
                    file_bytes, drive_path, filename, opts = self._extract_input_and_options()
                    job = service.submit_job(file_bytes, drive_path, filename, opts)
                    self._send_json(202, job)
                    return

                if path in ("/api/parse", "/parse", "/api/is-complex", "/is-complex", "/api/screenshots", "/screenshots", "/api/compare"):
                    file_bytes, drive_path, filename, opts = self._extract_input_and_options()
                    src_path, safe_name, tmp_dir = self._with_temp_input(file_bytes, drive_path, filename)
                    try:
                        if path in ("/api/is-complex", "/is-complex"):
                            self._send_json(200, service.inspect_complexity(src_path, safe_name))
                            return
                        if path in ("/api/screenshots", "/screenshots"):
                            import base64

                            pnums = None
                            if opts.get("pages"):
                                comp = service.engine.is_complex(src_path)
                                pnums = parse_page_spec(opts["pages"], len(comp))
                            shots = service.engine.screenshot_pages(src_path, page_numbers=pnums, dpi=opts.get("dpi") or 150)
                            self._send_json(200, {
                                "ok": True,
                                "filename": safe_name,
                                "pages": [
                                    {
                                        "page_num": s["page_num"],
                                        "width": s["width"],
                                        "height": s["height"],
                                        "image_b64": base64.b64encode(s["image_bytes"]).decode("ascii"),
                                    }
                                    for s in shots
                                ],
                            })
                            return
                        if path == "/api/compare":
                            res = service.compare_page(
                                src_path,
                                safe_name,
                                page=opts.get("page", 1),
                                dpi=opts.get("dpi"),
                                ocr_backend=opts.get("ocr_backend", "ocria-nano"),
                                keep_headers_footers=opts.get("keep_headers_footers", False),
                                extract_blocks=opts.get("extract_blocks", True),
                                max_pixels=opts.get("max_pixels", 4_100_000),
                                max_tokens=opts.get("max_tokens", 24576),
                            )
                            self._send_json(200, res)
                            return
                        res = service.parse_document(
                            src_path,
                            safe_name,
                            model=opts.get("model", "auto"),
                            target_pages=opts.get("target_pages"),
                            dpi=opts.get("dpi"),
                            ocr_backend=opts.get("ocr_backend", "ocria-nano"),
                            keep_headers_footers=opts.get("keep_headers_footers", False),
                            extract_blocks=opts.get("extract_blocks", True),
                            max_pixels=opts.get("max_pixels", 4_100_000),
                            max_tokens=opts.get("max_tokens", 24576),
                        )
                        if opts.get("raw") and opts.get("format") in ("markdown", "md"):
                            self._send_bytes(200, "text/markdown; charset=utf-8", (res.get("markdown") or "").encode("utf-8"))
                        elif opts.get("raw") and opts.get("format") == "text":
                            self._send_bytes(200, "text/plain; charset=utf-8", (res.get("text") or "").encode("utf-8"))
                        else:
                            self._send_json(200, res)
                        return
                    finally:
                        if tmp_dir is not None:
                            tmp_dir.cleanup()

                self._send_json(404, {"error": "not found"})
            except ValueError as err:
                self._send_json(400, {"error": str(err)})
            except RuntimeError as err:
                self._send_json(503, {"error": str(err)})
            except Exception as err:
                self._send_json(500, {"error": f"服务器内部错误: {err}"})

    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    host = os.environ.get("CT_LITEPARSE_HOST", "127.0.0.1")
    port = int(os.environ.get("CT_SERVICE_PORT", "8000"))
    server = create_server(host=host, port=port)
    print(f"LiteParse server listening on http://{host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
