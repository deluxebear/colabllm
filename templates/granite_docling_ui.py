"""Self-contained Granite Docling V2 Web UI (Archival Lithograph Drafting Workbench)."""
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
  <title>Granite Docling V2 Workbench</title>
  <style nonce="__NONCE__">
    :root {
      --bg-light: #f4f5f2;
      --bg-dark: #101413;
      --surface-light: #ffffff;
      --surface-dark: #171c1a;
      --surface-2-light: #e8ebe6;
      --surface-2-dark: #202724;
      --text-light: #161b18;
      --text-dark: #eef2ee;
      --muted-light: #4e5953;
      --muted-dark: #9ba8a1;
      --border-light: #cfd6cf;
      --border-dark: #2d3632;
      --accent-light: #1d4ed8;
      --accent-hover-light: #1e40af;
      --accent-dark: #60a5fa;
      --accent-hover-dark: #93c5fd;
      --accent-text-light: #ffffff;
      --accent-text-dark: #071529;
      --ok-light: #147a49;
      --ok-dark: #4ade80;
      --ok-bg-light: #e7f6ee;
      --ok-bg-dark: #112a1d;
      --warn-light: #9a5204;
      --warn-dark: #fbbf24;
      --warn-bg-light: #fef4e6;
      --warn-bg-dark: #2d210b;
      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --danger-bg-light: #fdecec;
      --danger-bg-dark: #331316;

      --cat-heading: #dc2626;
      --cat-table: #059669;
      --cat-formula: #7c3aed;
      --cat-code: #0284c7;
      --cat-picture: #d97706;
      --cat-list: #0d9488;
      --cat-text: #3b82f6;
      --cat-furniture: #64748b;

      --series-0: #1d4ed8;
      --series-1: #059669;
      --series-2: #d97706;
      --series-3: #7c3aed;
      --series-4: #dc2626;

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

      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SFMono-Regular", Menlo, Consolas, monospace;
      --text-heading: 1rem;
      --text-body: 0.875rem;
      --text-sm: 0.8125rem;
      --ease: cubic-bezier(0.22, 1, 0.36, 1);

      color-scheme: light dark;
      accent-color: var(--accent);
    }

    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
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
      }
    }

    :root[data-theme="light"] {
      color-scheme: light;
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
    }

    :root[data-theme="dark"] {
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
    }

    *, *::before, *::after { box-sizing: border-box; }
    [hidden] { display: none !important; }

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

    button, input, select {
      font: inherit;
      color: inherit;
    }

    button {
      cursor: pointer;
      border: 1px solid var(--border);
      background: var(--surface);
      border-radius: 6px;
      padding: 6px 11px;
      font-size: var(--text-sm);
      font-weight: 500;
      transition: background-color 0.16s var(--ease), border-color 0.16s var(--ease), color 0.16s var(--ease), opacity 0.16s var(--ease);
    }

    button:hover:not(:disabled) {
      background: var(--surface-2);
    }

    button:focus-visible, input:focus-visible, select:focus-visible {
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

    .app-shell {
      display: flex;
      flex-direction: column;
      min-height: 100dvh;
      max-width: 100vw;
      overflow-x: clip;
    }

    .topbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding: 8px 16px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      min-width: 0;
    }

    .brand-mark {
      width: 28px;
      height: 28px;
      flex: 0 0 28px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      display: grid;
      place-items: center;
      color: var(--accent);
    }

    .brand-mark svg {
      width: 18px;
      height: 18px;
    }

    .brand-title {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
      letter-spacing: -0.015em;
      white-space: nowrap;
    }

    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 4px 10px;
      border-radius: 999px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: var(--text-sm);
      color: var(--muted);
      max-width: 100%;
    }

    .status-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--warn);
      flex: 0 0 8px;
    }

    .status-dot.ready {
      background: var(--ok);
    }

    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      min-width: 0;
    }

    .control-bar {
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding: 10px 16px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }

    .control-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      min-width: 0;
    }

    .preset-group {
      display: flex;
      align-items: center;
      gap: 4px;
      flex-wrap: wrap;
      background: var(--surface-2);
      padding: 3px;
      border-radius: 8px;
      border: 1px solid var(--border);
      min-width: 0;
    }

    .preset-btn {
      border: 1px solid transparent;
      background: transparent;
      padding: 5px 10px;
      border-radius: 5px;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .preset-btn.active {
      background: var(--surface);
      border-color: var(--border);
      color: var(--text);
      font-weight: 600;
    }

    .parse-options {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      min-width: 0;
    }

    .inline-field {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .inline-field select,
    .inline-field input[type="text"] {
      height: 31px;
      padding: 4px 8px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--surface);
      color: var(--text);
      font-size: var(--text-sm);
    }

    .pages-input {
      width: 118px;
      font-family: var(--font-mono);
    }

    .check-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 8px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--surface);
      font-size: var(--text-sm);
      cursor: pointer;
    }

    .custom-tasks-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding: 8px 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
    }

    .task-pills {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }

    .task-chip {
      padding: 4px 9px;
      font-size: var(--text-sm);
      font-family: var(--font-mono);
      border-radius: 6px;
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--muted);
    }

    .task-chip.active {
      border-color: var(--accent);
      background: var(--accent);
      color: var(--accent-text);
    }

    .prompt-preview {
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      color: var(--text);
      padding: 4px 8px;
      border-radius: 6px;
      background: var(--surface);
      border: 1px solid var(--border);
      word-break: break-all;
    }

    .workbench {
      flex: 1 1 auto;
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      min-height: 0;
    }

    .pane {
      display: flex;
      flex-direction: column;
      min-width: 0;
      min-height: 540px;
      background: var(--bg);
    }

    .pane-left {
      border-right: 1px solid var(--border);
    }

    .pane-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      padding: 8px 14px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      min-height: 46px;
    }

    .toolbar-group {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      min-width: 0;
    }

    .toggle-btn {
      padding: 4px 9px;
      font-size: var(--text-sm);
      color: var(--muted);
      background: var(--surface);
      border: 1px solid var(--border);
    }

    .toggle-btn.active {
      background: var(--surface-2);
      border-color: var(--accent);
      color: var(--text);
      font-weight: 600;
    }

    .page-counter {
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      padding: 0 4px;
      color: var(--text);
      white-space: nowrap;
    }

    .canvas-scroll {
      flex: 1 1 auto;
      overflow: auto;
      padding: 16px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: flex-start;
      background: var(--bg);
    }

    .dropzone {
      width: 100%;
      max-width: 560px;
      margin: auto 0;
      padding: 36px 24px;
      border: 2px dashed var(--border);
      border-radius: 10px;
      background: var(--surface);
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 12px;
      transition: border-color 0.16s var(--ease), background-color 0.16s var(--ease);
    }

    .dropzone.dragover {
      border-color: var(--accent);
      background: var(--surface-2);
    }

    .dropzone-icon {
      width: 44px;
      height: 44px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      display: grid;
      place-items: center;
      color: var(--accent);
    }

    .dropzone-icon svg {
      width: 22px;
      height: 22px;
    }

    .dropzone-title {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .dropzone-sub {
      margin: 0;
      font-size: var(--text-sm);
      color: var(--muted);
      max-width: 420px;
    }

    .dropzone-actions {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 4px;
    }

    .pdf-card {
      width: 100%;
      max-width: 480px;
      margin: auto 0;
      padding: 20px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .pdf-card-title {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 600;
      word-break: break-word;
    }

    .pdf-card-meta {
      margin: 0;
      font-size: var(--text-sm);
      color: var(--muted);
      font-family: var(--font-mono);
    }

    .stage-wrap {
      position: relative;
      display: inline-block;
      max-width: 100%;
      border: 1px solid var(--border);
      background: #ffffff;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.06);
    }

    .stage-wrap.zoom-fit {
      width: min(100%, 720px);
    }

    .stage-wrap.zoom-100 {
      width: 760px;
      max-width: none;
    }

    .stage-wrap.zoom-140 {
      width: 1080px;
      max-width: none;
    }

    .page-img {
      display: block;
      width: 100%;
      height: auto;
      user-select: none;
    }

    .overlay-layer {
      position: absolute;
      inset: 0;
      pointer-events: none;
    }

    .overlay-svg {
      display: block;
      width: 100%;
      height: 100%;
    }

    .bbox-group {
      pointer-events: all;
      cursor: pointer;
    }

    .bbox-rect {
      fill-opacity: 0.10;
      stroke-width: 1.5;
      vector-effect: non-scaling-stroke;
      transition: fill-opacity 0.14s var(--ease), stroke-width 0.14s var(--ease);
    }

    .bbox-group:hover .bbox-rect,
    .bbox-group.active .bbox-rect {
      fill-opacity: 0.24;
      stroke-width: 2.6;
    }

    .bbox-badge {
      fill-opacity: 0.92;
    }

    .bbox-badge-text {
      fill: #ffffff;
      font-family: var(--font-mono);
      font-size: 9.5px;
      font-weight: 700;
    }

    .cat-heading .bbox-rect { fill: var(--cat-heading); stroke: var(--cat-heading); }
    .cat-heading .bbox-badge { fill: var(--cat-heading); }
    .cat-table .bbox-rect { fill: var(--cat-table); stroke: var(--cat-table); }
    .cat-table .bbox-badge { fill: var(--cat-table); }
    .cat-formula .bbox-rect { fill: var(--cat-formula); stroke: var(--cat-formula); }
    .cat-formula .bbox-badge { fill: var(--cat-formula); }
    .cat-code .bbox-rect { fill: var(--cat-code); stroke: var(--cat-code); }
    .cat-code .bbox-badge { fill: var(--cat-code); }
    .cat-picture .bbox-rect { fill: var(--cat-picture); stroke: var(--cat-picture); }
    .cat-picture .bbox-badge { fill: var(--cat-picture); }
    .cat-list .bbox-rect { fill: var(--cat-list); stroke: var(--cat-list); }
    .cat-list .bbox-badge { fill: var(--cat-list); }
    .cat-text .bbox-rect { fill: var(--cat-text); stroke: var(--cat-text); }
    .cat-text .bbox-badge { fill: var(--cat-text); }
    .cat-furniture .bbox-rect { fill: var(--cat-furniture); stroke: var(--cat-furniture); }
    .cat-furniture .bbox-badge { fill: var(--cat-furniture); }

    .tab-group {
      display: flex;
      align-items: center;
      gap: 4px;
      flex-wrap: wrap;
    }

    .tab-btn {
      padding: 5px 10px;
      font-size: var(--text-sm);
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
    }

    .tab-btn.active {
      background: var(--surface-2);
      border-color: var(--border);
      color: var(--text);
      font-weight: 600;
    }

    .subview-group {
      display: inline-flex;
      align-items: center;
      gap: 2px;
      padding: 2px;
      border-radius: 6px;
      background: var(--surface-2);
      border: 1px solid var(--border);
    }

    .subview-btn {
      padding: 3px 9px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--muted);
      font-size: var(--text-sm);
      border-radius: 4px;
    }

    .subview-btn.active {
      background: var(--surface);
      border-color: var(--border);
      color: var(--text);
      font-weight: 600;
    }

    .stream-strip {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      padding: 7px 14px;
      background: var(--surface-2);
      border-bottom: 1px solid var(--border);
      font-size: var(--text-sm);
      font-family: var(--font-mono);
    }

    .error-banner {
      margin: 12px 14px 0;
      padding: 10px 12px;
      border-radius: 6px;
      border: 1px solid var(--danger);
      background: var(--danger-bg);
      color: var(--danger);
      font-size: var(--text-sm);
    }

    .filter-strip {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      padding: 8px 14px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
    }

    .filter-chip {
      padding: 3px 9px;
      border-radius: 999px;
      font-size: var(--text-sm);
      color: var(--muted);
      background: var(--surface);
      border: 1px solid var(--border);
    }

    .filter-chip.active {
      background: var(--accent);
      border-color: var(--accent);
      color: var(--accent-text);
    }

    .output-scroll {
      flex: 1 1 auto;
      overflow: auto;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      min-width: 0;
    }

    .empty-output {
      margin: auto;
      text-align: center;
      max-width: 380px;
      color: var(--muted);
      font-size: var(--text-body);
    }

    .elem-card {
      border: 1px solid var(--border);
      border-left: 3px solid var(--border);
      border-radius: 6px;
      background: var(--surface);
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      cursor: pointer;
      transition: border-color 0.14s var(--ease), background-color 0.14s var(--ease);
    }

    .elem-card:hover,
    .elem-card.active {
      background: var(--surface-2);
      border-color: var(--accent);
    }

    .elem-card.type-heading { border-left-color: var(--cat-heading); }
    .elem-card.type-table { border-left-color: var(--cat-table); }
    .elem-card.type-formula { border-left-color: var(--cat-formula); }
    .elem-card.type-code { border-left-color: var(--cat-code); }
    .elem-card.type-picture { border-left-color: var(--cat-picture); }
    .elem-card.type-list { border-left-color: var(--cat-list); }
    .elem-card.type-text { border-left-color: var(--cat-text); }
    .elem-card.type-furniture { border-left-color: var(--cat-furniture); }

    .elem-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      font-size: var(--text-sm);
    }

    .elem-meta {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-family: var(--font-mono);
      color: var(--muted);
    }

    .elem-order {
      font-weight: 700;
      color: var(--text);
    }

    .elem-kind {
      font-weight: 600;
      color: var(--text);
    }

    .elem-actions {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }

    .mini-btn {
      padding: 2px 8px;
      font-size: 12px;
      border-radius: 4px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--text);
    }

    .mini-btn.active {
      border-color: var(--accent);
      color: var(--accent);
    }

    .elem-heading-body {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .elem-text-body {
      margin: 0;
      white-space: pre-wrap;
      word-break: break-word;
    }

    .formula-mathml {
      padding: 12px 14px;
      border-radius: 6px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      overflow-x: auto;
      text-align: center;
      font-size: 1.08rem;
    }

    .formula-mathml math {
      font-family: "Cambria Math", "STIX Two Math", "Latin Modern Math", serif;
    }

    .elem-formula-body {
      margin: 0;
      padding: 8px 10px;
      border-radius: 5px;
      background: var(--surface-2);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      overflow-x: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }

    .elem-code-body {
      margin: 0;
      padding: 10px;
      border-radius: 5px;
      background: var(--surface-2);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      overflow-x: auto;
      white-space: pre;
    }

    .elem-table-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 5px;
    }

    .elem-table {
      width: 100%;
      border-collapse: collapse;
      font-size: var(--text-sm);
    }

    .elem-table th,
    .elem-table td {
      border: 1px solid var(--border);
      padding: 5px 8px;
      text-align: left;
      vertical-align: top;
    }

    .elem-table th {
      background: var(--surface-2);
      font-weight: 600;
    }

    .chart-box {
      padding: 10px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .chart-svg {
      display: block;
      width: 100%;
      height: auto;
      overflow: visible;
    }

    .chart-grid-line {
      stroke: var(--border);
      stroke-dasharray: 3 3;
      stroke-width: 1;
    }

    .chart-axis {
      stroke: var(--muted);
      stroke-width: 1.2;
    }

    .chart-label {
      fill: var(--muted);
      font-family: var(--font-mono);
      font-size: 10px;
    }

    .chart-val {
      fill: var(--text);
      font-family: var(--font-mono);
      font-size: 9.5px;
      font-weight: 600;
    }

    .bar-series-0 { fill: var(--series-0); }
    .bar-series-1 { fill: var(--series-1); }
    .bar-series-2 { fill: var(--series-2); }
    .bar-series-3 { fill: var(--series-3); }
    .bar-series-4 { fill: var(--series-4); }

    .chart-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      font-size: 12px;
      color: var(--muted);
    }

    .legend-item {
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }

    .legend-swatch {
      width: 10px;
      height: 10px;
      border-radius: 2px;
      display: inline-block;
    }

    .swatch-0 { background: var(--series-0); }
    .swatch-1 { background: var(--series-1); }
    .swatch-2 { background: var(--series-2); }
    .swatch-3 { background: var(--series-3); }
    .swatch-4 { background: var(--series-4); }

    .elem-figure {
      margin: 0;
      padding: 10px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      display: flex;
      flex-direction: column;
      gap: 8px;
      align-items: center;
    }

    .elem-crop-img {
      display: block;
      max-width: 100%;
      max-height: 300px;
      height: auto;
      border-radius: 4px;
      border: 1px solid var(--border);
      background: #ffffff;
      cursor: zoom-in;
    }

    .elem-subnote {
      margin: 0;
      padding: 6px 8px;
      border-radius: 5px;
      background: var(--surface-2);
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .md-preview {
      padding: 18px 20px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 12px;
      line-height: 1.65;
    }

    .md-preview h1,
    .md-preview h2,
    .md-preview h3,
    .md-preview h4 {
      margin: 8px 0 2px;
      line-height: 1.3;
    }

    .md-preview h1 {
      font-size: 1.35rem;
      padding-bottom: 6px;
      border-bottom: 2px solid var(--accent);
    }

    .md-preview h2 { font-size: 1.15rem; }
    .md-preview h3 { font-size: 1rem; }

    .md-preview p {
      margin: 0;
      word-break: break-word;
    }

    .md-inline-code {
      padding: 1px 5px;
      border-radius: 4px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 0.85em;
    }

    .md-quote {
      margin: 0;
      padding: 8px 12px;
      border-left: 3px solid var(--accent);
      background: var(--surface-2);
      border-radius: 0 6px 6px 0;
      color: var(--muted);
    }

    .md-list {
      margin: 0;
      padding-left: 22px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .md-hr {
      border: none;
      border-top: 1px solid var(--border);
      margin: 6px 0;
    }

    .md-code-wrap {
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
      background: var(--surface-2);
    }

    .md-code-lang {
      padding: 4px 10px;
      border-bottom: 1px solid var(--border);
      font-family: var(--font-mono);
      font-size: 12px;
      color: var(--muted);
    }

    .md-table-block {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .md-table-bar {
      display: flex;
      justify-content: flex-end;
      gap: 6px;
    }

    .html-preview-wrap {
      flex: 1 1 auto;
      display: flex;
      flex-direction: column;
      min-height: 480px;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: #ffffff;
    }

    .html-preview-frame {
      width: 100%;
      flex: 1 1 auto;
      min-height: 520px;
      border: none;
      background: #ffffff;
    }

    .raw-view {
      margin: 0;
      padding: 14px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--surface);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      line-height: 1.55;
      white-space: pre-wrap;
      word-break: break-word;
      overflow: auto;
    }

    .drawer-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.42);
      z-index: 40;
    }

    .drawer {
      position: fixed;
      top: 0;
      right: 0;
      bottom: 0;
      width: min(440px, 100vw);
      background: var(--surface);
      border-left: 1px solid var(--border);
      z-index: 50;
      display: flex;
      flex-direction: column;
    }

    .drawer-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 12px 16px;
      border-bottom: 1px solid var(--border);
    }

    .drawer-title {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .drawer-body {
      flex: 1 1 auto;
      overflow-y: auto;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .drawer-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 12px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--bg);
    }

    .drawer-item-info {
      min-width: 0;
      flex: 1 1 auto;
    }

    .drawer-item-title {
      margin: 0;
      font-weight: 600;
      word-break: break-all;
    }

    .drawer-item-sub {
      margin: 2px 0 0;
      font-size: var(--text-sm);
      color: var(--muted);
      font-family: var(--font-mono);
    }

    .drive-nav {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .drive-path-input {
      flex: 1 1 auto;
      min-width: 0;
      height: 32px;
      padding: 4px 8px;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--bg);
      font-family: var(--font-mono);
      font-size: var(--text-sm);
    }

    dialog.confirm-dialog {
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      color: var(--text);
      padding: 18px 20px;
      max-width: 380px;
      width: calc(100vw - 32px);
    }

    dialog.confirm-dialog::backdrop,
    dialog.lightbox-dialog::backdrop {
      background: rgba(0, 0, 0, 0.58);
    }

    dialog.lightbox-dialog {
      border: 1px solid var(--border);
      border-radius: 10px;
      background: var(--surface);
      color: var(--text);
      padding: 16px;
      max-width: min(92vw, 900px);
      max-height: 90vh;
    }

    .lightbox-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 10px;
    }

    .lightbox-img {
      display: block;
      max-width: 100%;
      max-height: 70vh;
      margin: 0 auto;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: #ffffff;
    }

    .dialog-title {
      margin: 0 0 8px;
      font-size: var(--text-heading);
      font-weight: 700;
    }

    .dialog-text {
      margin: 0 0 16px;
      color: var(--muted);
    }

    .dialog-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
    }

    @media (max-width: 960px) {
      .workbench {
        grid-template-columns: minmax(0, 1fr);
      }
      .pane-left {
        border-right: none;
        border-bottom: 1px solid var(--border);
        min-height: 400px;
      }
      .pane-right {
        min-height: 440px;
      }
      .topbar, .control-bar, .pane-toolbar {
        padding-left: 12px;
        padding-right: 12px;
      }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        transition-duration: 0.001ms !important;
        animation-duration: 0.001ms !important;
      }
    }
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect x="4" y="3" width="16" height="18" rx="2"/>
            <line x1="8" y1="8" x2="16" y2="8"/>
            <line x1="8" y1="12" x2="16" y2="12"/>
            <line x1="8" y1="16" x2="12" y2="16"/>
          </svg>
        </div>
        <h1 class="brand-title">Granite Docling V2</h1>
        <span class="status-pill" id="status-pill">
          <span class="status-dot" id="status-dot"></span>
          <span id="status-text">检查服务状态</span>
        </span>
      </div>
      <div class="topbar-actions">
        <button type="button" id="btn-sample">示例页</button>
        <button type="button" id="btn-drive">Drive</button>
        <button type="button" id="btn-history">历史 <span id="history-badge">0</span></button>
        <button type="button" id="btn-theme" title="切换明暗主题">外观</button>
      </div>
    </header>

    <section class="control-bar" aria-label="解析参数">
      <div class="control-row">
        <div class="preset-group" id="preset-group" role="tablist" aria-label="DocLang 解析模式">
          <button type="button" class="preset-btn active" data-preset="full">全文 DocLang</button>
          <button type="button" class="preset-btn" data-preset="detailed">图文详述</button>
          <button type="button" class="preset-btn" data-preset="tables">仅表格</button>
          <button type="button" class="preset-btn" data-preset="formulas">仅公式</button>
          <button type="button" class="preset-btn" data-preset="code">仅代码</button>
          <button type="button" class="preset-btn" data-preset="ocr-layout">纯文本+框</button>
          <button type="button" class="preset-btn" data-preset="custom">自定义</button>
        </div>

        <div class="parse-options">
          <label class="inline-field">
            <span>DPI</span>
            <select id="select-dpi">
              <option value="100">100</option>
              <option value="144" selected>144</option>
              <option value="200">200</option>
              <option value="240">240</option>
            </select>
          </label>
          <label class="inline-field">
            <span>页码</span>
            <input type="text" id="input-pages" class="pages-input" placeholder="全部 (如 1-3)">
          </label>
          <label class="check-pill" id="save-drive-wrap">
            <input type="checkbox" id="check-save-drive">
            <span>存入 Drive</span>
          </label>
          <button type="button" class="btn-primary" id="btn-parse" disabled>开始解析</button>
          <button type="button" class="btn-danger" id="btn-cancel" hidden>停止</button>
        </div>
      </div>

      <div class="custom-tasks-bar" id="custom-tasks-bar" hidden>
        <div class="task-pills" id="task-pills">
          <button type="button" class="task-chip" data-task="ocr">&lt;ocr&gt;</button>
          <button type="button" class="task-chip" data-task="table">&lt;table&gt;</button>
          <button type="button" class="task-chip" data-task="formula">&lt;formula&gt;</button>
          <button type="button" class="task-chip" data-task="picture">&lt;picture&gt;</button>
          <button type="button" class="task-chip" data-task="code">&lt;code&gt;</button>
          <button type="button" class="task-chip" data-task="layout">&lt;layout&gt;</button>
          <button type="button" class="task-chip" data-task="detailed">&lt;detailed&gt;</button>
        </div>
        <span class="prompt-preview" id="prompt-preview">&lt;doclang&gt;</span>
      </div>
    </section>

    <main class="workbench">
      <section class="pane pane-left" aria-label="文档画布与版面框选">
        <div class="pane-toolbar">
          <div class="toolbar-group">
            <button type="button" id="btn-prev-page" disabled>&lt;</button>
            <span class="page-counter" id="page-counter">0 / 0</span>
            <button type="button" id="btn-next-page" disabled>&gt;</button>
          </div>
          <div class="toolbar-group">
            <button type="button" class="toggle-btn active" id="btn-toggle-boxes">框选</button>
            <button type="button" class="toggle-btn active" id="btn-toggle-order">序号</button>
            <button type="button" class="toggle-btn" id="btn-toggle-labels">标签</button>
            <select id="select-zoom" aria-label="画布缩放">
              <option value="fit" selected>适应宽度</option>
              <option value="100">100%</option>
              <option value="140">140%</option>
            </select>
            <button type="button" id="btn-replace" hidden>更换文档</button>
          </div>
        </div>

        <div class="canvas-scroll" id="canvas-scroll">
          <input type="file" id="file-input" accept=".pdf,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,.gif" hidden>
          <div class="dropzone" id="dropzone">
            <div class="dropzone-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                <polyline points="14 2 14 8 20 8"/>
                <line x1="12" y1="18" x2="12" y2="12"/>
                <polyline points="9 15 12 12 15 15"/>
              </svg>
            </div>
            <h2 class="dropzone-title">拖放 PDF 或页面图像至此</h2>
            <p class="dropzone-sub">支持 PDF 多页文档与 PNG/JPG/WebP/TIFF 图像，也可直接 Ctrl+V 粘贴截图或从 Drive 选取。</p>
            <div class="dropzone-actions">
              <button type="button" class="btn-primary" id="btn-choose-file">选择本地文件</button>
              <button type="button" id="btn-drop-sample">加载示例页</button>
              <button type="button" id="btn-drop-drive">浏览 Drive</button>
            </div>
          </div>

          <div class="pdf-card" id="pdf-card" hidden>
            <h3 class="pdf-card-title" id="pdf-card-title">document.pdf</h3>
            <p class="pdf-card-meta" id="pdf-card-meta">点击“开始解析”将在服务端按所选 DPI 栅格化并逐页流式提取 DocLang 结构。</p>
          </div>

          <div class="stage-wrap zoom-fit" id="stage-wrap" hidden>
            <img class="page-img" id="page-img" alt="文档页面预览">
            <div class="overlay-layer" id="overlay-layer">
              <svg class="overlay-svg" id="overlay-svg" viewBox="0 0 512 512" preserveAspectRatio="none"></svg>
            </div>
          </div>
        </div>
      </section>

      <section class="pane pane-right" aria-label="解析结果工作区">
        <div class="pane-toolbar">
          <div class="tab-group" id="tab-group" role="tablist">
            <button type="button" class="tab-btn active" data-tab="reading">阅读视图</button>
            <button type="button" class="tab-btn" data-tab="markdown">Markdown</button>
            <button type="button" class="tab-btn" data-tab="html">HTML</button>
            <button type="button" class="tab-btn" data-tab="json">JSON</button>
            <button type="button" class="tab-btn" data-tab="doclang">DocLang</button>
          </div>
          <div class="toolbar-group">
            <div class="subview-group" id="subview-group" hidden>
              <button type="button" class="subview-btn active" data-subview="preview" id="btn-subview-preview">预览</button>
              <button type="button" class="subview-btn" data-subview="source" id="btn-subview-source">源码</button>
            </div>
            <button type="button" id="btn-copy" disabled>复制</button>
            <button type="button" id="btn-download" disabled>下载 .md</button>
          </div>
        </div>

        <div class="stream-strip" id="stream-strip" hidden>
          <span id="stream-msg">准备解析</span>
          <span id="stream-metrics">0 tokens</span>
        </div>

        <div class="error-banner" id="error-banner" hidden></div>

        <div class="filter-strip" id="filter-strip" hidden>
          <button type="button" class="filter-chip active" data-filter="all">全部 <span id="count-all">0</span></button>
          <button type="button" class="filter-chip" data-filter="heading">标题</button>
          <button type="button" class="filter-chip" data-filter="table">表格</button>
          <button type="button" class="filter-chip" data-filter="formula">公式</button>
          <button type="button" class="filter-chip" data-filter="code">代码</button>
          <button type="button" class="filter-chip" data-filter="picture">图像</button>
        </div>

        <div class="output-scroll" id="output-scroll">
          <div class="empty-output" id="empty-output">
            上传 PDF 或图片后点击“开始解析”，此处将同步展示带 MathML 公式、SVG 数据图表、裁剪嵌图、Markdown 富文本与沙盒 HTML 预览。
          </div>
          <div id="reading-list" hidden></div>
          <article class="md-preview" id="md-preview" hidden></article>
          <div class="html-preview-wrap" id="html-preview-wrap" hidden>
            <iframe class="html-preview-frame" id="html-preview-frame" title="HTML 文档预览" sandbox=""></iframe>
          </div>
          <pre class="raw-view" id="raw-view" hidden></pre>
        </div>
      </section>
    </main>
  </div>

  <div class="drawer-backdrop" id="drawer-backdrop" hidden></div>

  <aside class="drawer" id="drive-drawer" hidden aria-label="Google Drive 文件浏览">
    <div class="drawer-head">
      <h2 class="drawer-title">Google Drive 文件</h2>
      <button type="button" class="btn-ghost" id="btn-close-drive">关闭</button>
    </div>
    <div class="drawer-body">
      <div class="drive-nav">
        <button type="button" id="btn-drive-up">上级</button>
        <input type="text" id="drive-path-input" class="drive-path-input" placeholder="MyDrive 子路径">
        <button type="button" id="btn-drive-go">进入</button>
      </div>
      <div id="drive-list"></div>
    </div>
  </aside>

  <aside class="drawer" id="history-drawer" hidden aria-label="解析历史">
    <div class="drawer-head">
      <h2 class="drawer-title">解析历史</h2>
      <button type="button" class="btn-ghost" id="btn-close-history">关闭</button>
    </div>
    <div class="drawer-body" id="history-list"></div>
  </aside>

  <dialog class="confirm-dialog" id="delete-dialog">
    <h3 class="dialog-title">确认删除记录</h3>
    <p class="dialog-text" id="delete-dialog-text">删除后将无法恢复此解析历史。</p>
    <div class="dialog-actions">
      <button type="button" id="btn-delete-cancel" autofocus>取消</button>
      <button type="button" class="btn-danger" id="btn-delete-confirm">删除</button>
    </div>
  </dialog>

  <dialog class="lightbox-dialog" id="lightbox-dialog">
    <div class="lightbox-head">
      <strong id="lightbox-title">图像预览</strong>
      <button type="button" id="btn-lightbox-close" autofocus>关闭</button>
    </div>
    <img class="lightbox-img" id="lightbox-img" alt="裁剪图像大图">
    <p class="elem-subnote" id="lightbox-caption" hidden></p>
  </dialog>

  <script nonce="__NONCE__" id="bootstrap-data" type="application/json">__INITIAL_INFO_JSON__</script>
  <script nonce="__NONCE__">
    (function () {
      "use strict";

      var SVG_NS = "http://www.w3.org/2000/svg";
      var MATH_NS = "http://www.w3.org/1998/Math/MathML";
      var PRESET_PROMPTS = {
        "full": "<doclang>",
        "detailed": "<doclang> [<detailed>]",
        "tables": "<doclang> [<table>]",
        "formulas": "<doclang> [<formula>]",
        "code": "<doclang> [<code>]",
        "ocr-layout": "<doclang> [<ocr>, <layout>]"
      };
      var TASK_ORDER = ["ocr", "table", "formula", "picture", "code", "layout", "detailed"];
      var TYPE_LABELS = {
        heading: "标题",
        text: "正文",
        table: "表格",
        formula: "公式",
        code: "代码",
        picture: "图像",
        list: "列表",
        caption: "图注",
        footnote: "脚注",
        page_header: "页眉",
        page_footer: "页脚",
        form: "表单",
        handwriting: "手写",
        other: "元素"
      };
      var EXT_BY_TAB = {
        reading: ".md",
        markdown: ".md",
        html: ".html",
        json: ".json",
        doclang: ".doclang"
      };

      var LATEX_SYMS = {
        alpha: "\u03b1", beta: "\u03b2", gamma: "\u03b3", delta: "\u03b4",
        epsilon: "\u03b5", varepsilon: "\u03b5", zeta: "\u03b6", eta: "\u03b7",
        theta: "\u03b8", vartheta: "\u03d1", iota: "\u03b9", kappa: "\u03ba",
        lambda: "\u03bb", mu: "\u03bc", nu: "\u03bd", xi: "\u03be",
        pi: "\u03c0", rho: "\u03c1", sigma: "\u03c3", tau: "\u03c4",
        upsilon: "\u03c5", phi: "\u03c6", varphi: "\u03c6", chi: "\u03c7",
        psi: "\u03c8", omega: "\u03c9",
        Gamma: "\u0393", Delta: "\u0394", Theta: "\u0398", Lambda: "\u039b",
        Xi: "\u039e", Pi: "\u03a0", Sigma: "\u03a3", Phi: "\u03a6",
        Psi: "\u03a8", Omega: "\u03a9",
        cdot: "\u00b7", times: "\u00d7", div: "\u00f7", pm: "\u00b1", mp: "\u2213",
        approx: "\u2248", sim: "\u223c", equiv: "\u2261", le: "\u2264", leq: "\u2264",
        ge: "\u2265", geq: "\u2265", ne: "\u2260", neq: "\u2260", to: "\u2192",
        rightarrow: "\u2192", leftarrow: "\u2190", Rightarrow: "\u21d2",
        infty: "\u221e", partial: "\u2202", nabla: "\u2207", forall: "\u2200",
        exists: "\u2203", "in": "\u2208", notin: "\u2209", subset: "\u2282",
        subseteq: "\u2286", cup: "\u222a", cap: "\u2229", sum: "\u2211",
        prod: "\u220f", "int": "\u222b", oint: "\u222e", ldots: "\u2026",
        cdots: "\u22ef", dots: "\u2026", star: "\u22c6", ast: "\u2217",
        prime: "\u2032", deg: "\u00b0", quad: "\u2003", qquad: "\u2003\u2003"
      };
      var LATEX_FUNCS = ["ln", "log", "exp", "sin", "cos", "tan", "sec", "csc", "cot", "lim", "sup", "inf", "max", "min", "det", "arg"];
      var LATEX_BIG_OPS = ["sum", "prod", "int", "oint", "lim"];
      var LATEX_OP_CHARS = "+-=<>*/(),[]|:!";

      function byId(id) { return document.getElementById(id); }

      var els = {
        statusDot: byId("status-dot"),
        statusText: byId("status-text"),
        btnSample: byId("btn-sample"),
        btnDrive: byId("btn-drive"),
        btnHistory: byId("btn-history"),
        historyBadge: byId("history-badge"),
        btnTheme: byId("btn-theme"),
        presetGroup: byId("preset-group"),
        customTasksBar: byId("custom-tasks-bar"),
        taskPills: byId("task-pills"),
        promptPreview: byId("prompt-preview"),
        selectDpi: byId("select-dpi"),
        inputPages: byId("input-pages"),
        checkSaveDrive: byId("check-save-drive"),
        saveDriveWrap: byId("save-drive-wrap"),
        btnParse: byId("btn-parse"),
        btnCancel: byId("btn-cancel"),
        btnPrevPage: byId("btn-prev-page"),
        pageCounter: byId("page-counter"),
        btnNextPage: byId("btn-next-page"),
        btnToggleBoxes: byId("btn-toggle-boxes"),
        btnToggleOrder: byId("btn-toggle-order"),
        btnToggleLabels: byId("btn-toggle-labels"),
        selectZoom: byId("select-zoom"),
        btnReplace: byId("btn-replace"),
        fileInput: byId("file-input"),
        dropzone: byId("dropzone"),
        btnChooseFile: byId("btn-choose-file"),
        btnDropSample: byId("btn-drop-sample"),
        btnDropDrive: byId("btn-drop-drive"),
        pdfCard: byId("pdf-card"),
        pdfCardTitle: byId("pdf-card-title"),
        pdfCardMeta: byId("pdf-card-meta"),
        stageWrap: byId("stage-wrap"),
        pageImg: byId("page-img"),
        overlayLayer: byId("overlay-layer"),
        overlaySvg: byId("overlay-svg"),
        canvasScroll: byId("canvas-scroll"),
        tabGroup: byId("tab-group"),
        subviewGroup: byId("subview-group"),
        btnSubviewPreview: byId("btn-subview-preview"),
        btnSubviewSource: byId("btn-subview-source"),
        btnCopy: byId("btn-copy"),
        btnDownload: byId("btn-download"),
        streamStrip: byId("stream-strip"),
        streamMsg: byId("stream-msg"),
        streamMetrics: byId("stream-metrics"),
        errorBanner: byId("error-banner"),
        filterStrip: byId("filter-strip"),
        countAll: byId("count-all"),
        emptyOutput: byId("empty-output"),
        readingList: byId("reading-list"),
        mdPreview: byId("md-preview"),
        htmlPreviewWrap: byId("html-preview-wrap"),
        htmlPreviewFrame: byId("html-preview-frame"),
        rawView: byId("raw-view"),
        drawerBackdrop: byId("drawer-backdrop"),
        driveDrawer: byId("drive-drawer"),
        btnCloseDrive: byId("btn-close-drive"),
        btnDriveUp: byId("btn-drive-up"),
        drivePathInput: byId("drive-path-input"),
        btnDriveGo: byId("btn-drive-go"),
        driveList: byId("drive-list"),
        historyDrawer: byId("history-drawer"),
        btnCloseHistory: byId("btn-close-history"),
        historyList: byId("history-list"),
        deleteDialog: byId("delete-dialog"),
        deleteDialogText: byId("delete-dialog-text"),
        btnDeleteCancel: byId("btn-delete-cancel"),
        btnDeleteConfirm: byId("btn-delete-confirm"),
        lightboxDialog: byId("lightbox-dialog"),
        lightboxTitle: byId("lightbox-title"),
        lightboxImg: byId("lightbox-img"),
        lightboxCaption: byId("lightbox-caption"),
        btnLightboxClose: byId("btn-lightbox-close")
      };

      var initialInfo = {};
      try {
        initialInfo = JSON.parse(byId("bootstrap-data").textContent || "{}");
      } catch (_err) {
        initialInfo = {};
      }

      var state = {
        preset: "full",
        customTasks: ["ocr", "table", "formula"],
        activeTab: "reading",
        subviewMode: { markdown: "preview", html: "preview" },
        filter: "all",
        showBoxes: true,
        showOrder: true,
        showLabels: false,
        zoom: "fit",
        sourceMode: null,
        file: null,
        fileName: "document",
        drivePath: "",
        objectUrl: "",
        currentPageIdx: 0,
        pages: [],
        result: null,
        activeElementIdx: null,
        streaming: false,
        abortController: null,
        driveCurrentPath: "",
        pendingDeleteId: ""
      };

      function clearNode(node) {
        while (node.firstChild) {
          node.removeChild(node.firstChild);
        }
      }

      function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) {
          node.className = className;
        }
        if (text !== undefined && text !== null) {
          node.textContent = String(text);
        }
        return node;
      }

      function mEl(tag, text) {
        var node = document.createElementNS(MATH_NS, tag);
        if (text !== undefined && text !== null) {
          node.textContent = String(text);
        }
        return node;
      }

      function tokenizeLatex(src) {
        var out = [];
        var i = 0;
        var s = String(src || "");
        while (i < s.length) {
          var ch = s.charAt(i);
          if (/\s/.test(ch)) {
            i += 1;
            continue;
          }
          if (ch === "\\") {
            i += 1;
            if (i >= s.length) { break; }
            if (s.charAt(i) === "\\") {
              out.push("\\\\");
              i += 1;
            } else if (/[A-Za-z]/.test(s.charAt(i))) {
              var j = i;
              while (j < s.length && /[A-Za-z]/.test(s.charAt(j))) { j += 1; }
              out.push("\\" + s.slice(i, j));
              i = j;
            } else {
              out.push("\\" + s.charAt(i));
              i += 1;
            }
          } else if (/[0-9.]/.test(ch)) {
            var k = i;
            while (k < s.length && /[0-9.]/.test(s.charAt(k))) { k += 1; }
            out.push(s.slice(i, k));
            i = k;
          } else {
            out.push(ch);
            i += 1;
          }
        }
        return out;
      }

      function renderMathML(latex, displayMode) {
        var clean = String(latex || "").trim();
        clean = clean.replace(/^\$\$|\$\$$/g, "").replace(/^\\\[|\\\]$/g, "").trim();
        var tokens = tokenizeLatex(clean);

        function readBracedRaw(idx) {
          if (tokens[idx] !== "{") { return ["", idx]; }
          idx += 1;
          var parts = [];
          var depth = 1;
          while (idx < tokens.length && depth > 0) {
            var t = tokens[idx];
            idx += 1;
            if (t === "{") { depth += 1; }
            else if (t === "}") { depth -= 1; }
            else { parts.push(t); }
          }
          return [parts.join(" "), idx];
        }

        function parseTable(idx, envName) {
          var rows = [[]];
          while (idx < tokens.length) {
            if (tokens[idx] === "\\end") {
              idx += 1;
              if (tokens[idx] === "{") { readBracedRaw(idx); idx = readBracedRaw(idx)[1]; }
              break;
            }
            if (tokens[idx] === "\\\\") {
              rows.push([]);
              idx += 1;
              continue;
            }
            if (tokens[idx] === "&") {
              rows[rows.length - 1].push(null);
              idx += 1;
              continue;
            }
            var cellItems = [];
            while (idx < tokens.length && tokens[idx] !== "&" && tokens[idx] !== "\\\\" && tokens[idx] !== "\\end") {
              var res = parseAtomWithScripts(idx);
              cellItems.push(res[0]);
              idx = res[1];
            }
            var cellMtd = mEl("mtd");
            cellItems.forEach(function (n) { cellMtd.appendChild(n); });
            rows[rows.length - 1].push(cellMtd);
          }
          var mtable = mEl("mtable");
          rows.forEach(function (rCells) {
            var hasActual = rCells.some(function (x) { return x !== null; });
            if (!hasActual && rCells.length === 0) { return; }
            var mtr = mEl("mtr");
            var pendingCell = null;
            rCells.forEach(function (c) {
              if (c !== null) {
                mtr.appendChild(c);
                pendingCell = c;
              } else if (!pendingCell) {
                mtr.appendChild(mEl("mtd"));
              }
            });
            if (!mtr.firstChild) { mtr.appendChild(mEl("mtd")); }
            mtable.appendChild(mtr);
          });
          var wrap = mEl("mrow");
          var l = envName === "pmatrix" ? "(" : envName === "bmatrix" ? "[" : envName === "vmatrix" ? "|" : envName === "cases" ? "{" : "";
          var r = envName === "pmatrix" ? ")" : envName === "bmatrix" ? "]" : envName === "vmatrix" ? "|" : "";
          if (l) { wrap.appendChild(mEl("mo", l)); }
          wrap.appendChild(mtable);
          if (r) { wrap.appendChild(mEl("mo", r)); }
          return [wrap, idx];
        }

        function readAtom(idx) {
          if (idx >= tokens.length) {
            return [mEl("mi", ""), idx];
          }
          var tok = tokens[idx];
          if (tok === "{") {
            idx += 1;
            var group = [];
            while (idx < tokens.length && tokens[idx] !== "}") {
              var sub = parseAtomWithScripts(idx);
              group.push(sub[0]);
              idx = sub[1];
            }
            if (tokens[idx] === "}") { idx += 1; }
            if (group.length === 1) { return [group[0], idx]; }
            var mrow = mEl("mrow");
            group.forEach(function (g) { mrow.appendChild(g); });
            return [mrow, idx];
          }
          if (tok === "\\begin") {
            var envPair = readBracedRaw(idx + 1);
            return parseTable(envPair[1], envPair[0]);
          }
          if (tok === "\\left") {
            var lTok = tokens[idx + 1] || "(";
            idx += 2;
            var inside = [];
            while (idx < tokens.length && tokens[idx] !== "\\right") {
              var step = parseAtomWithScripts(idx);
              inside.push(step[0]);
              idx = step[1];
            }
            var rTok = ")";
            if (tokens[idx] === "\\right") {
              rTok = tokens[idx + 1] || ")";
              idx += 2;
            }
            var fence = mEl("mrow");
            var ld = lTok === "." ? "" : lTok.replace(/^\\/, "");
            var rd = rTok === "." ? "" : rTok.replace(/^\\/, "");
            if (ld) { fence.appendChild(mEl("mo", ld)); }
            inside.forEach(function (n) { fence.appendChild(n); });
            if (rd) { fence.appendChild(mEl("mo", rd)); }
            return [fence, idx];
          }
          if (tok === "\\frac" || tok === "\\dfrac" || tok === "\\tfrac") {
            var num = readAtom(idx + 1);
            var den = readAtom(num[1]);
            var frac = mEl("mfrac");
            frac.appendChild(num[0]);
            frac.appendChild(den[0]);
            return [frac, den[1]];
          }
          if (tok === "\\sqrt") {
            idx += 1;
            if (tokens[idx] === "[") {
              idx += 1;
              var degRow = mEl("mrow");
              while (idx < tokens.length && tokens[idx] !== "]") {
                var dg = parseAtomWithScripts(idx);
                degRow.appendChild(dg[0]);
                idx = dg[1];
              }
              if (tokens[idx] === "]") { idx += 1; }
              var rad = readAtom(idx);
              var mroot = mEl("mroot");
              mroot.appendChild(rad[0]);
              mroot.appendChild(degRow);
              return [mroot, rad[1]];
            }
            var baseRad = readAtom(idx);
            var msqrt = mEl("msqrt");
            msqrt.appendChild(baseRad[0]);
            return [msqrt, baseRad[1]];
          }
          if (tok === "\\hat" || tok === "\\bar" || tok === "\\vec" || tok === "\\tilde") {
            var accentMap = { "\\hat": "^", "\\bar": "\u00af", "\\vec": "\u2192", "\\tilde": "~" };
            var argNode = readAtom(idx + 1);
            var mover = mEl("mover");
            mover.appendChild(argNode[0]);
            mover.appendChild(mEl("mo", accentMap[tok]));
            return [mover, argNode[1]];
          }
          if (tok === "\\text" || tok === "\\mathrm" || tok === "\\mathbf" || tok === "\\mathit" || tok === "\\operatorname") {
            var txtPair = readBracedRaw(idx + 1);
            var tTag = tok === "\\operatorname" ? "mi" : "mtext";
            return [mEl(tTag, txtPair[0]), txtPair[1]];
          }
          if (tok.charAt(0) === "\\") {
            var cmd = tok.slice(1);
            if (Object.prototype.hasOwnProperty.call(LATEX_SYMS, cmd)) {
              var sym = LATEX_SYMS[cmd];
              var isOp = LATEX_BIG_OPS.indexOf(cmd) >= 0 || ["cdot", "times", "div", "pm", "mp", "approx", "sim", "equiv", "le", "leq", "ge", "geq", "ne", "neq", "to", "rightarrow", "leftarrow", "Rightarrow"].indexOf(cmd) >= 0;
              var symEl = mEl(isOp ? "mo" : "mi", sym);
              if (LATEX_BIG_OPS.indexOf(cmd) >= 0) {
                symEl.setAttribute("data-big-op", "1");
              }
              return [symEl, idx + 1];
            }
            if (LATEX_FUNCS.indexOf(cmd) >= 0) {
              var fEl = mEl("mi", cmd);
              if (cmd === "lim") { fEl.setAttribute("data-big-op", "1"); }
              return [fEl, idx + 1];
            }
            return [mEl("mi", cmd), idx + 1];
          }
          if (/^[0-9]/.test(tok)) {
            return [mEl("mn", tok), idx + 1];
          }
          if (LATEX_OP_CHARS.indexOf(tok) >= 0) {
            return [mEl("mo", tok), idx + 1];
          }
          return [mEl("mi", tok), idx + 1];
        }

        function parseAtomWithScripts(idx) {
          var baseRes = readAtom(idx);
          var base = baseRes[0];
          idx = baseRes[1];
          var sub = null;
          var sup = null;
          while (idx < tokens.length && (tokens[idx] === "_" || tokens[idx] === "^")) {
            var op = tokens[idx];
            var argRes = readAtom(idx + 1);
            idx = argRes[1];
            if (op === "_") { sub = argRes[0]; }
            else { sup = argRes[0]; }
          }
          var isUnderOver = Boolean(displayMode && base.getAttribute && base.getAttribute("data-big-op") === "1");
          if (sub && sup) {
            var comb = mEl(isUnderOver ? "munderover" : "msubsup");
            comb.appendChild(base);
            comb.appendChild(sub);
            comb.appendChild(sup);
            return [comb, idx];
          }
          if (sub) {
            var s1 = mEl(isUnderOver ? "munder" : "msub");
            s1.appendChild(base);
            s1.appendChild(sub);
            return [s1, idx];
          }
          if (sup) {
            var s2 = mEl(isUnderOver ? "mover" : "msup");
            s2.appendChild(base);
            s2.appendChild(sup);
            return [s2, idx];
          }
          return [base, idx];
        }

        var math = mEl("math");
        math.setAttribute("xmlns", MATH_NS);
        math.setAttribute("display", displayMode ? "block" : "inline");
        var rootRow = mEl("mrow");
        var cursor = 0;
        while (cursor < tokens.length) {
          var item = parseAtomWithScripts(cursor);
          rootRow.appendChild(item[0]);
          cursor = item[1];
        }
        math.appendChild(rootRow);
        return math;
      }

      function appendRichInlineText(parent, text) {
        var str = String(text || "");
        var tokenRe = /\\\((.+?)\\\)|\$([^$\n]+?)\$|\*\*([^*]+?)\*\*|\*([^*]+?)\*|`([^`]+?)`|\[([^\]]+)\]\(([^)]+)\)/g;
        var pos = 0;
        var m;
        while ((m = tokenRe.exec(str)) !== null) {
          if (m.index > pos) {
            parent.appendChild(document.createTextNode(str.slice(pos, m.index)));
          }
          if (m[1] !== undefined || m[2] !== undefined) {
            parent.appendChild(renderMathML(m[1] !== undefined ? m[1] : m[2], false));
          } else if (m[3] !== undefined) {
            var strong = el("strong", null, m[3]);
            parent.appendChild(strong);
          } else if (m[4] !== undefined) {
            var em = el("em", null, m[4]);
            parent.appendChild(em);
          } else if (m[5] !== undefined) {
            parent.appendChild(el("code", "md-inline-code", m[5]));
          } else if (m[6] !== undefined) {
            var href = String(m[7] || "").trim();
            if (/^(https?:\/\/|\/api\/)/i.test(href)) {
              var a = el("a", null, m[6]);
              a.setAttribute("href", href);
              a.setAttribute("target", "_blank");
              a.setAttribute("rel", "noopener noreferrer");
              parent.appendChild(a);
            } else {
              parent.appendChild(document.createTextNode(m[6]));
            }
          }
          pos = tokenRe.lastIndex;
        }
        if (pos < str.length) {
          parent.appendChild(document.createTextNode(str.slice(pos)));
        }
      }

      function parseNumericValue(cellText) {
        var cleaned = String(cellText || "").trim().replace(/[,\s%$]/g, "");
        if (!cleaned || !/^-?\d+(?:\.\d+)?$/.test(cleaned)) {
          return null;
        }
        var num = Number(cleaned);
        return Number.isFinite(num) ? num : null;
      }

      function extractChartDataset(tableData) {
        var rows = (tableData && tableData.rows) ? tableData.rows : [];
        if (rows.length < 2 || rows[0].length < 2) {
          return null;
        }
        var headers = rows[0].map(function (c) { return String((c && c.text) || "").trim(); });
        var dataRows = rows.slice(1);
        var numericCols = [];
        for (var col = 1; col < headers.length; col++) {
          var validCount = 0;
          for (var r = 0; r < dataRows.length; r++) {
            var cell = dataRows[r][col];
            if (cell && parseNumericValue(cell.text) !== null) {
              validCount += 1;
            }
          }
          if (validCount > 0 && validCount === dataRows.length) {
            numericCols.push(col);
          }
        }
        if (!numericCols.length) {
          return null;
        }
        var categories = dataRows.map(function (r) {
          var lbl = String((r[0] && r[0].text) || "").trim();
          return lbl.length > 18 ? lbl.slice(0, 17) + "…" : lbl;
        });
        var series = numericCols.map(function (colIdx) {
          return {
            name: headers[colIdx] || ("Col " + colIdx),
            values: dataRows.map(function (r) {
              return parseNumericValue(r[colIdx] ? r[colIdx].text : "") || 0;
            })
          };
        });
        return { categories: categories, series: series };
      }

      function buildTableChartSvg(dataset) {
        var box = el("div", "chart-box");
        var W = 620;
        var H = 240;
        var padL = 44;
        var padR = 16;
        var padT = 20;
        var padB = 38;
        var plotW = W - padL - padR;
        var plotH = H - padT - padB;

        var maxVal = 0;
        dataset.series.forEach(function (s) {
          s.values.forEach(function (v) { if (v > maxVal) { maxVal = v; } });
        });
        if (maxVal <= 0) { maxVal = 1; }
        var niceMax = maxVal * 1.12;

        var svg = document.createElementNS(SVG_NS, "svg");
        svg.setAttribute("class", "chart-svg");
        svg.setAttribute("viewBox", "0 0 " + W + " " + H);

        for (var t = 0; t <= 4; t++) {
          var frac = t / 4;
          var gy = padT + plotH * (1 - frac);
          var gl = document.createElementNS(SVG_NS, "line");
          gl.setAttribute("class", "chart-grid-line");
          gl.setAttribute("x1", String(padL));
          gl.setAttribute("x2", String(W - padR));
          gl.setAttribute("y1", gy.toFixed(1));
          gl.setAttribute("y2", gy.toFixed(1));
          svg.appendChild(gl);

          var tickVal = niceMax * frac;
          var lbl = document.createElementNS(SVG_NS, "text");
          lbl.setAttribute("class", "chart-label");
          lbl.setAttribute("x", String(padL - 6));
          lbl.setAttribute("y", (gy + 3).toFixed(1));
          lbl.setAttribute("text-anchor", "end");
          lbl.textContent = tickVal >= 100 ? String(Math.round(tickVal)) : tickVal.toFixed(1);
          svg.appendChild(lbl);
        }

        var xAxis = document.createElementNS(SVG_NS, "line");
        xAxis.setAttribute("class", "chart-axis");
        xAxis.setAttribute("x1", String(padL));
        xAxis.setAttribute("x2", String(W - padR));
        xAxis.setAttribute("y1", String(padT + plotH));
        xAxis.setAttribute("y2", String(padT + plotH));
        svg.appendChild(xAxis);

        var catCount = dataset.categories.length;
        var serCount = dataset.series.length;
        var groupW = plotW / Math.max(1, catCount);
        var barW = Math.min(34, Math.max(8, (groupW * 0.7) / Math.max(1, serCount)));
        var groupInnerW = barW * serCount + Math.max(0, serCount - 1) * 4;

        dataset.categories.forEach(function (catName, cIdx) {
          var cx = padL + groupW * (cIdx + 0.5);
          var startX = cx - groupInnerW / 2;

          dataset.series.forEach(function (ser, sIdx) {
            var val = ser.values[cIdx] || 0;
            var barH = Math.max(2, (val / niceMax) * plotH);
            var bx = startX + sIdx * (barW + 4);
            var by = padT + plotH - barH;

            var rect = document.createElementNS(SVG_NS, "rect");
            rect.setAttribute("class", "bar-series-" + (sIdx % 5));
            rect.setAttribute("x", bx.toFixed(1));
            rect.setAttribute("y", by.toFixed(1));
            rect.setAttribute("width", barW.toFixed(1));
            rect.setAttribute("height", barH.toFixed(1));
            rect.setAttribute("rx", "2");
            svg.appendChild(rect);

            var vTxt = document.createElementNS(SVG_NS, "text");
            vTxt.setAttribute("class", "chart-val");
            vTxt.setAttribute("x", (bx + barW / 2).toFixed(1));
            vTxt.setAttribute("y", (by - 4).toFixed(1));
            vTxt.setAttribute("text-anchor", "middle");
            vTxt.textContent = String(val);
            svg.appendChild(vTxt);
          });

          var cTxt = document.createElementNS(SVG_NS, "text");
          cTxt.setAttribute("class", "chart-label");
          cTxt.setAttribute("x", cx.toFixed(1));
          cTxt.setAttribute("y", String(padT + plotH + 16));
          cTxt.setAttribute("text-anchor", "middle");
          cTxt.textContent = catName;
          svg.appendChild(cTxt);
        });

        box.appendChild(svg);
        var legend = el("div", "chart-legend");
        dataset.series.forEach(function (ser, sIdx) {
          var item = el("span", "legend-item");
          item.appendChild(el("span", "legend-swatch swatch-" + (sIdx % 5)));
          item.appendChild(document.createTextNode(ser.name));
          legend.appendChild(item);
        });
        box.appendChild(legend);
        return box;
      }

      function buildInteractiveTableView(tableData) {
        var container = el("div", "md-table-block");
        var dataset = extractChartDataset(tableData);
        var wrap = el("div", "elem-table-wrap");
        var tbl = el("table", "elem-table");
        var rows = (tableData && tableData.rows) ? tableData.rows : [];
        rows.forEach(function (row) {
          var tr = el("tr");
          (row || []).forEach(function (cell) {
            var tag = cell.header ? "th" : "td";
            var td = el(tag);
            appendRichInlineText(td, cell.text || "");
            if (cell.colspan && cell.colspan > 1) { td.setAttribute("colspan", String(cell.colspan)); }
            if (cell.rowspan && cell.rowspan > 1) { td.setAttribute("rowspan", String(cell.rowspan)); }
            tr.appendChild(td);
          });
          tbl.appendChild(tr);
        });
        wrap.appendChild(tbl);

        if (dataset) {
          var bar = el("div", "md-table-bar");
          var btnTbl = el("button", "mini-btn active", "表格");
          btnTbl.type = "button";
          var btnChart = el("button", "mini-btn", "图表");
          btnChart.type = "button";
          var chartNode = buildTableChartSvg(dataset);
          chartNode.hidden = true;

          btnTbl.addEventListener("click", function (ev) {
            ev.stopPropagation();
            btnTbl.classList.add("active");
            btnChart.classList.remove("active");
            wrap.hidden = false;
            chartNode.hidden = true;
          });
          btnChart.addEventListener("click", function (ev) {
            ev.stopPropagation();
            btnChart.classList.add("active");
            btnTbl.classList.remove("active");
            wrap.hidden = true;
            chartNode.hidden = false;
          });

          bar.appendChild(btnTbl);
          bar.appendChild(btnChart);
          container.appendChild(bar);
          container.appendChild(wrap);
          container.appendChild(chartNode);
        } else {
          container.appendChild(wrap);
        }
        return container;
      }

      function openLightbox(src, title, caption) {
        els.lightboxTitle.textContent = title || "图像预览";
        els.lightboxImg.setAttribute("src", src);
        if (caption) {
          els.lightboxCaption.textContent = caption;
          els.lightboxCaption.hidden = false;
        } else {
          els.lightboxCaption.hidden = true;
        }
        els.lightboxDialog.showModal();
      }

      function cropFromLoadedPageImg(bbox) {
        if (!bbox || bbox.length !== 4 || !els.pageImg || !els.pageImg.complete || !els.pageImg.naturalWidth) {
          return "";
        }
        try {
          var nw = els.pageImg.naturalWidth;
          var nh = els.pageImg.naturalHeight;
          var x0 = Math.max(0, Math.floor(bbox[0] * nw / 512) - 2);
          var y0 = Math.max(0, Math.floor(bbox[1] * nh / 512) - 2);
          var x1 = Math.min(nw, Math.ceil(bbox[2] * nw / 512) + 2);
          var y1 = Math.min(nh, Math.ceil(bbox[3] * nh / 512) + 2);
          var cw = Math.max(2, x1 - x0);
          var ch = Math.max(2, y1 - y0);
          var canvas = document.createElement("canvas");
          canvas.width = cw;
          canvas.height = ch;
          var ctx = canvas.getContext("2d");
          ctx.drawImage(els.pageImg, x0, y0, cw, ch, 0, 0, cw, ch);
          return canvas.toDataURL("image/png");
        } catch (_err) {
          return "";
        }
      }

      function showError(msg) {
        if (!msg) {
          els.errorBanner.hidden = true;
          els.errorBanner.textContent = "";
          return;
        }
        els.errorBanner.textContent = msg;
        els.errorBanner.hidden = false;
      }

      function currentPrompt() {
        if (state.preset !== "custom") {
          return PRESET_PROMPTS[state.preset] || "<doclang>";
        }
        var picked = TASK_ORDER.filter(function (t) { return state.customTasks.indexOf(t) >= 0; });
        if (!picked.length) { return "<doclang>"; }
        return "<doclang> [" + picked.map(function (t) { return "<" + t + ">"; }).join(", ") + "]";
      }

      function syncPromptUi() {
        var isCustom = state.preset === "custom";
        els.customTasksBar.hidden = !isCustom;
        els.promptPreview.textContent = currentPrompt();
        els.taskPills.querySelectorAll(".task-chip").forEach(function (btn) {
          btn.classList.toggle("active", state.customTasks.indexOf(btn.getAttribute("data-task")) >= 0);
        });
      }

      function updateStatus(info) {
        if (!info) { return; }
        var ready = Boolean(info.vllm_ready);
        els.statusDot.classList.toggle("ready", ready);
        var parts = [];
        if (info.gpu_info) { parts.push(info.gpu_info); }
        if (info.mtp_tokens !== undefined && info.mtp_tokens > 0) { parts.push("MTP-" + info.mtp_tokens); }
        parts.push(ready ? "vLLM 就绪" : "模型加载中");
        els.statusText.textContent = parts.join(" · ");
        if (info.history_count !== undefined) { els.historyBadge.textContent = String(info.history_count); }
        var noDrive = info.drive_available === false;
        els.saveDriveWrap.hidden = noDrive;
        els.btnDrive.disabled = noDrive;
        els.btnDropDrive.disabled = noDrive;
      }

      function revokeObjectUrl() {
        if (state.objectUrl) {
          URL.revokeObjectURL(state.objectUrl);
          state.objectUrl = "";
        }
      }

      function categoryClass(category) {
        if (category === "page_header" || category === "page_footer") { return "furniture"; }
        if (["heading", "table", "formula", "code", "picture", "list", "text"].indexOf(category) >= 0) { return category; }
        return "text";
      }

      function currentPageObj() {
        if (!state.pages.length) { return null; }
        var idx = Math.max(0, Math.min(state.currentPageIdx, state.pages.length - 1));
        return state.pages[idx];
      }

      function renderOverlay() {
        clearNode(els.overlaySvg);
        els.overlayLayer.hidden = !state.showBoxes;
        if (!state.showBoxes) { return; }
        var pageObj = currentPageObj();
        if (!pageObj || !pageObj.elements || !pageObj.elements.length) { return; }
        pageObj.elements.forEach(function (item) {
          if (!item.bbox || item.bbox.length !== 4) { return; }
          var x0 = Number(item.bbox[0]);
          var y0 = Number(item.bbox[1]);
          var x1 = Number(item.bbox[2]);
          var y1 = Number(item.bbox[3]);
          var w = Math.max(2, x1 - x0);
          var h = Math.max(2, y1 - y0);
          var cat = categoryClass(item.category);

          var g = document.createElementNS(SVG_NS, "g");
          g.setAttribute("class", "bbox-group cat-" + cat + (state.activeElementIdx === item.index ? " active" : ""));
          g.setAttribute("data-elem-index", String(item.index));

          var rect = document.createElementNS(SVG_NS, "rect");
          rect.setAttribute("class", "bbox-rect");
          rect.setAttribute("x", String(x0));
          rect.setAttribute("y", String(y0));
          rect.setAttribute("width", String(w));
          rect.setAttribute("height", String(h));
          g.appendChild(rect);

          if (state.showOrder || state.showLabels) {
            var labelStr = "";
            if (state.showOrder && state.showLabels) {
              labelStr = String(item.index) + " " + (TYPE_LABELS[item.category] || item.category);
            } else if (state.showOrder) {
              labelStr = String(item.index);
            } else {
              labelStr = TYPE_LABELS[item.category] || item.category;
            }
            var textUnits = 0;
            for (var ci = 0; ci < labelStr.length; ci++) {
              textUnits += labelStr.charCodeAt(ci) > 127 ? 10.6 : 6.4;
            }
            var bw = Math.max(18, Math.ceil(textUnits) + 10);
            var bh = 15;
            var by = Math.max(0, y0 - bh);
            var badge = document.createElementNS(SVG_NS, "rect");
            badge.setAttribute("class", "bbox-badge");
            badge.setAttribute("x", String(x0));
            badge.setAttribute("y", String(by));
            badge.setAttribute("width", String(bw));
            badge.setAttribute("height", String(bh));
            badge.setAttribute("rx", "2");
            g.appendChild(badge);

            var txt = document.createElementNS(SVG_NS, "text");
            txt.setAttribute("class", "bbox-badge-text");
            txt.setAttribute("x", String(x0 + 5));
            txt.setAttribute("y", String(by + 11));
            txt.textContent = labelStr;
            g.appendChild(txt);
          }

          g.addEventListener("click", function () {
            selectElement(item.index, true);
          });
          els.overlaySvg.appendChild(g);
        });
      }

      function renderCanvas() {
        var pageObj = currentPageObj();
        var hasSource = Boolean(state.sourceMode);
        els.btnReplace.hidden = !hasSource;
        els.btnParse.disabled = !hasSource || state.streaming;

        if (!hasSource) {
          els.dropzone.hidden = false;
          els.pdfCard.hidden = true;
          els.stageWrap.hidden = true;
          els.pageCounter.textContent = "0 / 0";
          els.btnPrevPage.disabled = true;
          els.btnNextPage.disabled = true;
          return;
        }

        els.dropzone.hidden = true;
        if (pageObj && pageObj.imageUrl) {
          els.pdfCard.hidden = true;
          els.stageWrap.hidden = false;
          if (els.pageImg.getAttribute("src") !== pageObj.imageUrl) {
            els.pageImg.setAttribute("src", pageObj.imageUrl);
          }
          els.stageWrap.classList.remove("zoom-fit", "zoom-100", "zoom-140");
          els.stageWrap.classList.add("zoom-" + state.zoom);
          renderOverlay();
        } else {
          els.stageWrap.hidden = true;
          els.pdfCard.hidden = false;
          els.pdfCardTitle.textContent = state.fileName || "待解析文档";
          var sizeNote = state.file ? (" · " + (state.file.size / 1024).toFixed(1) + " KB") : "";
          els.pdfCardMeta.textContent = "准备就绪" + sizeNote + " · 点击“开始解析”将在服务端以 " + els.selectDpi.value + " DPI 渲染并识别";
        }

        var total = state.pages.length || 0;
        var cur = total ? (state.currentPageIdx + 1) : 0;
        els.pageCounter.textContent = String(cur) + " / " + String(total);
        els.btnPrevPage.disabled = total <= 1 || state.currentPageIdx <= 0;
        els.btnNextPage.disabled = total <= 1 || state.currentPageIdx >= total - 1;
      }

      function renderReadingView() {
        var pageObj = currentPageObj();
        var elements = (pageObj && pageObj.elements) ? pageObj.elements : [];
        clearNode(els.readingList);

        if (!elements.length) {
          els.filterStrip.hidden = true;
          els.readingList.hidden = true;
          els.emptyOutput.hidden = false;
          return;
        }

        els.filterStrip.hidden = false;
        els.emptyOutput.hidden = true;
        els.readingList.hidden = false;
        els.countAll.textContent = String(elements.length);

        var filtered = elements.filter(function (item) {
          if (state.filter === "all") { return true; }
          return item.category === state.filter;
        });

        filtered.forEach(function (item) {
          var catCls = categoryClass(item.category);
          var card = el("article", "elem-card type-" + catCls + (state.activeElementIdx === item.index ? " active" : ""));
          card.setAttribute("data-elem-index", String(item.index));

          var head = el("div", "elem-head");
          var meta = el("div", "elem-meta");
          meta.appendChild(el("span", "elem-order", "#" + item.index));
          var kindLabel = TYPE_LABELS[item.category] || item.category;
          if (item.category === "heading" && item.attrs && item.attrs.level) {
            kindLabel = kindLabel + " H" + item.attrs.level;
          }
          meta.appendChild(el("span", "elem-kind", kindLabel));
          head.appendChild(meta);

          var rightHead = el("div", "elem-actions");
          if (item.category === "formula") {
            var toggleTex = el("button", "mini-btn", "LaTeX");
            toggleTex.type = "button";
            rightHead.appendChild(toggleTex);
          }
          if (item.bbox && item.bbox.length === 4) {
            rightHead.appendChild(el("span", "elem-meta", "[" + item.bbox.join(", ") + "]"));
          }
          head.appendChild(rightHead);
          card.appendChild(head);

          if (item.category === "heading") {
            var hBody = el("h3", "elem-heading-body");
            appendRichInlineText(hBody, item.content || "");
            card.appendChild(hBody);
          } else if (item.category === "formula") {
            var mWrap = el("div", "formula-mathml");
            mWrap.appendChild(renderMathML(item.content || "", true));
            card.appendChild(mWrap);
            var rawTex = el("pre", "elem-formula-body", item.content || "");
            rawTex.hidden = true;
            card.appendChild(rawTex);
            var texBtn = head.querySelector(".mini-btn");
            if (texBtn) {
              texBtn.addEventListener("click", function (ev) {
                ev.stopPropagation();
                rawTex.hidden = !rawTex.hidden;
                texBtn.classList.toggle("active", !rawTex.hidden);
              });
            }
          } else if (item.category === "code") {
            card.appendChild(el("pre", "elem-code-body", item.content || ""));
          } else if (item.category === "table" && item.table && item.table.rows && item.table.rows.length) {
            if (item.caption) {
              var capP = el("p", "elem-subnote");
              appendRichInlineText(capP, item.caption);
              card.appendChild(capP);
            }
            card.appendChild(buildInteractiveTableView(item.table));
          } else if (item.category === "picture") {
            var cropSrc = item.crop_url || cropFromLoadedPageImg(item.bbox);
            if (cropSrc) {
              var fig = el("figure", "elem-figure");
              var img = el("img", "elem-crop-img");
              img.setAttribute("src", cropSrc);
              img.setAttribute("alt", item.caption || ("Figure " + item.index));
              img.addEventListener("click", function (ev) {
                ev.stopPropagation();
                openLightbox(cropSrc, item.caption || ("#" + item.index + " 裁剪图像"), item.description || "");
              });
              fig.appendChild(img);
              card.appendChild(fig);
            }
            if (item.caption) {
              var picCap = el("p", "elem-text-body");
              appendRichInlineText(picCap, "图注: " + item.caption);
              card.appendChild(picCap);
            }
            if (item.description) {
              var picDesc = el("p", "elem-subnote");
              appendRichInlineText(picDesc, "描述: " + item.description);
              card.appendChild(picDesc);
            }
            if (item.content && item.content !== item.caption && item.content !== item.description) {
              var picTxt = el("p", "elem-text-body");
              appendRichInlineText(picTxt, item.content);
              card.appendChild(picTxt);
            }
          } else {
            var pBody = el("p", "elem-text-body");
            appendRichInlineText(pBody, item.content || (item.closed === false ? "..." : ""));
            card.appendChild(pBody);
          }

          card.addEventListener("click", function () {
            selectElement(item.index, false);
          });
          els.readingList.appendChild(card);
        });
      }

      function findCropUrlByFallbackRef(refStr) {
        var pageObj = currentPageObj();
        var m = /^figure-(\d+)$/.exec(String(refStr || "").trim());
        if (m && pageObj && pageObj.elements) {
          var targetIdx = Number(m[1]);
          for (var i = 0; i < pageObj.elements.length; i++) {
            var it = pageObj.elements[i];
            if (it.index === targetIdx) {
              return it.crop_url || cropFromLoadedPageImg(it.bbox) || "";
            }
          }
        }
        return "";
      }

      function isSafeImgSrc(src) {
        var s = String(src || "").trim();
        return /^(\/api\/|data:image\/|blob:)/i.test(s);
      }

      function parseMdTableBlock(lines) {
        var cleanLines = lines.map(function (ln) {
          return ln.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(function (c) { return c.trim(); });
        });
        if (cleanLines.length < 2) { return null; }
        var isSep = cleanLines[1].every(function (cell) { return /^:?-{2,}:?$/.test(cell); });
        if (!isSep) { return null; }
        var rows = [];
        rows.push(cleanLines[0].map(function (txt) { return { header: true, colspan: 1, rowspan: 1, text: txt }; }));
        for (var i = 2; i < cleanLines.length; i++) {
          rows.push(cleanLines[i].map(function (txt) { return { header: false, colspan: 1, rowspan: 1, text: txt }; }));
        }
        return { rows: rows };
      }

      function renderMarkdownPreview(mdText) {
        clearNode(els.mdPreview);
        var lines = String(mdText || "").replace(/\r\n/g, "\n").split("\n");
        var i = 0;
        var n = lines.length;

        while (i < n) {
          var line = lines[i];
          var trimmed = line.trim();

          if (!trimmed) {
            i += 1;
            continue;
          }

          if (/^<!--.*-->$/.test(trimmed)) {
            i += 1;
            continue;
          }

          if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
            els.mdPreview.appendChild(el("hr", "md-hr"));
            i += 1;
            continue;
          }

          if (trimmed.indexOf("```") === 0) {
            var lang = trimmed.slice(3).trim();
            i += 1;
            var codeLines = [];
            while (i < n && lines[i].trim().indexOf("```") !== 0) {
              codeLines.push(lines[i]);
              i += 1;
            }
            if (i < n) { i += 1; }
            var cw = el("div", "md-code-wrap");
            if (lang) { cw.appendChild(el("div", "md-code-lang", lang)); }
            cw.appendChild(el("pre", "elem-code-body", codeLines.join("\n")));
            els.mdPreview.appendChild(cw);
            continue;
          }

          if (trimmed === "$$" || trimmed === "\\[") {
            var endTok = trimmed === "$$" ? "$$" : "\\]";
            i += 1;
            var mathLines = [];
            while (i < n && lines[i].trim() !== endTok) {
              mathLines.push(lines[i]);
              i += 1;
            }
            if (i < n) { i += 1; }
            var fBox = el("div", "formula-mathml");
            fBox.appendChild(renderMathML(mathLines.join("\n"), true));
            els.mdPreview.appendChild(fBox);
            continue;
          }

          var singleMath = /^\$\$(.+)\$\$$/.exec(trimmed) || /^\\\[(.+)\\\]$/.exec(trimmed);
          if (singleMath) {
            var sfBox = el("div", "formula-mathml");
            sfBox.appendChild(renderMathML(singleMath[1], true));
            els.mdPreview.appendChild(sfBox);
            i += 1;
            continue;
          }

          var hMatch = /^(#{1,6})\s+(.+)$/.exec(trimmed);
          if (hMatch) {
            var hLvl = Math.min(4, hMatch[1].length);
            var hEl = el("h" + hLvl);
            appendRichInlineText(hEl, hMatch[2]);
            els.mdPreview.appendChild(hEl);
            i += 1;
            continue;
          }

          var imgMatch = /^!\[([^\]]*)\]\(([^)]+)\)$/.exec(trimmed);
          if (imgMatch) {
            var alt = imgMatch[1] || "Figure";
            var rawSrc = imgMatch[2].trim();
            var resolvedSrc = isSafeImgSrc(rawSrc) ? rawSrc : findCropUrlByFallbackRef(rawSrc);
            if (resolvedSrc) {
              var mFig = el("figure", "elem-figure");
              var mImg = el("img", "elem-crop-img");
              mImg.setAttribute("src", resolvedSrc);
              mImg.setAttribute("alt", alt);
              (function (srcCopy, altCopy) {
                mImg.addEventListener("click", function () {
                  openLightbox(srcCopy, altCopy, "");
                });
              })(resolvedSrc, alt);
              mFig.appendChild(mImg);
              if (alt) { mFig.appendChild(el("figcaption", "elem-subnote", alt)); }
              els.mdPreview.appendChild(mFig);
            } else {
              els.mdPreview.appendChild(el("p", "elem-subnote", "[图像: " + alt + "]"));
            }
            i += 1;
            continue;
          }

          if (trimmed.indexOf("|") >= 0 && i + 1 < n && /^\s*\|?[\s:|-]+\|/.test(lines[i + 1])) {
            var tLines = [];
            while (i < n && lines[i].trim().indexOf("|") >= 0) {
              tLines.push(lines[i]);
              i += 1;
            }
            var parsedTbl = parseMdTableBlock(tLines);
            if (parsedTbl) {
              els.mdPreview.appendChild(buildInteractiveTableView(parsedTbl));
              continue;
            }
          }

          if (trimmed.indexOf("> ") === 0) {
            var qLines = [];
            while (i < n && lines[i].trim().indexOf("> ") === 0) {
              qLines.push(lines[i].trim().slice(2));
              i += 1;
            }
            var qEl = el("blockquote", "md-quote");
            appendRichInlineText(qEl, qLines.join(" "));
            els.mdPreview.appendChild(qEl);
            continue;
          }

          if (/^(?:[-*+]|\d+\.)\s+/.test(trimmed)) {
            var isOrd = /^\d+\.\s+/.test(trimmed);
            var listEl = el(isOrd ? "ol" : "ul", "md-list");
            while (i < n && /^(?:[-*+]|\d+\.)\s+/.test(lines[i].trim())) {
              var liTxt = lines[i].trim().replace(/^(?:[-*+]|\d+\.)\s+/, "");
              var liEl = el("li");
              appendRichInlineText(liEl, liTxt);
              listEl.appendChild(liEl);
              i += 1;
            }
            els.mdPreview.appendChild(listEl);
            continue;
          }

          var pLines = [];
          while (i < n) {
            var lt = lines[i].trim();
            if (!lt || /^(#{1,6}\s|```|\$\$|\\\[|!\[|> |[-*+]\s|\d+\.\s|<!--)/.test(lt) || (lt.indexOf("|") >= 0 && i + 1 < n && /^\s*\|?[\s:|-]+\|/.test(lines[i + 1]))) {
              break;
            }
            pLines.push(lt);
            i += 1;
          }
          var pEl = el("p");
          appendRichInlineText(pEl, pLines.join(" "));
          els.mdPreview.appendChild(pEl);
        }
      }

      function currentRawText(tab) {
        var pageObj = currentPageObj();
        var res = state.result;
        if (tab === "markdown") {
          return (res && res.markdown) || (pageObj && pageObj.markdown) || "";
        }
        if (tab === "html") {
          return (res && res.html) || "";
        }
        if (tab === "json") {
          if (res && res.json_doc) {
            return typeof res.json_doc === "string" ? res.json_doc : JSON.stringify(res.json_doc, null, 2);
          }
          if (pageObj && pageObj.elements) {
            return JSON.stringify(pageObj.elements, null, 2);
          }
          return "";
        }
        if (tab === "doclang") {
          return (res && res.doclang) || (pageObj && pageObj.doclang) || "";
        }
        return (res && res.markdown) || (pageObj && pageObj.markdown) || (pageObj && pageObj.doclang) || "";
      }

      function renderOutputPane() {
        var tab = state.activeTab;
        var hasContent = Boolean(state.result || (currentPageObj() && (currentPageObj().doclang || (currentPageObj().elements && currentPageObj().elements.length))));
        els.btnCopy.disabled = !hasContent;
        els.btnDownload.disabled = !hasContent;
        els.btnDownload.textContent = "下载 " + (EXT_BY_TAB[tab] || ".md");

        els.tabGroup.querySelectorAll(".tab-btn").forEach(function (btn) {
          btn.classList.toggle("active", btn.getAttribute("data-tab") === tab);
        });

        var hasSubview = (tab === "markdown" || tab === "html");
        els.subviewGroup.hidden = !hasSubview;
        if (hasSubview) {
          var curSub = state.subviewMode[tab] || "preview";
          els.btnSubviewPreview.classList.toggle("active", curSub === "preview");
          els.btnSubviewSource.classList.toggle("active", curSub === "source");
        }

        els.readingList.hidden = true;
        els.filterStrip.hidden = true;
        els.mdPreview.hidden = true;
        els.htmlPreviewWrap.hidden = true;
        els.rawView.hidden = true;

        if (tab === "reading") {
          renderReadingView();
          return;
        }

        var txt = currentRawText(tab);
        if (!txt && !(tab === "html" && state.result && state.result.preview_html_url)) {
          els.emptyOutput.hidden = false;
          return;
        }
        els.emptyOutput.hidden = true;

        if (tab === "markdown" && (state.subviewMode.markdown || "preview") === "preview") {
          els.mdPreview.hidden = false;
          renderMarkdownPreview(txt);
          return;
        }

        if (tab === "html" && (state.subviewMode.html || "preview") === "preview") {
          var prevUrl = (state.result && state.result.preview_html_url) || "";
          if (prevUrl) {
            els.htmlPreviewWrap.hidden = false;
            if (els.htmlPreviewFrame.getAttribute("src") !== prevUrl) {
              els.htmlPreviewFrame.setAttribute("src", prevUrl);
            }
            return;
          }
        }

        els.rawView.hidden = false;
        els.rawView.textContent = txt;
      }

      function selectElement(elemIdx, scrollReading) {
        state.activeElementIdx = elemIdx;
        renderOverlay();
        els.readingList.querySelectorAll(".elem-card").forEach(function (card) {
          var isMatch = Number(card.getAttribute("data-elem-index")) === elemIdx;
          card.classList.toggle("active", isMatch);
          if (isMatch && scrollReading) {
            card.scrollIntoView({ block: "nearest", behavior: "smooth" });
          }
        });
      }

      function setLocalFile(file) {
        if (!file) { return; }
        revokeObjectUrl();
        showError("");
        state.sourceMode = "file";
        state.file = file;
        state.fileName = file.name || "upload";
        state.drivePath = "";
        state.result = null;
        state.activeElementIdx = null;
        var isPdf = /\.pdf$/i.test(state.fileName) || file.type === "application/pdf";
        if (isPdf) {
          state.pages = [];
          state.currentPageIdx = 0;
        } else {
          state.objectUrl = URL.createObjectURL(file);
          state.pages = [{ page: 1, imageUrl: state.objectUrl, elements: [], doclang: "", markdown: "" }];
          state.currentPageIdx = 0;
        }
        renderCanvas();
        renderOutputPane();
      }

      async function loadSample() {
        revokeObjectUrl();
        showError("");
        try {
          var resp = await fetch("/api/sample");
          if (!resp.ok) { throw new Error("加载示例页失败: HTTP " + resp.status); }
          var blob = await resp.blob();
          state.sourceMode = "sample";
          state.file = null;
          state.fileName = "specimen.png";
          state.drivePath = "";
          state.result = null;
          state.activeElementIdx = null;
          state.objectUrl = URL.createObjectURL(blob);
          state.pages = [{ page: 1, imageUrl: state.objectUrl, elements: [], doclang: "", markdown: "" }];
          state.currentPageIdx = 0;
          renderCanvas();
          renderOutputPane();
        } catch (err) {
          showError(err.message || "加载示例页失败");
        }
      }

      function setStreamingUi(active, msg, metrics) {
        state.streaming = active;
        els.btnParse.disabled = active || !state.sourceMode;
        els.btnCancel.hidden = !active;
        els.streamStrip.hidden = !active && !msg;
        if (msg !== undefined) { els.streamMsg.textContent = msg; }
        if (metrics !== undefined) { els.streamMetrics.textContent = metrics; }
      }

      function parseSseChunk(buffer, onEvent) {
        var idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          var block = buffer.slice(0, idx);
          buffer = buffer.slice(idx + 2);
          var evName = "message";
          var dataLines = [];
          block.split(/\r?\n/).forEach(function (line) {
            if (line.indexOf("event:") === 0) { evName = line.slice(6).trim(); }
            else if (line.indexOf("data:") === 0) { dataLines.push(line.slice(5).trim()); }
          });
          if (dataLines.length) {
            try { onEvent(evName, JSON.parse(dataLines.join("\n"))); } catch (_ignore) {}
          }
        }
        return buffer;
      }

      async function startParse() {
        if (!state.sourceMode || state.streaming) { return; }
        showError("");
        state.result = null;
        state.activeElementIdx = null;

        var form = new FormData();
        form.append("prompt", currentPrompt());
        form.append("preset", state.preset);
        form.append("dpi", els.selectDpi.value);
        if (els.inputPages.value.trim()) { form.append("pages", els.inputPages.value.trim()); }
        form.append("save_to_drive", els.checkSaveDrive.checked ? "true" : "false");

        if (state.sourceMode === "file" && state.file) {
          form.append("file", state.file, state.fileName);
        } else if (state.sourceMode === "drive" && state.drivePath) {
          form.append("drive_path", state.drivePath);
        } else if (state.sourceMode === "sample") {
          form.append("use_sample", "true");
        } else {
          showError("当前历史记录请先选择新的源文件再重新解析");
          return;
        }

        var controller = new AbortController();
        state.abortController = controller;
        setStreamingUi(true, "正在连接模型...", "0 tokens");

        try {
          var resp = await fetch("/api/parse/stream", {
            method: "POST",
            body: form,
            signal: controller.signal
          });
          if (!resp.ok || !resp.body) {
            var errText = await resp.text();
            throw new Error(errText || ("HTTP " + resp.status));
          }
          var reader = resp.body.getReader();
          var decoder = new TextDecoder("utf-8");
          var buf = "";
          while (true) {
            var step = await reader.read();
            if (step.done) { break; }
            buf += decoder.decode(step.value, { stream: true });
            buf = parseSseChunk(buf, handleSseEvent);
          }
          if (buf.trim()) { parseSseChunk(buf + "\n\n", handleSseEvent); }
        } catch (err) {
          if (err && err.name === "AbortError") {
            setStreamingUi(false, "已取消解析", "");
          } else {
            showError((err && err.message) || "解析请求失败");
            setStreamingUi(false, "", "");
          }
        } finally {
          state.abortController = null;
          state.streaming = false;
          els.btnParse.disabled = !state.sourceMode;
          els.btnCancel.hidden = true;
          refreshInfo();
        }
      }

      function handleSseEvent(eventName, data) {
        if (eventName === "start") {
          setStreamingUi(true, "已提交 " + String(data.pages_total || 1) + " 页 · " + (data.prompt || "<doclang>"), "0 tokens");
          return;
        }
        if (eventName === "page_start") {
          var idx = Math.max(0, Number(data.page_index || 0));
          while (state.pages.length <= idx) {
            state.pages.push({ page: state.pages.length + 1, imageUrl: "", elements: [], doclang: "", markdown: "" });
          }
          state.pages[idx].page = data.page || (idx + 1);
          if (data.image_url) { state.pages[idx].imageUrl = data.image_url; }
          state.currentPageIdx = idx;
          setStreamingUi(true, "正在流式识别第 " + String(data.page || (idx + 1)) + " 页...", "0 tokens");
          renderCanvas();
          renderOutputPane();
          return;
        }
        if (eventName === "delta") {
          var pIdx = Math.max(0, Number(data.page_index !== undefined ? data.page_index : state.currentPageIdx));
          var target = state.pages[pIdx];
          if (target) {
            target.elements = data.elements || [];
            target.doclang = data.doclang_partial || "";
          }
          var tps = data.elapsed_ms > 0 ? ((Number(data.tokens || 0) * 1000) / data.elapsed_ms).toFixed(1) : "0.0";
          setStreamingUi(
            true,
            "流式解码第 " + String(pIdx + 1) + " 页 · 已提取 " + String((data.elements || []).length) + " 个区块",
            String(data.tokens || 0) + " tokens · " + tps + " tok/s"
          );
          renderOverlay();
          renderOutputPane();
          return;
        }
        if (eventName === "page_done") {
          var dIdx = Math.max(0, Number(data.page_index !== undefined ? data.page_index : state.currentPageIdx));
          var pObj = state.pages[dIdx];
          if (pObj) {
            pObj.elements = data.elements || [];
            pObj.doclang = data.doclang || "";
            pObj.markdown = data.markdown || "";
            if (data.image_url) { pObj.imageUrl = data.image_url; }
          }
          renderCanvas();
          renderOutputPane();
          return;
        }
        if (eventName === "done") {
          state.result = data;
          if (Array.isArray(data.pages) && data.pages.length) {
            state.pages = data.pages.map(function (pg, i) {
              var existingImg = (state.pages[i] && state.pages[i].imageUrl) || "";
              return {
                page: pg.page || (i + 1),
                width: pg.width,
                height: pg.height,
                imageUrl: pg.image_url || existingImg,
                elements: pg.elements || [],
                doclang: pg.doclang || "",
                markdown: pg.markdown || ""
              };
            });
          }
          var toks = (data.usage && data.usage.completion_tokens) || 0;
          var rate = data.tokens_per_sec || 0;
          var savedNote = data.saved_path ? (" · 已存至 " + data.saved_path) : "";
          setStreamingUi(
            false,
            "解析完成 · " + String((data.pages || []).length || 1) + " 页 · " + ((data.elapsed_ms || 0) / 1000).toFixed(2) + "s" + savedNote,
            String(toks) + " tokens · " + String(rate) + " tok/s"
          );
          renderCanvas();
          renderOutputPane();
          return;
        }
        if (eventName === "error") {
          showError(data.error || "解析失败");
          setStreamingUi(false, "", "");
        }
      }

      async function refreshInfo() {
        try {
          var resp = await fetch("/api/info");
          if (resp.ok) { updateStatus(await resp.json()); }
        } catch (_ignore) {}
      }

      function closeDrawers() {
        els.drawerBackdrop.hidden = true;
        els.driveDrawer.hidden = true;
        els.historyDrawer.hidden = true;
      }

      async function openDriveDrawer(path) {
        closeDrawers();
        els.drawerBackdrop.hidden = false;
        els.driveDrawer.hidden = false;
        var targetPath = path !== undefined ? path : state.driveCurrentPath;
        els.drivePathInput.value = targetPath;
        clearNode(els.driveList);
        els.driveList.appendChild(el("p", "drawer-item-sub", "正在读取 Drive 目录..."));
        try {
          var resp = await fetch("/api/drive-list", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ path: targetPath })
          });
          var data = await resp.json();
          if (!resp.ok) { throw new Error(data.error || ("HTTP " + resp.status)); }
          state.driveCurrentPath = data.path || "";
          els.drivePathInput.value = state.driveCurrentPath;
          clearNode(els.driveList);
          var entries = data.entries || [];
          if (!entries.length) {
            els.driveList.appendChild(el("p", "drawer-item-sub", "当前目录没有受支持的 PDF 或图像文件"));
            return;
          }
          entries.forEach(function (entry) {
            var row = el("div", "drawer-item");
            var info = el("div", "drawer-item-info");
            info.appendChild(el("p", "drawer-item-title", (entry.is_dir ? "[目录] " : "") + entry.name));
            var sub = entry.is_dir ? entry.rel_path : ((entry.size_kb || 0) + " KB · " + entry.rel_path);
            info.appendChild(el("p", "drawer-item-sub", sub));
            row.appendChild(info);

            var act = el("button", entry.is_dir ? "" : "btn-primary", entry.is_dir ? "打开" : "选择");
            act.type = "button";
            act.addEventListener("click", function () {
              if (entry.is_dir) {
                openDriveDrawer(entry.rel_path);
              } else {
                revokeObjectUrl();
                state.sourceMode = "drive";
                state.file = null;
                state.fileName = entry.name;
                state.drivePath = entry.rel_path;
                state.pages = [];
                state.currentPageIdx = 0;
                state.result = null;
                closeDrawers();
                renderCanvas();
                renderOutputPane();
              }
            });
            row.appendChild(act);
            els.driveList.appendChild(row);
          });
        } catch (err) {
          clearNode(els.driveList);
          els.driveList.appendChild(el("p", "error-banner", err.message || "读取 Drive 失败"));
        }
      }

      async function openHistoryDrawer() {
        closeDrawers();
        els.drawerBackdrop.hidden = false;
        els.historyDrawer.hidden = false;
        clearNode(els.historyList);
        els.historyList.appendChild(el("p", "drawer-item-sub", "正在加载历史记录..."));
        try {
          var resp = await fetch("/api/history");
          var data = await resp.json();
          var items = data.items || [];
          clearNode(els.historyList);
          if (!items.length) {
            els.historyList.appendChild(el("p", "drawer-item-sub", "暂无解析历史"));
            return;
          }
          items.forEach(function (item) {
            var row = el("div", "drawer-item");
            var info = el("div", "drawer-item-info");
            info.appendChild(el("p", "drawer-item-title", item.filename || item.id));
            info.appendChild(el("p", "drawer-item-sub", (item.pages_total || 1) + " 页 · " + (item.prompt || "<doclang>")));
            row.appendChild(info);

            var actions = el("div", "toolbar-group");
            var openBtn = el("button", "btn-primary", "查看");
            openBtn.type = "button";
            openBtn.addEventListener("click", function () { loadHistoryItem(item.id); });
            var delBtn = el("button", "btn-danger", "删除");
            delBtn.type = "button";
            delBtn.addEventListener("click", function () {
              state.pendingDeleteId = item.id;
              els.deleteDialogText.textContent = "确定要删除“" + (item.filename || item.id) + "”的解析记录吗？";
              els.deleteDialog.showModal();
            });
            actions.appendChild(openBtn);
            actions.appendChild(delBtn);
            row.appendChild(actions);
            els.historyList.appendChild(row);
          });
        } catch (err) {
          clearNode(els.historyList);
          els.historyList.appendChild(el("p", "error-banner", err.message || "加载历史失败"));
        }
      }

      async function loadHistoryItem(hid) {
        try {
          var resp = await fetch("/api/history/" + encodeURIComponent(hid));
          var data = await resp.json();
          if (!resp.ok) { throw new Error(data.error || ("HTTP " + resp.status)); }
          revokeObjectUrl();
          state.sourceMode = "history";
          state.file = null;
          state.fileName = data.filename || hid;
          state.drivePath = "";
          state.result = data;
          state.pages = data.pages || [];
          state.currentPageIdx = 0;
          state.activeElementIdx = null;
          closeDrawers();
          setStreamingUi(false, "已加载历史记录: " + state.fileName, String((data.usage && data.usage.completion_tokens) || 0) + " tokens");
          renderCanvas();
          renderOutputPane();
        } catch (err) {
          showError(err.message || "加载历史记录失败");
        }
      }

      function toggleTheme() {
        var root = document.documentElement;
        var cur = root.getAttribute("data-theme");
        var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
        var next = cur ? (cur === "dark" ? "light" : "dark") : (prefersDark ? "light" : "dark");
        root.setAttribute("data-theme", next);
      }

      els.presetGroup.addEventListener("click", function (ev) {
        var btn = ev.target.closest(".preset-btn");
        if (!btn) { return; }
        state.preset = btn.getAttribute("data-preset") || "full";
        els.presetGroup.querySelectorAll(".preset-btn").forEach(function (b) { b.classList.toggle("active", b === btn); });
        syncPromptUi();
      });

      els.taskPills.addEventListener("click", function (ev) {
        var btn = ev.target.closest(".task-chip");
        if (!btn) { return; }
        var task = btn.getAttribute("data-task");
        var pos = state.customTasks.indexOf(task);
        if (pos >= 0) { state.customTasks.splice(pos, 1); } else { state.customTasks.push(task); }
        syncPromptUi();
      });

      els.btnChooseFile.addEventListener("click", function () { els.fileInput.click(); });
      els.btnReplace.addEventListener("click", function () { els.fileInput.click(); });
      els.fileInput.addEventListener("change", function () {
        if (els.fileInput.files && els.fileInput.files[0]) { setLocalFile(els.fileInput.files[0]); }
      });

      els.dropzone.addEventListener("dragover", function (ev) {
        ev.preventDefault();
        els.dropzone.classList.add("dragover");
      });
      els.dropzone.addEventListener("dragleave", function () { els.dropzone.classList.remove("dragover"); });
      els.dropzone.addEventListener("drop", function (ev) {
        ev.preventDefault();
        els.dropzone.classList.remove("dragover");
        if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0]) {
          setLocalFile(ev.dataTransfer.files[0]);
        }
      });

      document.addEventListener("paste", function (ev) {
        if (ev.clipboardData && ev.clipboardData.files && ev.clipboardData.files[0]) {
          setLocalFile(ev.clipboardData.files[0]);
        }
      });

      els.btnSample.addEventListener("click", loadSample);
      els.btnDropSample.addEventListener("click", loadSample);
      els.btnDrive.addEventListener("click", function () { openDriveDrawer(state.driveCurrentPath); });
      els.btnDropDrive.addEventListener("click", function () { openDriveDrawer(""); });
      els.btnHistory.addEventListener("click", openHistoryDrawer);
      els.btnTheme.addEventListener("click", toggleTheme);

      els.btnParse.addEventListener("click", startParse);
      els.btnCancel.addEventListener("click", function () {
        if (state.abortController) { state.abortController.abort(); }
      });

      els.btnPrevPage.addEventListener("click", function () {
        if (state.currentPageIdx > 0) {
          state.currentPageIdx -= 1;
          state.activeElementIdx = null;
          renderCanvas();
          renderOutputPane();
        }
      });
      els.btnNextPage.addEventListener("click", function () {
        if (state.currentPageIdx < state.pages.length - 1) {
          state.currentPageIdx += 1;
          state.activeElementIdx = null;
          renderCanvas();
          renderOutputPane();
        }
      });

      els.btnToggleBoxes.addEventListener("click", function () {
        state.showBoxes = !state.showBoxes;
        els.btnToggleBoxes.classList.toggle("active", state.showBoxes);
        renderOverlay();
      });
      els.btnToggleOrder.addEventListener("click", function () {
        state.showOrder = !state.showOrder;
        els.btnToggleOrder.classList.toggle("active", state.showOrder);
        renderOverlay();
      });
      els.btnToggleLabels.addEventListener("click", function () {
        state.showLabels = !state.showLabels;
        els.btnToggleLabels.classList.toggle("active", state.showLabels);
        renderOverlay();
      });
      els.selectZoom.addEventListener("change", function () {
        state.zoom = els.selectZoom.value || "fit";
        renderCanvas();
      });

      els.tabGroup.addEventListener("click", function (ev) {
        var btn = ev.target.closest(".tab-btn");
        if (!btn) { return; }
        state.activeTab = btn.getAttribute("data-tab") || "reading";
        renderOutputPane();
      });

      els.subviewGroup.addEventListener("click", function (ev) {
        var btn = ev.target.closest(".subview-btn");
        if (!btn) { return; }
        var mode = btn.getAttribute("data-subview") || "preview";
        if (state.activeTab === "markdown" || state.activeTab === "html") {
          state.subviewMode[state.activeTab] = mode;
          renderOutputPane();
        }
      });

      els.filterStrip.addEventListener("click", function (ev) {
        var btn = ev.target.closest(".filter-chip");
        if (!btn) { return; }
        state.filter = btn.getAttribute("data-filter") || "all";
        els.filterStrip.querySelectorAll(".filter-chip").forEach(function (c) { c.classList.toggle("active", c === btn); });
        renderReadingView();
      });

      els.btnCopy.addEventListener("click", async function () {
        var txt = currentRawText(state.activeTab);
        if (!txt || !navigator.clipboard) { return; }
        await navigator.clipboard.writeText(txt);
        els.btnCopy.textContent = "已复制";
        setTimeout(function () { els.btnCopy.textContent = "复制"; }, 1200);
      });

      els.btnDownload.addEventListener("click", function () {
        var txt = currentRawText(state.activeTab);
        if (!txt) { return; }
        var ext = EXT_BY_TAB[state.activeTab] || ".md";
        var base = (state.fileName || "document").replace(/\.[^.]+$/, "");
        var blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = base + ext;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      });

      els.drawerBackdrop.addEventListener("click", closeDrawers);
      els.btnCloseDrive.addEventListener("click", closeDrawers);
      els.btnCloseHistory.addEventListener("click", closeDrawers);
      els.btnDriveGo.addEventListener("click", function () { openDriveDrawer(els.drivePathInput.value.trim()); });
      els.btnDriveUp.addEventListener("click", function () {
        var cur = (state.driveCurrentPath || "").replace(/\/+$/, "");
        var parts = cur ? cur.split("/") : [];
        parts.pop();
        openDriveDrawer(parts.join("/"));
      });

      els.btnDeleteCancel.addEventListener("click", function () {
        state.pendingDeleteId = "";
        els.deleteDialog.close();
      });
      els.btnDeleteConfirm.addEventListener("click", async function () {
        var hid = state.pendingDeleteId;
        els.deleteDialog.close();
        state.pendingDeleteId = "";
        if (!hid) { return; }
        await fetch("/api/history/" + encodeURIComponent(hid), { method: "DELETE" });
        await refreshInfo();
        openHistoryDrawer();
      });

      els.btnLightboxClose.addEventListener("click", function () { els.lightboxDialog.close(); });

      syncPromptUi();
      updateStatus(initialInfo);
      renderCanvas();
      renderOutputPane();
    })();
  </script>
</body>
</html>
"""


def render_granite_docling_ui(nonce: str, initial_info: dict | None = None) -> str:
    """Render the complete Granite Docling V2 Web UI HTML with a per-request CSP nonce."""
    payload = json.dumps(initial_info or {}, ensure_ascii=False).replace("</", "<\\/")
    return (
        HTML_TEMPLATE
        .replace("__NONCE__", nonce)
        .replace("__INITIAL_INFO_JSON__", payload)
    )
