"""Self-contained LiteParse (OCRia-nano-1 + OCRia-1) interactive Web UI."""
from __future__ import annotations

import json


def make_csp(nonce: str) -> str:
    """Return a strict per-request CSP header without external origins."""
    return (
        "default-src 'self'; "
        f"script-src 'nonce-{nonce}'; "
        f"style-src 'nonce-{nonce}'; "
        "img-src 'self' data: blob:; "
        "connect-src 'self'; "
        "font-src 'self'; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "base-uri 'none'"
    )


HTML_TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>LiteParse · OCRia-1 / OCRia-nano-1</title>
  <style nonce="__NONCE__">
    :root {
      --bg-light: #f4f6fa;
      --bg-dark: #0d121a;
      --surface-light: #ffffff;
      --surface-dark: #151c27;
      --surface-2-light: #eef2f8;
      --surface-2-dark: #1d2635;
      --text-light: #16202e;
      --text-dark: #e6edf7;
      --muted-light: #526074;
      --muted-dark: #97a6bc;
      --border-light: #d2dae6;
      --border-dark: #2c384b;
      --brand-light: #0f5cc0;
      --brand-dark: #60a5fa;
      --brand-text-light: #ffffff;
      --brand-text-dark: #06182e;
      --ok-light: #15803d;
      --ok-dark: #86efac;
      --ok-bg-light: #eafaf0;
      --ok-bg-dark: #122d1f;
      --warn-light: #b45309;
      --warn-dark: #fcd34d;
      --warn-bg-light: #fef3c7;
      --warn-bg-dark: #33250c;
      --danger-light: #b91c1c;
      --danger-dark: #fca5a5;
      --danger-bg-light: #fef2f2;
      --danger-bg-dark: #3a1418;
      --scroll-track-light: #e7ecf4;
      --scroll-track-dark: #18202c;
      --scroll-thumb-light: #69778b;
      --scroll-thumb-dark: #8594aa;

      --bg: var(--bg-light);
      --surface: var(--surface-light);
      --surface-2: var(--surface-2-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --border: var(--border-light);
      --brand: var(--brand-light);
      --brand-text: var(--brand-text-light);
      --ok: var(--ok-light);
      --ok-bg: var(--ok-bg-light);
      --warn: var(--warn-light);
      --warn-bg: var(--warn-bg-light);
      --danger: var(--danger-light);
      --danger-bg: var(--danger-bg-light);
      --scroll-track: var(--scroll-track-light);
      --scroll-thumb: var(--scroll-thumb-light);

      color-scheme: light dark;
      accent-color: var(--brand);
      scrollbar-color: var(--scroll-thumb) var(--scroll-track);
    }

    @media (prefers-color-scheme: dark) {
      :root {
        --bg: var(--bg-dark);
        --surface: var(--surface-dark);
        --surface-2: var(--surface-2-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --border: var(--border-dark);
        --brand: var(--brand-dark);
        --brand-text: var(--brand-text-dark);
        --ok: var(--ok-dark);
        --ok-bg: var(--ok-bg-dark);
        --warn: var(--warn-dark);
        --warn-bg: var(--warn-bg-dark);
        --danger: var(--danger-dark);
        --danger-bg: var(--danger-bg-dark);
        --scroll-track: var(--scroll-track-dark);
        --scroll-thumb: var(--scroll-thumb-dark);
      }
    }

    @supports (color: light-dark(white, black)) {
      :root {
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --surface: light-dark(var(--surface-light), var(--surface-dark));
        --surface-2: light-dark(var(--surface-2-light), var(--surface-2-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --brand: light-dark(var(--brand-light), var(--brand-dark));
        --brand-text: light-dark(var(--brand-text-light), var(--brand-text-dark));
        --ok: light-dark(var(--ok-light), var(--ok-dark));
        --ok-bg: light-dark(var(--ok-bg-light), var(--ok-bg-dark));
        --warn: light-dark(var(--warn-light), var(--warn-dark));
        --warn-bg: light-dark(var(--warn-bg-light), var(--warn-bg-dark));
        --danger: light-dark(var(--danger-light), var(--danger-dark));
        --danger-bg: light-dark(var(--danger-bg-light), var(--danger-bg-dark));
        --scroll-track: light-dark(var(--scroll-track-light), var(--scroll-track-dark));
        --scroll-thumb: light-dark(var(--scroll-thumb-light), var(--scroll-thumb-dark));
      }
    }

    @supports not (scrollbar-color: auto) {
      * { scrollbar-width: auto; }
      *::-webkit-scrollbar { width: 10px; height: 10px; }
      *::-webkit-scrollbar-thumb { background: var(--scroll-thumb); border-radius: 999px; }
      *::-webkit-scrollbar-track { background: var(--scroll-track); }
    }

    *, *::before, *::after { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }

    .visually-hidden:where(:not(:focus-within, :active)) {
      position: absolute !important;
      clip-path: inset(50%) !important;
      overflow: hidden !important;
      width: 1px !important;
      height: 1px !important;
      margin: -1px !important;
      padding: 0 !important;
      border: 0 !important;
      white-space: nowrap !important;
    }

    header.topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 20px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }
    .brand-title {
      display: flex;
      align-items: baseline;
      gap: 10px;
    }
    .brand-title h1 {
      margin: 0;
      font-size: 1.15rem;
      letter-spacing: -0.01em;
    }
    .brand-sub {
      font-size: 0.85rem;
      color: var(--muted);
    }
    .status-strip {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
    }
    .badge.ok { background: var(--ok-bg); color: var(--ok); border-color: color-mix(in srgb, var(--ok) 35%, transparent); }
    .badge.warn { background: var(--warn-bg); color: var(--warn); border-color: color-mix(in srgb, var(--warn) 35%, transparent); }
    .badge.off { opacity: 0.72; }

    .layout {
      display: grid;
      grid-template-columns: minmax(310px, 370px) minmax(0, 1fr);
      gap: 16px;
      padding: 16px 20px 28px;
      max-width: 1800px;
      margin: 0 auto;
    }
    @media (max-width: 980px) {
      .layout { grid-template-columns: 1fr; }
    }

    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 14px 16px;
    }
    .sidebar { display: flex; flex-direction: column; gap: 14px; }
    .workspace { display: flex; flex-direction: column; gap: 14px; min-width: 0; }

    h2.sec-title {
      margin: 0 0 10px;
      font-size: 0.95rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .mode-group {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 8px;
    }
    .mode-btn {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 2px;
      padding: 9px 10px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      cursor: pointer;
      text-align: left;
      font: inherit;
    }
    .mode-btn strong { font-size: 0.86rem; }
    .mode-btn span { font-size: 0.75rem; color: var(--muted); }
    .mode-btn[aria-pressed="true"] {
      border-color: var(--brand);
      background: color-mix(in srgb, var(--brand) 12%, var(--surface));
      box-shadow: inset 0 0 0 1px var(--brand);
    }
    .mode-btn:disabled { opacity: 0.45; cursor: not-allowed; }

    .dropzone {
      border: 2px dashed var(--border);
      border-radius: 10px;
      padding: 16px 12px;
      text-align: center;
      background: var(--surface-2);
      cursor: pointer;
      transition: border-color 120ms ease;
    }
    .dropzone.dragover { border-color: var(--brand); }
    .dropzone p { margin: 4px 0; font-size: 0.85rem; color: var(--muted); }
    .dropzone strong { font-size: 0.9rem; }
    .file-pill {
      margin-top: 8px;
      padding: 6px 10px;
      border-radius: 8px;
      background: var(--surface);
      border: 1px solid var(--border);
      font-size: 0.82rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      word-break: break-all;
    }

    .field { display: flex; flex-direction: column; gap: 4px; margin-top: 10px; }
    .field label { font-size: 0.82rem; font-weight: 600; }
    .hint { font-size: 0.76rem; color: var(--muted); }
    .field input[type="text"],
    .field input[type="number"],
    .field select {
      width: 100%;
      padding: 7px 9px;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font: inherit;
      font-size: 0.86rem;
    }
    .error-msg {
      display: none;
      color: var(--danger);
      font-size: 0.78rem;
      margin-top: 2px;
    }
    :is(:user-invalid, .user-invalid-fallback) {
      border-color: var(--danger) !important;
      background: var(--danger-bg) !important;
    }
    :is(:user-invalid, .user-invalid-fallback) + .error-msg {
      display: block;
    }

    .row-2 {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }
    .check-row {
      display: flex;
      align-items: center;
      gap: 8px;
      margin-top: 10px;
      font-size: 0.84rem;
    }
    details.advanced {
      margin-top: 10px;
      border-top: 1px solid var(--border);
      padding-top: 8px;
    }
    details.advanced summary {
      cursor: pointer;
      font-size: 0.84rem;
      font-weight: 600;
      color: var(--muted);
    }

    .actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 14px;
    }
    button.btn {
      padding: 8px 13px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      font: inherit;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
    }
    button.btn.primary {
      background: var(--brand);
      color: var(--brand-text);
      border-color: var(--brand);
    }
    button.btn.danger {
      color: var(--danger);
      border-color: color-mix(in srgb, var(--danger) 45%, var(--border));
    }
    button.btn.small { padding: 4px 9px; font-size: 0.78rem; }
    button.btn:disabled { opacity: 0.5; cursor: not-allowed; }

    .banner {
      padding: 10px 12px;
      border-radius: 9px;
      font-size: 0.85rem;
      border: 1px solid var(--border);
      background: var(--surface-2);
    }
    .banner.error { background: var(--danger-bg); color: var(--danger); border-color: color-mix(in srgb, var(--danger) 45%, transparent); }
    .banner.ok { background: var(--ok-bg); color: var(--ok); border-color: color-mix(in srgb, var(--ok) 45%, transparent); }

    .jobs-list {
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-height: 300px;
      overflow: auto;
    }
    .job-item {
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
      background: var(--surface-2);
      display: flex;
      flex-direction: column;
      gap: 5px;
      font-size: 0.82rem;
    }
    .job-item.active { border-color: var(--brand); box-shadow: inset 0 0 0 1px var(--brand); }
    .job-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
    .job-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .job-meta { display: flex; justify-content: space-between; align-items: center; gap: 6px; color: var(--muted); font-size: 0.76rem; }

    .split-grid {
      display: grid;
      grid-template-columns: minmax(280px, 1fr) minmax(320px, 1.15fr);
      gap: 14px;
      align-items: start;
    }
    @media (max-width: 1180px) {
      .split-grid { grid-template-columns: 1fr; }
    }

    .pane-toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 10px;
    }
    .tab-row { display: flex; flex-wrap: wrap; gap: 6px; }
    .tab-btn[aria-selected="true"] {
      background: var(--brand);
      color: var(--brand-text);
      border-color: var(--brand);
    }

    .page-canvas-wrap {
      position: relative;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface-2);
      overflow: auto;
      max-height: 76vh;
      text-align: center;
    }
    .page-stage {
      position: relative;
      display: inline-block;
      max-width: 100%;
    }
    .page-stage img {
      display: block;
      max-width: 100%;
      height: auto;
    }
    .page-stage svg.overlay {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      pointer-events: none;
    }
    .page-stage svg.overlay rect {
      pointer-events: all;
      cursor: pointer;
      fill-opacity: 0.14;
      stroke-width: 2;
    }
    .page-stage svg.overlay rect.selected {
      fill-opacity: 0.34;
      stroke-width: 3.5;
    }

    .output-box {
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      background: var(--surface-2);
      max-height: 76vh;
      overflow: auto;
      font-size: 0.9rem;
    }
    .md-preview h1, .md-preview h2, .md-preview h3, .md-preview h4 { margin: 0.7em 0 0.35em; }
    .md-preview table {
      border-collapse: collapse;
      width: 100%;
      margin: 10px 0;
      font-size: 0.84rem;
      background: var(--surface);
    }
    .md-preview th, .md-preview td {
      border: 1px solid var(--border);
      padding: 5px 8px;
      text-align: left;
      vertical-align: top;
    }
    .md-preview th { background: var(--surface-2); font-weight: 600; }
    .md-preview pre {
      padding: 10px;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: var(--surface);
      overflow: auto;
      font-size: 0.82rem;
    }
    .md-preview blockquote {
      margin: 8px 0;
      padding: 4px 12px;
      border-left: 3px solid var(--brand);
      color: var(--muted);
    }
    pre.code-view {
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.82rem;
    }

    .compare-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
    }
    @media (max-width: 960px) {
      .compare-grid { grid-template-columns: 1fr; }
    }

    .block-card {
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      margin-bottom: 8px;
      font-size: 0.82rem;
    }
    .block-card.selected { border-color: var(--brand); box-shadow: inset 0 0 0 1px var(--brand); }

    table.complexity-tbl {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.83rem;
    }
    table.complexity-tbl th, table.complexity-tbl td {
      border: 1px solid var(--border);
      padding: 6px 8px;
      text-align: left;
    }

    dialog {
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--surface);
      color: var(--text);
      padding: 18px 20px;
      max-width: 420px;
      width: calc(100vw - 32px);
    }
    dialog[open] { display: block; }
    dialog:modal { overscroll-behavior: contain; }
    dialog::backdrop {
      background: rgb(0 0 0 / 0.55);
      overflow: hidden;
      overscroll-behavior: contain;
    }
    .dialog-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 16px;
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand-title">
      <h1>LiteParse 文档解析控制台</h1>
      <span class="brand-sub">OCRia-nano-1 (8.1M CPU) + OCRia-1 (4B VLM)</span>
    </div>
    <div class="status-strip" id="status-strip">
      <span class="badge">正在检测引擎状态…</span>
    </div>
  </header>

  <main class="layout">
    <aside class="sidebar">
      <section class="card" aria-labelledby="mode-heading">
        <h2 class="sec-title" id="mode-heading">1. 选择解析模型</h2>
        <div class="mode-group" role="group" aria-label="解析模式选择">
          <button type="button" class="mode-btn" data-mode="auto" aria-pressed="true">
            <strong>Auto 智能路由</strong>
            <span>简单页走 nano，复杂/扫描页走 OCRia-1</span>
          </button>
          <button type="button" class="mode-btn" data-mode="ocria-1" aria-pressed="false">
            <strong>OCRia-1 (4B VLM)</strong>
            <span>复杂表格 / 图表转表 / 手写与数学公式</span>
          </button>
          <button type="button" class="mode-btn" data-mode="ocria-nano" aria-pressed="false">
            <strong>OCRia-nano-1 (CPU)</strong>
            <span>极速解析 + 72-DPI 版面框</span>
          </button>
          <button type="button" class="mode-btn" data-mode="compare" aria-pressed="false">
            <strong>双模型对比</strong>
            <span>同页并排对比 nano 与 OCRia-1</span>
          </button>
        </div>
      </section>

      <section class="card" aria-labelledby="upload-heading">
        <h2 class="sec-title" id="upload-heading">2. 文档输入与参数</h2>
        <form id="parse-form" novalidate>
          <div class="dropzone" id="dropzone" tabindex="0" role="button" aria-label="选择或拖拽 PDF、图片或 Office 文档">
            <strong>拖拽文件到此处，或点击选择</strong>
            <p>支持 PDF · PNG/JPG/WEBP/TIFF/SVG · DOCX/XLSX/PPTX/ODT/CSV</p>
            <input type="file" id="file-input" class="visually-hidden" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.gif,.svg,.doc,.docx,.docm,.odt,.rtf,.ppt,.pptx,.pptm,.odp,.xls,.xlsx,.xlsm,.ods,.csv,.tsv">
          </div>
          <div id="selected-file-pill" class="file-pill" hidden>
            <span id="selected-file-name"></span>
            <button type="button" class="btn small" id="clear-file-btn">清除</button>
          </div>

          <div class="field">
            <label for="drive-path">或输入 Google Drive 路径（可选）</label>
            <span id="drive-hint" class="hint">仅限 MyDrive 内路径，例如 drive://docs/report.pdf</span>
            <input type="text" id="drive-path" name="drive_path" placeholder="drive://scans/invoice.pdf"
              autocorrect="off" autocapitalize="none" spellcheck="false"
              aria-describedby="drive-hint" data-error="drive-error">
            <div id="drive-error" class="error-msg">请输入有效的 Drive 路径（不能包含 .. 越界）</div>
          </div>

          <div class="row-2">
            <div class="field">
              <label for="target-pages">页码范围（可选）</label>
              <span id="pages-hint" class="hint">例: 1-5,8</span>
              <input type="text" id="target-pages" name="target_pages" placeholder="全部页面"
                pattern="^\s*\d+(\s*-\s*\d+)?(\s*,\s*\d+(\s*-\s*\d+)?)*\s*$"
                autocorrect="off" autocapitalize="none" spellcheck="false"
                aria-describedby="pages-hint" data-error="pages-error">
              <div id="pages-error" class="error-msg">格式示例：1-3,5</div>
            </div>
            <div class="field" id="compare-page-field" hidden>
              <label for="compare-page">对比页码</label>
              <span id="cmp-hint" class="hint">1 起编号</span>
              <input type="number" id="compare-page" name="compare_page" min="1" max="9999" value="1"
                aria-describedby="cmp-hint" data-error="cmp-error">
              <div id="cmp-error" class="error-msg">页码需为大于等于 1 的整数</div>
            </div>
            <div class="field" id="dpi-field">
              <label for="dpi-input">渲染 DPI（可选）</label>
              <span id="dpi-hint" class="hint">72–400（留空自动）</span>
              <input type="number" id="dpi-input" name="dpi" min="72" max="400" placeholder="自动"
                aria-describedby="dpi-hint" data-error="dpi-error">
              <div id="dpi-error" class="error-msg">DPI 需在 72 到 400 之间</div>
            </div>
          </div>

          <div class="check-row">
            <input type="checkbox" id="keep-hf" name="keep_headers_footers">
            <label for="keep-hf">保留页眉与页脚（keep_headers_footers）</label>
          </div>

          <details class="advanced">
            <summary>高级模型参数</summary>
            <div class="row-2">
              <div class="field">
                <label for="ocr-backend">Nano OCR 后端</label>
                <select id="ocr-backend" name="ocr_backend">
                  <option value="ocria-nano">ocria-nano（默认）</option>
                  <option value="tesseract">tesseract</option>
                  <option value="none">禁用 OCR（仅文本层）</option>
                </select>
              </div>
              <div class="field">
                <label for="max-tokens">OCRia-1 max_tokens</label>
                <input type="number" id="max-tokens" name="max_tokens" min="512" max="30000" value="24576"
                  data-error="tok-error">
                <div id="tok-error" class="error-msg">范围 512–30000</div>
              </div>
            </div>
            <div class="field">
              <label for="max-pixels">OCRia-1 图像像素上限（max_pixels）</label>
              <span id="px-hint" class="hint">官方基准为 4100000（约 4.1 MP）</span>
              <input type="number" id="max-pixels" name="max_pixels" min="500000" max="16777216" value="4100000"
                aria-describedby="px-hint" data-error="px-error">
              <div id="px-error" class="error-msg">像素上限需在 500000–16777216 之间</div>
            </div>
            <div class="check-row">
              <input type="checkbox" id="extract-blocks" name="extract_blocks" checked>
              <label for="extract-blocks">提取 Layout Blocks 版面框（nano 模式）</label>
            </div>
          </details>

          <div class="actions">
            <button type="submit" class="btn primary" id="submit-btn">开始解析</button>
            <button type="button" class="btn" id="inspect-btn">仅检测复杂度</button>
          </div>
        </form>
        <div id="action-banner" class="banner" hidden style="margin-top: 10px;"></div>
      </section>

      <section class="card" aria-labelledby="jobs-heading">
        <h2 class="sec-title" id="jobs-heading">
          <span>3. 任务历史</span>
          <button type="button" class="btn small" id="refresh-jobs-btn">刷新</button>
        </h2>
        <div id="jobs-list" class="jobs-list">
          <div class="hint">暂无任务</div>
        </div>
      </section>
    </aside>

    <section class="workspace">
      <div class="card" id="empty-state">
        <h2 class="sec-title">解析工作区</h2>
        <p class="hint">在左侧选择模型（<code>Auto</code> / <code>OCRia-1</code> / <code>OCRia-nano-1</code> / <code>双模型对比</code>）并上传 PDF、图片或 Office 文档即可在此处对照预览。</p>
      </div>

      <div class="card" id="complexity-card" hidden>
        <h2 class="sec-title">
          <span id="complexity-title">文档复杂度检测结果</span>
          <button type="button" class="btn small" id="close-complexity-btn">关闭</button>
        </h2>
        <div id="complexity-summary" class="banner" style="margin-bottom: 10px;"></div>
        <div style="overflow:auto;">
          <table class="complexity-tbl" id="complexity-table">
            <thead>
              <tr><th>页码</th><th>需要 VLM / OCR</th><th>判定原因</th><th>推荐模型</th></tr>
            </thead>
            <tbody id="complexity-tbody"></tbody>
          </table>
        </div>
      </div>

      <div class="card" id="result-card" hidden>
        <div class="pane-toolbar">
          <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <strong id="result-title">解析结果</strong>
            <span id="result-badge" class="badge"></span>
          </div>
          <div class="tab-row">
            <button type="button" class="btn small" id="copy-md-btn">复制 Markdown</button>
            <button type="button" class="btn small" id="dl-md-btn">下载 .md</button>
            <button type="button" class="btn small" id="dl-json-btn">下载 .json</button>
            <button type="button" class="btn small" id="dl-txt-btn">下载 .txt</button>
          </div>
        </div>

        <div class="split-grid" id="split-view">
          <div>
            <div class="pane-toolbar">
              <div style="display:flex; align-items:center; gap:6px;">
                <button type="button" class="btn small" id="prev-page-btn">上一页</button>
                <span id="page-indicator" class="hint">第 1 / 1 页</span>
                <button type="button" class="btn small" id="next-page-btn">下一页</button>
              </div>
              <label class="check-row" style="margin-top:0;">
                <input type="checkbox" id="toggle-boxes" checked>
                <span>叠加版面框</span>
              </label>
            </div>
            <div class="page-canvas-wrap">
              <div class="page-stage" id="page-stage">
                <img id="page-img" alt="文档页渲染预览">
                <svg class="overlay" id="blocks-svg" aria-label="版面区域叠加"></svg>
              </div>
            </div>
            <div id="page-meta-line" class="hint" style="margin-top:6px;"></div>
          </div>

          <div>
            <div class="pane-toolbar">
              <div class="tab-row" role="tablist" aria-label="结果视图切换">
                <button type="button" class="btn small tab-btn" role="tab" data-tab="preview" aria-selected="true">Markdown 预览</button>
                <button type="button" class="btn small tab-btn" role="tab" data-tab="source" aria-selected="false">Markdown 源码</button>
                <button type="button" class="btn small tab-btn" role="tab" data-tab="blocks" aria-selected="false">版面 / JSON</button>
                <button type="button" class="btn small tab-btn" role="tab" data-tab="text" aria-selected="false">纯文本</button>
              </div>
              <label class="check-row" style="margin-top:0;">
                <input type="checkbox" id="whole-doc-toggle">
                <span>显示全文（所有页）</span>
              </label>
            </div>
            <div id="tab-preview" class="output-box md-preview"></div>
            <div id="tab-source" class="output-box" hidden><pre class="code-view" id="source-pre"></pre></div>
            <div id="tab-blocks" class="output-box" hidden></div>
            <div id="tab-text" class="output-box" hidden><pre class="code-view" id="text-pre"></pre></div>
          </div>
        </div>
      </div>

      <div class="card" id="compare-card" hidden>
        <div class="pane-toolbar">
          <div>
            <strong id="compare-title">双模型对比结果</strong>
            <span id="compare-verdict" class="badge" style="margin-left:8px;"></span>
          </div>
          <div class="tab-row">
            <button type="button" class="btn small tab-btn" id="cmp-mode-preview" aria-selected="true">渲染预览</button>
            <button type="button" class="btn small tab-btn" id="cmp-mode-raw" aria-selected="false">Markdown 源码</button>
          </div>
        </div>
        <div class="page-canvas-wrap" style="max-height:360px; margin-bottom:12px;">
          <div class="page-stage">
            <img id="compare-img" alt="对比页预览图">
          </div>
        </div>
        <div class="compare-grid">
          <div class="card" style="padding:12px;">
            <h2 class="sec-title">
              <span>OCRia-nano-1 (CPU)</span>
              <span id="cmp-nano-meta" class="badge"></span>
            </h2>
            <div id="cmp-nano-out" class="output-box md-preview" style="max-height:55vh;"></div>
          </div>
          <div class="card" style="padding:12px;">
            <h2 class="sec-title">
              <span>OCRia-1 (4B VLM)</span>
              <span id="cmp-ocria1-meta" class="badge"></span>
            </h2>
            <div id="cmp-ocria1-out" class="output-box md-preview" style="max-height:55vh;"></div>
          </div>
        </div>
      </div>
    </section>
  </main>

  <dialog id="confirm-dialog" aria-labelledby="confirm-title">
    <h1 id="confirm-title" style="margin:0 0 8px; font-size:1.05rem;">确认删除该解析任务？</h1>
    <p id="confirm-desc" class="hint" style="margin:0;">删除后将从历史记录与磁盘目录移除对应输出文件，不可撤销。</p>
    <form method="dialog">
      <div class="dialog-actions">
        <button type="submit" class="btn" value="cancel" autofocus>取消</button>
        <button type="submit" class="btn danger" value="confirm">确认删除</button>
      </div>
    </form>
  </dialog>

  <script nonce="__NONCE__">
  (() => {
    const INITIAL = __INITIAL_JSON__;
    const BLOCK_COLORS = {
      heading: '#dc2626',
      paragraph: '#2563eb',
      list_item: '#16a34a',
      table: '#d97706',
      code: '#7c3aed',
      figure: '#9333ea',
      grid_fallback: '#0891b2',
      rule: '#64748b'
    };
    const ALLOWED_TAGS = [
      'h1','h2','h3','h4','h5','h6','p','br','hr','blockquote','pre','code',
      'ul','ol','li','strong','b','em','i','del','s','u','mark','sub','sup',
      'table','thead','tbody','tfoot','tr','th','td','caption','input','span','div'
    ];
    const ALLOWED_ATTRS = ['colspan','rowspan','class','type','checked','disabled'];

    const state = {
      mode: 'auto',
      file: null,
      modelsInfo: INITIAL.models || {},
      jobs: [],
      activeJob: null,
      currentPageIdx: 0,
      selectedBlockIdx: -1,
      activeTab: 'preview',
      compareData: null,
      compareRaw: false,
      pendingDeleteJobId: null,
      pollTimer: null
    };

    const $ = (id) => document.getElementById(id);

    // Accessible validation synchronization (native :user-invalid + fallback)
    const linkError = (el, shown) => {
      const errorId = el.dataset.error;
      if (!errorId) return;
      const ids = (el.getAttribute('aria-describedby') || '').split(/\s+/).filter((id) => id && id !== errorId);
      if (shown) ids.push(errorId);
      if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
      else el.removeAttribute('aria-describedby');
    };

    const announcer = document.createElement('div');
    announcer.setAttribute('aria-live', 'polite');
    announcer.classList.add('visually-hidden');
    document.body.append(announcer);
    let announceTimer;
    let announcedField;

    const spokenText = (node) => {
      const copy = node.cloneNode(true);
      copy.querySelectorAll('[aria-hidden="true"]').forEach((n) => n.remove());
      return copy.textContent.replace(/\s+/g, ' ').trim();
    };
    const announceError = (el) => {
      const err = document.getElementById(el.dataset.error);
      if (!err) return;
      const label = el.labels && el.labels[0] ? `${spokenText(el.labels[0])}: ` : '';
      clearTimeout(announceTimer);
      announcer.textContent = '';
      announcedField = el;
      announceTimer = setTimeout(() => { announcer.textContent = label + spokenText(err); }, 450);
    };

    const supportsUserInvalid = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('selector(:user-invalid)');
    const dirtyState = new WeakMap();
    const flagged = new WeakSet();
    const announced = new WeakSet();

    const syncAria = (el, announce = false) => {
      if (!el.matches || !el.matches('input, select, textarea')) return;
      const invalid = supportsUserInvalid
        ? el.matches(':user-invalid')
        : el.classList.contains('user-invalid-fallback');
      if (invalid) {
        if (announce && !announced.has(el)) {
          announceError(el);
          announced.add(el);
        }
        el.setAttribute('aria-invalid', 'true');
        linkError(el, true);
        flagged.add(el);
      } else if (flagged.has(el) || el.getAttribute('aria-invalid') !== 'true') {
        el.setAttribute('aria-invalid', 'false');
        linkError(el, false);
        flagged.delete(el);
        announced.delete(el);
        if (announcedField === el) {
          clearTimeout(announceTimer);
          announcer.textContent = '';
        }
      }
    };

    document.querySelectorAll('input, select, textarea').forEach((el) => {
      el.setAttribute('aria-invalid', 'false');
      syncAria(el);
    });
    document.addEventListener('blur', (e) => {
      if (!supportsUserInvalid && e.target.checkValidity) {
        const st = dirtyState.get(e.target) || { hasInteracted: false, hasBlurred: false };
        st.hasBlurred = true;
        dirtyState.set(e.target, st);
        if (st.hasInteracted) {
          const ok = e.target.validity.valid;
          e.target.classList.toggle('user-invalid-fallback', !ok);
        }
      }
      syncAria(e.target, true);
    }, true);
    document.addEventListener('input', (e) => {
      if (!supportsUserInvalid && e.target.checkValidity) {
        const st = dirtyState.get(e.target) || { hasInteracted: false, hasBlurred: false };
        st.hasInteracted = true;
        dirtyState.set(e.target, st);
        if (st.hasBlurred) {
          e.target.classList.toggle('user-invalid-fallback', !e.target.validity.valid);
        }
      }
      if (e.target.hasAttribute('aria-invalid')) syncAria(e.target);
    });
    document.addEventListener('invalid', (e) => {
      if (!supportsUserInvalid) e.target.classList.add('user-invalid-fallback');
      announced.add(e.target);
      syncAria(e.target);
    }, true);

    // Safe HTML sanitization (Sanitizer API + strict DOMParser allowlist fallback)
    const cleanTree = (srcNode, doc) => {
      if (srcNode.nodeType === Node.TEXT_NODE) {
        return doc.createTextNode(srcNode.textContent || '');
      }
      if (srcNode.nodeType !== Node.ELEMENT_NODE) return null;
      const tag = srcNode.tagName.toLowerCase();
      if (!ALLOWED_TAGS.includes(tag)) {
        return null;
      }
      const el = doc.createElement(tag);
      for (const attr of ALLOWED_ATTRS) {
        if (!srcNode.hasAttribute(attr)) continue;
        const val = srcNode.getAttribute(attr);
        if (attr === 'type' && tag === 'input') {
          if (val === 'checkbox') el.setAttribute('type', 'checkbox');
        } else if (attr === 'checked' && tag === 'input') {
          el.setAttribute('checked', '');
        } else if (attr === 'disabled' && tag === 'input') {
          el.setAttribute('disabled', '');
        } else if ((attr === 'colspan' || attr === 'rowspan') && (tag === 'td' || tag === 'th')) {
          const n = parseInt(val || '', 10);
          if (Number.isFinite(n) && n > 0 && n <= 200) el.setAttribute(attr, String(n));
        } else if (attr === 'class') {
          el.setAttribute('class', (val || '').replace(/[^a-zA-Z0-9_\- ]/g, ''));
        }
      }
      for (const child of srcNode.childNodes) {
        const cloned = cleanTree(child, doc);
        if (cloned) el.appendChild(cloned);
      }
      return el;
    };

    const safeSetHTML = (container, html) => {
      if ('setHTML' in Element.prototype) {
        try {
          container.setHTML(html, { sanitizer: { elements: ALLOWED_TAGS, attributes: ALLOWED_ATTRS } });
          return;
        } catch (_) {
          // fall through to DOMParser sanitizer
        }
      }
      const parsed = new DOMParser().parseFromString(html, 'text/html');
      const frag = document.createDocumentFragment();
      for (const child of parsed.body.childNodes) {
        const cloned = cleanTree(child, document);
        if (cloned) frag.appendChild(cloned);
      }
      container.replaceChildren(frag);
    };

    // Lightweight Markdown + embedded HTML table renderer
    const escHtml = (s) => String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

    const formatInline = (text) => {
      const protectedInline = [];
      let s = escHtml(text);
      // Restore safe inline HTML tags produced by OCRia-1
      s = s.replace(/&lt;(\/?(?:u|sub|sup|mark|del|s|b|i|strong|em))(?:\s+[^&]*)?&gt;/gi, (_, tag) => {
        const idx = protectedInline.length;
        protectedInline.push(`<${tag.toLowerCase()}>`);
        return `\u0000TAG${idx}\u0000`;
      });
      s = s.replace(/`([^`]+)`/g, (_, code) => `<code>${code}</code>`);
      s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/~~([^~]+)~~/g, '<del>$1</del>');
      s = s.replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, '$1<em>$2</em>');
      s = s.replace(/!\[([^\]]*)\](?:\([^)]*\))?/g, '<span class="badge">[图: $1]</span>');
      s = s.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');
      s = s.replace(/\u0000TAG(\d+)\u0000/g, (_, i) => protectedInline[Number(i)] || '');
      return s;
    };

    const markdownToSafeHtml = (md) => {
      if (!md || !md.trim()) return '<p class="hint">（无内容）</p>';
      const lines = String(md).replace(/\r\n/g, '\n').split('\n');
      const out = [];
      let i = 0;
      while (i < lines.length) {
        const line = lines[i];
        const trimmed = line.trim();
        if (!trimmed) { i++; continue; }

        if (trimmed.startsWith('```')) {
          const lang = trimmed.slice(3).trim();
          const codeLines = [];
          i++;
          while (i < lines.length && !lines[i].trim().startsWith('```')) {
            codeLines.push(lines[i]);
            i++;
          }
          i++;
          const prefix = lang ? `[${escHtml(lang)}]\n` : '';
          out.push(`<pre><code>${prefix}${escHtml(codeLines.join('\n'))}</code></pre>`);
          continue;
        }

        if (/^<table[\s>]/i.test(trimmed)) {
          const tblLines = [line];
          if (!/<\/table>/i.test(line)) {
            i++;
            while (i < lines.length) {
              tblLines.push(lines[i]);
              if (/<\/table>/i.test(lines[i])) { i++; break; }
              i++;
            }
          } else {
            i++;
          }
          out.push(tblLines.join('\n'));
          continue;
        }

        const hdr = trimmed.match(/^(#{1,6})\s+(.+)$/);
        if (hdr) {
          const lvl = hdr[1].length;
          out.push(`<h${lvl}>${formatInline(hdr[2])}</h${lvl}>`);
          i++;
          continue;
        }

        if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
          out.push('<hr>');
          i++;
          continue;
        }

        if (trimmed.startsWith('>')) {
          const bq = [];
          while (i < lines.length && lines[i].trim().startsWith('>')) {
            bq.push(lines[i].trim().replace(/^>\s?/, ''));
            i++;
          }
          out.push(`<blockquote>${bq.map(formatInline).join('<br>')}</blockquote>`);
          continue;
        }

        if (/^(\s*[-*]|\s*\d+\.)\s+/.test(line)) {
          const ordered = /^\s*\d+\./.test(line);
          const tag = ordered ? 'ol' : 'ul';
          const items = [];
          while (i < lines.length && /^(\s*[-*]|\s*\d+\.)\s+/.test(lines[i])) {
            let itemText = lines[i].replace(/^(\s*[-*]|\s*\d+\.)\s+/, '');
            if (/^\[ \]\s*/.test(itemText)) {
              itemText = `<input type="checkbox" disabled> ` + formatInline(itemText.slice(4));
            } else if (/^\[[xX]\]\s*/.test(itemText)) {
              itemText = `<input type="checkbox" checked disabled> ` + formatInline(itemText.slice(4));
            } else {
              itemText = formatInline(itemText);
            }
            items.push(`<li>${itemText}</li>`);
            i++;
          }
          out.push(`<${tag}>${items.join('')}</${tag}>`);
          continue;
        }

        // Markdown pipe table
        if (trimmed.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1])) {
          const splitRow = (row) => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim());
          const headers = splitRow(line);
          i += 2;
          const rows = [];
          while (i < lines.length && lines[i].trim().includes('|')) {
            rows.push(splitRow(lines[i]));
            i++;
          }
          const ths = headers.map((h) => `<th>${formatInline(h)}</th>`).join('');
          const trs = rows.map((r) => `<tr>${r.map((c) => `<td>${formatInline(c)}</td>`).join('')}</tr>`).join('');
          out.push(`<table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`);
          continue;
        }

        const para = [trimmed];
        i++;
        while (
          i < lines.length &&
          lines[i].trim() &&
          !/^(#{1,6}\s|```|<table|>|\s*[-*]\s|\s*\d+\.\s|-{3,}$|\*{3,}$)/i.test(lines[i].trim())
        ) {
          para.push(lines[i].trim());
          i++;
        }
        out.push(`<p>${para.map(formatInline).join(' ')}</p>`);
      }
      return out.join('\n');
    };

    const setBanner = (msg, kind = '') => {
      const b = $('action-banner');
      if (!msg) { b.hidden = true; b.textContent = ''; b.className = 'banner'; return; }
      b.hidden = false;
      b.className = kind ? `banner ${kind}` : 'banner';
      b.textContent = msg;
    };

    const renderStatusStrip = (health) => {
      const strip = $('status-strip');
      const items = [];
      const models = (health && health.models) || state.modelsInfo || {};
      const mkBadge = (text, cls) => {
        const s = document.createElement('span');
        s.className = `badge ${cls}`;
        s.textContent = text;
        return s;
      };
      const nano = models['ocria-nano'] || {};
      const vlm = models['ocria-1'] || {};
      items.push(mkBadge(
        nano.available ? 'OCRia-nano-1 · 就绪 (CPU)' : 'OCRia-nano-1 · 未启用',
        nano.available ? 'ok' : 'off'
      ));
      items.push(mkBadge(
        vlm.available ? 'OCRia-1 4B · 就绪 (vLLM)' : (vlm.enabled ? 'OCRia-1 · 加载中' : 'OCRia-1 · 未启用'),
        vlm.available ? 'ok' : (vlm.enabled ? 'warn' : 'off')
      ));
      if (health && health.office_enabled) {
        items.push(mkBadge('LibreOffice · Office 转 PDF', 'ok'));
      }
      if (health && health.gpu) {
        items.push(mkBadge(String(health.gpu), ''));
      }
      strip.replaceChildren(...items);
      syncModeButtons(models);
    };

    const syncModeButtons = (models) => {
      const nanoAvail = Boolean(models['ocria-nano'] && models['ocria-nano'].available);
      const ocria1Avail = Boolean(models['ocria-1'] && models['ocria-1'].available);
      document.querySelectorAll('.mode-btn').forEach((btn) => {
        const m = btn.dataset.mode;
        let disabled = false;
        if (m === 'ocria-nano') disabled = !nanoAvail;
        else if (m === 'ocria-1') disabled = !ocria1Avail;
        else if (m === 'auto') disabled = !(nanoAvail || ocria1Avail);
        else if (m === 'compare') disabled = !(nanoAvail && ocria1Avail);
        btn.disabled = disabled;
      });
      const currentBtn = document.querySelector(`.mode-btn[data-mode="${state.mode}"]`);
      if (currentBtn && currentBtn.disabled) {
        const fallback = nanoAvail ? 'ocria-nano' : 'ocria-1';
        setMode(fallback);
      }
    };

    const setMode = (mode) => {
      state.mode = mode;
      document.querySelectorAll('.mode-btn').forEach((b) => {
        b.setAttribute('aria-pressed', b.dataset.mode === mode ? 'true' : 'false');
      });
      const isCmp = mode === 'compare';
      $('compare-page-field').hidden = !isCmp;
      $('dpi-field').hidden = isCmp;
      $('submit-btn').textContent = isCmp ? '双模型对比该页' : '开始解析';
    };

    document.querySelectorAll('.mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (!btn.disabled) setMode(btn.dataset.mode);
      });
    });

    // File selection & drag-drop
    const setSelectedFile = (file) => {
      state.file = file || null;
      if (file) {
        $('selected-file-name').textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
        $('selected-file-pill').hidden = false;
      } else {
        $('selected-file-pill').hidden = true;
        $('selected-file-name').textContent = '';
        $('file-input').value = '';
      }
    };

    const dz = $('dropzone');
    dz.addEventListener('click', () => $('file-input').click());
    dz.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('file-input').click(); }
    });
    dz.addEventListener('dragover', (e) => { e.preventDefault(); dz.classList.add('dragover'); });
    dz.addEventListener('dragleave', () => dz.classList.remove('dragover'));
    dz.addEventListener('drop', (e) => {
      e.preventDefault();
      dz.classList.remove('dragover');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        setSelectedFile(e.dataTransfer.files[0]);
      }
    });
    $('file-input').addEventListener('change', () => {
      if ($('file-input').files && $('file-input').files[0]) {
        setSelectedFile($('file-input').files[0]);
      }
    });
    $('clear-file-btn').addEventListener('click', () => setSelectedFile(null));

    const buildFormData = (includeComparePage = false) => {
      const fd = new FormData();
      if (state.file) fd.append('file', state.file, state.file.name);
      const dp = $('drive-path').value.trim();
      if (dp) fd.append('drive_path', dp);
      fd.append('model', state.mode === 'compare' ? 'compare' : state.mode);
      const tp = $('target-pages').value.trim();
      if (tp) fd.append('target_pages', tp);
      const dpi = $('dpi-input').value.trim();
      if (dpi) fd.append('dpi', dpi);
      fd.append('keep_headers_footers', $('keep-hf').checked ? 'true' : 'false');
      fd.append('extract_blocks', $('extract-blocks').checked ? 'true' : 'false');
      fd.append('ocr_backend', $('ocr-backend').value);
      fd.append('max_tokens', $('max-tokens').value || '24576');
      fd.append('max_pixels', $('max-pixels').value || '4100000');
      if (includeComparePage) fd.append('page', $('compare-page').value || '1');
      return fd;
    };

    const validateInputs = () => {
      const dp = $('drive-path').value.trim();
      if (!state.file && !dp) {
        setBanner('请先选择本机文件或填写 Google Drive 文件路径', 'error');
        return false;
      }
      if (dp && dp.split(/[\\/]/).includes('..')) {
        $('drive-path').setCustomValidity('invalid');
        syncAria($('drive-path'), true);
        setBanner('Drive 路径不能包含越界目录 ..', 'error');
        return false;
      }
      $('drive-path').setCustomValidity('');
      if (!$('parse-form').reportValidity()) return false;
      return true;
    };

    // Complexity inspection
    $('inspect-btn').addEventListener('click', async () => {
      if (!validateInputs()) return;
      setBanner('正在检测文档复杂度…');
      try {
        const resp = await fetch('/api/is-complex', { method: 'POST', body: buildFormData() });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
        renderComplexity(data);
        setBanner('');
      } catch (err) {
        setBanner(`复杂度检测失败: ${err.message}`, 'error');
      }
    });

    const renderComplexity = (data) => {
      $('empty-state').hidden = true;
      $('complexity-card').hidden = false;
      $('complexity-title').textContent = `复杂度检测 · ${data.filename || ''}`;
      $('complexity-summary').textContent =
        `共 ${data.total_pages} 页，其中 ${data.complex_pages} 页需要 OCR / 复杂解析 · 推荐默认模型: ${data.recommended_model}`;
      const rows = (data.pages || []).map((p) => {
        const tr = document.createElement('tr');
        const c1 = document.createElement('td'); c1.textContent = `第 ${p.page_number} 页`;
        const c2 = document.createElement('td'); c2.textContent = p.needs_ocr ? '是' : '否（原生文本）';
        const c3 = document.createElement('td'); c3.textContent = (p.reasons || []).join(', ') || '无';
        const c4 = document.createElement('td'); c4.textContent = p.needs_ocr ? 'OCRia-1' : 'OCRia-nano-1';
        tr.append(c1, c2, c3, c4);
        return tr;
      });
      $('complexity-tbody').replaceChildren(...rows);
    };
    $('close-complexity-btn').addEventListener('click', () => { $('complexity-card').hidden = true; });

    // Submit parse job or compare
    $('parse-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!validateInputs()) return;
      if (state.mode === 'compare') {
        setBanner('正在并行调用 OCRia-nano-1 与 OCRia-1 对比该页…');
        try {
          const resp = await fetch('/api/compare', { method: 'POST', body: buildFormData(true) });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
          state.compareData = data;
          renderCompare(data);
          setBanner('双模型对比完成', 'ok');
          refreshJobs();
        } catch (err) {
          setBanner(`双模型对比失败: ${err.message}`, 'error');
        }
        return;
      }

      setBanner('正在提交解析任务…');
      try {
        const resp = await fetch('/api/jobs', { method: 'POST', body: buildFormData(false) });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
        setBanner(`任务已提交: ${data.job_id}`, 'ok');
        await refreshJobs();
        await loadJob(data.job_id);
      } catch (err) {
        setBanner(`提交任务失败: ${err.message}`, 'error');
      }
    });

    const renderCompare = (data) => {
      $('empty-state').hidden = true;
      $('result-card').hidden = true;
      $('compare-card').hidden = false;
      $('compare-title').textContent = `${data.filename || ''} · 第 ${data.page} 页双模型对比`;
      const c = data.complexity || {};
      $('compare-verdict').textContent = c.needs_ocr
        ? `复杂度: 推荐 OCRia-1 (${(c.reasons || []).join(', ') || 'needs_ocr'})`
        : '复杂度: 原生文本页 (nano 即可胜任)';
      if (data.image_url) $('compare-img').src = data.image_url;

      const nano = data.nano || {};
      const vlm = data.ocria1 || {};
      $('cmp-nano-meta').textContent = `${nano.elapsed_ms ?? '-'} ms · ${(nano.blocks || []).length} blocks`;
      const tokens = vlm.usage && vlm.usage.completion_tokens ? ` · ${vlm.usage.completion_tokens} tok` : '';
      $('cmp-ocria1-meta').textContent = `${vlm.elapsed_ms ?? '-'} ms${tokens}`;

      if (state.compareRaw) {
        const p1 = document.createElement('pre'); p1.className = 'code-view'; p1.textContent = nano.markdown || '';
        const p2 = document.createElement('pre'); p2.className = 'code-view'; p2.textContent = vlm.markdown || '';
        $('cmp-nano-out').replaceChildren(p1);
        $('cmp-ocria1-out').replaceChildren(p2);
      } else {
        safeSetHTML($('cmp-nano-out'), markdownToSafeHtml(nano.markdown || ''));
        safeSetHTML($('cmp-ocria1-out'), markdownToSafeHtml(vlm.markdown || ''));
      }
    };

    $('cmp-mode-preview').addEventListener('click', () => {
      state.compareRaw = false;
      $('cmp-mode-preview').setAttribute('aria-selected', 'true');
      $('cmp-mode-raw').setAttribute('aria-selected', 'false');
      if (state.compareData) renderCompare(state.compareData);
    });
    $('cmp-mode-raw').addEventListener('click', () => {
      state.compareRaw = true;
      $('cmp-mode-preview').setAttribute('aria-selected', 'false');
      $('cmp-mode-raw').setAttribute('aria-selected', 'true');
      if (state.compareData) renderCompare(state.compareData);
    });

    // Jobs list & polling
    const refreshJobs = async () => {
      try {
        const resp = await fetch('/api/jobs');
        const data = await resp.json();
        state.jobs = data.jobs || [];
        renderJobsList();
      } catch (_) {}
    };

    const renderJobsList = () => {
      const box = $('jobs-list');
      if (!state.jobs.length) {
        const empty = document.createElement('div');
        empty.className = 'hint';
        empty.textContent = '暂无任务';
        box.replaceChildren(empty);
        return;
      }
      const nodes = state.jobs.map((job) => {
        const item = document.createElement('div');
        item.className = 'job-item' + (state.activeJob && state.activeJob.job_id === job.job_id ? ' active' : '');

        const top = document.createElement('div');
        top.className = 'job-top';
        const name = document.createElement('span');
        name.className = 'job-name';
        name.textContent = job.filename || job.job_id;
        const st = document.createElement('span');
        st.className = 'badge ' + (job.status === 'completed' ? 'ok' : (job.status === 'failed' ? 'warn' : ''));
        st.textContent = `${job.status} (${job.done_pages || 0}/${job.total_pages || '?'})`;
        top.append(name, st);

        const meta = document.createElement('div');
        meta.className = 'job-meta';
        const info = document.createElement('span');
        info.textContent = `${job.model || 'auto'} · ${job.elapsed_ms ? job.elapsed_ms + 'ms' : (job.created_at || '')}`;
        const btns = document.createElement('div');
        btns.style.display = 'flex';
        btns.style.gap = '6px';
        const openBtn = document.createElement('button');
        openBtn.type = 'button';
        openBtn.className = 'btn small';
        openBtn.textContent = '查看';
        openBtn.addEventListener('click', () => loadJob(job.job_id));
        const delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 'btn small danger';
        delBtn.textContent = '删除';
        delBtn.addEventListener('click', () => confirmDeleteJob(job.job_id, job.filename || job.job_id));
        btns.append(openBtn, delBtn);
        meta.append(info, btns);

        item.append(top, meta);
        return item;
      });
      box.replaceChildren(...nodes);
    };

    const loadJob = async (jobId) => {
      clearTimeout(state.pollTimer);
      try {
        const resp = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
        const job = await resp.json();
        if (!resp.ok) throw new Error(job.error || `HTTP ${resp.status}`);
        state.activeJob = job;
        state.currentPageIdx = 0;
        state.selectedBlockIdx = -1;
        renderJobsList();
        renderActiveJob();
        if (job.status === 'queued' || job.status === 'running') {
          state.pollTimer = setTimeout(() => loadJob(jobId), 1200);
        }
      } catch (err) {
        setBanner(`读取任务失败: ${err.message}`, 'error');
      }
    };

    const renderActiveJob = () => {
      const job = state.activeJob;
      if (!job) return;
      $('empty-state').hidden = true;
      $('compare-card').hidden = true;
      $('result-card').hidden = false;
      $('result-title').textContent = job.filename || job.job_id;
      const badge = $('result-badge');
      badge.className = 'badge ' + (job.status === 'completed' ? 'ok' : (job.status === 'failed' ? 'warn' : ''));
      badge.textContent = job.status === 'completed'
        ? `完成 · ${job.model} · ${job.elapsed_ms ?? 0} ms`
        : (job.status === 'failed' ? `失败: ${job.error || ''}` : `${job.status} (${job.done_pages || 0}/${job.total_pages || '?'})`);

      const pages = (job.result && job.result.pages) || [];
      const total = pages.length;
      if (state.currentPageIdx >= total) state.currentPageIdx = Math.max(0, total - 1);
      $('page-indicator').textContent = total ? `第 ${state.currentPageIdx + 1} / ${total} 页` : '等待页结果…';
      $('prev-page-btn').disabled = state.currentPageIdx <= 0;
      $('next-page-btn').disabled = state.currentPageIdx >= total - 1;

      const cur = pages[state.currentPageIdx];
      if (cur) {
        const pageNum = cur.page_num || (state.currentPageIdx + 1);
        $('page-img').src = `/api/jobs/${encodeURIComponent(job.job_id)}/pages/${pageNum}/image`;
        const reasons = (cur.complexity_reasons || []).join(', ');
        $('page-meta-line').textContent =
          `页码 ${pageNum} · 使用模型: ${cur.model_used || job.model} · 耗时: ${cur.elapsed_ms ?? '-'} ms` +
          (reasons ? ` · 复杂度信号: ${reasons}` : '');
        renderBlocksOverlay(cur);
      } else {
        $('page-img').removeAttribute('src');
        $('blocks-svg').replaceChildren();
        $('page-meta-line').textContent = job.status === 'failed' ? (job.error || '任务失败') : '正在处理文档页面…';
      }
      renderOutputTabs();
    };

    const renderBlocksOverlay = (page) => {
      const svg = $('blocks-svg');
      const show = $('toggle-boxes').checked;
      const blocks = (page && page.blocks) || [];
      if (!show || !blocks.length || !page.width || !page.height) {
        svg.replaceChildren();
        return;
      }
      svg.setAttribute('viewBox', `0 0 ${page.width} ${page.height}`);
      const rects = [];
      blocks.forEach((blk, idx) => {
        const b = blk.bbox;
        if (!b) return;
        const color = BLOCK_COLORS[blk.kind] || '#0ea5e9';
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', String(b.x));
        rect.setAttribute('y', String(b.y));
        rect.setAttribute('width', String(Math.max(1, b.width)));
        rect.setAttribute('height', String(Math.max(1, b.height)));
        rect.setAttribute('stroke', color);
        rect.setAttribute('fill', color);
        if (idx === state.selectedBlockIdx) rect.classList.add('selected');
        const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
        title.textContent = `[${blk.kind}] ${(blk.text || '').slice(0, 80)}`;
        rect.appendChild(title);
        rect.addEventListener('click', () => {
          state.selectedBlockIdx = idx;
          setActiveTab('blocks');
          renderBlocksOverlay(page);
        });
        rects.push(rect);
      });
      svg.replaceChildren(...rects);
    };

    const renderOutputTabs = () => {
      const job = state.activeJob;
      const res = (job && job.result) || {};
      const pages = res.pages || [];
      const cur = pages[state.currentPageIdx];
      const wholeDoc = $('whole-doc-toggle').checked || !cur;
      const mdText = wholeDoc ? (res.markdown || '') : (cur.markdown || '');
      const plainText = wholeDoc ? (res.text || '') : (cur.text || cur.markdown || '');

      safeSetHTML($('tab-preview'), markdownToSafeHtml(mdText));
      $('source-pre').textContent = mdText || '（无内容）';
      $('text-pre').textContent = plainText || '（无内容）';

      const blocksWrap = $('tab-blocks');
      const blocks = (cur && cur.blocks) || [];
      if (blocks.length) {
        const cards = blocks.map((blk, idx) => {
          const card = document.createElement('div');
          card.className = 'block-card' + (idx === state.selectedBlockIdx ? ' selected' : '');
          const hdr = document.createElement('div');
          hdr.style.fontWeight = '600';
          const bb = blk.bbox ? `[${Math.round(blk.bbox.x)}, ${Math.round(blk.bbox.y)}, ${Math.round(blk.bbox.width)}×${Math.round(blk.bbox.height)}]` : '';
          hdr.textContent = `#${idx + 1} ${blk.kind || 'block'} ${bb}`;
          const body = document.createElement('div');
          body.style.marginTop = '4px';
          body.textContent = blk.text || (blk.lines ? blk.lines.join('\n') : JSON.stringify(blk));
          card.append(hdr, body);
          card.addEventListener('click', () => {
            state.selectedBlockIdx = idx;
            renderBlocksOverlay(cur);
            renderOutputTabs();
          });
          return card;
        });
        blocksWrap.replaceChildren(...cards);
      } else {
        const pre = document.createElement('pre');
        pre.className = 'code-view';
        pre.textContent = JSON.stringify(cur || res, null, 2);
        blocksWrap.replaceChildren(pre);
      }
    };

    const setActiveTab = (tab) => {
      state.activeTab = tab;
      document.querySelectorAll('#result-card [role="tab"]').forEach((btn) => {
        btn.setAttribute('aria-selected', btn.dataset.tab === tab ? 'true' : 'false');
      });
      $('tab-preview').hidden = tab !== 'preview';
      $('tab-source').hidden = tab !== 'source';
      $('tab-blocks').hidden = tab !== 'blocks';
      $('tab-text').hidden = tab !== 'text';
    };

    document.querySelectorAll('#result-card [role="tab"]').forEach((btn) => {
      btn.addEventListener('click', () => setActiveTab(btn.dataset.tab));
    });
    $('prev-page-btn').addEventListener('click', () => {
      if (state.currentPageIdx > 0) {
        state.currentPageIdx--;
        state.selectedBlockIdx = -1;
        renderActiveJob();
      }
    });
    $('next-page-btn').addEventListener('click', () => {
      const total = ((state.activeJob && state.activeJob.result && state.activeJob.result.pages) || []).length;
      if (state.currentPageIdx < total - 1) {
        state.currentPageIdx++;
        state.selectedBlockIdx = -1;
        renderActiveJob();
      }
    });
    $('toggle-boxes').addEventListener('change', () => {
      const pages = (state.activeJob && state.activeJob.result && state.activeJob.result.pages) || [];
      renderBlocksOverlay(pages[state.currentPageIdx]);
    });
    $('whole-doc-toggle').addEventListener('change', renderOutputTabs);

    $('copy-md-btn').addEventListener('click', async () => {
      const text = $('source-pre').textContent || '';
      try {
        await navigator.clipboard.writeText(text);
        setBanner('已复制 Markdown 到剪贴板', 'ok');
      } catch (_) {
        setBanner('剪贴板写入被浏览器拦截，请切换“Markdown 源码”手动复制', 'warn');
      }
    });

    const downloadFormat = (fmt) => {
      if (!state.activeJob) return;
      window.location.href = `/api/jobs/${encodeURIComponent(state.activeJob.job_id)}/download?format=${fmt}`;
    };
    $('dl-md-btn').addEventListener('click', () => downloadFormat('md'));
    $('dl-json-btn').addEventListener('click', () => downloadFormat('json'));
    $('dl-txt-btn').addEventListener('click', () => downloadFormat('text'));

    // Native <dialog> delete confirmation + light-dismiss fallback
    const dlg = $('confirm-dialog');
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      const outside = (e, d) => {
        const r = d.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let pressedOut = false;
      dlg.addEventListener('pointerdown', (e) => { pressedOut = outside(e, dlg); });
      dlg.addEventListener('pointerup', (e) => { if (pressedOut && outside(e, dlg)) dlg.close(''); });
    }
    const confirmDeleteJob = (jobId, name) => {
      state.pendingDeleteJobId = jobId;
      $('confirm-desc').textContent = `即将删除任务「${name}」及其缓存页面与输出文件，此操作不可撤销。`;
      dlg.showModal();
    };
    dlg.addEventListener('close', async () => {
      const verdict = dlg.returnValue;
      dlg.returnValue = '';
      const targetId = state.pendingDeleteJobId;
      state.pendingDeleteJobId = null;
      if (verdict !== 'confirm' || !targetId) return;
      try {
        const resp = await fetch(`/api/jobs/${encodeURIComponent(targetId)}`, { method: 'DELETE' });
        if (!resp.ok) {
          const d = await resp.json().catch(() => ({}));
          throw new Error(d.error || `HTTP ${resp.status}`);
        }
        if (state.activeJob && state.activeJob.job_id === targetId) {
          state.activeJob = null;
          $('result-card').hidden = true;
          $('empty-state').hidden = false;
        }
        await refreshJobs();
      } catch (err) {
        setBanner(`删除任务失败: ${err.message}`, 'error');
      }
    });

    $('refresh-jobs-btn').addEventListener('click', refreshJobs);

    // Boot
    renderStatusStrip(INITIAL);
    fetch('/health').then((r) => r.json()).then(renderStatusStrip).catch(() => {});
    refreshJobs();
  })();
  </script>
</body>
</html>
"""


def render_ui_html(nonce: str, initial_state: dict | None = None) -> str:
    """Render the self-contained LiteParse Web UI HTML with per-request CSP nonce."""
    payload = json.dumps(initial_state or {}, ensure_ascii=False).replace("</", "<\\/")
    return (
        HTML_TEMPLATE
        .replace("__NONCE__", nonce)
        .replace("__INITIAL_JSON__", payload)
    )
