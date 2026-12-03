"""Self-contained Ming-Image-0.2-Design-Layer Studio Web UI."""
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
  <title>Ming Layer Studio</title>
  <style nonce="__NONCE__">
    :root {
      color-scheme: light dark;

      --bg-light: #f4f5f3;
      --bg-dark: #121417;
      --surface-light: #ffffff;
      --surface-dark: #1a1d21;
      --surface-2-light: #eaede8;
      --surface-2-dark: #23272e;
      --stage-light: #dfe2dc;
      --stage-dark: #0c0e11;

      --text-light: #16181a;
      --text-dark: #eff1f4;
      --muted-light: #545a62;
      --muted-dark: #9ba3ae;
      --border-light: #cfd5ce;
      --border-dark: #2f353f;

      --accent-light: #2563eb;
      --accent-hover-light: #1d4ed8;
      --accent-dark: #60a5fa;
      --accent-hover-dark: #93c5fd;
      --accent-text-light: #ffffff;
      --accent-text-dark: #071529;

      --ok-light: #157a49;
      --ok-dark: #4ade80;
      --ok-bg-light: #e7f6ee;
      --ok-bg-dark: #122b1e;
      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --danger-bg-light: #fdecec;
      --danger-bg-dark: #331316;
      --warn-light: #9a5204;
      --warn-dark: #fbbf24;

      --check-a-light: #d8ddd7;
      --check-b-light: #ecefe9;
      --check-a-dark: #1f242b;
      --check-b-dark: #282e37;

      --bg: var(--bg-light);
      --surface: var(--surface-light);
      --surface-2: var(--surface-2-light);
      --stage: var(--stage-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --border: var(--border-light);
      --accent: var(--accent-light);
      --accent-hover: var(--accent-hover-light);
      --accent-text: var(--accent-text-light);
      --ok: var(--ok-light);
      --ok-bg: var(--ok-bg-light);
      --danger: var(--danger-light);
      --danger-bg: var(--danger-bg-light);
      --warn: var(--warn-light);
      --check-a: var(--check-a-light);
      --check-b: var(--check-b-light);

      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SFMono-Regular", Menlo, Consolas, monospace;

      /* Strictly 3 body font sizes + brand wordmark */
      --text-heading: 1.0625rem;
      --text-body: 0.875rem;
      --text-sm: 0.8125rem;
      --text-brand: 1.125rem;
      --ease: cubic-bezier(0.22, 1, 0.36, 1);

      --scrollbar-thumb: #9da4ad;
      --scrollbar-track: transparent;
      scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
    }

    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) {
        --bg: var(--bg-dark);
        --surface: var(--surface-dark);
        --surface-2: var(--surface-2-dark);
        --stage: var(--stage-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --border: var(--border-dark);
        --accent: var(--accent-dark);
        --accent-hover: var(--accent-hover-dark);
        --accent-text: var(--accent-text-dark);
        --ok: var(--ok-dark);
        --ok-bg: var(--ok-bg-dark);
        --danger: var(--danger-dark);
        --danger-bg: var(--danger-bg-dark);
        --warn: var(--warn-dark);
        --check-a: var(--check-a-dark);
        --check-b: var(--check-b-dark);
        --scrollbar-thumb: #4b535f;
      }
    }

    :root[data-theme="dark"] {
      color-scheme: dark;
      --bg: var(--bg-dark);
      --surface: var(--surface-dark);
      --surface-2: var(--surface-2-dark);
      --stage: var(--stage-dark);
      --text: var(--text-dark);
      --muted: var(--muted-dark);
      --border: var(--border-dark);
      --accent: var(--accent-dark);
      --accent-hover: var(--accent-hover-dark);
      --accent-text: var(--accent-text-dark);
      --ok: var(--ok-dark);
      --ok-bg: var(--ok-bg-dark);
      --danger: var(--danger-dark);
      --danger-bg: var(--danger-bg-dark);
      --warn: var(--warn-dark);
      --check-a: var(--check-a-dark);
      --check-b: var(--check-b-dark);
      --scrollbar-thumb: #4b535f;
    }

    :root[data-theme="light"] {
      color-scheme: light;
    }

    @supports (color: light-dark(white, black)) {
      :root {
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --surface: light-dark(var(--surface-light), var(--surface-dark));
        --surface-2: light-dark(var(--surface-2-light), var(--surface-2-dark));
        --stage: light-dark(var(--stage-light), var(--stage-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --accent: light-dark(var(--accent-light), var(--accent-dark));
        --accent-hover: light-dark(var(--accent-hover-light), var(--accent-hover-dark));
        --accent-text: light-dark(var(--accent-text-light), var(--accent-text-dark));
        --ok: light-dark(var(--ok-light), var(--ok-dark));
        --ok-bg: light-dark(var(--ok-bg-light), var(--ok-bg-dark));
        --danger: light-dark(var(--danger-light), var(--danger-dark));
        --danger-bg: light-dark(var(--danger-bg-light), var(--danger-bg-dark));
        --warn: light-dark(var(--warn-light), var(--warn-dark));
        --check-a: light-dark(var(--check-a-light), var(--check-a-dark));
        --check-b: light-dark(var(--check-b-light), var(--check-b-dark));
      }
    }

    *, *::before, *::after { box-sizing: border-box; }

    html, body {
      margin: 0;
      padding: 0;
      min-height: 100dvh;
      background: var(--bg);
      color: var(--text);
      font-family: var(--font-sans);
      font-size: var(--text-body);
      line-height: 1.45;
      -webkit-font-smoothing: antialiased;
    }

    [hidden] { display: none !important; }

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

    button, input, select, textarea {
      font: inherit;
      color: inherit;
    }

    button {
      cursor: pointer;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 7px;
      padding: 6px 11px;
      font-size: var(--text-sm);
      font-weight: 500;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      white-space: nowrap;
      transition: background-color 0.16s var(--ease), border-color 0.16s var(--ease), color 0.16s var(--ease), transform 0.14s var(--ease);
    }

    button:hover:not(:disabled) {
      background: var(--surface-2);
      border-color: var(--muted);
    }

    button:active:not(:disabled) {
      transform: translateY(1px);
    }

    button:disabled {
      opacity: 0.52;
      cursor: not-allowed;
    }

    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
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
      background: var(--danger);
      border-color: var(--danger);
      color: #ffffff;
      font-weight: 600;
    }

    .btn-danger:hover:not(:disabled) {
      opacity: 0.92;
      background: var(--danger);
      border-color: var(--danger);
    }

    .btn-ghost {
      background: transparent;
      border-color: transparent;
      padding: 5px 8px;
    }

    .btn-ghost:hover:not(:disabled) {
      background: var(--surface-2);
      border-color: transparent;
    }

    .btn-icon {
      padding: 5px 7px;
      min-width: 28px;
      min-height: 28px;
    }

    input[type="text"],
    input[type="number"],
    input[type="search"],
    select,
    textarea {
      width: 100%;
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 6px 9px;
      font-size: var(--text-sm);
      transition: border-color 0.16s var(--ease), background-color 0.16s var(--ease);
    }

    textarea {
      resize: vertical;
      min-height: 84px;
      line-height: 1.45;
    }

    .mono {
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
    }

    .tabular {
      font-variant-numeric: tabular-nums;
    }

    /* Form validation after interaction */
    :is(input, select, textarea):is(:user-invalid, .user-invalid-fallback) {
      border-color: var(--danger);
      background-color: var(--danger-bg);
    }

    .error-msg {
      display: none;
      color: var(--danger);
      font-size: var(--text-sm);
      margin-top: 4px;
    }

    :is(input, select, textarea):is(:user-invalid, .user-invalid-fallback) + .error-msg {
      display: block;
    }

    /* Shell layout */
    .app-shell {
      display: flex;
      flex-direction: column;
      min-height: 100dvh;
    }

    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      height: 54px;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 0 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .brand {
      display: flex;
      align-items: center;
      gap: 9px;
      min-width: 0;
    }

    .brand-mark {
      flex: 0 0 auto;
      color: var(--accent);
    }

    .brand-title {
      font-size: var(--text-brand);
      font-weight: 700;
      letter-spacing: -0.025em;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .seg-group {
      display: inline-flex;
      align-items: center;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 2px;
      gap: 2px;
    }

    .seg-btn {
      border: 0;
      background: transparent;
      color: var(--muted);
      border-radius: 6px;
      padding: 5px 11px;
      font-size: var(--text-sm);
      font-weight: 500;
    }

    .seg-btn:hover:not(:disabled) {
      color: var(--text);
      background: transparent;
    }

    .seg-btn[aria-pressed="true"],
    .seg-btn[aria-selected="true"] {
      background: var(--surface);
      color: var(--text);
      font-weight: 600;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
    }

    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .workspace {
      flex: 1 1 auto;
      display: grid;
      grid-template-columns: 312px minmax(0, 1fr) 304px;
      min-height: calc(100dvh - 54px);
    }

    .rail {
      background: var(--surface);
      display: flex;
      flex-direction: column;
      min-width: 0;
      overflow-y: auto;
      max-height: calc(100dvh - 54px);
    }

    .rail-left {
      border-right: 1px solid var(--border);
    }

    .rail-right {
      border-left: 1px solid var(--border);
    }

    .pane-section {
      padding: 13px 14px;
      border-bottom: 1px solid var(--border);
    }

    .pane-section:last-child {
      border-bottom: 0;
    }

    .section-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 9px;
    }

    .section-head h2 {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 650;
      letter-spacing: -0.015em;
    }

    .section-sub {
      font-size: var(--text-sm);
      color: var(--muted);
    }

    /* Dropzone */
    .dropzone {
      border: 1.5px dashed var(--border);
      background: var(--bg);
      border-radius: 9px;
      padding: 12px;
      text-align: center;
      cursor: pointer;
      transition: border-color 0.16s var(--ease), background-color 0.16s var(--ease);
    }

    .dropzone:hover, .dropzone.dragover {
      border-color: var(--accent);
      background: var(--surface-2);
    }

    .dropzone-main {
      font-size: var(--text-sm);
      font-weight: 600;
      margin-bottom: 3px;
    }

    .dropzone-sub {
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .input-actions-row {
      display: flex;
      gap: 6px;
      margin-top: 8px;
    }

    .input-actions-row button {
      flex: 1 1 0;
    }

    .source-summary {
      margin-top: 8px;
      font-size: var(--text-sm);
      color: var(--muted);
      display: flex;
      justify-content: space-between;
      gap: 8px;
    }

    /* Plan editors */
    .field-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-bottom: 9px;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin-bottom: 8px;
    }

    .field label {
      font-size: var(--text-sm);
      font-weight: 500;
      color: var(--muted);
    }

    .plan-list {
      display: flex;
      flex-direction: column;
      gap: 7px;
      margin-top: 8px;
    }

    .plan-item {
      border: 1px solid var(--border);
      background: var(--bg);
      border-radius: 8px;
      padding: 7px 8px;
      display: flex;
      flex-direction: column;
      gap: 5px;
    }

    .plan-item.active {
      border-color: var(--accent);
    }

    .plan-item-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }

    .plan-item-label {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: var(--text-sm);
      font-weight: 600;
      min-width: 0;
    }

    .color-dot {
      width: 9px;
      height: 9px;
      border-radius: 50%;
      flex: 0 0 auto;
      display: inline-block;
    }

    .plan-item-tools {
      display: inline-flex;
      align-items: center;
      gap: 2px;
    }

    .bbox-coords {
      font-size: var(--text-sm);
      color: var(--muted);
    }

    details.advanced-box {
      border-top: 1px solid var(--border);
      padding: 11px 14px;
    }

    details.advanced-box summary {
      font-size: var(--text-sm);
      font-weight: 600;
      cursor: pointer;
      list-style: none;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    details.advanced-box summary::-webkit-details-marker {
      display: none;
    }

    .adv-body {
      margin-top: 10px;
    }

    .check-row {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: var(--text-sm);
      margin-top: 6px;
    }

    .check-row input[type="checkbox"] {
      width: 15px;
      height: 15px;
      accent-color: var(--accent);
    }

    /* Center Stage */
    .stage-col {
      background: var(--stage);
      display: flex;
      flex-direction: column;
      min-width: 0;
      position: relative;
    }

    .stage-toolbar {
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 8px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .stage-toolbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
    }

    .stage-viewport {
      flex: 1 1 auto;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 18px;
      overflow: auto;
      min-height: 360px;
      position: relative;
    }

    .stage-surface {
      position: relative;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: 6px;
      box-shadow: 0 8px 28px rgba(0, 0, 0, 0.14);
      overflow: hidden;
      max-width: 100%;
    }

    .backdrop-checker {
      background-color: var(--check-b);
      background-image:
        linear-gradient(45deg, var(--check-a) 25%, transparent 25%),
        linear-gradient(-45deg, var(--check-a) 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, var(--check-a) 75%),
        linear-gradient(-45deg, transparent 75%, var(--check-a) 75%);
      background-size: 20px 20px;
      background-position: 0 0, 0 10px, 10px -10px, -10px 0;
    }

    .backdrop-dark {
      background: #171a1f;
    }

    .backdrop-white {
      background: #ffffff;
    }

    .stage-empty {
      max-width: 420px;
      text-align: center;
      padding: 28px 24px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
    }

    .stage-empty h2 {
      margin: 0 0 8px;
      font-size: var(--text-heading);
      font-weight: 650;
    }

    .stage-empty p {
      margin: 0 0 14px;
      color: var(--muted);
      font-size: var(--text-body);
    }

    /* Interactive source & bbox stage */
    .source-stage-wrap {
      position: relative;
      display: inline-block;
      line-height: 0;
      user-select: none;
      touch-action: none;
    }

    .source-stage-wrap img {
      display: block;
      max-width: min(760px, 100%);
      max-height: calc(100dvh - 200px);
      width: auto;
      height: auto;
      pointer-events: none;
    }

    .bbox-overlay {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      cursor: crosshair;
    }

    .bbox-rect {
      position: absolute;
      border: 2px solid var(--accent);
      background: rgba(37, 99, 235, 0.14);
      pointer-events: auto;
      cursor: pointer;
    }

    .bbox-rect.active {
      border-width: 2.5px;
      box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.85);
    }

    .bbox-tag {
      position: absolute;
      left: -2px;
      top: -22px;
      background: var(--accent);
      color: #ffffff;
      font-size: 13px;
      line-height: 1.25;
      padding: 2px 6px;
      border-radius: 4px;
      white-space: nowrap;
      font-weight: 600;
      pointer-events: none;
    }

    .bbox-draft {
      position: absolute;
      border: 2px dashed var(--accent);
      background: rgba(37, 99, 235, 0.18);
      pointer-events: none;
    }

    /* Interactive canvas compositor */
    #comp-canvas {
      display: block;
      max-width: min(820px, 100%);
      max-height: calc(100dvh - 200px);
      width: auto;
      height: auto;
      cursor: grab;
      touch-action: none;
    }

    #comp-canvas.dragging {
      cursor: grabbing;
    }

    /* Before/After compare curtain */
    .compare-wrap {
      position: relative;
      display: inline-block;
      line-height: 0;
      user-select: none;
      touch-action: none;
    }

    .compare-wrap img {
      display: block;
      max-width: min(760px, 100%);
      max-height: calc(100dvh - 200px);
      width: auto;
      height: auto;
      pointer-events: none;
    }

    .compare-top {
      position: absolute;
      inset: 0;
      overflow: hidden;
    }

    .compare-divider {
      position: absolute;
      top: 0;
      bottom: 0;
      width: 2px;
      background: #ffffff;
      box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.35);
      cursor: ew-resize;
      transform: translateX(-1px);
    }

    .compare-handle {
      position: absolute;
      top: 50%;
      left: 50%;
      transform: translate(-50%, -50%);
      width: 28px;
      height: 28px;
      border-radius: 50%;
      background: var(--surface);
      border: 1.5px solid var(--text);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 13px;
      font-weight: 700;
      color: var(--text);
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.28);
    }

    /* Exploded layer grid */
    .exploded-grid {
      width: 100%;
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
      gap: 14px;
      align-self: stretch;
      align-content: start;
    }

    .exploded-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 9px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }

    .exploded-thumb {
      aspect-ratio: 1 / 1;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 10px;
      cursor: pointer;
    }

    .exploded-thumb img {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }

    .exploded-meta {
      padding: 9px 10px;
      border-top: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 5px;
    }

    .exploded-title {
      font-size: var(--text-sm);
      font-weight: 600;
    }

    .exploded-desc {
      font-size: var(--text-sm);
      color: var(--muted);
      display: -webkit-box;
      -webkit-line-clamp: 2;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .exploded-foot {
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: var(--text-sm);
      color: var(--muted);
      margin-top: 2px;
    }

    /* Stage status strip */
    .stage-status {
      background: var(--surface);
      border-top: 1px solid var(--border);
      padding: 8px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: var(--text-sm);
      min-height: 40px;
    }

    .status-text {
      display: flex;
      align-items: center;
      gap: 8px;
      min-width: 0;
    }

    .status-msg {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .progress-track {
      width: 150px;
      height: 6px;
      border-radius: 999px;
      background: var(--surface-2);
      overflow: hidden;
      flex-shrink: 0;
    }

    .progress-fill {
      height: 100%;
      width: 0%;
      background: var(--accent);
      transition: width 0.24s var(--ease);
    }

    /* Right Rail Layer Stack */
    .layers-list {
      flex: 1 1 auto;
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      overflow-y: auto;
    }

    .layer-row {
      border: 1px solid var(--border);
      background: var(--bg);
      border-radius: 8px;
      padding: 8px;
      display: grid;
      grid-template-columns: 52px minmax(0, 1fr);
      gap: 9px;
      align-items: start;
      transition: border-color 0.16s var(--ease), background-color 0.16s var(--ease);
    }

    .layer-row.selected {
      border-color: var(--accent);
      background: var(--surface);
    }

    .layer-row.hidden-layer {
      opacity: 0.56;
    }

    .layer-thumb-box {
      width: 52px;
      height: 52px;
      border-radius: 6px;
      border: 1px solid var(--border);
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
    }

    .layer-thumb-box img {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }

    .layer-body {
      min-width: 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .layer-title-line {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }

    .layer-name {
      font-size: var(--text-sm);
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .layer-controls {
      display: flex;
      align-items: center;
      gap: 4px;
      flex-wrap: wrap;
    }

    .opacity-slider {
      flex: 1 1 80px;
      min-width: 64px;
      accent-color: var(--accent);
    }

    .export-footer {
      border-top: 1px solid var(--border);
      padding: 12px 14px;
      background: var(--surface);
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .export-row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }

    /* Native dialogs */
    dialog {
      border: 1px solid var(--border);
      border-radius: 11px;
      background: var(--surface);
      color: var(--text);
      padding: 0;
      width: min(640px, calc(100vw - 24px));
      max-height: calc(100dvh - 32px);
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.28);
    }

    dialog[open] {
      display: flex;
      flex-direction: column;
    }

    dialog:modal {
      overscroll-behavior: contain;
    }

    dialog::backdrop {
      background: rgba(12, 14, 17, 0.56);
      overflow: hidden;
      overscroll-behavior: contain;
    }

    .dlg-head {
      padding: 13px 16px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    .dlg-head h1 {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 650;
    }

    .dlg-body {
      padding: 14px 16px;
      overflow-y: auto;
      flex: 1 1 auto;
    }

    .dlg-foot {
      padding: 11px 16px;
      border-top: 1px solid var(--border);
      display: flex;
      justify-content: flex-end;
      gap: 8px;
    }

    .list-table {
      width: 100%;
      border-collapse: collapse;
    }

    .list-table tr {
      border-bottom: 1px solid var(--border);
    }

    .list-table td {
      padding: 8px 6px;
      font-size: var(--text-sm);
    }

    .lightbox-img {
      max-width: 100%;
      max-height: 70dvh;
      display: block;
      margin: 0 auto;
    }

    .mt-10 { margin-top: 10px; }
    .mb-8 { margin-bottom: 8px; }
    .mb-10 { margin-bottom: 10px; }
    .m-0 { margin: 0; }
    .row-inline-5 { display: flex; gap: 5px; }
    .row-inline-8 { display: flex; align-items: center; gap: 8px; }
    .row-dialog-search { display: flex; gap: 8px; margin-bottom: 10px; }
    .lightbox-box { padding: 12px; border-radius: 8px; }

    @media (max-width: 1080px) {
      .workspace {
        grid-template-columns: 280px minmax(0, 1fr);
      }
      .rail-right {
        grid-column: 1 / -1;
        border-left: 0;
        border-top: 1px solid var(--border);
        max-height: none;
      }
    }

    @media (max-width: 780px) {
      .topbar {
        height: auto;
        flex-wrap: wrap;
        padding: 8px 12px;
      }
      .workspace {
        grid-template-columns: 1fr;
        min-height: auto;
      }
      .rail {
        max-height: none;
        border-right: 0;
        border-left: 0;
      }
      .rail-left {
        border-bottom: 1px solid var(--border);
      }
      .stage-viewport {
        min-height: 300px;
        padding: 12px;
      }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
      }
    }
  </style>
</head>
<body>
  <div id="live-announcer" class="visually-hidden" aria-live="polite"></div>

  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <svg class="brand-mark" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <polygon points="12 2 2 7 12 12 22 7 12 2"></polygon>
          <polyline points="2 12 12 17 22 12"></polyline>
          <polyline points="2 17 12 22 22 17"></polyline>
        </svg>
        <span class="brand-title">Ming Layer Studio</span>
      </div>

      <div class="seg-group" role="group" aria-label="拆层工作模式">
        <button type="button" class="seg-btn" data-mode="design" aria-pressed="true">通用设计</button>
        <button type="button" class="seg-btn" data-mode="rigging" aria-pressed="false">2D 角色拆层</button>
        <button type="button" class="seg-btn" data-mode="bbox" aria-pressed="false">框选提取</button>
      </div>

      <div class="topbar-actions">
        <button type="button" id="btn-history" command="show-modal" commandfor="history-dialog">历史记录</button>
        <button type="button" id="btn-theme" aria-label="切换浅色或深色主题">主题: 跟随系统</button>
        <button type="button" id="btn-run" class="btn-primary">开始拆层</button>
      </div>
    </header>

    <main class="workspace">
      <aside class="rail rail-left" aria-label="输入图像与图层规格">
        <section class="pane-section">
          <div class="section-head">
            <h2>输入图像</h2>
            <span class="section-sub" id="source-dim-label">未加载</span>
          </div>
          <div id="dropzone" class="dropzone" tabindex="0" role="button" aria-label="选择或拖拽图像文件到此处">
            <div class="dropzone-main">拖拽、点击上传或 Ctrl+V 粘贴图像</div>
            <div class="dropzone-sub">支持 PNG · JPG · WebP（保持原始纵横比）</div>
          </div>
          <input id="file-input" type="file" accept="image/png,image/jpeg,image/webp,image/bmp,image/gif" hidden>
          <div class="input-actions-row">
            <button type="button" id="btn-load-sample">加载示例</button>
            <button type="button" id="btn-open-drive" command="show-modal" commandfor="drive-dialog">从 Drive 选取</button>
          </div>
          <div class="source-summary">
            <span id="source-name-label">等待输入</span>
            <span class="tabular" id="work-size-label">工作尺寸: 待定</span>
          </div>
        </section>

        <section class="pane-section" id="panel-design">
          <div class="section-head">
            <h2>通用设计图层计划</h2>
            <button type="button" class="btn-ghost" id="btn-design-raw-toggle">源码模式</button>
          </div>
          <div id="design-builder">
            <div class="field-row">
              <div class="field">
                <label for="design-num-layers">拆分层数 (2-12)</label>
                <input id="design-num-layers" type="number" min="2" max="12" value="6" required data-error="design-layers-err">
                <div id="design-layers-err" class="error-msg">请输入 2 到 12 之间的整数层数。</div>
              </div>
              <div class="field">
                <label>&nbsp;</label>
                <button type="button" id="btn-fill-design-template">填充示例规划</button>
              </div>
            </div>
            <div class="section-sub">由前景 (Layer 1) 到背景排序，留空将使用通用默认描述。</div>
            <div id="design-plan-list" class="plan-list"></div>
          </div>
          <div id="design-raw-wrap" hidden>
            <div class="field">
              <label for="design-raw-prompt">完整 Layer Decomposition Prompt</label>
              <textarea id="design-raw-prompt" rows="8" spellcheck="false" placeholder="Decompose this image into 6 layers with the following specifications:&#10;&#10;Number of layers: 6&#10;Layer 1: ..."></textarea>
            </div>
          </div>
        </section>

        <section class="pane-section" id="panel-rigging" hidden>
          <div class="section-head">
            <h2>2D 角色绑定拆层</h2>
            <button type="button" class="btn-ghost" id="btn-rigging-copy-sys">复制 VLM 提示词</button>
          </div>
          <div class="field">
            <label for="rigging-preset">部位拆分模板</label>
            <select id="rigging-preset">
              <option value="standard-11">标准全身立绘 (11 层)</option>
              <option value="portrait-7">半身人像与五官 (7 层)</option>
              <option value="chibi-8">Q版二头身角色 (8 层)</option>
            </select>
          </div>
          <div class="section-head">
            <span class="section-sub">前至后遮挡顺序</span>
            <button type="button" class="btn-ghost" id="btn-rigging-add-layer">+ 添加部位</button>
          </div>
          <div id="rigging-plan-list" class="plan-list"></div>
        </section>

        <section class="pane-section" id="panel-bbox" hidden>
          <div class="section-head">
            <h2>框选目标提取 (0-999 xyxy)</h2>
            <button type="button" class="btn-ghost" id="btn-bbox-clear">清空框选</button>
          </div>
          <div class="section-sub">直接在中间画布上按住鼠标左键拖拽框选前景物体，背景层将自动追加至最后。</div>
          <div id="bbox-list" class="plan-list"></div>
          <div class="field mt-10">
            <label for="bbox-bg-desc">底层背景层描述</label>
            <input id="bbox-bg-desc" type="text" value="The remaining background." required data-error="bbox-bg-err">
            <div id="bbox-bg-err" class="error-msg">请填写背景层描述。</div>
          </div>
        </section>

        <details class="advanced-box">
          <summary>
            <span>采样参数与持久化</span>
            <span class="section-sub tabular" id="summary-params">512 · 12步 · CFG 2.0</span>
          </summary>
          <div class="adv-body">
            <div class="field-row">
              <div class="field">
                <label for="param-resolution">工作分辨率桶</label>
                <select id="param-resolution">
                  <option value="512" selected>512（标准推荐）</option>
                  <option value="1024">1024（高细节）</option>
                </select>
              </div>
              <div class="field">
                <label for="param-steps">采样步数 (1-50)</label>
                <input id="param-steps" type="number" min="1" max="50" value="12" required data-error="steps-err">
                <div id="steps-err" class="error-msg">采样步数需在 1 到 50 之间。</div>
              </div>
            </div>
            <div class="field-row">
              <div class="field">
                <label for="param-cfg">CFG 引导尺度</label>
                <input id="param-cfg" type="number" min="1" max="10" step="0.1" value="2.0" required data-error="cfg-err">
                <div id="cfg-err" class="error-msg">CFG 需大于等于 1.0。</div>
              </div>
              <div class="field">
                <label for="param-seed">随机种子</label>
                <div class="row-inline-5">
                  <input id="param-seed" type="number" min="0" max="2147483647" value="42">
                  <button type="button" id="btn-rand-seed" class="btn-icon" title="随机种子" aria-label="生成随机种子">↻</button>
                </div>
              </div>
            </div>
            <label class="check-row">
              <input id="param-save-drive" type="checkbox">
              <span>同时导出图层、PSD 与清单到 Google Drive</span>
            </label>
          </div>
        </details>
      </aside>

      <section class="stage-col" aria-label="实时交互工作舞台">
        <div class="stage-toolbar">
          <div class="seg-group" role="tablist" aria-label="画布视图切换">
            <button type="button" class="seg-btn" data-view="source" role="tab" aria-selected="true">原图与框选</button>
            <button type="button" class="seg-btn" data-view="canvas" role="tab" aria-selected="false">交互合成画布</button>
            <button type="button" class="seg-btn" data-view="compare" role="tab" aria-selected="false">前后对比</button>
            <button type="button" class="seg-btn" data-view="exploded" role="tab" aria-selected="false">平铺检视</button>
          </div>
          <div class="stage-toolbar-right">
            <div class="seg-group" role="group" aria-label="透明背景底纹">
              <button type="button" class="seg-btn" data-backdrop="checker" aria-pressed="true">棋盘格</button>
              <button type="button" class="seg-btn" data-backdrop="dark" aria-pressed="false">深灰</button>
              <button type="button" class="seg-btn" data-backdrop="white" aria-pressed="false">纯白</button>
            </div>
            <button type="button" id="btn-reset-offsets" hidden>重置图层位移</button>
          </div>
        </div>

        <div class="stage-viewport" id="stage-viewport">
          <div id="stage-empty" class="stage-empty">
            <h2>准备进入设计图层拆解工作台</h2>
            <p>上传任意平面海报、UI 稿或 2D 角色立绘，支持按图层规划、角色绑定语义或画布框选拆分出独立透明 RGBA 图层与可编辑 PSD。</p>
            <button type="button" id="btn-empty-sample" class="btn-primary">加载内置海报示例</button>
          </div>

          <div id="view-source" class="stage-surface backdrop-checker" hidden>
            <div id="source-stage-wrap" class="source-stage-wrap">
              <img id="source-img" alt="输入设计原图">
              <div id="bbox-overlay" class="bbox-overlay"></div>
            </div>
          </div>

          <div id="view-canvas" class="stage-surface backdrop-checker" hidden>
            <canvas id="comp-canvas" aria-label="可拖拽调整与显隐切换的多图层合成画布"></canvas>
          </div>

          <div id="view-compare" class="stage-surface backdrop-checker" hidden>
            <div id="compare-wrap" class="compare-wrap">
              <img id="compare-base" alt="合成重建结果">
              <div id="compare-top" class="compare-top">
                <img id="compare-orig" alt="原始输入图像">
              </div>
              <div id="compare-divider" class="compare-divider" tabindex="0" role="slider" aria-label="前后对比分割线" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">
                <div class="compare-handle" aria-hidden="true">↔</div>
              </div>
            </div>
          </div>

          <div id="view-exploded" class="exploded-grid" hidden></div>
        </div>

        <div class="stage-status">
          <div class="status-text">
            <span id="status-model" class="mono">Ming-Image-0.2-Design-Layer</span>
            <span id="status-msg" class="status-msg">就绪</span>
          </div>
          <div class="row-inline-8">
            <div class="progress-track" aria-hidden="true">
              <div id="progress-fill" class="progress-fill"></div>
            </div>
            <button type="button" id="btn-cancel-run" hidden>取消</button>
          </div>
        </div>
      </section>

      <aside class="rail rail-right" aria-label="图层栈与导出">
        <div class="pane-section">
          <div class="section-head">
            <h2>图层栈</h2>
            <button type="button" class="btn-ghost" id="btn-show-all-layers" hidden>全部显示</button>
          </div>
          <div class="section-sub" id="layers-summary">运行拆层后在此调整可见性、顺序、透明度与位移。</div>
        </div>

        <div id="layers-list" class="layers-list"></div>

        <div class="export-footer">
          <div class="export-row">
            <button type="button" id="btn-export-psd" disabled>导出 PSD</button>
            <button type="button" id="btn-export-zip" disabled>导出 ZIP</button>
          </div>
          <button type="button" id="btn-export-canvas" class="btn-primary" disabled>导出当前合成画布 PNG</button>
        </div>
      </aside>
    </main>
  </div>

  <!-- Drive Picker Dialog -->
  <dialog id="drive-dialog" closedby="any" aria-labelledby="drive-dialog-title">
    <div class="dlg-head">
      <h1 id="drive-dialog-title">选择 Google Drive 图像</h1>
      <button type="button" class="btn-ghost btn-icon" command="close" commandfor="drive-dialog" aria-label="关闭">✕</button>
    </div>
    <div class="dlg-body">
      <div class="row-dialog-search">
        <input id="drive-path-input" type="text" value="" placeholder="子目录路径（留空代表 MyDrive 根目录）" autocorrect="off" autocapitalize="none" spellcheck="false">
        <button type="button" id="btn-drive-go">进入目录</button>
      </div>
      <div id="drive-status" class="section-sub mb-8"></div>
      <table class="list-table" id="drive-table">
        <tbody id="drive-tbody"></tbody>
      </table>
    </div>
    <div class="dlg-foot">
      <button type="button" command="close" commandfor="drive-dialog">关闭</button>
    </div>
  </dialog>

  <!-- History Dialog -->
  <dialog id="history-dialog" closedby="any" aria-labelledby="history-dialog-title">
    <div class="dlg-head">
      <h1 id="history-dialog-title">拆层历史记录</h1>
      <button type="button" class="btn-ghost btn-icon" command="close" commandfor="history-dialog" aria-label="关闭">✕</button>
    </div>
    <div class="dlg-body">
      <div id="history-status" class="section-sub mb-8">点击记录可在工作台重新载入所有透明图层与导出文件。</div>
      <table class="list-table" id="history-table">
        <tbody id="history-tbody"></tbody>
      </table>
    </div>
    <div class="dlg-foot">
      <button type="button" id="btn-history-refresh">刷新</button>
      <button type="button" command="close" commandfor="history-dialog">关闭</button>
    </div>
  </dialog>

  <!-- Destructive Delete Confirmation Dialog -->
  <dialog id="delete-dialog" aria-labelledby="delete-dialog-title">
    <div class="dlg-head">
      <h1 id="delete-dialog-title">确认删除拆层记录</h1>
    </div>
    <div class="dlg-body">
      <p id="delete-dialog-desc" class="m-0">此操作将从服务端移除该次拆层输出与图层缓存，无法撤销。</p>
    </div>
    <form method="dialog" class="dlg-foot">
      <button type="submit" value="cancel" autofocus>取消</button>
      <button type="submit" value="confirm" class="btn-danger">确认删除</button>
    </form>
  </dialog>

  <!-- Layer Lightbox Dialog -->
  <dialog id="lightbox-dialog" closedby="any" aria-labelledby="lightbox-title">
    <div class="dlg-head">
      <h1 id="lightbox-title">图层预览</h1>
      <button type="button" class="btn-ghost btn-icon" command="close" commandfor="lightbox-dialog" aria-label="关闭">✕</button>
    </div>
    <div class="dlg-body">
      <div id="lightbox-surface" class="backdrop-checker lightbox-box">
        <img id="lightbox-img" class="lightbox-img" alt="单层放大预览">
      </div>
    </div>
    <div class="dlg-foot">
      <button type="button" id="btn-lightbox-download" class="btn-primary">下载单层 PNG</button>
      <button type="button" command="close" commandfor="lightbox-dialog">关闭</button>
    </div>
  </dialog>

  <script nonce="__NONCE__">
  (() => {
    const MODEL_REPO = __MODEL_REPO_JSON__;
    const RIGGING_PRESETS = {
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
        "Background. Plain, solid clean backdrop with no character marks."
      ],
      "portrait-7": [
        "Front Hair. Bangs and hair strands overlapping the forehead and cheeks.",
        "Facial Features. Eyes, eyebrows, nose, and mouth above the face base.",
        "Head and Neck Base. Unoccluded face, ears, and neck skin tone.",
        "Collar and Upper Torso Garment. Jacket, shirt collar, or shoulder attire.",
        "Accessories. Glasses, earrings, hairpins, or scarf.",
        "Back Hair. Rear hair silhouette behind the head and neck.",
        "Background. Clean solid or softly lit studio backdrop."
      ],
      "chibi-8": [
        "Headgear and Front Hair. Hat, hair clips, and stylized front bangs.",
        "Eyes and Mouth. Oversized stylized eyes and simple expression.",
        "Head Base. Chibi head and ear silhouette.",
        "Outfit Torso and Arms. Stylized jacket, dress, and small hands.",
        "Legs and Shoes. Short legs and simplified footwear.",
        "Back Hair or Tail. Rear hair volume or character tail.",
        "Props and Aura. Handheld object or floating effect graphics.",
        "Background. Clean flat pastel or solid backdrop."
      ]
    };

    const DESIGN_TEMPLATES = [
      "Headline typography stack centered near the top in high-contrast display lettering.",
      "Supporting subtitle and concise badge text positioned below the main headline.",
      "Text-supporting banner ribbon or geometric backing card directly behind the typography.",
      "Primary focal product or hero illustration positioned at the center of the layout.",
      "Decorative graphic accents, leaves, sparkles, or framing border elements.",
      "Clean gradient, textured paper, or studio environment background absorbing ground shadows."
    ];

    const BBOX_COLORS = [
      "#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed",
      "#db2777", "#0891b2", "#4f46e5", "#65a30d", "#ea580c"
    ];

    const RIGGING_VLM_TEMPLATE = [
      "You are an expert 2D character rigging layer-decomposition planner.",
      "Decompose the visible character in strict front-to-back occlusion order.",
      "Facial features (Front Hair, Eyes, Eyebrows, Mouth) must appear BEFORE Head (Source Base).",
      "Keep Back Hair behind Torso/Head, and reserve the LAST layer for Background.",
      "Output format:",
      "Decompose this image into N layers with the following specifications:",
      "",
      "Number of layers: N",
      "Layer 1: <front-most semantic role and concrete visual description>",
      "Layer N: Background. <actual background color and visible background content>"
    ].join("\n");

    const state = {
      mode: "design",
      view: "source",
      backdrop: "checker",
      theme: localStorage.getItem("ming_layer_theme") || "system",
      source: {
        kind: "", // file | sample | drive
        name: "",
        drivePath: "",
        file: null,
        dataUrl: "",
        width: 0,
        height: 0
      },
      designLayers: DESIGN_TEMPLATES.slice(0, 6),
      designRawMode: false,
      riggingPreset: "standard-11",
      riggingLayers: RIGGING_PRESETS["standard-11"].slice(),
      boxes: [], // {id, label, x1, y1, x2, y2, color}
      selectedBoxId: null,
      result: null, // {history_id, source_url, composite_url, width, height, layers: [...]}
      layerStates: [], // {index, name, desc, imageUrl, imgObj, visible, opacity, ox, oy, coveragePct}
      selectedLayerIdx: 0,
      soloIdx: null,
      runningController: null,
      comparePct: 50,
      pendingDeleteId: null
    };

    const $ = (id) => document.getElementById(id);
    const announcer = $("live-announcer");
    function announce(msg) {
      announcer.textContent = "";
      setTimeout(() => { announcer.textContent = msg; }, 50);
    }

    /* ----- Theme handling (dark-mode guide) ----- */
    function applyTheme(theme) {
      state.theme = theme;
      localStorage.setItem("ming_layer_theme", theme);
      const root = document.documentElement;
      if (theme === "system") {
        root.removeAttribute("data-theme");
      } else {
        root.setAttribute("data-theme", theme);
      }
      const labels = { system: "主题: 跟随系统", light: "主题: 浅色", dark: "主题: 深色" };
      $("btn-theme").textContent = labels[theme] || labels.system;
    }

    $("btn-theme").addEventListener("click", () => {
      const next = state.theme === "system" ? "light" : state.theme === "light" ? "dark" : "system";
      applyTheme(next);
    });
    applyTheme(state.theme);

    /* ----- Dialog fallbacks (dialog guide) ----- */
    if (!("commandForElement" in HTMLButtonElement.prototype)) {
      document.addEventListener("click", (ev) => {
        const btn = ev.target.closest("button[commandfor]");
        if (!btn) return;
        const target = document.getElementById(btn.getAttribute("commandfor"));
        if (!target || typeof target.showModal !== "function") return;
        const cmd = btn.getAttribute("command");
        if (cmd === "show-modal" && !target.open) target.showModal();
        else if (cmd === "close" && target.open) target.close();
      });
    }

    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const outside = (e, dlg) => {
        const r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      for (const dlg of document.querySelectorAll('dialog[closedby="any"]')) {
        let pressedOutside = false;
        dlg.addEventListener("pointerdown", (e) => { pressedOutside = outside(e, dlg); });
        dlg.addEventListener("pointerup", (e) => {
          if (pressedOutside && outside(e, dlg)) dlg.close();
        });
      }
    }

    for (const dlg of document.querySelectorAll("dialog")) {
      dlg.addEventListener("close", () => {
        if (dlg.id === "delete-dialog" && dlg.returnValue === "confirm" && state.pendingDeleteId) {
          performDeleteHistory(state.pendingDeleteId);
        }
        state.pendingDeleteId = null;
        dlg.returnValue = "";
      });
    }

    /* ----- ARIA validation sync (validate-input-after-interaction guide) ----- */
    const flaggedFields = new WeakSet();
    const supportsUserInvalid = CSS.supports && CSS.supports("selector(:user-invalid)");
    const dirtyMap = new WeakMap();

    function linkError(el, shown) {
      const errId = el.dataset.error;
      if (!errId) return;
      const ids = (el.getAttribute("aria-describedby") || "").split(/\s+/).filter((id) => id && id !== errId);
      if (shown) ids.push(errId);
      if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
      else el.removeAttribute("aria-describedby");
    }

    function syncFieldValidity(el) {
      if (!el.matches || !el.matches("input, select, textarea") || !el.checkValidity) return;
      let invalid = false;
      if (supportsUserInvalid) {
        invalid = el.matches(":user-invalid");
      } else {
        const st = dirtyMap.get(el);
        invalid = Boolean(st && st.hasBlurred && st.hasInteracted && !el.validity.valid);
        el.classList.toggle("user-invalid-fallback", invalid);
      }
      if (invalid) {
        el.setAttribute("aria-invalid", "true");
        linkError(el, true);
        flaggedFields.add(el);
      } else if (flaggedFields.has(el) || el.getAttribute("aria-invalid") !== "true") {
        el.setAttribute("aria-invalid", "false");
        linkError(el, false);
        flaggedFields.delete(el);
      }
    }

    document.querySelectorAll("input, select, textarea").forEach((el) => syncFieldValidity(el));
    document.addEventListener("blur", (e) => {
      const st = dirtyMap.get(e.target) || { hasInteracted: false, hasBlurred: false };
      st.hasBlurred = true;
      dirtyMap.set(e.target, st);
      syncFieldValidity(e.target);
    }, true);
    document.addEventListener("input", (e) => {
      const st = dirtyMap.get(e.target) || { hasInteracted: false, hasBlurred: false };
      st.hasInteracted = true;
      dirtyMap.set(e.target, st);
      syncFieldValidity(e.target);
    });
    document.addEventListener("change", (e) => syncFieldValidity(e.target), true);

    /* ----- Mode & View Switchers ----- */
    function setMode(mode) {
      state.mode = mode;
      document.querySelectorAll(".seg-btn[data-mode]").forEach((btn) => {
        btn.setAttribute("aria-pressed", btn.dataset.mode === mode ? "true" : "false");
      });
      $("panel-design").hidden = mode !== "design";
      $("panel-rigging").hidden = mode !== "rigging";
      $("panel-bbox").hidden = mode !== "bbox";
      if (mode === "bbox" && state.source.dataUrl && state.view !== "source") {
        setView("source");
      }
      renderBboxOverlay();
    }

    function setView(view) {
      state.view = view;
      document.querySelectorAll(".seg-btn[data-view]").forEach((btn) => {
        btn.setAttribute("aria-selected", btn.dataset.view === view ? "true" : "false");
      });
      const hasSrc = Boolean(state.source.dataUrl);
      const hasResult = Boolean(state.result && state.layerStates.length);
      $("stage-empty").hidden = hasSrc || hasResult;
      $("view-source").hidden = !(hasSrc && view === "source");
      $("view-canvas").hidden = !(hasResult && view === "canvas");
      $("view-compare").hidden = !(hasSrc && hasResult && view === "compare");
      $("view-exploded").hidden = !(hasResult && view === "exploded");
      $("btn-reset-offsets").hidden = !(hasResult && view === "canvas");

      if (view === "canvas" && hasResult) {
        drawCompositor();
      } else if (view === "compare" && hasResult) {
        updateCompareCurtain();
      } else if (view === "exploded" && hasResult) {
        renderExplodedGrid();
      }
    }

    function setBackdrop(backdrop) {
      state.backdrop = backdrop;
      document.querySelectorAll(".seg-btn[data-backdrop]").forEach((btn) => {
        btn.setAttribute("aria-pressed", btn.dataset.backdrop === backdrop ? "true" : "false");
      });
      const cls = "backdrop-" + backdrop;
      for (const el of [$("view-source"), $("view-canvas"), $("view-compare"), $("lightbox-surface")]) {
        el.classList.remove("backdrop-checker", "backdrop-dark", "backdrop-white");
        el.classList.add(cls);
      }
      document.querySelectorAll(".layer-thumb-box, .exploded-thumb").forEach((el) => {
        el.classList.remove("backdrop-checker", "backdrop-dark", "backdrop-white");
        el.classList.add(cls);
      });
    }

    document.querySelectorAll(".seg-btn[data-mode]").forEach((b) => {
      b.addEventListener("click", () => setMode(b.dataset.mode));
    });
    document.querySelectorAll(".seg-btn[data-view]").forEach((b) => {
      b.addEventListener("click", () => setView(b.dataset.view));
    });
    document.querySelectorAll(".seg-btn[data-backdrop]").forEach((b) => {
      b.addEventListener("click", () => setBackdrop(b.dataset.backdrop));
    });

    /* ----- Design & Rigging Plan Editors ----- */
    function renderDesignPlanList() {
      const host = $("design-plan-list");
      const items = [];
      state.designLayers.forEach((txt, idx) => {
        const card = document.createElement("div");
        card.className = "plan-item";

        const head = document.createElement("div");
        head.className = "plan-item-head";
        const lbl = document.createElement("span");
        lbl.className = "plan-item-label";
        lbl.textContent = idx === state.designLayers.length - 1
          ? `Layer ${idx + 1} · 背景`
          : `Layer ${idx + 1} · 前景元素`;

        const tools = document.createElement("div");
        tools.className = "plan-item-tools";
        const up = document.createElement("button");
        up.type = "button";
        up.className = "btn-ghost btn-icon";
        up.textContent = "↑";
        up.disabled = idx === 0;
        up.title = "上移（更靠前）";
        up.addEventListener("click", () => {
          const tmp = state.designLayers[idx - 1];
          state.designLayers[idx - 1] = state.designLayers[idx];
          state.designLayers[idx] = tmp;
          renderDesignPlanList();
        });

        const dn = document.createElement("button");
        dn.type = "button";
        dn.className = "btn-ghost btn-icon";
        dn.textContent = "↓";
        dn.disabled = idx === state.designLayers.length - 1;
        dn.title = "下移（更靠后）";
        dn.addEventListener("click", () => {
          const tmp = state.designLayers[idx + 1];
          state.designLayers[idx + 1] = state.designLayers[idx];
          state.designLayers[idx] = tmp;
          renderDesignPlanList();
        });

        tools.append(up, dn);
        head.append(lbl, tools);

        const inp = document.createElement("input");
        inp.type = "text";
        inp.value = txt;
        inp.placeholder = idx === state.designLayers.length - 1
          ? "描述背景环境与地面投影..."
          : `描述第 ${idx + 1} 层元素（颜色、文字、位置）...`;
        inp.addEventListener("input", () => {
          state.designLayers[idx] = inp.value;
        });

        card.append(head, inp);
        items.push(card);
      });
      host.replaceChildren(...items);
      $("design-num-layers").value = String(state.designLayers.length);
    }

    $("design-num-layers").addEventListener("change", () => {
      const n = Math.max(2, Math.min(12, parseInt($("design-num-layers").value || "6", 10) || 6));
      $("design-num-layers").value = String(n);
      while (state.designLayers.length < n) {
        const bg = state.designLayers.pop();
        state.designLayers.push(`Foreground visual element ${state.designLayers.length + 1}.`);
        if (bg !== undefined) state.designLayers.push(bg);
      }
      if (state.designLayers.length > n) {
        const bg = state.designLayers[state.designLayers.length - 1];
        state.designLayers = state.designLayers.slice(0, n - 1).concat([bg]);
      }
      renderDesignPlanList();
    });

    $("btn-fill-design-template").addEventListener("click", () => {
      state.designLayers = DESIGN_TEMPLATES.slice(0, 6);
      renderDesignPlanList();
    });

    $("btn-design-raw-toggle").addEventListener("click", () => {
      state.designRawMode = !state.designRawMode;
      $("design-builder").hidden = state.designRawMode;
      $("design-raw-wrap").hidden = !state.designRawMode;
      $("btn-design-raw-toggle").textContent = state.designRawMode ? "可视化编辑" : "源码模式";
      if (state.designRawMode && !$("design-raw-prompt").value.trim()) {
        const n = state.designLayers.length;
        const lines = [
          `Decompose this image into ${n} layers with the following specifications:`,
          "",
          `Number of layers: ${n}`
        ];
        state.designLayers.forEach((d, i) => lines.push(`Layer ${i + 1}: ${d.trim() || "Visual element."}`));
        $("design-raw-prompt").value = lines.join("\n");
      }
    });

    function renderRiggingList() {
      const host = $("rigging-plan-list");
      const items = [];
      state.riggingLayers.forEach((txt, idx) => {
        const card = document.createElement("div");
        card.className = "plan-item";
        const head = document.createElement("div");
        head.className = "plan-item-head";
        const lbl = document.createElement("span");
        lbl.className = "plan-item-label";
        lbl.textContent = `Layer ${idx + 1}`;
        const tools = document.createElement("div");
        tools.className = "plan-item-tools";

        const up = document.createElement("button");
        up.type = "button";
        up.className = "btn-ghost btn-icon";
        up.textContent = "↑";
        up.disabled = idx === 0;
        up.addEventListener("click", () => {
          const tmp = state.riggingLayers[idx - 1];
          state.riggingLayers[idx - 1] = state.riggingLayers[idx];
          state.riggingLayers[idx] = tmp;
          renderRiggingList();
        });

        const dn = document.createElement("button");
        dn.type = "button";
        dn.className = "btn-ghost btn-icon";
        dn.textContent = "↓";
        dn.disabled = idx === state.riggingLayers.length - 1;
        dn.addEventListener("click", () => {
          const tmp = state.riggingLayers[idx + 1];
          state.riggingLayers[idx + 1] = state.riggingLayers[idx];
          state.riggingLayers[idx] = tmp;
          renderRiggingList();
        });

        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "btn-ghost btn-icon";
        rm.textContent = "✕";
        rm.disabled = state.riggingLayers.length <= 2;
        rm.addEventListener("click", () => {
          state.riggingLayers.splice(idx, 1);
          renderRiggingList();
        });

        tools.append(up, dn, rm);
        head.append(lbl, tools);

        const inp = document.createElement("input");
        inp.type = "text";
        inp.value = txt;
        inp.addEventListener("input", () => { state.riggingLayers[idx] = inp.value; });
        card.append(head, inp);
        items.push(card);
      });
      host.replaceChildren(...items);
    }

    $("rigging-preset").addEventListener("change", () => {
      const k = $("rigging-preset").value;
      state.riggingPreset = k;
      state.riggingLayers = (RIGGING_PRESETS[k] || RIGGING_PRESETS["standard-11"]).slice();
      renderRiggingList();
    });

    $("btn-rigging-add-layer").addEventListener("click", () => {
      if (state.riggingLayers.length >= 16) return;
      const bg = state.riggingLayers.pop();
      state.riggingLayers.push("Accessory or garment detail.");
      if (bg !== undefined) state.riggingLayers.push(bg);
      renderRiggingList();
    });

    $("btn-rigging-copy-sys").addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(RIGGING_VLM_TEMPLATE);
        setStatus("已复制 2D 角色拆层 VLM 提示词模板");
      } catch (_err) {
        setStatus("剪贴板写入受限");
      }
    });

    /* ----- BBox List & Stage Interactive Drawing ----- */
    function renderBboxList() {
      const host = $("bbox-list");
      if (!state.boxes.length) {
        const empty = document.createElement("div");
        empty.className = "section-sub";
        empty.textContent = "尚未创建框选区域，请在画布中按住左键拖出矩形。";
        host.replaceChildren(empty);
        return;
      }
      const nodes = [];
      state.boxes.forEach((box, idx) => {
        const card = document.createElement("div");
        card.className = "plan-item" + (box.id === state.selectedBoxId ? " active" : "");
        const head = document.createElement("div");
        head.className = "plan-item-head";

        const lbl = document.createElement("span");
        lbl.className = "plan-item-label";
        const dot = document.createElement("span");
        dot.className = "color-dot";
        dot.style.backgroundColor = box.color;
        const textSpan = document.createElement("span");
        textSpan.textContent = `Layer ${idx + 1}`;
        lbl.append(dot, textSpan);

        const tools = document.createElement("div");
        tools.className = "plan-item-tools";

        const up = document.createElement("button");
        up.type = "button";
        up.className = "btn-ghost btn-icon";
        up.textContent = "↑";
        up.disabled = idx === 0;
        up.addEventListener("click", () => {
          const tmp = state.boxes[idx - 1];
          state.boxes[idx - 1] = state.boxes[idx];
          state.boxes[idx] = tmp;
          renderBboxList();
          renderBboxOverlay();
        });

        const dn = document.createElement("button");
        dn.type = "button";
        dn.className = "btn-ghost btn-icon";
        dn.textContent = "↓";
        dn.disabled = idx === state.boxes.length - 1;
        dn.addEventListener("click", () => {
          const tmp = state.boxes[idx + 1];
          state.boxes[idx + 1] = state.boxes[idx];
          state.boxes[idx] = tmp;
          renderBboxList();
          renderBboxOverlay();
        });

        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "btn-ghost btn-icon";
        rm.textContent = "✕";
        rm.addEventListener("click", () => {
          state.boxes.splice(idx, 1);
          if (state.selectedBoxId === box.id) state.selectedBoxId = null;
          renderBboxList();
          renderBboxOverlay();
        });

        tools.append(up, dn, rm);
        head.append(lbl, tools);

        const inp = document.createElement("input");
        inp.type = "text";
        inp.value = box.label;
        inp.placeholder = "描述框内前景目标（例如: The cat figurine）";
        inp.addEventListener("focus", () => {
          state.selectedBoxId = box.id;
          renderBboxOverlay();
        });
        inp.addEventListener("input", () => {
          box.label = inp.value;
          renderBboxOverlay();
        });

        const coords = document.createElement("div");
        coords.className = "bbox-coords mono";
        coords.textContent = `bbox [${box.x1}, ${box.y1}, ${box.x2}, ${box.y2}]`;

        card.append(head, inp, coords);
        nodes.push(card);
      });
      host.replaceChildren(...nodes);
    }

    function renderBboxOverlay() {
      const overlay = $("bbox-overlay");
      if (!overlay) return;
      if (state.mode !== "bbox") {
        overlay.replaceChildren();
        overlay.style.cursor = "default";
        return;
      }
      overlay.style.cursor = "crosshair";
      const items = [];
      state.boxes.forEach((box, idx) => {
        const div = document.createElement("div");
        div.className = "bbox-rect" + (box.id === state.selectedBoxId ? " active" : "");
        div.style.left = (box.x1 / 10) + "%";
        div.style.top = (box.y1 / 10) + "%";
        div.style.width = ((box.x2 - box.x1) / 10) + "%";
        div.style.height = ((box.y2 - box.y1) / 10) + "%";
        div.style.borderColor = box.color;

        const tag = document.createElement("span");
        tag.className = "bbox-tag";
        tag.style.backgroundColor = box.color;
        tag.textContent = `L${idx + 1}: ${box.label || "目标"}`;
        div.appendChild(tag);

        div.addEventListener("pointerdown", (ev) => {
          ev.stopPropagation();
          state.selectedBoxId = box.id;
          renderBboxList();
          renderBboxOverlay();
        });
        items.push(div);
      });
      overlay.replaceChildren(...items);
    }

    (() => {
      const overlay = $("bbox-overlay");
      let drawing = false;
      let sx = 0, sy = 0;
      let draftEl = null;

      overlay.addEventListener("pointerdown", (ev) => {
        if (state.mode !== "bbox" || !state.source.dataUrl) return;
        const rect = overlay.getBoundingClientRect();
        if (rect.width < 10 || rect.height < 10) return;
        drawing = true;
        overlay.setPointerCapture(ev.pointerId);
        sx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
        sy = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
        draftEl = document.createElement("div");
        draftEl.className = "bbox-draft";
        draftEl.style.left = (sx * 100) + "%";
        draftEl.style.top = (sy * 100) + "%";
        draftEl.style.width = "0%";
        draftEl.style.height = "0%";
        overlay.appendChild(draftEl);
      });

      overlay.addEventListener("pointermove", (ev) => {
        if (!drawing || !draftEl) return;
        const rect = overlay.getBoundingClientRect();
        const cx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
        const cy = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
        const x1 = Math.min(sx, cx), x2 = Math.max(sx, cx);
        const y1 = Math.min(sy, cy), y2 = Math.max(sy, cy);
        draftEl.style.left = (x1 * 100) + "%";
        draftEl.style.top = (y1 * 100) + "%";
        draftEl.style.width = ((x2 - x1) * 100) + "%";
        draftEl.style.height = ((y2 - y1) * 100) + "%";
      });

      const finishDraw = (ev) => {
        if (!drawing) return;
        drawing = false;
        const rect = overlay.getBoundingClientRect();
        const cx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
        const cy = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
        if (draftEl) draftEl.remove();
        draftEl = null;

        const x1 = Math.round(Math.min(sx, cx) * 999);
        const y1 = Math.round(Math.min(sy, cy) * 999);
        const x2 = Math.round(Math.max(sx, cx) * 999);
        const y2 = Math.round(Math.max(sy, cy) * 999);
        if (x2 - x1 < 12 || y2 - y1 < 12) return;

        const id = "b_" + Date.now() + "_" + state.boxes.length;
        const color = BBOX_COLORS[state.boxes.length % BBOX_COLORS.length];
        state.boxes.push({
          id,
          label: `Foreground object ${state.boxes.length + 1}`,
          x1, y1, x2, y2,
          color
        });
        state.selectedBoxId = id;
        renderBboxList();
        renderBboxOverlay();
      };

      overlay.addEventListener("pointerup", finishDraw);
      overlay.addEventListener("pointercancel", finishDraw);
    })();

    $("btn-bbox-clear").addEventListener("click", () => {
      state.boxes = [];
      state.selectedBoxId = null;
      renderBboxList();
      renderBboxOverlay();
    });

    /* ----- Resolution Computation ----- */
    function snapSize16(w, h, bucket) {
      if (!w || !h) return [bucket, bucket];
      const scale = bucket / Math.max(w, h);
      const nw = Math.max(256, Math.min(1536, Math.round((w * scale) / 16) * 16));
      const nh = Math.max(256, Math.min(1536, Math.round((h * scale) / 16) * 16));
      return [nw, nh];
    }

    function updateSummaryLabel() {
      const bucket = parseInt($("param-resolution").value || "512", 10);
      const steps = parseInt($("param-steps").value || "12", 10);
      const cfg = parseFloat($("param-cfg").value || "2.0").toFixed(1);
      $("summary-params").textContent = `${bucket} · ${steps}步 · CFG ${cfg}`;
      if (state.source.width && state.source.height) {
        const [ww, wh] = snapSize16(state.source.width, state.source.height, bucket);
        $("work-size-label").textContent = `工作尺寸: ${ww} × ${wh}`;
      }
    }

    $("param-resolution").addEventListener("change", updateSummaryLabel);
    $("param-steps").addEventListener("input", updateSummaryLabel);
    $("param-cfg").addEventListener("input", updateSummaryLabel);
    $("btn-rand-seed").addEventListener("click", () => {
      $("param-seed").value = String(Math.floor(Math.random() * 1000000));
    });

    /* ----- Image Loading (Upload / Paste / Sample / Drive) ----- */
    function setSourceImage({ kind, name, drivePath = "", file = null, dataUrl }) {
      const img = new Image();
      img.onload = () => {
        state.source = {
          kind,
          name,
          drivePath,
          file,
          dataUrl,
          width: img.naturalWidth,
          height: img.naturalHeight
        };
        $("source-img").src = dataUrl;
        $("compare-orig").src = dataUrl;
        $("source-dim-label").textContent = `${img.naturalWidth} × ${img.naturalHeight}`;
        $("source-name-label").textContent = name;
        updateSummaryLabel();
        setView("source");
        renderBboxOverlay();
        setStatus(`已加载图像: ${name}`);
      };
      img.src = dataUrl;
    }

    function handleFile(file) {
      if (!file || !file.type.startsWith("image/")) {
        setStatus("请选择有效的图像文件", true);
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        setSourceImage({ kind: "file", name: file.name, file, dataUrl: reader.result });
      };
      reader.readAsDataURL(file);
    }

    const dropzone = $("dropzone");
    dropzone.addEventListener("click", () => $("file-input").click());
    dropzone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        $("file-input").click();
      }
    });
    $("file-input").addEventListener("change", (e) => {
      if (e.target.files && e.target.files[0]) handleFile(e.target.files[0]);
      e.target.value = "";
    });
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) handleFile(e.dataTransfer.files[0]);
    });
    document.addEventListener("paste", (e) => {
      const items = e.clipboardData ? e.clipboardData.items : [];
      for (const item of items) {
        if (item.type && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) handleFile(f);
          break;
        }
      }
    });

    async function loadSampleImage() {
      setStatus("正在加载示例海报...");
      try {
        const res = await fetch("/api/sample");
        if (!res.ok) throw new Error("示例加载失败");
        const blob = await res.blob();
        const dataUrl = await new Promise((resolve) => {
          const r = new FileReader();
          r.onload = () => resolve(r.result);
          r.readAsDataURL(blob);
        });
        setSourceImage({ kind: "sample", name: "specimen_poster.png", dataUrl });
        if (state.mode === "bbox" && !state.boxes.length) {
          state.boxes = [
            { id: "sample_1", label: "Header banner typography", x1: 110, y1: 75, x2: 890, y2: 240, color: BBOX_COLORS[0] },
            { id: "sample_2", label: "Central geometric emblem", x1: 280, y1: 310, x2: 720, y2: 740, color: BBOX_COLORS[1] }
          ];
          renderBboxList();
          renderBboxOverlay();
        }
      } catch (err) {
        setStatus(err.message || "示例加载失败", true);
      }
    }

    $("btn-load-sample").addEventListener("click", loadSampleImage);
    $("btn-empty-sample").addEventListener("click", loadSampleImage);

    /* ----- Drive Picker ----- */
    async function loadDriveDir(relPath = "") {
      $("drive-status").textContent = "正在读取 Drive 目录...";
      try {
        const res = await fetch("/api/drive-list", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: relPath })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Drive 读取失败");
        $("drive-path-input").value = data.path || "";
        $("drive-status").textContent = data.path ? `当前目录: MyDrive/${data.path}` : "当前目录: MyDrive 根目录";
        const rows = [];
        if (data.path) {
          const upTr = document.createElement("tr");
          const upTd = document.createElement("td");
          upTd.colSpan = 2;
          const upBtn = document.createElement("button");
          upBtn.type = "button";
          upBtn.textContent = ".. 返回上级目录";
          upBtn.addEventListener("click", () => {
            const parts = data.path.split("/").filter(Boolean);
            parts.pop();
            loadDriveDir(parts.join("/"));
          });
          upTd.appendChild(upBtn);
          upTr.appendChild(upTd);
          rows.push(upTr);
        }
        for (const ent of data.entries || []) {
          const tr = document.createElement("tr");
          const tdName = document.createElement("td");
          tdName.textContent = ent.is_dir ? `[目录] ${ent.name}` : ent.name;
          const tdAct = document.createElement("td");
          tdAct.style.textAlign = "right";
          const btn = document.createElement("button");
          btn.type = "button";
          btn.textContent = ent.is_dir ? "打开" : `载入 (${ent.size_kb} KB)`;
          btn.addEventListener("click", () => {
            if (ent.is_dir) {
              loadDriveDir(ent.rel_path);
            } else {
              setSourceImage({
                kind: "drive",
                name: ent.name,
                drivePath: "drive://" + ent.rel_path,
                dataUrl: "/api/drive-preview?path=" + encodeURIComponent(ent.rel_path)
              });
              $("drive-dialog").close();
            }
          });
          tdAct.appendChild(btn);
          tr.append(tdName, tdAct);
          rows.push(tr);
        }
        if (!rows.length) {
          const tr = document.createElement("tr");
          const td = document.createElement("td");
          td.colSpan = 2;
          td.textContent = "目录中没有受支持的图像文件。";
          tr.appendChild(td);
          rows.push(tr);
        }
        $("drive-tbody").replaceChildren(...rows);
      } catch (err) {
        $("drive-status").textContent = err.message || "无法读取 Google Drive";
        $("drive-tbody").replaceChildren();
      }
    }

    $("btn-open-drive").addEventListener("click", () => loadDriveDir($("drive-path-input").value));
    $("btn-drive-go").addEventListener("click", () => loadDriveDir($("drive-path-input").value));

    /* ----- Decompose Execution (SSE) ----- */
    function setStatus(msg, isError = false, pct = null) {
      $("status-msg").textContent = msg;
      $("status-msg").style.color = isError ? "var(--danger)" : "";
      if (pct !== null) {
        $("progress-fill").style.width = Math.max(0, Math.min(100, pct)) + "%";
      }
    }

    function buildDecomposePayload() {
      const resolution = parseInt($("param-resolution").value || "512", 10);
      const steps = parseInt($("param-steps").value || "12", 10);
      const cfg = parseFloat($("param-cfg").value || "2.0");
      const seed = parseInt($("param-seed").value || "42", 10);
      const saveToDrive = $("param-save-drive").checked;

      const payload = {
        mode: state.mode,
        resolution,
        steps,
        cfg,
        seed,
        save_to_drive: saveToDrive,
        filename: state.source.name || "input.png"
      };

      if (state.source.kind === "sample") {
        payload.use_sample = true;
      } else if (state.source.kind === "drive") {
        payload.drive_path = state.source.drivePath;
      } else if (state.source.dataUrl) {
        payload.image = state.source.dataUrl;
      }

      if (state.mode === "design") {
        if (state.designRawMode) {
          payload.prompt = $("design-raw-prompt").value;
        } else {
          payload.layer_specs = state.designLayers.map((s) => s.trim() || "Visual design element.");
          payload.num_layers = state.designLayers.length;
        }
      } else if (state.mode === "rigging") {
        payload.rigging_preset = state.riggingPreset;
        payload.layer_specs = state.riggingLayers.map((s) => s.trim() || "Character part.");
        payload.num_layers = state.riggingLayers.length;
      } else if (state.mode === "bbox") {
        if (!state.boxes.length) {
          throw new Error("请先在画布上框选至少 1 个前景目标");
        }
        payload.boxes = state.boxes.map((b) => ({
          x1: b.x1, y1: b.y1, x2: b.x2, y2: b.y2,
          label: b.label.trim() || "foreground object"
        }));
        payload.background_desc = $("bbox-bg-desc").value.trim() || "The remaining background.";
        payload.num_layers = payload.boxes.length + 1;
      }
      return payload;
    }

    async function runDecomposition() {
      if (!state.source.dataUrl) {
        setStatus("请先上传图像或点击“加载示例”", true);
        announce("请先加载输入图像");
        return;
      }
      const invalidEls = Array.from(document.querySelectorAll("input, select, textarea")).filter((el) => el.checkValidity && !el.checkValidity());
      if (invalidEls.length) {
        invalidEls.forEach(syncFieldValidity);
        invalidEls[0].focus();
        setStatus("请检查标红的参数字段", true);
        return;
      }

      let payload;
      try {
        payload = buildDecomposePayload();
      } catch (err) {
        setStatus(err.message, true);
        return;
      }

      if (state.runningController) state.runningController.abort();
      const ctrl = new AbortController();
      state.runningController = ctrl;
      $("btn-run").disabled = true;
      $("btn-cancel-run").hidden = false;
      setStatus("正在提交拆层任务至 Ming-Image...", false, 10);

      try {
        const res = await fetch("/api/decompose/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
          signal: ctrl.signal
        });
        if (!res.ok) {
          let errMsg = `请求失败 (HTTP ${res.status})`;
          try {
            const j = await res.json();
            if (j.error) errMsg = j.error;
          } catch (_e) {}
          throw new Error(errMsg);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buf = "";
        let curEvent = "message";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          let idx;
          while ((idx = buf.indexOf("\n\n")) !== -1) {
            const rawBlock = buf.slice(0, idx);
            buf = buf.slice(idx + 2);
            let dataStr = "";
            for (const line of rawBlock.split("\n")) {
              if (line.startsWith("event:")) curEvent = line.slice(6).trim();
              else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
            }
            if (!dataStr) continue;
            const evData = JSON.parse(dataStr);
            if (curEvent === "start") {
              setStatus(`正在准备 ${evData.width}×${evData.height} · ${evData.num_layers} 层拆解...`, false, 18);
            } else if (curEvent === "stage") {
              setStatus(evData.message || "模型推理中...", false, evData.progress || 45);
            } else if (curEvent === "heartbeat") {
              setStatus(`DiT 多帧去噪与 RGBA 解码中 · ${evData.elapsed_s}s`, false, Math.min(90, 35 + evData.elapsed_s * 1.5));
            } else if (curEvent === "done") {
              await loadDecompositionResult(evData);
              setStatus(`拆层完成 · ${evData.layers.length} 个透明图层 · ${evData.elapsed_ms} ms`, false, 100);
              announce(`已完成 ${evData.layers.length} 个透明图层拆解`);
            } else if (curEvent === "error") {
              throw new Error(evData.error || "拆层失败");
            }
            curEvent = "message";
          }
        }
      } catch (err) {
        if (err.name === "AbortError") {
          setStatus("已取消拆层任务", false, 0);
        } else {
          setStatus(err.message || "拆层发生错误", true, 0);
        }
      } finally {
        state.runningController = null;
        $("btn-run").disabled = false;
        $("btn-cancel-run").hidden = true;
      }
    }

    $("btn-run").addEventListener("click", runDecomposition);
    $("btn-cancel-run").addEventListener("click", () => {
      if (state.runningController) state.runningController.abort();
    });

    /* ----- Load Result & Layer Stack Management ----- */
    function loadImageElement(url) {
      return new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = () => reject(new Error("图层图像加载失败"));
        img.src = url;
      });
    }

    async function loadDecompositionResult(result) {
      state.result = result;
      state.soloIdx = null;
      if (result.source_url && (!state.source.dataUrl || result.from_history)) {
        const srcImg = await loadImageElement(result.source_url);
        state.source = {
          kind: "history",
          name: result.filename || "history.png",
          drivePath: "",
          file: null,
          dataUrl: result.source_url,
          width: srcImg.naturalWidth,
          height: srcImg.naturalHeight
        };
        $("source-img").src = result.source_url;
        $("compare-orig").src = result.source_url;
        $("source-dim-label").textContent = `${srcImg.naturalWidth} × ${srcImg.naturalHeight}`;
        $("source-name-label").textContent = result.filename || result.history_id;
      }

      const loadedLayers = [];
      for (let i = 0; i < (result.layers || []).length; i++) {
        const meta = result.layers[i];
        const imgObj = await loadImageElement(meta.url);
        loadedLayers.push({
          index: meta.index,
          name: meta.name || `Layer ${meta.index}`,
          desc: meta.description || "",
          imageUrl: meta.url,
          imgObj,
          visible: true,
          opacity: 1,
          ox: 0,
          oy: 0,
          coveragePct: meta.coverage_pct !== undefined ? meta.coverage_pct : 100
        });
      }
      state.layerStates = loadedLayers;
      state.selectedLayerIdx = 0;

      if (result.composite_url) {
        $("compare-base").src = result.composite_url;
      }

      $("btn-show-all-layers").hidden = false;
      $("btn-export-psd").disabled = !result.history_id;
      $("btn-export-zip").disabled = !result.history_id;
      $("btn-export-canvas").disabled = !loadedLayers.length;
      $("layers-summary").textContent = `${loadedLayers.length} 个独立 RGBA 图层 (${result.width} × ${result.height})`;

      renderLayersList();
      setView("canvas");
      drawCompositor();
    }

    function renderLayersList() {
      const host = $("layers-list");
      const nodes = [];
      const anySolo = state.soloIdx !== null;
      state.layerStates.forEach((layer, arrIdx) => {
        const isShown = anySolo ? (layer.index === state.soloIdx) : layer.visible;
        const row = document.createElement("div");
        row.className = "layer-row"
          + (arrIdx === state.selectedLayerIdx ? " selected" : "")
          + (isShown ? "" : " hidden-layer");

        const thumbBox = document.createElement("div");
        thumbBox.className = "layer-thumb-box backdrop-" + state.backdrop;
        const thumbImg = document.createElement("img");
        thumbImg.src = layer.imageUrl;
        thumbImg.alt = layer.name;
        thumbBox.appendChild(thumbImg);
        thumbBox.addEventListener("click", () => {
          openLightbox(layer.name, layer.imageUrl);
        });

        const body = document.createElement("div");
        body.className = "layer-body";

        const titleLine = document.createElement("div");
        titleLine.className = "layer-title-line";
        const nameEl = document.createElement("span");
        nameEl.className = "layer-name";
        nameEl.textContent = layer.desc ? `${layer.name} · ${layer.desc}` : layer.name;
        nameEl.title = layer.desc || layer.name;
        const covEl = document.createElement("span");
        covEl.className = "section-sub tabular";
        covEl.textContent = `${layer.coveragePct}%`;
        titleLine.append(nameEl, covEl);

        const controls = document.createElement("div");
        controls.className = "layer-controls";

        const visBtn = document.createElement("button");
        visBtn.type = "button";
        visBtn.className = "btn-ghost btn-icon";
        visBtn.textContent = isShown ? "显" : "隐";
        visBtn.title = isShown ? "隐藏图层" : "显示图层";
        visBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          state.soloIdx = null;
          layer.visible = !layer.visible;
          renderLayersList();
          drawCompositor();
        });

        const soloBtn = document.createElement("button");
        soloBtn.type = "button";
        soloBtn.className = "btn-ghost btn-icon";
        soloBtn.textContent = state.soloIdx === layer.index ? "全" : "独";
        soloBtn.title = "仅查看此图层";
        soloBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          state.soloIdx = state.soloIdx === layer.index ? null : layer.index;
          renderLayersList();
          drawCompositor();
        });

        const upBtn = document.createElement("button");
        upBtn.type = "button";
        upBtn.className = "btn-ghost btn-icon";
        upBtn.textContent = "↑";
        upBtn.disabled = arrIdx === 0;
        upBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          const tmp = state.layerStates[arrIdx - 1];
          state.layerStates[arrIdx - 1] = state.layerStates[arrIdx];
          state.layerStates[arrIdx] = tmp;
          state.selectedLayerIdx = arrIdx - 1;
          renderLayersList();
          drawCompositor();
        });

        const dnBtn = document.createElement("button");
        dnBtn.type = "button";
        dnBtn.className = "btn-ghost btn-icon";
        dnBtn.textContent = "↓";
        dnBtn.disabled = arrIdx === state.layerStates.length - 1;
        dnBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          const tmp = state.layerStates[arrIdx + 1];
          state.layerStates[arrIdx + 1] = state.layerStates[arrIdx];
          state.layerStates[arrIdx] = tmp;
          state.selectedLayerIdx = arrIdx + 1;
          renderLayersList();
          drawCompositor();
        });

        const slider = document.createElement("input");
        slider.type = "range";
        slider.className = "opacity-slider";
        slider.min = "0";
        slider.max = "100";
        slider.value = String(Math.round(layer.opacity * 100));
        slider.setAttribute("aria-label", `${layer.name} 不透明度`);
        slider.addEventListener("input", () => {
          layer.opacity = parseInt(slider.value, 10) / 100;
          drawCompositor();
        });

        controls.append(visBtn, soloBtn, upBtn, dnBtn, slider);
        body.append(titleLine, controls);
        row.append(thumbBox, body);
        row.addEventListener("click", () => {
          state.selectedLayerIdx = arrIdx;
          renderLayersList();
        });
        nodes.push(row);
      });
      host.replaceChildren(...nodes);
    }

    $("btn-show-all-layers").addEventListener("click", () => {
      state.soloIdx = null;
      for (const l of state.layerStates) l.visible = true;
      renderLayersList();
      drawCompositor();
    });

    $("btn-reset-offsets").addEventListener("click", () => {
      for (const l of state.layerStates) { l.ox = 0; l.oy = 0; }
      drawCompositor();
      setStatus("已重置所有图层画布偏移");
    });

    /* ----- Live Interactive Canvas Compositor ----- */
    function drawCompositor() {
      const canvas = $("comp-canvas");
      if (!state.result || !state.layerStates.length) return;
      const w = state.result.width || 512;
      const h = state.result.height || 512;
      if (canvas.width !== w) canvas.width = w;
      if (canvas.height !== h) canvas.height = h;
      const ctx = canvas.getContext("2d");
      ctx.clearRect(0, 0, w, h);

      const anySolo = state.soloIdx !== null;
      // Render back-to-front (last element in list is background)
      for (let i = state.layerStates.length - 1; i >= 0; i--) {
        const l = state.layerStates[i];
        const isShown = anySolo ? (l.index === state.soloIdx) : l.visible;
        if (!isShown || !l.imgObj || l.opacity <= 0) continue;
        ctx.save();
        ctx.globalAlpha = l.opacity;
        ctx.drawImage(l.imgObj, l.ox, l.oy, w, h);
        ctx.restore();
      }
    }

    (() => {
      const canvas = $("comp-canvas");
      let dragLayer = null;
      let startClientX = 0, startClientY = 0;
      let startOx = 0, startOy = 0;

      function hitTestLayer(canvasX, canvasY) {
        const w = canvas.width;
        const h = canvas.height;
        const probe = document.createElement("canvas");
        probe.width = 1;
        probe.height = 1;
        const pctx = probe.getContext("2d");
        const anySolo = state.soloIdx !== null;
        for (let i = 0; i < state.layerStates.length; i++) {
          const l = state.layerStates[i];
          const isShown = anySolo ? (l.index === state.soloIdx) : l.visible;
          if (!isShown || !l.imgObj) continue;
          pctx.clearRect(0, 0, 1, 1);
          pctx.drawImage(l.imgObj, l.ox - canvasX, l.oy - canvasY, w, h);
          const alpha = pctx.getImageData(0, 0, 1, 1).data[3];
          if (alpha > 16) return i;
        }
        return state.selectedLayerIdx;
      }

      canvas.addEventListener("pointerdown", (ev) => {
        if (!state.layerStates.length) return;
        const rect = canvas.getBoundingClientRect();
        const cx = ((ev.clientX - rect.left) / rect.width) * canvas.width;
        const cy = ((ev.clientY - rect.top) / rect.height) * canvas.height;
        const hitIdx = hitTestLayer(cx, cy);
        if (hitIdx < 0 || hitIdx >= state.layerStates.length) return;
        state.selectedLayerIdx = hitIdx;
        dragLayer = state.layerStates[hitIdx];
        startClientX = ev.clientX;
        startClientY = ev.clientY;
        startOx = dragLayer.ox;
        startOy = dragLayer.oy;
        canvas.classList.add("dragging");
        canvas.setPointerCapture(ev.pointerId);
        renderLayersList();
      });

      canvas.addEventListener("pointermove", (ev) => {
        if (!dragLayer) return;
        const rect = canvas.getBoundingClientRect();
        const scaleX = canvas.width / Math.max(1, rect.width);
        const scaleY = canvas.height / Math.max(1, rect.height);
        dragLayer.ox = Math.round(startOx + (ev.clientX - startClientX) * scaleX);
        dragLayer.oy = Math.round(startOy + (ev.clientY - startClientY) * scaleY);
        drawCompositor();
      });

      const stopDrag = () => {
        if (!dragLayer) return;
        dragLayer = null;
        canvas.classList.remove("dragging");
      };
      canvas.addEventListener("pointerup", stopDrag);
      canvas.addEventListener("pointercancel", stopDrag);
    })();

    /* ----- Before/After Compare Curtain ----- */
    function updateCompareCurtain() {
      const pct = Math.max(0, Math.min(100, state.comparePct));
      $("compare-top").style.clipPath = `inset(0 ${100 - pct}% 0 0)`;
      $("compare-divider").style.left = pct + "%";
      $("compare-divider").setAttribute("aria-valuenow", String(Math.round(pct)));
    }

    (() => {
      const wrap = $("compare-wrap");
      const divider = $("compare-divider");
      let sliding = false;
      const updateFromEv = (ev) => {
        const rect = wrap.getBoundingClientRect();
        if (rect.width < 10) return;
        state.comparePct = ((ev.clientX - rect.left) / rect.width) * 100;
        updateCompareCurtain();
      };
      wrap.addEventListener("pointerdown", (ev) => {
        sliding = true;
        wrap.setPointerCapture(ev.pointerId);
        updateFromEv(ev);
      });
      wrap.addEventListener("pointermove", (ev) => { if (sliding) updateFromEv(ev); });
      wrap.addEventListener("pointerup", () => { sliding = false; });
      wrap.addEventListener("pointercancel", () => { sliding = false; });
      divider.addEventListener("keydown", (ev) => {
        if (ev.key === "ArrowLeft") { state.comparePct -= 4; updateCompareCurtain(); }
        else if (ev.key === "ArrowRight") { state.comparePct += 4; updateCompareCurtain(); }
      });
    })();

    /* ----- Exploded Grid & Lightbox ----- */
    function renderExplodedGrid() {
      const grid = $("view-exploded");
      const cards = [];
      for (const layer of state.layerStates) {
        const card = document.createElement("div");
        card.className = "exploded-card";
        const thumb = document.createElement("div");
        thumb.className = "exploded-thumb backdrop-" + state.backdrop;
        const img = document.createElement("img");
        img.src = layer.imageUrl;
        img.alt = layer.name;
        thumb.appendChild(img);
        thumb.addEventListener("click", () => openLightbox(layer.name, layer.imageUrl));

        const meta = document.createElement("div");
        meta.className = "exploded-meta";
        const title = document.createElement("div");
        title.className = "exploded-title";
        title.textContent = layer.name;
        const desc = document.createElement("div");
        desc.className = "exploded-desc";
        desc.textContent = layer.desc || "透明 RGBA 图层";

        const foot = document.createElement("div");
        foot.className = "exploded-foot";
        const cov = document.createElement("span");
        cov.className = "tabular";
        cov.textContent = `覆盖率 ${layer.coveragePct}%`;
        const dl = document.createElement("button");
        dl.type = "button";
        dl.textContent = "下载 PNG";
        dl.addEventListener("click", () => triggerDownloadUrl(layer.imageUrl, `layer_${layer.index}.png`));
        foot.append(cov, dl);

        meta.append(title, desc, foot);
        card.append(thumb, meta);
        cards.push(card);
      }
      grid.replaceChildren(...cards);
    }

    function openLightbox(title, url) {
      $("lightbox-title").textContent = title;
      $("lightbox-img").src = url;
      $("btn-lightbox-download").onclick = () => triggerDownloadUrl(url, title.replace(/\s+/g, "_") + ".png");
      $("lightbox-dialog").showModal();
    }

    function triggerDownloadUrl(url, filename) {
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }

    $("btn-export-psd").addEventListener("click", () => {
      if (!state.result) return;
      triggerDownloadUrl(`/api/history/${state.result.history_id}/export.psd`, `${state.result.history_id}_layers.psd`);
    });

    $("btn-export-zip").addEventListener("click", () => {
      if (!state.result) return;
      triggerDownloadUrl(`/api/history/${state.result.history_id}/export.zip`, `${state.result.history_id}_layers.zip`);
    });

    $("btn-export-canvas").addEventListener("click", () => {
      drawCompositor();
      $("comp-canvas").toBlob((blob) => {
        if (!blob) return;
        const url = URL.createObjectURL(blob);
        triggerDownloadUrl(url, `${state.result ? state.result.history_id : "ming"}_composited.png`);
        setTimeout(() => URL.revokeObjectURL(url), 4000);
      }, "image/png");
    });

    /* ----- History Modal ----- */
    async function loadHistoryList() {
      $("history-status").textContent = "正在加载历史记录...";
      try {
        const res = await fetch("/api/history");
        const data = await res.json();
        const items = data.items || [];
        $("history-status").textContent = items.length ? `共 ${items.length} 条记录` : "暂无拆层历史记录";
        const rows = [];
        for (const item of items) {
          const tr = document.createElement("tr");
          const tdInfo = document.createElement("td");
          tdInfo.textContent = `${item.filename || item.id} · ${item.mode} · ${item.num_layers} 层 · ${item.width}×${item.height}`;
          const tdAct = document.createElement("td");
          tdAct.style.textAlign = "right";
          tdAct.style.display = "flex";
          tdAct.style.justifyContent = "flex-end";
          tdAct.style.gap = "6px";

          const btnOpen = document.createElement("button");
          btnOpen.type = "button";
          btnOpen.textContent = "载入";
          btnOpen.addEventListener("click", async () => {
            const detailRes = await fetch(`/api/history/${item.id}`);
            if (detailRes.ok) {
              const detail = await detailRes.json();
              detail.from_history = true;
              await loadDecompositionResult(detail);
              $("history-dialog").close();
            }
          });

          const btnDel = document.createElement("button");
          btnDel.type = "button";
          btnDel.textContent = "删除";
          btnDel.addEventListener("click", () => {
            state.pendingDeleteId = item.id;
            $("delete-dialog-desc").textContent = `确认删除记录 ${item.filename || item.id}（${item.num_layers} 层）？此操作无法撤销。`;
            $("delete-dialog").showModal();
          });

          tdAct.append(btnOpen, btnDel);
          tr.append(tdInfo, tdAct);
          rows.push(tr);
        }
        $("history-tbody").replaceChildren(...rows);
      } catch (_err) {
        $("history-status").textContent = "历史记录加载失败";
      }
    }

    async function performDeleteHistory(hid) {
      try {
        const res = await fetch(`/api/history/${hid}`, { method: "DELETE" });
        if (res.ok) {
          await loadHistoryList();
          setStatus("已删除历史记录");
        }
      } catch (_err) {
        setStatus("删除历史记录失败", true);
      }
    }

    $("btn-history").addEventListener("click", loadHistoryList);
    $("btn-history-refresh").addEventListener("click", loadHistoryList);

    /* ----- Initial Render ----- */
    $("status-model").textContent = MODEL_REPO;
    renderDesignPlanList();
    renderRiggingList();
    renderBboxList();
    updateSummaryLabel();
  })();
  </script>
</body>
</html>
"""


def render_ming_layer_ui(
    nonce: str,
    model_repo: str = "inclusionAI/Ming-Image-0.2-Design-Layer",
) -> str:
    """Render the Ming Layer Studio HTML with per-request CSP nonce."""
    return (
        HTML_TEMPLATE.replace("__NONCE__", nonce).replace(
            "__MODEL_REPO_JSON__", json.dumps(model_repo, ensure_ascii=False)
        )
    )
