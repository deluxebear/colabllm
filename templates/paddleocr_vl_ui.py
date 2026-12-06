"""Self-contained PaddleOCR-VL 1.8 Web UI (Vermilion & Ink Survey Desk)."""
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
        "frame-src 'self'; "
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
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Crect width='24' height='24' rx='4' fill='%23c8372d'/%3E%3Ctext x='12' y='17' text-anchor='middle' font-size='14' font-family='sans-serif' font-weight='700' fill='%23fff'%3E%E5%8D%B0%3C/text%3E%3C/svg%3E">
  <script nonce="__NONCE__">try{var _s=localStorage.getItem("paddleocr_vl_color_scheme");if(_s==="light"||_s==="dark"){document.querySelector('meta[name="color-scheme"]').content=_s;}}catch(_e){}</script>
  <title>PaddleOCR-VL 1.8 工作台</title>
  <style nonce="__NONCE__">
    :root {
      --bg-light: #f2f4f6;
      --bg-dark: #0d1218;
      --surface-light: #ffffff;
      --surface-dark: #141b24;
      --surface-2-light: #e6eaef;
      --surface-2-dark: #1c2532;
      --text-light: #11161d;
      --text-dark: #edf2f7;
      --muted-light: #485463;
      --muted-dark: #97a6ba;
      --border-light: #ccd4de;
      --border-dark: #293545;
      --accent-light: #c8372d;
      --accent-hover-light: #a82b22;
      --accent-text-light: #ffffff;
      --accent-dark: #f06458;
      --accent-hover-dark: #f5847a;
      --accent-text-dark: #190706;

      --ok-light: #127045;
      --ok-dark: #4ade80;
      --ok-bg-light: #e7f6ee;
      --ok-bg-dark: #102a1d;
      --warn-light: #9a5204;
      --warn-dark: #fbbf24;
      --warn-bg-light: #fef4e6;
      --warn-bg-dark: #2d210b;
      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --danger-bg-light: #fdecec;
      --danger-bg-dark: #331316;

      --cat-title: #c8372d;
      --cat-text: #2563eb;
      --cat-table: #0d9488;
      --cat-formula: #7c3aed;
      --cat-chart: #d97706;
      --cat-image: #d97706;
      --cat-seal: #be123c;
      --cat-furniture: #64748b;

      --bg: var(--bg-light);
      --surface: var(--surface-light);
      --surface-2: var(--surface-2-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --border: var(--border-light);
      --accent: var(--accent-light);
      --accent-hover: var(--accent-hover-light);
      --accent-text: var(--accent-text-light);
      --ok: var(--ok-light);
      --ok-bg: var(--ok-bg-light);
      --warn: var(--warn-light);
      --warn-bg: var(--warn-bg-light);
      --danger: var(--danger-light);
      --danger-bg: var(--danger-bg-light);
      --scrollbar-track: #e6eaef;
      --scrollbar-thumb: #7b8796;

      --font-sans: "Inter", "PingFang SC", "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SFMono-Regular", Menlo, Consolas, monospace;

      --text-heading: 1rem;
      --text-body: 0.875rem;
      --text-sm: 0.8125rem;
      --ease: cubic-bezier(0.22, 1, 0.36, 1);

      color-scheme: light dark;
      accent-color: var(--accent);
      scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
    }

    @media (prefers-color-scheme: dark) {
      :root:not(:has(> head > meta[name="color-scheme"][content="light"])) {
        --bg: var(--bg-dark);
        --surface: var(--surface-dark);
        --surface-2: var(--surface-2-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --border: var(--border-dark);
        --accent: var(--accent-dark);
        --accent-hover: var(--accent-hover-dark);
        --accent-text: var(--accent-text-dark);
        --ok: var(--ok-dark);
        --ok-bg: var(--ok-bg-dark);
        --warn: var(--warn-dark);
        --warn-bg: var(--warn-bg-dark);
        --danger: var(--danger-dark);
        --danger-bg: var(--danger-bg-dark);
        --scrollbar-track: #18202c;
        --scrollbar-thumb: #607085;
      }
    }

    :root:has(> head > meta[name="color-scheme"][content="dark"]) {
      color-scheme: dark;
      --bg: var(--bg-dark);
      --surface: var(--surface-dark);
      --surface-2: var(--surface-2-dark);
      --text: var(--text-dark);
      --muted: var(--muted-dark);
      --border: var(--border-dark);
      --accent: var(--accent-dark);
      --accent-hover: var(--accent-hover-dark);
      --accent-text: var(--accent-text-dark);
      --ok: var(--ok-dark);
      --ok-bg: var(--ok-bg-dark);
      --warn: var(--warn-dark);
      --warn-bg: var(--warn-bg-dark);
      --danger: var(--danger-dark);
      --danger-bg: var(--danger-bg-dark);
      --scrollbar-track: #18202c;
      --scrollbar-thumb: #607085;
    }

    :root:has(> head > meta[name="color-scheme"][content="light"]) {
      color-scheme: light;
    }

    @supports (color: light-dark(white, black)) {
      :root {
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --surface: light-dark(var(--surface-light), var(--surface-dark));
        --surface-2: light-dark(var(--surface-2-light), var(--surface-2-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --accent: light-dark(var(--accent-light), var(--accent-dark));
        --accent-hover: light-dark(var(--accent-hover-light), var(--accent-hover-dark));
        --accent-text: light-dark(var(--accent-text-light), var(--accent-text-dark));
        --ok: light-dark(var(--ok-light), var(--ok-dark));
        --ok-bg: light-dark(var(--ok-bg-light), var(--ok-bg-dark));
        --warn: light-dark(var(--warn-light), var(--warn-dark));
        --warn-bg: light-dark(var(--warn-bg-light), var(--warn-bg-dark));
        --danger: light-dark(var(--danger-light), var(--danger-dark));
        --danger-bg: light-dark(var(--danger-bg-light), var(--danger-bg-dark));
        --scrollbar-track: light-dark(#e6eaef, #18202c);
        --scrollbar-thumb: light-dark(#7b8796, #607085);
      }
    }

    @supports not (scrollbar-color: auto) {
      *::-webkit-scrollbar {
        width: 10px;
        height: 10px;
      }
      *::-webkit-scrollbar-thumb {
        background: var(--scrollbar-thumb);
      }
      *::-webkit-scrollbar-track {
        background: var(--scrollbar-track);
      }
    }

    *, *::before, *::after {
      box-sizing: border-box;
    }

    [hidden] {
      display: none !important;
    }

    html, body {
      margin: 0;
      padding: 0;
      min-height: 100%;
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-sans);
      font-size: var(--text-body);
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }

    .num {
      font-variant-numeric: tabular-nums;
    }

    button, input, select {
      font: inherit;
      color: inherit;
    }

    button {
      cursor: pointer;
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 6px;
      padding: 6px 12px;
      font-size: var(--text-sm);
      font-weight: 500;
      transition: background-color 0.16s var(--ease), border-color 0.16s var(--ease), color 0.16s var(--ease), opacity 0.16s var(--ease);
    }

    button:hover:not(:disabled) {
      background: var(--surface-2);
    }

    button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible, [tabindex]:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    button:disabled {
      opacity: 0.48;
      cursor: not-allowed;
    }

    .btn-primary {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-text);
      font-weight: 600;
    }

    .btn-primary:hover:not(:disabled) {
      background: var(--accent-hover);
      border-color: var(--accent-hover);
      color: var(--accent-text);
    }

    .btn-danger {
      background: var(--danger-bg);
      border-color: var(--danger);
      color: var(--danger);
    }

    .btn-danger:hover:not(:disabled) {
      background: var(--danger);
      color: #ffffff;
    }

    .btn-ghost {
      background: transparent;
      border-color: transparent;
    }

    .btn-ghost:hover:not(:disabled) {
      background: var(--surface-2);
      border-color: var(--border);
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

    .app-shell {
      display: flex;
      flex-direction: column;
      min-height: 100dvh;
      max-width: 100vw;
      overflow-x: clip;
    }

    /* Single-line compact header */
    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 8px 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      min-height: 50px;
    }

    .brand {
      display: flex;
      align-items: baseline;
      gap: 14px;
      min-width: 0;
      flex-wrap: nowrap;
    }

    .brand-lockup {
      display: inline-flex;
      align-items: center;
      gap: 9px;
      flex: 0 0 auto;
    }

    .brand-seal {
      width: 24px;
      height: 24px;
      border-radius: 4px;
      background: var(--accent);
      color: var(--accent-text);
      display: grid;
      place-items: center;
      font-weight: 700;
      font-size: var(--text-sm);
      letter-spacing: -0.02em;
      flex: 0 0 24px;
    }

    .brand-title {
      margin: 0;
      font-size: 1.125rem;
      font-weight: 700;
      letter-spacing: -0.025em;
      white-space: nowrap;
    }

    .runtime-meta {
      font-size: var(--text-sm);
      color: var(--muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .runtime-meta[data-state="ok"] {
      color: var(--ok);
    }

    .runtime-meta[data-state="warn"] {
      color: var(--warn);
    }

    .runtime-meta[data-state="err"] {
      color: var(--danger);
    }

    .header-actions {
      display: flex;
      align-items: center;
      gap: 6px;
      flex: 0 0 auto;
    }

    /* Control ribbon */
    .control-ribbon {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding: 10px 18px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }

    .control-group {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .segmented {
      display: inline-flex;
      align-items: stretch;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--surface-2);
      padding: 2px;
      gap: 2px;
    }

    .segmented label {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 4px;
      font-size: var(--text-sm);
      font-weight: 500;
      cursor: pointer;
      user-select: none;
      white-space: nowrap;
      transition: background-color 0.16s var(--ease), color 0.16s var(--ease);
    }

    .segmented input[type="radio"] {
      position: absolute;
      opacity: 0;
      width: 1px;
      height: 1px;
      margin: 0;
    }

    .segmented label:has(input:checked) {
      background: var(--surface);
      color: var(--text);
      font-weight: 600;
      box-shadow: 0 1px 2px rgb(0 0 0 / 0.08);
    }

    .segmented label:has(input:focus-visible) {
      outline: 2px solid var(--accent);
      outline-offset: 1px;
    }

    .seg-btn {
      border: none;
      background: transparent;
      padding: 4px 10px;
      border-radius: 4px;
      font-size: var(--text-sm);
      font-weight: 500;
    }

    .seg-btn[aria-pressed="true"] {
      background: var(--surface);
      font-weight: 600;
      box-shadow: 0 1px 2px rgb(0 0 0 / 0.08);
    }

    .check-row {
      display: inline-flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }

    .check-item {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: var(--text-sm);
      cursor: pointer;
      white-space: nowrap;
    }

    .field-inline {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: var(--text-sm);
      position: relative;
    }

    .field-inline label {
      color: var(--muted);
      white-space: nowrap;
    }

    .input-sm, .select-sm {
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 6px;
      padding: 4px 8px;
      font-size: var(--text-sm);
      min-height: 30px;
    }

    .input-pages {
      width: 112px;
    }

    .input-dpi {
      width: 74px;
    }

    :is(.input-sm, .select-sm, input[type="text"]):is(:user-invalid, .user-invalid-fallback) {
      border-color: var(--danger);
      background-color: var(--danger-bg);
    }

    .field-error {
      display: none;
      color: var(--danger);
      font-size: var(--text-sm);
      margin-top: 2px;
    }

    :is(input, select):is(:user-invalid, .user-invalid-fallback) + .field-error {
      display: block;
    }

    .ribbon-error-bar {
      width: 100%;
      font-size: var(--text-sm);
      color: var(--danger);
      padding-top: 2px;
    }

    /* Split workspace */
    .workspace {
      flex: 1 1 auto;
      display: grid;
      grid-template-columns: minmax(360px, 47%) minmax(420px, 1fr);
      min-height: 0;
    }

    .pane {
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 0;
    }

    .pane-canvas {
      border-right: 1px solid var(--border);
      background: var(--bg);
    }

    .pane-output {
      background: var(--surface);
    }

    .pane-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding: 8px 16px;
      border-bottom: 1px solid var(--border);
      background: var(--surface);
      min-height: 44px;
    }

    .pane-heading {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 600;
      letter-spacing: -0.01em;
    }

    .pane-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .file-summary {
      font-size: var(--text-sm);
      color: var(--muted);
      max-width: 240px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    /* Drop / stage */
    .stage-scroll {
      flex: 1 1 auto;
      overflow: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 380px;
      position: relative;
    }

    .dropzone {
      width: 100%;
      max-width: 480px;
      padding: 36px 24px;
      border: 1.5px dashed var(--border);
      border-radius: 8px;
      background: var(--surface);
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
      transition: border-color 0.16s var(--ease), background-color 0.16s var(--ease);
    }

    .dropzone[data-drag="true"] {
      border-color: var(--accent);
      background: var(--surface-2);
    }

    .dropzone h2 {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 600;
    }

    .dropzone p {
      margin: 0;
      color: var(--muted);
      font-size: var(--text-sm);
      max-width: 42ch;
    }

    .dropzone-actions {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      flex-wrap: wrap;
      margin-top: 4px;
    }

    .canvas-stage {
      position: relative;
      display: inline-block;
      background: var(--surface);
      border: 1px solid var(--border);
      box-shadow: 0 2px 10px rgb(0 0 0 / 0.06);
      transform-origin: top center;
    }

    .canvas-stage img {
      display: block;
      max-width: 100%;
      height: auto;
      user-select: none;
    }

    .overlay-svg {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      pointer-events: auto;
    }

    .overlay-shape {
      fill: transparent;
      stroke-width: 2;
      vector-effect: non-scaling-stroke;
      cursor: pointer;
      transition: fill-opacity 0.14s var(--ease), stroke-width 0.14s var(--ease);
    }

    .overlay-shape:hover,
    .overlay-shape[data-active="true"] {
      fill-opacity: 0.18;
      stroke-width: 3.5;
    }

    .overlay-order-tag {
      font-family: var(--font-sans);
      font-size: 13px;
      font-weight: 700;
      paint-order: stroke;
      stroke: rgb(255 255 255 / 0.94);
      stroke-width: 3.5px;
      stroke-linejoin: round;
      pointer-events: none;
    }

    .canvas-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding: 8px 16px;
      background: var(--surface);
      border-top: 1px solid var(--border);
      font-size: var(--text-sm);
    }

    /* Tabs on right pane */
    .tabs-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 0 16px;
      border-bottom: 1px solid var(--border);
      background: var(--surface);
    }

    .tablist {
      display: flex;
      align-items: stretch;
      overflow-x: auto;
      gap: 4px;
    }

    .tablist button[role="tab"] {
      position: relative;
      flex: none;
      border: none;
      background: transparent;
      border-radius: 0;
      padding: 10px 12px;
      color: var(--muted);
      font-size: var(--text-sm);
      font-weight: 500;
    }

    .tablist button[role="tab"][aria-selected="true"] {
      color: var(--accent);
    }

    .tablist button[role="tab"][aria-selected="true"]::after {
      content: "";
      position: absolute;
      inset: auto 0 0;
      border-block-end: 3px solid var(--accent);
    }

    .progress-strip {
      padding: 8px 16px;
      border-bottom: 1px solid var(--border);
      background: var(--surface-2);
      font-size: var(--text-sm);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .panels-host {
      flex: 1 1 auto;
      min-height: 0;
      display: grid;
    }

    .panels-host > [role="tabpanel"] {
      grid-area: 1 / 1;
      min-height: 0;
      overflow: auto;
    }

    .tab-panel-body {
      padding: 16px;
    }

    .panel-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding-bottom: 12px;
      margin-bottom: 12px;
      border-bottom: 1px solid var(--border);
    }

    .empty-state {
      padding: 28px 12px;
      color: var(--muted);
      font-size: var(--text-body);
    }

    /* Reading view blocks */
    .block-list {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .doc-block {
      border-left: 3px solid var(--border);
      padding: 10px 12px;
      background: var(--bg);
      border-radius: 0 6px 6px 0;
      transition: background-color 0.16s var(--ease), border-color 0.16s var(--ease);
    }

    .doc-block:hover,
    .doc-block[data-active="true"] {
      background: var(--surface-2);
      border-left-color: var(--accent);
    }

    .doc-block-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .doc-block-label {
      font-weight: 600;
      color: var(--text);
    }

    .doc-block-body {
      font-size: var(--text-body);
      max-width: 65ch;
      overflow-wrap: anywhere;
    }

    .doc-block-body h2, .doc-block-body h3 {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .doc-block-body p {
      margin: 0;
      white-space: pre-wrap;
    }

    .formula-box {
      padding: 8px 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow-x: auto;
    }

    .formula-raw {
      margin: 6px 0 0;
      padding: 8px;
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 4px;
      white-space: pre-wrap;
    }

    .crop-btn {
      padding: 0;
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 6px;
      overflow: hidden;
      margin-bottom: 6px;
    }

    .crop-btn img {
      display: block;
      max-width: 100%;
      max-height: 220px;
    }

    .code-pane {
      margin: 0;
      padding: 14px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      line-height: 1.55;
      overflow: auto;
      white-space: pre-wrap;
      overflow-wrap: anywhere;
      max-height: 68vh;
    }

    .md-preview {
      max-width: 65ch;
      font-size: var(--text-body);
      line-height: 1.6;
    }

    .md-preview h1, .md-preview h2, .md-preview h3 {
      font-size: var(--text-heading);
      margin: 1em 0 0.4em;
    }

    .md-preview p {
      margin: 0.4em 0 0.8em;
    }

    .html-frame {
      width: 100%;
      min-height: 520px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: #ffffff;
    }

    /* Responsive @container table */
    .table-wrapper {
      overflow: auto;
      max-inline-size: 100%;
      max-block-size: min(560px, 68vh);
      container-type: inline-size;
      border: 1px solid var(--border);
      border-radius: 6px;
    }

    .data-table {
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      font-size: var(--text-sm);
    }

    .data-table caption {
      text-align: left;
      padding: 8px 12px;
      font-weight: 600;
      background: var(--surface-2);
      border-bottom: 1px solid var(--border);
    }

    .data-table thead {
      position: sticky;
      inset-block-start: 0;
      z-index: 1;
      background: var(--surface-2);
    }

    .data-table th, .data-table td {
      padding: 8px 10px;
      text-align: left;
      border-bottom: 1px solid var(--border);
      border-right: 1px solid var(--border);
      vertical-align: top;
    }

    .data-table th:last-child, .data-table td:last-child {
      border-right: none;
    }

    .data-table tbody th {
      position: sticky;
      inset-inline-start: 0;
      background: var(--surface);
      font-weight: 600;
    }

    .data-table tbody tr {
      cursor: pointer;
    }

    .data-table tbody tr:hover td,
    .data-table tbody tr:hover th,
    .data-table tbody tr[data-active="true"] td,
    .data-table tbody tr[data-active="true"] th {
      background: var(--surface-2);
    }

    @container (width < 580px) {
      .blocks-table table,
      .blocks-table thead,
      .blocks-table tbody,
      .blocks-table tr,
      .blocks-table th,
      .blocks-table td {
        display: block;
      }

      .blocks-table thead {
        display: none;
      }

      .blocks-table tr {
        margin-block-end: 10px;
        border: 1px solid var(--border);
        border-radius: 6px;
      }

      .blocks-table tbody th {
        position: sticky;
        inset-block-start: 0;
        z-index: 2;
        background: var(--surface-2);
        border-right: none;
      }

      .blocks-table td {
        border-right: none;
      }

      .blocks-table table {
        --col-2: "类别";
        --col-3: "坐标";
        --col-4: "内容摘要";
      }

      .blocks-table td:nth-child(2)::before { content: var(--col-2) ": "; font-weight: 600; color: var(--muted); }
      .blocks-table td:nth-child(3)::before { content: var(--col-3) ": "; font-weight: 600; color: var(--muted); }
      .blocks-table td:nth-child(4)::before { content: var(--col-4) ": "; font-weight: 600; color: var(--muted); }
    }

    /* Modals */
    dialog {
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      color: var(--text);
      padding: 0;
      width: min(640px, 94vw);
      max-height: 86vh;
      box-shadow: 0 18px 40px rgb(0 0 0 / 0.25);
    }

    dialog[open] {
      display: flex;
      flex-direction: column;
    }

    dialog:modal {
      overscroll-behavior: contain;
    }

    dialog::backdrop {
      background: rgb(10 14 20 / 0.52);
      overflow: hidden;
      overscroll-behavior: contain;
    }

    .dialog-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 14px 18px;
      border-bottom: 1px solid var(--border);
    }

    .dialog-head h1 {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .dialog-body {
      padding: 16px 18px;
      overflow: auto;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }

    .dialog-foot {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 8px;
      padding: 12px 18px;
      border-top: 1px solid var(--border);
    }

    .list-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
    }

    .list-row-meta {
      min-width: 0;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }

    .list-row-title {
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .list-row-sub {
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .lightbox-img {
      max-width: 100%;
      max-height: 70vh;
      object-fit: contain;
      display: block;
      margin: 0 auto;
    }

    @media (max-width: 960px) {
      .workspace {
        grid-template-columns: 1fr;
      }

      .pane-canvas {
        border-right: none;
        border-bottom: 1px solid var(--border);
      }

      .runtime-meta {
        display: none;
      }
    }

    @media (max-width: 540px) {
      .topbar, .control-ribbon, .pane-head, .canvas-toolbar {
        padding-inline: 12px;
      }
      .topbar {
        flex-wrap: wrap;
        gap: 8px;
        padding-block: 10px;
      }
      .header-actions {
        width: 100%;
        justify-content: flex-start;
        flex-wrap: wrap;
      }
      .header-actions button {
        padding: 5px 10px;
      }
      .segmented {
        max-width: 100%;
        flex-wrap: wrap;
      }
      .brand-title {
        font-size: 1.0625rem;
      }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
      }
    }
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-lockup">
          <span class="brand-seal" aria-hidden="true">印</span>
          <h1 class="brand-title">PaddleOCR-VL 1.8</h1>
        </div>
        <span id="runtime-meta" class="runtime-meta" data-state="warn">正在检查服务状态...</span>
      </div>
      <div class="header-actions">
        <button type="button" id="btn-history" command="show-modal" commandfor="dialog-history">历史记录</button>
        <button type="button" id="btn-drive" command="show-modal" commandfor="dialog-drive">Drive 浏览</button>
        <button type="button" id="btn-settings" command="show-modal" commandfor="dialog-settings">设置</button>
      </div>
    </header>

    <form id="parse-form" class="control-ribbon" novalidate>
      <div class="control-group">
        <div class="segmented" role="radiogroup" aria-label="解析模式">
          <label>
            <input type="radio" name="mode" value="document" checked>
            <span>全文版面解析 (PP-DocLayoutV4)</span>
          </label>
          <label>
            <input type="radio" name="mode" value="element">
            <span>单区域专项 (VLM Direct)</span>
          </label>
        </div>

        <div id="doc-options" class="check-row">
          <label class="check-item">
            <input type="checkbox" id="opt-deform">
            <span>畸变矫正</span>
          </label>
          <label class="check-item">
            <input type="checkbox" id="opt-chart">
            <span>图表转表</span>
          </label>
          <label class="check-item">
            <input type="checkbox" id="opt-seal">
            <span>印章识别</span>
          </label>
          <label class="check-item">
            <input type="checkbox" id="opt-restructure" checked>
            <span>跨页重组</span>
          </label>
          <div class="field-inline">
            <label for="opt-pages">页码</label>
            <input
              id="opt-pages"
              name="pages"
              type="text"
              class="input-sm input-pages"
              placeholder="如 1-3,5"
              pattern="^(\s*\d+(\s*-\s*\d+)?(\s*,\s*\d+(\s*-\s*\d+)?)*)?$"
              autocorrect="off"
              autocapitalize="none"
              spellcheck="false"
              data-error="pages-error"
            >
            <span id="pages-error" class="field-error">请填写如 1-3,5 的页码范围。</span>
          </div>
          <div class="field-inline">
            <label for="opt-dpi">DPI</label>
            <input
              id="opt-dpi"
              name="dpi"
              type="number"
              class="input-sm input-dpi num"
              min="72"
              max="300"
              value="144"
              required
              data-error="dpi-error"
            >
            <span id="dpi-error" class="field-error">DPI 须为 72 到 300 之间的整数。</span>
          </div>
        </div>

        <div id="elem-options" class="field-inline" hidden>
          <label for="opt-task">专项任务</label>
          <select id="opt-task" class="select-sm">
            <option value="ocr">通用 OCR (OCR:)</option>
            <option value="table">表格识别 (Table Recognition:)</option>
            <option value="formula">公式识别 (Formula Recognition:)</option>
            <option value="chart">图表识别 (Chart Recognition:)</option>
            <option value="spotting">文本定位 (Spotting:)</option>
            <option value="seal">印章识别 (Seal Recognition:)</option>
          </select>
        </div>
      </div>

      <div class="control-group">
        <label class="check-item">
          <input type="checkbox" id="opt-save-drive">
          <span>保存到 Drive</span>
        </label>
        <button type="submit" id="btn-run" class="btn-primary">开始解析</button>
      </div>
      <div id="ribbon-error" class="ribbon-error-bar" hidden></div>
    </form>

    <main class="workspace">
      <section class="pane pane-canvas" aria-label="文档画布与版面框选">
        <div class="pane-head">
          <h2 class="pane-heading">文档画布</h2>
          <div class="pane-actions">
            <span id="file-summary" class="file-summary">尚未选择文件</span>
            <div id="rectified-toggle" class="segmented" hidden>
              <button type="button" class="seg-btn" id="btn-view-orig" aria-pressed="true">原图</button>
              <button type="button" class="seg-btn" id="btn-view-rect" aria-pressed="false">矫正图</button>
            </div>
            <button type="button" id="btn-pick-file">选择文件</button>
            <button type="button" id="btn-load-sample" class="btn-ghost">加载示例页</button>
          </div>
        </div>

        <input id="file-input" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.gif" hidden>

        <div id="stage-scroll" class="stage-scroll">
          <div id="dropzone" class="dropzone" tabindex="0">
            <h2>拖入 PDF 或页面图像</h2>
            <p>支持多页 PDF、扫描文档、拍摄畸变页、复杂表格与印章区域，也可用 Ctrl+V 直接粘贴截图。</p>
            <div class="dropzone-actions">
              <button type="button" id="btn-drop-pick" class="btn-primary">选择本地文件</button>
              <button type="button" id="btn-drop-sample">加载示例页</button>
              <button type="button" id="btn-drop-drive" command="show-modal" commandfor="dialog-drive">从 Drive 选择</button>
            </div>
          </div>

          <div id="canvas-stage" class="canvas-stage" hidden>
            <img id="page-img" alt="当前文档页图像">
            <svg id="overlay-svg" class="overlay-svg" aria-label="版面区域框选"></svg>
          </div>
        </div>

        <div class="canvas-toolbar">
          <div class="control-group">
            <button type="button" id="btn-prev-page" disabled>上一页</button>
            <span id="page-indicator" class="num">0 / 0</span>
            <button type="button" id="btn-next-page" disabled>下一页</button>
          </div>
          <div class="control-group">
            <label class="check-item"><input type="checkbox" id="layer-box" checked><span>边界框</span></label>
            <label class="check-item"><input type="checkbox" id="layer-order" checked><span>阅读序</span></label>
            <label class="check-item"><input type="checkbox" id="layer-label" checked><span>类别</span></label>
          </div>
          <div class="control-group">
            <button type="button" id="btn-zoom-out">-</button>
            <span id="zoom-label" class="num">适应</span>
            <button type="button" id="btn-zoom-in">+</button>
            <button type="button" id="btn-zoom-fit">适应</button>
          </div>
        </div>
      </section>

      <section class="pane pane-output" aria-label="结构化识别结果">
        <div class="tabs-bar">
          <div id="result-tablist" focusgroup="tablist nomemory" aria-label="结果视图" class="tablist">
            <button type="button" role="tab" id="tab-reading" aria-selected="true" focusgroupstart>阅读视图</button>
            <button type="button" role="tab" id="tab-markdown" aria-selected="false">Markdown</button>
            <button type="button" role="tab" id="tab-html" aria-selected="false">HTML</button>
            <button type="button" role="tab" id="tab-json" aria-selected="false">JSON</button>
            <button type="button" role="tab" id="tab-blocks" aria-selected="false">区块清单</button>
          </div>
          <span id="metrics-summary" class="runtime-meta num"></span>
        </div>

        <div id="progress-strip" class="progress-strip" hidden>
          <span id="progress-text">正在准备解析...</span>
          <span id="progress-counter" class="num"></span>
        </div>

        <div class="panels-host">
          <div id="panel-reading" role="tabpanel" aria-labelledby="tab-reading" tabindex="0">
            <div class="tab-panel-body">
              <div id="reading-content" class="empty-state">上传文件或加载示例页后点击“开始解析”，结果将按阅读顺序实时呈现。</div>
            </div>
          </div>

          <div id="panel-markdown" role="tabpanel" aria-labelledby="tab-markdown" hidden="until-found">
            <div class="tab-panel-body">
              <div class="panel-toolbar">
                <div class="segmented">
                  <button type="button" class="seg-btn" id="btn-md-preview" aria-pressed="true">预览</button>
                  <button type="button" class="seg-btn" id="btn-md-source" aria-pressed="false">源码</button>
                </div>
                <div class="pane-actions">
                  <button type="button" id="btn-copy-md">复制 Markdown</button>
                  <button type="button" id="btn-dl-md">下载 .md</button>
                </div>
              </div>
              <div id="md-preview-box" class="md-preview empty-state">暂无 Markdown 输出。</div>
              <pre id="md-source-box" class="code-pane" hidden></pre>
            </div>
          </div>

          <div id="panel-html" role="tabpanel" aria-labelledby="tab-html" hidden="until-found">
            <div class="tab-panel-body">
              <div class="panel-toolbar">
                <div class="segmented">
                  <button type="button" class="seg-btn" id="btn-html-preview" aria-pressed="true">预览</button>
                  <button type="button" class="seg-btn" id="btn-html-source" aria-pressed="false">源码</button>
                </div>
                <div class="pane-actions">
                  <button type="button" id="btn-copy-html">复制 HTML</button>
                  <button type="button" id="btn-dl-html">下载 .html</button>
                </div>
              </div>
              <iframe id="html-preview-frame" class="html-frame" title="HTML 沙盒预览" sandbox=""></iframe>
              <pre id="html-source-box" class="code-pane" hidden></pre>
            </div>
          </div>

          <div id="panel-json" role="tabpanel" aria-labelledby="tab-json" hidden="until-found">
            <div class="tab-panel-body">
              <div class="panel-toolbar">
                <span>结构化文档 JSON</span>
                <div class="pane-actions">
                  <button type="button" id="btn-copy-json">复制 JSON</button>
                  <button type="button" id="btn-dl-json">下载 .json</button>
                </div>
              </div>
              <pre id="json-source-box" class="code-pane">暂无 JSON 数据。</pre>
            </div>
          </div>

          <div id="panel-blocks" role="tabpanel" aria-labelledby="tab-blocks" hidden="until-found">
            <div class="tab-panel-body">
              <div tabindex="0" role="region" aria-labelledby="blocks-table-caption" class="table-wrapper blocks-table">
                <table class="data-table">
                  <caption id="blocks-table-caption">当前页版面区块与阅读顺序</caption>
                  <thead>
                    <tr>
                      <th>顺序</th>
                      <th>类别</th>
                      <th>坐标</th>
                      <th>内容摘要</th>
                    </tr>
                  </thead>
                  <tbody id="blocks-tbody"></tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>

  <!-- History modal -->
  <dialog id="dialog-history" closedby="any" aria-labelledby="history-title">
    <div class="dialog-head">
      <h1 id="history-title">历史解析记录</h1>
      <button type="button" command="close" commandfor="dialog-history" class="btn-ghost" aria-label="关闭">关闭</button>
    </div>
    <div id="history-list" class="dialog-body"></div>
  </dialog>

  <!-- Delete confirmation modal -->
  <dialog id="dialog-confirm-delete" aria-labelledby="confirm-del-title">
    <div class="dialog-head">
      <h1 id="confirm-del-title">确认删除记录？</h1>
    </div>
    <div class="dialog-body">
      <p id="confirm-del-desc">此操作会移除该次解析的本地缓存图像与导出文件，且无法撤销。</p>
    </div>
    <form method="dialog" class="dialog-foot">
      <button value="cancel" autofocus>取消</button>
      <button value="delete" class="btn-danger">确认删除</button>
    </form>
  </dialog>

  <!-- Drive browser modal -->
  <dialog id="dialog-drive" closedby="any" aria-labelledby="drive-title">
    <div class="dialog-head">
      <h1 id="drive-title">从 Google Drive 选择文件</h1>
      <button type="button" command="close" commandfor="dialog-drive" class="btn-ghost" aria-label="关闭">关闭</button>
    </div>
    <div class="dialog-body">
      <form id="drive-nav-form" class="control-group" novalidate>
        <input
          id="drive-dir-input"
          type="text"
          class="input-sm"
          style="flex:1 1 auto"
          placeholder="MyDrive 子目录，例如 docs"
          autocorrect="off"
          autocapitalize="none"
          spellcheck="false"
        >
        <button type="submit">列出目录</button>
      </form>
      <div id="drive-list-body"></div>
    </div>
  </dialog>

  <!-- Settings modal -->
  <dialog id="dialog-settings" closedby="any" aria-labelledby="settings-title">
    <div class="dialog-head">
      <h1 id="settings-title">工作台设置</h1>
      <button type="button" command="close" commandfor="dialog-settings" class="btn-ghost" aria-label="关闭">关闭</button>
    </div>
    <div class="dialog-body">
      <div>
        <div style="font-weight:600;margin-bottom:6px">界面主题</div>
        <div class="segmented" role="radiogroup" aria-label="界面主题">
          <label><input type="radio" name="theme" value="system" checked><span id="theme-system-label">跟随系统</span></label>
          <label><input type="radio" name="theme" value="light"><span>浅色</span></label>
          <label><input type="radio" name="theme" value="dark"><span>深色</span></label>
        </div>
      </div>
      <div>
        <label for="setting-drive-dir" style="display:block;font-weight:600;margin-bottom:4px">默认 Drive 输出子目录</label>
        <input
          id="setting-drive-dir"
          type="text"
          class="input-sm"
          style="width:100%"
          placeholder="例如 OCR/paddleocr-vl"
          autocorrect="off"
          autocapitalize="none"
          spellcheck="false"
        >
      </div>
    </div>
    <div class="dialog-foot">
      <button type="button" command="close" commandfor="dialog-settings" class="btn-primary">完成</button>
    </div>
  </dialog>

  <!-- Lightbox modal -->
  <dialog id="dialog-lightbox" closedby="any" aria-labelledby="lightbox-title">
    <div class="dialog-head">
      <h1 id="lightbox-title">区域图像放大</h1>
      <button type="button" command="close" commandfor="dialog-lightbox" class="btn-ghost" aria-label="关闭">关闭</button>
    </div>
    <div class="dialog-body">
      <img id="lightbox-img" class="lightbox-img" alt="裁剪区域放大预览">
    </div>
  </dialog>

  <script id="bootstrap-json" type="application/json" nonce="__NONCE__">__BOOTSTRAP_JSON__</script>
  <script nonce="__NONCE__">
  (function () {
    "use strict";

    var BOOT = {};
    try {
      BOOT = JSON.parse(document.getElementById("bootstrap-json").textContent || "{}");
    } catch (_) {}

    var CAT_COLORS = {
      title: "#c8372d",
      text: "#2563eb",
      table: "#0d9488",
      formula: "#7c3aed",
      chart: "#d97706",
      image: "#d97706",
      seal: "#be123c",
      furniture: "#64748b",
      spotting: "#c8372d"
    };

    var state = {
      selectedFile: null,
      selectedDrivePath: "",
      useSample: false,
      localPreviewUrl: "",
      activeResult: null,
      livePages: [],
      pageIdx: 0,
      showRectified: false,
      zoom: 0,
      activeBlockIdx: -1,
      runningController: null,
      pendingDeleteId: "",
      mdView: "preview",
      htmlView: "preview"
    };

    function byId(id) { return document.getElementById(id); }

    /* ---- Theme management (3-state system / light / dark) ---- */
    var themeMeta = document.querySelector('meta[name="color-scheme"]');
    var sysMql = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

    function updateSystemThemeLabel() {
      var lbl = byId("theme-system-label");
      if (!lbl) return;
      var isDark = sysMql ? sysMql.matches : false;
      lbl.textContent = "跟随系统（当前" + (isDark ? "深色" : "浅色") + "）";
    }

    function applyThemeChoice(choice, persist) {
      if (choice === "light" || choice === "dark") {
        themeMeta.content = choice;
        if (persist) {
          try { localStorage.setItem("paddleocr_vl_color_scheme", choice); } catch (_) {}
        }
      } else {
        themeMeta.content = "light dark";
        if (persist) {
          try { localStorage.removeItem("paddleocr_vl_color_scheme"); } catch (_) {}
        }
      }
      var radios = document.querySelectorAll('input[name="theme"]');
      radios.forEach(function (r) {
        r.checked = r.value === (choice === "light" || choice === "dark" ? choice : "system");
      });
    }

    (function initTheme() {
      var stored = "";
      try { stored = localStorage.getItem("paddleocr_vl_color_scheme") || ""; } catch (_) {}
      applyThemeChoice(stored === "light" || stored === "dark" ? stored : "system", false);
      updateSystemThemeLabel();
      if (sysMql && sysMql.addEventListener) {
        sysMql.addEventListener("change", updateSystemThemeLabel);
      }
      window.addEventListener("storage", function (ev) {
        if (ev.key === "paddleocr_vl_color_scheme") {
          var v = ev.newValue;
          applyThemeChoice(v === "light" || v === "dark" ? v : "system", false);
        }
      });
      document.querySelectorAll('input[name="theme"]').forEach(function (radio) {
        radio.addEventListener("change", function () {
          if (radio.checked) applyThemeChoice(radio.value, true);
        });
      });
    })();

    /* ---- Dialog polyfills (command/commandfor + closedby fallback) ---- */
    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      document.addEventListener("click", function (ev) {
        var btn = ev.target && ev.target.closest ? ev.target.closest("button[command][commandfor]") : null;
        if (!btn) return;
        var target = byId(btn.getAttribute("commandfor"));
        if (!target || typeof target.showModal !== "function") return;
        var cmd = btn.getAttribute("command");
        if (cmd === "show-modal" && !target.open) target.showModal();
        else if (cmd === "close" && target.open) target.close();
      });
    }

    if (!("closedBy" in HTMLDialogElement.prototype)) {
      var outside = function (e, dlg) {
        var r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      document.querySelectorAll('dialog[closedby="any"]').forEach(function (dlg) {
        var pressedOutside = false;
        dlg.addEventListener("pointerdown", function (e) { pressedOutside = outside(e, dlg); });
        dlg.addEventListener("pointerup", function (e) {
          if (pressedOutside && outside(e, dlg) && dlg.open) dlg.close();
        });
      });
    }

    /* ---- Validation after interaction (:user-invalid + aria-describedby + live region) ---- */
    (function initFormValidation() {
      var announcer = document.createElement("div");
      announcer.setAttribute("aria-live", "polite");
      announcer.className = "visually-hidden";
      document.body.appendChild(announcer);
      var timer = null;
      var announcedEl = null;

      function linkError(el, shown) {
        var errId = el.dataset.error;
        if (!errId) return;
        var ids = (el.getAttribute("aria-describedby") || "").split(/\s+/).filter(function (id) { return id && id !== errId; });
        if (shown) ids.push(errId);
        if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
        else el.removeAttribute("aria-describedby");
      }

      var hasNativeUserInvalid = false;
      try { hasNativeUserInvalid = CSS.supports("selector(:user-invalid)"); } catch (_) {}
      var dirty = new WeakMap();

      function syncField(el, announce) {
        if (!el || !el.matches || !el.matches("input, select")) return;
        var invalid = hasNativeUserInvalid ? el.matches(":user-invalid") : (!el.validity.valid && (dirty.get(el) || {}).blurred);
        if (!hasNativeUserInvalid) {
          var st = dirty.get(el);
          if (st && st.blurred && st.interacted) {
            el.classList.toggle("user-invalid-fallback", !el.validity.valid);
          }
        }
        el.setAttribute("aria-invalid", invalid ? "true" : "false");
        linkError(el, invalid);
        if (invalid && announce) {
          var err = byId(el.dataset.error);
          if (err) {
            clearTimeout(timer);
            announcedEl = el;
            timer = setTimeout(function () { announcer.textContent = err.textContent; }, 350);
          }
        } else if (!invalid && announcedEl === el) {
          clearTimeout(timer);
          announcer.textContent = "";
        }
      }

      document.querySelectorAll("#parse-form input, #parse-form select").forEach(function (el) {
        el.setAttribute("aria-invalid", "false");
      });
      document.addEventListener("blur", function (e) {
        var st = dirty.get(e.target) || { interacted: false, blurred: false };
        st.blurred = true;
        dirty.set(e.target, st);
        syncField(e.target, true);
      }, true);
      document.addEventListener("input", function (e) {
        var st = dirty.get(e.target) || { interacted: false, blurred: false };
        st.interacted = true;
        dirty.set(e.target, st);
        if (e.target.hasAttribute("aria-invalid")) syncField(e.target, false);
      });
      document.addEventListener("invalid", function (e) {
        var st = dirty.get(e.target) || { interacted: true, blurred: true };
        st.interacted = true;
        st.blurred = true;
        dirty.set(e.target, st);
        syncField(e.target, false);
      }, true);
    })();

    /* ---- Accessible Tabs (focusgroup + arrow fallback + hidden=until-found + beforematch) ---- */
    var tabListEl = byId("result-tablist");
    var tabs = Array.prototype.slice.call(tabListEl.querySelectorAll('button[role="tab"]'));
    var panels = tabs.map(function (t) { return document.querySelector('[role="tabpanel"][aria-labelledby="' + t.id + '"]'); });

    function selectTab(targetTab, focusTab) {
      tabs.forEach(function (tab, i) {
        var active = tab === targetTab;
        tab.setAttribute("aria-selected", active ? "true" : "false");
        tab.toggleAttribute("focusgroupstart", active);
        var panel = panels[i];
        if (!panel) return;
        if (active) {
          panel.removeAttribute("hidden");
          panel.setAttribute("tabindex", "0");
        } else {
          panel.setAttribute("hidden", "until-found");
          panel.removeAttribute("tabindex");
        }
      });
      if (focusTab) targetTab.focus();
      targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { selectTab(tab, false); });
      tab.addEventListener("keydown", function (ev) {
        if (!Object.hasOwn(HTMLElement.prototype, "focusGroup")) {
          if (ev.key === "ArrowRight") {
            ev.preventDefault();
            selectTab(tabs[(i + 1) % tabs.length], true);
          } else if (ev.key === "ArrowLeft") {
            ev.preventDefault();
            selectTab(tabs[(i - 1 + tabs.length) % tabs.length], true);
          }
        }
      });
      var p = panels[i];
      if (p) {
        p.addEventListener("beforematch", function () { selectTab(tab, false); });
      }
    });

    /* ---- Mode switching ---- */
    function getMode() {
      var checked = document.querySelector('input[name="mode"]:checked');
      return checked ? checked.value : "document";
    }

    function syncModeVisibility() {
      var isDoc = getMode() === "document";
      byId("doc-options").hidden = !isDoc;
      byId("elem-options").hidden = isDoc;
    }

    document.querySelectorAll('input[name="mode"]').forEach(function (r) {
      r.addEventListener("change", syncModeVisibility);
    });

    /* ---- Drive settings persistence ---- */
    var driveInput = byId("setting-drive-dir");
    try { driveInput.value = localStorage.getItem("paddleocr_vl_drive_dir") || ""; } catch (_) {}
    driveInput.addEventListener("input", function () {
      try { localStorage.setItem("paddleocr_vl_drive_dir", driveInput.value.trim()); } catch (_) {}
    });

    /* ---- Health & info polling ---- */
    function refreshStatus() {
      fetch("/api/info", { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
        .then(function (info) {
          var el = byId("runtime-meta");
          var gpu = info.gpu || "GPU";
          var layoutFlag = info.layout_engine_available ? "PP-DocLayoutV4 + VLM" : "仅 VLM 专项模式";
          if (info.vllm_ready) {
            el.dataset.state = "ok";
            el.textContent = "就绪 · " + layoutFlag + " · " + gpu;
          } else {
            el.dataset.state = "warn";
            el.textContent = "模型正在加载 · " + gpu;
          }
          if (!info.layout_engine_available) {
            var elemRadio = document.querySelector('input[name="mode"][value="element"]');
            var docRadio = document.querySelector('input[name="mode"][value="document"]');
            if (docRadio) docRadio.disabled = true;
            if (elemRadio) {
              elemRadio.checked = true;
              syncModeVisibility();
            }
          }
        })
        .catch(function () {
          var el = byId("runtime-meta");
          el.dataset.state = "err";
          el.textContent = "无法连接后端服务";
        });
    }

    /* ---- File selection, drag-drop, clipboard paste & sample ---- */
    function clearLocalUrl() {
      if (state.localPreviewUrl) {
        URL.revokeObjectURL(state.localPreviewUrl);
        state.localPreviewUrl = "";
      }
    }

    function setLocalFile(file) {
      if (!file) return;
      clearLocalUrl();
      state.selectedFile = file;
      state.selectedDrivePath = "";
      state.useSample = false;
      state.activeResult = null;
      state.livePages = [];
      state.pageIdx = 0;
      state.showRectified = false;
      byId("file-summary").textContent = file.name + " (" + Math.max(1, Math.round(file.size / 1024)) + " KB)";
      byId("rectified-toggle").hidden = true;
      if (file.type && file.type.startsWith("image/")) {
        state.localPreviewUrl = URL.createObjectURL(file);
        showStageImage(state.localPreviewUrl, []);
      } else {
        byId("dropzone").hidden = false;
        byId("canvas-stage").hidden = true;
        byId("dropzone").querySelector("h2").textContent = "已选择 PDF：" + file.name;
        byId("dropzone").querySelector("p").textContent = "点击右上角“开始解析”，逐页渲染并识别版面内容。";
      }
      resetOutputs();
    }

    function loadSample() {
      clearLocalUrl();
      state.selectedFile = null;
      state.selectedDrivePath = "";
      state.useSample = true;
      state.activeResult = null;
      state.livePages = [];
      state.pageIdx = 0;
      state.showRectified = false;
      byId("file-summary").textContent = "内置双语测试页";
      byId("rectified-toggle").hidden = true;
      showStageImage("/api/sample?t=" + Date.now(), []);
      resetOutputs();
    }

    function resetOutputs() {
      byId("reading-content").className = "empty-state";
      byId("reading-content").textContent = "就绪，点击“开始解析”即可启动识别。";
      byId("md-preview-box").className = "md-preview empty-state";
      byId("md-preview-box").textContent = "暂无 Markdown 输出。";
      byId("md-source-box").textContent = "";
      byId("html-source-box").textContent = "";
      byId("html-preview-frame").removeAttribute("src");
      byId("html-preview-frame").removeAttribute("srcdoc");
      byId("json-source-box").textContent = "暂无 JSON 数据。";
      byId("blocks-tbody").replaceChildren();
      byId("metrics-summary").textContent = "";
      byId("page-indicator").textContent = state.useSample || state.localPreviewUrl ? "1 / 1" : "0 / 0";
      byId("btn-prev-page").disabled = true;
      byId("btn-next-page").disabled = true;
    }

    function showStageImage(url, elements) {
      byId("dropzone").hidden = true;
      byId("canvas-stage").hidden = false;
      var img = byId("page-img");
      img.onload = function () {
        renderOverlay(elements, img.naturalWidth || 1000, img.naturalHeight || 1000);
        applyZoom();
      };
      img.src = url;
    }

    byId("btn-pick-file").addEventListener("click", function () { byId("file-input").click(); });
    byId("btn-drop-pick").addEventListener("click", function () { byId("file-input").click(); });
    byId("file-input").addEventListener("change", function (ev) {
      if (ev.target.files && ev.target.files[0]) setLocalFile(ev.target.files[0]);
    });
    byId("btn-load-sample").addEventListener("click", loadSample);
    byId("btn-drop-sample").addEventListener("click", loadSample);

    var dz = byId("dropzone");
    ["dragenter", "dragover"].forEach(function (t) {
      dz.addEventListener(t, function (e) { e.preventDefault(); dz.dataset.drag = "true"; });
    });
    ["dragleave", "drop"].forEach(function (t) {
      dz.addEventListener(t, function (e) { e.preventDefault(); dz.dataset.drag = "false"; });
    });
    dz.addEventListener("drop", function (e) {
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        setLocalFile(e.dataTransfer.files[0]);
      }
    });
    document.addEventListener("paste", function (e) {
      var items = e.clipboardData && e.clipboardData.items;
      if (!items) return;
      for (var i = 0; i < items.length; i++) {
        if (items[i].type && items[i].type.startsWith("image/")) {
          var f = items[i].getAsFile();
          if (f) { setLocalFile(f); break; }
        }
      }
    });

    /* ---- Canvas overlay & zoom ---- */
    function getActivePages() {
      if (state.activeResult && Array.isArray(state.activeResult.pages)) return state.activeResult.pages;
      return state.livePages;
    }

    function applyZoom() {
      var stage = byId("canvas-stage");
      var img = byId("page-img");
      if (state.zoom <= 0) {
        img.style.width = "";
        img.style.maxWidth = "100%";
        byId("zoom-label").textContent = "适应";
      } else {
        var baseW = img.naturalWidth || 800;
        var w = Math.max(180, Math.round(baseW * state.zoom));
        img.style.maxWidth = "none";
        img.style.width = w + "px";
        byId("zoom-label").textContent = Math.round(state.zoom * 100) + "%";
      }
      stage.dataset.zoom = String(state.zoom);
    }

    byId("btn-zoom-in").addEventListener("click", function () {
      state.zoom = state.zoom <= 0 ? 1.25 : Math.min(3, +(state.zoom + 0.25).toFixed(2));
      applyZoom();
    });
    byId("btn-zoom-out").addEventListener("click", function () {
      state.zoom = state.zoom <= 0 ? 0.75 : Math.max(0.25, +(state.zoom - 0.25).toFixed(2));
      applyZoom();
    });
    byId("btn-zoom-fit").addEventListener("click", function () {
      state.zoom = 0;
      applyZoom();
    });

    ["layer-box", "layer-order", "layer-label"].forEach(function (id) {
      byId(id).addEventListener("change", renderCurrentPage);
    });

    byId("btn-view-orig").addEventListener("click", function () {
      state.showRectified = false;
      byId("btn-view-orig").setAttribute("aria-pressed", "true");
      byId("btn-view-rect").setAttribute("aria-pressed", "false");
      renderCurrentPage();
    });
    byId("btn-view-rect").addEventListener("click", function () {
      state.showRectified = true;
      byId("btn-view-orig").setAttribute("aria-pressed", "false");
      byId("btn-view-rect").setAttribute("aria-pressed", "true");
      renderCurrentPage();
    });

    byId("btn-prev-page").addEventListener("click", function () {
      if (state.pageIdx > 0) { state.pageIdx--; state.activeBlockIdx = -1; renderCurrentPage(); }
    });
    byId("btn-next-page").addEventListener("click", function () {
      var pages = getActivePages();
      if (state.pageIdx + 1 < pages.length) { state.pageIdx++; state.activeBlockIdx = -1; renderCurrentPage(); }
    });

    function renderOverlay(elements, width, height) {
      var svg = byId("overlay-svg");
      svg.replaceChildren();
      svg.setAttribute("viewBox", "0 0 " + Math.max(1, width) + " " + Math.max(1, height));
      var showBox = byId("layer-box").checked;
      var showOrder = byId("layer-order").checked;
      var showLabel = byId("layer-label").checked;
      if (!elements || !elements.length) return;

      var NS = "http://www.w3.org/2000/svg";
      elements.forEach(function (blk, idx) {
        var color = CAT_COLORS[blk.category_group] || CAT_COLORS.text;
        var poly = Array.isArray(blk.polygon) && blk.polygon.length >= 3 ? blk.polygon : null;
        var bbox = Array.isArray(blk.bbox) && blk.bbox.length === 4 ? blk.bbox : null;
        var shape = null;
        var anchorX = 0;
        var anchorY = 0;

        if (poly) {
          shape = document.createElementNS(NS, "polygon");
          shape.setAttribute("points", poly.map(function (pt) { return pt[0] + "," + pt[1]; }).join(" "));
          anchorX = Number(poly[0][0]) || 0;
          anchorY = Number(poly[0][1]) || 0;
        } else if (bbox) {
          shape = document.createElementNS(NS, "rect");
          shape.setAttribute("x", String(bbox[0]));
          shape.setAttribute("y", String(bbox[1]));
          shape.setAttribute("width", String(Math.max(1, bbox[2] - bbox[0])));
          shape.setAttribute("height", String(Math.max(1, bbox[3] - bbox[1])));
          anchorX = Number(bbox[0]) || 0;
          anchorY = Number(bbox[1]) || 0;
        }
        if (!shape) return;

        shape.setAttribute("class", "overlay-shape");
        shape.setAttribute("stroke", showBox ? color : "transparent");
        shape.setAttribute("fill", color);
        shape.dataset.idx = String(idx);
        shape.dataset.active = state.activeBlockIdx === idx ? "true" : "false";
        shape.addEventListener("mouseenter", function () { highlightBlock(idx, false); });
        shape.addEventListener("click", function () { highlightBlock(idx, true); });
        svg.appendChild(shape);

        if (showOrder || showLabel) {
          var tag = document.createElementNS(NS, "text");
          tag.setAttribute("class", "overlay-order-tag");
          tag.setAttribute("x", String(Math.max(4, anchorX + 3)));
          tag.setAttribute("y", String(Math.max(14, anchorY + 14)));
          tag.setAttribute("fill", color);
          var pieces = [];
          if (showOrder) pieces.push("#" + (blk.order || idx + 1));
          if (showLabel && blk.label) pieces.push(blk.label);
          tag.textContent = pieces.join(" ");
          svg.appendChild(tag);
        }
      });
    }

    function highlightBlock(idx, scrollInto) {
      state.activeBlockIdx = idx;
      document.querySelectorAll(".overlay-shape").forEach(function (el) {
        el.dataset.active = el.dataset.idx === String(idx) ? "true" : "false";
      });
      document.querySelectorAll(".doc-block").forEach(function (el) {
        var hit = el.dataset.idx === String(idx);
        el.dataset.active = hit ? "true" : "false";
        if (hit && scrollInto) el.scrollIntoView({ behavior: "smooth", block: "nearest" });
      });
      document.querySelectorAll("#blocks-tbody tr").forEach(function (tr) {
        tr.dataset.active = tr.dataset.idx === String(idx) ? "true" : "false";
      });
    }

    /* ---- Offline safe LaTeX -> MathML converter ---- */
    function latexToMathML(tex) {
      var MNS = "http://www.w3.org/1998/Math/MathML";
      var math = document.createElementNS(MNS, "math");
      math.setAttribute("display", "block");
      var src = String(tex || "").replace(/^\$\$|\$\$$/g, "").replace(/^\\\[|\\\]$/g, "").trim();
      var symMap = {
        "\\alpha": "\u03b1", "\\beta": "\u03b2", "\\gamma": "\u03b3", "\\delta": "\u03b4",
        "\\epsilon": "\u03b5", "\\theta": "\u03b8", "\\lambda": "\u03bb", "\\mu": "\u03bc",
        "\\pi": "\u03c0", "\\sigma": "\u03c3", "\\phi": "\u03c6", "\\omega": "\u03c9",
        "\\Delta": "\u0394", "\\Sigma": "\u03a3", "\\Omega": "\u03a9", "\\infty": "\u221e",
        "\\sum": "\u2211", "\\prod": "\u220f", "\\int": "\u222b", "\\times": "\u00d7",
        "\\cdot": "\u00b7", "\\div": "\u00f7", "\\pm": "\u00b1", "\\leq": "\u2264",
        "\\le": "\u2264", "\\geq": "\u2265", "\\ge": "\u2265", "\\neq": "\u2260",
        "\\ne": "\u2260", "\\approx": "\u2248", "\\to": "\u2192", "\\rightarrow": "\u2192",
        "\\leftarrow": "\u2190", "\\partial": "\u2202", "\\nabla": "\u2207"
      };

      function readGroup(pos) {
        while (pos < src.length && src[pos] === " ") pos++;
        if (pos >= src.length) return ["", pos];
        if (src[pos] === "{") {
          var depth = 0, start = pos + 1, i = pos;
          for (; i < src.length; i++) {
            if (src[i] === "{") depth++;
            else if (src[i] === "}") {
              depth--;
              if (depth === 0) return [src.slice(start, i), i + 1];
            }
          }
          return [src.slice(start), src.length];
        }
        if (src[pos] === "\\") {
          var m = src.slice(pos).match(/^\\[A-Za-z]+/);
          if (m) return [m[0], pos + m[0].length];
        }
        return [src[pos], pos + 1];
      }

      function buildRow(str) {
        var row = document.createElementNS(MNS, "mrow");
        var i = 0;
        while (i < str.length) {
          var ch = str[i];
          if (ch === " " || ch === "\t" || ch === "\n") { i++; continue; }
          if (str.slice(i, i + 5) === "\\frac") {
            var old = src; src = str;
            var n1 = readGroup(i + 5);
            var n2 = readGroup(n1[1]);
            src = old;
            var mfrac = document.createElementNS(MNS, "mfrac");
            mfrac.appendChild(buildRow(n1[0]));
            mfrac.appendChild(buildRow(n2[0]));
            row.appendChild(mfrac);
            i = n2[1];
            continue;
          }
          if (str.slice(i, i + 5) === "\\sqrt") {
            var old2 = src; src = str;
            var arg = readGroup(i + 5);
            src = old2;
            var msqrt = document.createElementNS(MNS, "msqrt");
            msqrt.appendChild(buildRow(arg[0]));
            row.appendChild(msqrt);
            i = arg[1];
            continue;
          }
          if (ch === "^" || ch === "_") {
            var old3 = src; src = str;
            var sub = readGroup(i + 1);
            src = old3;
            var prev = row.lastElementChild || document.createElementNS(MNS, "mi");
            var wrap = document.createElementNS(MNS, ch === "^" ? "msup" : "msubsup");
            if (ch === "_") {
              var msub = document.createElementNS(MNS, "msub");
              msub.appendChild(prev);
              msub.appendChild(buildRow(sub[0]));
              row.appendChild(msub);
            } else {
              wrap.appendChild(prev);
              wrap.appendChild(buildRow(sub[0]));
              row.appendChild(wrap);
            }
            i = sub[1];
            continue;
          }
          if (ch === "{") {
            var old4 = src; src = str;
            var grp = readGroup(i);
            src = old4;
            row.appendChild(buildRow(grp[0]));
            i = grp[1];
            continue;
          }
          if (ch === "\\") {
            var cmd = str.slice(i).match(/^\\[A-Za-z]+/);
            if (cmd) {
              var tok = cmd[0];
              if (tok === "\\left" || tok === "\\right") { i += tok.length; continue; }
              var sym = symMap[tok];
              var el = document.createElementNS(MNS, sym ? "mo" : "mi");
              el.textContent = sym || tok.slice(1);
              row.appendChild(el);
              i += tok.length;
              continue;
            }
          }
          if (/[0-9]/.test(ch)) {
            var numMatch = str.slice(i).match(/^[0-9]+(\.[0-9]+)?/);
            var mn = document.createElementNS(MNS, "mn");
            mn.textContent = numMatch[0];
            row.appendChild(mn);
            i += numMatch[0].length;
            continue;
          }
          if (/[+\-=<>*/(),[\]|:]/.test(ch)) {
            var mo = document.createElementNS(MNS, "mo");
            mo.textContent = ch;
            row.appendChild(mo);
            i++;
            continue;
          }
          var mi = document.createElementNS(MNS, "mi");
          mi.textContent = ch;
          row.appendChild(mi);
          i++;
        }
        return row;
      }

      math.appendChild(buildRow(src));
      return math;
    }

    /* ---- Safe DOM table builder from structured table or sanitized HTML ---- */
    function buildTableElement(tblData) {
      var wrap = document.createElement("div");
      wrap.className = "table-wrapper";
      var table = document.createElement("table");
      table.className = "data-table";
      var rows = Array.isArray(tblData && tblData.rows) ? tblData.rows : [];
      var thead = document.createElement("thead");
      var tbody = document.createElement("tbody");
      rows.forEach(function (row, rIdx) {
        var tr = document.createElement("tr");
        row.forEach(function (cell) {
          var isHead = rIdx === 0 && cell.header;
          var td = document.createElement(isHead ? "th" : "td");
          if (cell.colspan && cell.colspan > 1) td.colSpan = cell.colspan;
          if (cell.rowspan && cell.rowspan > 1) td.rowSpan = cell.rowspan;
          td.textContent = cell.text || "";
          tr.appendChild(td);
        });
        if (rIdx === 0 && row.some(function (c) { return c.header; })) thead.appendChild(tr);
        else tbody.appendChild(tr);
      });
      if (thead.childNodes.length) table.appendChild(thead);
      table.appendChild(tbody);
      wrap.appendChild(table);
      return wrap;
    }

    function renderReadingBlocks(elements) {
      var host = byId("reading-content");
      if (!elements || !elements.length) {
        host.className = "empty-state";
        host.textContent = "当前页未检测到版面区块。";
        return;
      }
      host.className = "block-list";
      var nodes = elements.map(function (blk, idx) {
        var box = document.createElement("article");
        box.className = "doc-block";
        box.dataset.idx = String(idx);
        box.dataset.active = state.activeBlockIdx === idx ? "true" : "false";
        var color = CAT_COLORS[blk.category_group] || CAT_COLORS.text;
        box.style.borderLeftColor = color;
        box.addEventListener("mouseenter", function () { highlightBlock(idx, false); });
        box.addEventListener("click", function () { highlightBlock(idx, false); });

        var head = document.createElement("div");
        head.className = "doc-block-head";
        var left = document.createElement("span");
        var ordSpan = document.createElement("span");
        ordSpan.className = "doc-block-label num";
        ordSpan.textContent = "#" + (blk.order || idx + 1) + " " + (blk.label || "text");
        left.appendChild(ordSpan);
        head.appendChild(left);

        var copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "btn-ghost";
        copyBtn.textContent = "复制";
        copyBtn.addEventListener("click", function (ev) {
          ev.stopPropagation();
          copyText(blk.content || "", copyBtn);
        });
        head.appendChild(copyBtn);
        box.appendChild(head);

        var body = document.createElement("div");
        body.className = "doc-block-body";

        if (blk.crop_url) {
          var cropBtn = document.createElement("button");
          cropBtn.type = "button";
          cropBtn.className = "crop-btn";
          var cropImg = document.createElement("img");
          cropImg.src = blk.crop_url;
          cropImg.alt = (blk.label || "区域") + " 裁剪图";
          cropBtn.appendChild(cropImg);
          cropBtn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            byId("lightbox-img").src = blk.crop_url;
            byId("dialog-lightbox").showModal();
          });
          body.appendChild(cropBtn);
        }

        if (blk.table && Array.isArray(blk.table.rows) && blk.table.rows.length) {
          body.appendChild(buildTableElement(blk.table));
        } else if (blk.category_group === "formula" && blk.content) {
          var fBox = document.createElement("div");
          fBox.className = "formula-box";
          fBox.appendChild(latexToMathML(blk.content));
          var rawBtn = document.createElement("button");
          rawBtn.type = "button";
          rawBtn.className = "btn-ghost";
          rawBtn.textContent = "查看 LaTeX 源码";
          var rawPre = document.createElement("pre");
          rawPre.className = "formula-raw";
          rawPre.hidden = true;
          rawPre.textContent = blk.content;
          rawBtn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            rawPre.hidden = !rawPre.hidden;
            rawBtn.textContent = rawPre.hidden ? "查看 LaTeX 源码" : "收起 LaTeX 源码";
          });
          body.appendChild(fBox);
          body.appendChild(rawBtn);
          body.appendChild(rawPre);
        } else if (blk.category_group === "title") {
          var h = document.createElement("h3");
          h.textContent = blk.content || "";
          body.appendChild(h);
        } else {
          var p = document.createElement("p");
          p.textContent = blk.content || (blk.crop_url ? "" : "（空区块）");
          body.appendChild(p);
        }
        box.appendChild(body);
        return box;
      });
      host.replaceChildren.apply(host, nodes);
    }

    function renderBlocksTable(elements) {
      var tbody = byId("blocks-tbody");
      var rows = (elements || []).map(function (blk, idx) {
        var tr = document.createElement("tr");
        tr.dataset.idx = String(idx);
        tr.dataset.active = state.activeBlockIdx === idx ? "true" : "false";
        tr.addEventListener("click", function () { highlightBlock(idx, true); });

        var th = document.createElement("th");
        th.className = "num";
        th.textContent = "#" + (blk.order || idx + 1);
        var tdLabel = document.createElement("td");
        tdLabel.textContent = blk.label || "";
        var tdCoord = document.createElement("td");
        tdCoord.className = "num";
        tdCoord.textContent = Array.isArray(blk.bbox) ? blk.bbox.join(", ") : "";
        var tdText = document.createElement("td");
        var txt = String(blk.content || "").replace(/\s+/g, " ").trim();
        tdText.textContent = txt.length > 140 ? txt.slice(0, 140) + "..." : txt;

        tr.appendChild(th);
        tr.appendChild(tdLabel);
        tr.appendChild(tdCoord);
        tr.appendChild(tdText);
        return tr;
      });
      tbody.replaceChildren.apply(tbody, rows);
    }

    function renderMarkdownSafe(mdText) {
      var box = byId("md-preview-box");
      if (!mdText) {
        box.className = "md-preview empty-state";
        box.textContent = "暂无 Markdown 输出。";
        return;
      }
      box.className = "md-preview";
      var nodes = [];
      mdText.split(/\n{2,}/).forEach(function (chunk) {
        var s = chunk.trim();
        if (!s) return;
        if (s.startsWith("### ")) {
          var h3 = document.createElement("h3");
          h3.textContent = s.slice(4);
          nodes.push(h3);
        } else if (s.startsWith("## ")) {
          var h2 = document.createElement("h2");
          h2.textContent = s.slice(3);
          nodes.push(h2);
        } else if (s.startsWith("# ")) {
          var h1 = document.createElement("h1");
          h1.textContent = s.slice(2);
          nodes.push(h1);
        } else {
          var p = document.createElement("p");
          p.textContent = s;
          nodes.push(p);
        }
      });
      box.replaceChildren.apply(box, nodes);
    }

    function renderCurrentPage() {
      var pages = getActivePages();
      if (!pages.length) return;
      if (state.pageIdx >= pages.length) state.pageIdx = 0;
      var pg = pages[state.pageIdx];
      byId("page-indicator").textContent = (state.pageIdx + 1) + " / " + pages.length;
      byId("btn-prev-page").disabled = state.pageIdx <= 0;
      byId("btn-next-page").disabled = state.pageIdx + 1 >= pages.length;

      var hasRect = Boolean(pg.rectified_image_url);
      byId("rectified-toggle").hidden = !hasRect;
      var imgUrl = (state.showRectified && pg.rectified_image_url) ? pg.rectified_image_url : (pg.image_url || state.localPreviewUrl);
      if (imgUrl) {
        showStageImage(imgUrl, pg.elements || []);
      } else {
        renderOverlay(pg.elements || [], pg.width || 1000, pg.height || 1000);
      }
      renderReadingBlocks(pg.elements || []);
      renderBlocksTable(pg.elements || []);
    }

    function applyFinalResult(payload) {
      state.activeResult = payload;
      state.livePages = payload.pages || [];
      if (state.pageIdx >= state.livePages.length) state.pageIdx = 0;
      renderCurrentPage();

      var md = payload.markdown || "";
      byId("md-source-box").textContent = md;
      renderMarkdownSafe(md);

      var htmlDoc = payload.html || "";
      byId("html-source-box").textContent = htmlDoc;
      var frame = byId("html-preview-frame");
      if (payload.history_id) {
        frame.removeAttribute("srcdoc");
        frame.src = "/api/history/" + encodeURIComponent(payload.history_id) + "/preview.html";
      } else {
        frame.removeAttribute("src");
        frame.srcdoc = htmlDoc;
      }

      byId("json-source-box").textContent = JSON.stringify(payload.json_doc || payload, null, 2);
      var elapsed = payload.elapsed_ms ? (payload.elapsed_ms / 1000).toFixed(2) + "s" : "";
      var pgs = payload.pages_total || state.livePages.length;
      byId("metrics-summary").textContent = pgs + " 页" + (elapsed ? " · " + elapsed : "");
    }

    /* ---- Markdown / HTML Preview vs Source ---- */
    byId("btn-md-preview").addEventListener("click", function () {
      byId("btn-md-preview").setAttribute("aria-pressed", "true");
      byId("btn-md-source").setAttribute("aria-pressed", "false");
      byId("md-preview-box").hidden = false;
      byId("md-source-box").hidden = true;
    });
    byId("btn-md-source").addEventListener("click", function () {
      byId("btn-md-preview").setAttribute("aria-pressed", "false");
      byId("btn-md-source").setAttribute("aria-pressed", "true");
      byId("md-preview-box").hidden = true;
      byId("md-source-box").hidden = false;
    });
    byId("btn-html-preview").addEventListener("click", function () {
      byId("btn-html-preview").setAttribute("aria-pressed", "true");
      byId("btn-html-source").setAttribute("aria-pressed", "false");
      byId("html-preview-frame").hidden = false;
      byId("html-source-box").hidden = true;
    });
    byId("btn-html-source").addEventListener("click", function () {
      byId("btn-html-preview").setAttribute("aria-pressed", "false");
      byId("btn-html-source").setAttribute("aria-pressed", "true");
      byId("html-preview-frame").hidden = true;
      byId("html-source-box").hidden = false;
    });

    /* ---- Clipboard & downloads ---- */
    function copyText(text, btn) {
      if (!text) return;
      var orig = btn.textContent;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          btn.textContent = "已复制";
          setTimeout(function () { btn.textContent = orig; }, 1200);
        }).catch(function () {});
      }
    }

    function downloadText(filename, content, mime) {
      if (!content) return;
      var blob = new Blob([content], { type: mime });
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    }

    byId("btn-copy-md").addEventListener("click", function () { copyText(byId("md-source-box").textContent, this); });
    byId("btn-dl-md").addEventListener("click", function () { downloadText("paddleocr-vl.md", byId("md-source-box").textContent, "text/markdown"); });
    byId("btn-copy-html").addEventListener("click", function () { copyText(byId("html-source-box").textContent, this); });
    byId("btn-dl-html").addEventListener("click", function () { downloadText("paddleocr-vl.html", byId("html-source-box").textContent, "text/html"); });
    byId("btn-copy-json").addEventListener("click", function () { copyText(byId("json-source-box").textContent, this); });
    byId("btn-dl-json").addEventListener("click", function () { downloadText("paddleocr-vl.json", byId("json-source-box").textContent, "application/json"); });

    /* ---- Parse execution (SSE streaming) ---- */
    function setRunning(running) {
      var btn = byId("btn-run");
      if (running) {
        btn.textContent = "停止";
        btn.className = "btn-danger";
        byId("progress-strip").hidden = false;
      } else {
        btn.textContent = "开始解析";
        btn.className = "btn-primary";
      }
    }

    function showRibbonError(msg) {
      var el = byId("ribbon-error");
      el.textContent = msg || "";
      el.hidden = !msg;
    }

    byId("parse-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      if (state.runningController) {
        state.runningController.abort();
        state.runningController = null;
        setRunning(false);
        byId("progress-text").textContent = "已手动停止解析。";
        return;
      }
      showRibbonError("");
      var formEl = ev.target;
      if (!formEl.checkValidity()) {
        var firstBad = formEl.querySelector(":invalid");
        if (firstBad) firstBad.focus();
        return;
      }
      if (!state.selectedFile && !state.selectedDrivePath && !state.useSample) {
        showRibbonError("请先选择本地文件、Drive 文件或点击“加载示例页”。");
        return;
      }

      var fd = new FormData();
      fd.append("mode", getMode());
      fd.append("task", byId("opt-task").value);
      fd.append("use_layout_deform", byId("opt-deform").checked ? "true" : "false");
      fd.append("use_chart_recognition", byId("opt-chart").checked ? "true" : "false");
      fd.append("use_seal_recognition", byId("opt-seal").checked ? "true" : "false");
      fd.append("restructure_pages", byId("opt-restructure").checked ? "true" : "false");
      fd.append("dpi", byId("opt-dpi").value || "144");
      if (byId("opt-pages").value.trim()) fd.append("pages", byId("opt-pages").value.trim());
      fd.append("save_to_drive", byId("opt-save-drive").checked ? "true" : "false");
      if (driveInput.value.trim()) fd.append("save_drive_dir", driveInput.value.trim());

      if (state.selectedFile) fd.append("file", state.selectedFile, state.selectedFile.name);
      else if (state.selectedDrivePath) fd.append("drive_path", state.selectedDrivePath);
      else if (state.useSample) fd.append("use_sample", "true");

      state.livePages = [];
      state.activeResult = null;
      state.pageIdx = 0;
      state.activeBlockIdx = -1;
      state.runningController = new AbortController();
      setRunning(true);
      byId("progress-text").textContent = "正在提交至推理引擎...";
      byId("progress-counter").textContent = "";

      fetch("/api/parse/stream", {
        method: "POST",
        body: fd,
        signal: state.runningController.signal
      }).then(function (resp) {
        if (!resp.ok) {
          return resp.text().then(function (txt) { throw new Error(txt || ("HTTP " + resp.status)); });
        }
        var reader = resp.body.getReader();
        var decoder = new TextDecoder();
        var buf = "";

        function handleEvent(evName, dataStr) {
          var payload = {};
          try { payload = JSON.parse(dataStr); } catch (_) { return; }
          if (evName === "page_start") {
            byId("progress-text").textContent = "正在解析第 " + payload.page + " / " + payload.pages_total + " 页...";
            byId("progress-counter").textContent = payload.page + " / " + payload.pages_total;
            state.livePages[payload.page_index] = {
              page: payload.page,
              width: payload.width,
              height: payload.height,
              image_url: payload.image_url,
              elements: []
            };
            if (payload.page_index === 0) renderCurrentPage();
          } else if (evName === "stage") {
            byId("progress-text").textContent = payload.message || payload.stage || "处理中...";
          } else if (evName === "delta") {
            byId("progress-counter").textContent = (payload.tokens || 0) + " tokens";
            if (payload.partial_text && state.livePages[payload.page_index]) {
              state.livePages[payload.page_index].elements = [{
                index: 0,
                order: 1,
                label: byId("opt-task").value,
                category_group: "text",
                content: payload.partial_text
              }];
              if (state.pageIdx === payload.page_index) {
                renderReadingBlocks(state.livePages[payload.page_index].elements);
              }
            }
          } else if (evName === "page_done") {
            state.livePages[payload.page_index] = payload;
            if (state.pageIdx === payload.page_index) renderCurrentPage();
          } else if (evName === "done") {
            applyFinalResult(payload);
            byId("progress-text").textContent = "解析完成";
          } else if (evName === "error") {
            throw new Error(payload.error || "解析失败");
          }
        }

        function pump() {
          return reader.read().then(function (res) {
            if (res.done) return;
            buf += decoder.decode(res.value, { stream: true });
            var parts = buf.split("\n\n");
            buf = parts.pop() || "";
            parts.forEach(function (chunk) {
              var evName = "message";
              var dataLines = [];
              chunk.split(/\r?\n/).forEach(function (line) {
                if (line.startsWith("event:")) evName = line.slice(6).trim();
                else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
              });
              if (dataLines.length) handleEvent(evName, dataLines.join("\n"));
            });
            return pump();
          });
        }

        return pump();
      }).catch(function (err) {
        if (err && err.name === "AbortError") return;
        showRibbonError(err && err.message ? err.message : String(err));
        byId("progress-text").textContent = "解析出错";
      }).finally(function () {
        state.runningController = null;
        setRunning(false);
      });
    });

    /* ---- History & safe delete confirmation dialog ---- */
    function loadHistoryList() {
      var listEl = byId("history-list");
      listEl.textContent = "正在加载历史记录...";
      fetch("/api/history", { cache: "no-store" })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          var items = Array.isArray(data.items) ? data.items : [];
          if (!items.length) {
            listEl.textContent = "暂无历史记录。";
            return;
          }
          var rows = items.map(function (item) {
            var row = document.createElement("div");
            row.className = "list-row";
            var meta = document.createElement("div");
            meta.className = "list-row-meta";
            var title = document.createElement("div");
            title.className = "list-row-title";
            title.textContent = item.source_name || item.history_id;
            var sub = document.createElement("div");
            sub.className = "list-row-sub num";
            sub.textContent = (item.pages_total || 1) + " 页 · " + (item.mode || "document") + " · " + (item.created_at || "");
            meta.appendChild(title);
            meta.appendChild(sub);

            var actions = document.createElement("div");
            actions.className = "pane-actions";
            var openBtn = document.createElement("button");
            openBtn.type = "button";
            openBtn.textContent = "载入";
            openBtn.addEventListener("click", function () {
              fetch("/api/history/" + encodeURIComponent(item.history_id))
                .then(function (r) { return r.json(); })
                .then(function (detail) {
                  byId("file-summary").textContent = detail.source_name || item.history_id;
                  applyFinalResult(detail);
                  byId("dialog-history").close();
                });
            });
            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "btn-danger";
            delBtn.textContent = "删除";
            delBtn.addEventListener("click", function () {
              state.pendingDeleteId = item.history_id;
              byId("confirm-del-desc").textContent = "即将删除“" + (item.source_name || item.history_id) + "”的本地缓存与结果，此操作不可撤销。";
              byId("dialog-confirm-delete").showModal();
            });
            actions.appendChild(openBtn);
            actions.appendChild(delBtn);

            row.appendChild(meta);
            row.appendChild(actions);
            return row;
          });
          listEl.replaceChildren.apply(listEl, rows);
        })
        .catch(function () { listEl.textContent = "加载历史记录失败。"; });
    }

    byId("btn-history").addEventListener("click", loadHistoryList);

    var delDialog = byId("dialog-confirm-delete");
    delDialog.addEventListener("close", function () {
      var action = delDialog.returnValue;
      delDialog.returnValue = "";
      if (action === "delete" && state.pendingDeleteId) {
        var targetId = state.pendingDeleteId;
        state.pendingDeleteId = "";
        fetch("/api/history/" + encodeURIComponent(targetId), { method: "DELETE" })
          .then(function () { loadHistoryList(); });
      } else {
        state.pendingDeleteId = "";
      }
    });

    /* ---- Drive browser ---- */
    function loadDriveDir(dirPath) {
      var body = byId("drive-list-body");
      body.textContent = "正在列出 Drive 文件...";
      fetch("/api/drive-list", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: dirPath || "" })
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data.error) {
            body.textContent = data.error;
            return;
          }
          var files = Array.isArray(data.files) ? data.files : [];
          if (!files.length) {
            body.textContent = "该目录下没有受支持的 PDF 或图像文件。";
            return;
          }
          var rows = files.map(function (f) {
            var row = document.createElement("div");
            row.className = "list-row";
            var meta = document.createElement("div");
            meta.className = "list-row-meta";
            var title = document.createElement("div");
            title.className = "list-row-title";
            title.textContent = f.name || f.drive_path;
            var sub = document.createElement("div");
            sub.className = "list-row-sub num";
            sub.textContent = f.drive_path + " · " + Math.max(1, Math.round((f.size || 0) / 1024)) + " KB";
            meta.appendChild(title);
            meta.appendChild(sub);

            var pickBtn = document.createElement("button");
            pickBtn.type = "button";
            pickBtn.className = "btn-primary";
            pickBtn.textContent = "选择";
            pickBtn.addEventListener("click", function () {
              clearLocalUrl();
              state.selectedFile = null;
              state.useSample = false;
              state.selectedDrivePath = f.drive_path;
              byId("file-summary").textContent = f.drive_path;
              resetOutputs();
              byId("dialog-drive").close();
            });
            row.appendChild(meta);
            row.appendChild(pickBtn);
            return row;
          });
          body.replaceChildren.apply(body, rows);
        })
        .catch(function () { body.textContent = "无法读取 Drive 目录。"; });
    }

    byId("btn-drive").addEventListener("click", function () { loadDriveDir(byId("drive-dir-input").value.trim()); });
    byId("btn-drop-drive").addEventListener("click", function () { loadDriveDir(byId("drive-dir-input").value.trim()); });
    byId("drive-nav-form").addEventListener("submit", function (ev) {
      ev.preventDefault();
      loadDriveDir(byId("drive-dir-input").value.trim());
    });

    if (BOOT && BOOT.initial_history_id) {
      fetch("/api/history/" + encodeURIComponent(BOOT.initial_history_id))
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (detail) {
          if (detail) {
            byId("file-summary").textContent = detail.source_name || BOOT.initial_history_id;
            applyFinalResult(detail);
          }
        }).catch(function () {});
    }

    refreshStatus();
  })();
  </script>
</body>
</html>
"""


def render_paddleocr_vl_ui(nonce: str, bootstrap: dict | None = None) -> str:
    """Render the self-contained PaddleOCR-VL 1.8 Workbench HTML with a fresh CSP nonce."""
    boot_json = json.dumps(bootstrap or {}, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    return (
        HTML_TEMPLATE
        .replace("__NONCE__", nonce)
        .replace("__BOOTSTRAP_JSON__", boot_json)
    )
