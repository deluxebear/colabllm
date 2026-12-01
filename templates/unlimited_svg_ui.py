"""Self-contained Unlimited-SVG Studio Web UI (Architectural Drafting Table design)."""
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
  <title>Unlimited SVG Works</title>
  <style nonce="__NONCE__">
    :root {
      --bg-light: #f3f5f7;
      --bg-dark: #0b1017;
      --surface-light: #ffffff;
      --surface-dark: #121923;
      --surface-2-light: #eaedf1;
      --surface-2-dark: #192331;
      --text-light: #101720;
      --text-dark: #edf2f8;
      --muted-light: #4b5869;
      --muted-dark: #9aa8bc;
      --border-light: #d5dce4;
      --border-dark: #273244;
      --accent-light: #1652f0;
      --accent-hover-light: #0e40c8;
      --accent-dark: #5b9bff;
      --accent-hover-dark: #7eb2ff;
      --accent-text-light: #ffffff;
      --accent-text-dark: #06132b;
      --ok-light: #157a47;
      --ok-dark: #5ee09a;
      --ok-bg-light: #e9f8ef;
      --ok-bg-dark: #102a1d;
      --warn-light: #a85d00;
      --warn-dark: #f5b942;
      --warn-bg-light: #fef5e7;
      --warn-bg-dark: #2f220d;
      --danger-light: #b91c1c;
      --danger-dark: #f87171;
      --danger-bg-light: #fdeeee;
      --danger-bg-dark: #341316;
      --grid-line-light: rgba(16, 23, 32, 0.055);
      --grid-line-dark: rgba(237, 242, 248, 0.06);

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
      --grid-line: var(--grid-line-light);

      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans CJK SC", sans-serif;
      --font-mono: ui-monospace, "JetBrains Mono", "SFMono-Regular", Menlo, Consolas, monospace;
      --text-heading: 1.0625rem;
      --text-body: 0.9375rem;
      --text-sm: 0.8125rem;
      --ease-out: cubic-bezier(0.22, 1, 0.36, 1);

      --split-pct: 50%;
      --zoom-scale: 1;
      --pan-x: 0px;
      --pan-y: 0px;
      --cursor-x: 0px;
      --cursor-y: 0px;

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
        --grid-line: var(--grid-line-dark);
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
      --grid-line: var(--grid-line-light);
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
      --grid-line: var(--grid-line-dark);
    }

    *, *::before, *::after {
      box-sizing: border-box;
    }

    html, body {
      height: 100%;
      margin: 0;
    }

    body {
      font-family: var(--font-sans);
      font-size: var(--text-body);
      line-height: 1.5;
      background: var(--bg);
      color: var(--text);
      font-variant-numeric: tabular-nums;
      -webkit-font-smoothing: antialiased;
    }

    button, input, select {
      font: inherit;
      color: inherit;
    }

    [hidden] {
      display: none !important;
    }

    .sr-only {
      position: absolute;
      width: 1px;
      height: 1px;
      margin: -1px;
      padding: 0;
      overflow: hidden;
      clip-path: inset(50%);
      white-space: nowrap;
      border: 0;
    }

    .app-shell {
      display: grid;
      grid-template-rows: auto 1fr;
      height: 100dvh;
      min-height: 600px;
      overflow: hidden;
    }

    /* Single-line compact drafting header */
    .top-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      padding: 0.625rem 1.25rem;
      background: var(--surface);
      border-block-end: 1px solid var(--border);
      min-height: 54px;
    }

    .brand-group {
      display: flex;
      align-items: center;
      gap: 0.75rem;
      min-width: 0;
    }

    .brand-mark {
      width: 26px;
      height: 26px;
      flex: 0 0 auto;
      color: var(--accent);
    }

    .brand-title {
      margin: 0;
      font-size: 1.2rem;
      font-weight: 700;
      letter-spacing: -0.025em;
      line-height: 1.15;
      white-space: nowrap;
    }

    .brand-sep {
      width: 1px;
      height: 16px;
      background: var(--border);
      flex: 0 0 auto;
    }

    .status-line {
      margin: 0;
      font-size: var(--text-sm);
      color: var(--muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .status-line[data-state="ok"] {
      color: var(--ok);
    }

    .status-line[data-state="busy"] {
      color: var(--accent);
    }

    .status-line[data-state="warn"] {
      color: var(--warn);
    }

    .status-line[data-state="error"] {
      color: var(--danger);
    }

    .header-controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.5rem 0.75rem;
      min-width: 0;
      max-width: 100%;
    }

    /* Connected segmented controls (non-button clusters) */
    .seg-group {
      display: inline-flex;
      align-items: center;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 2px;
      gap: 2px;
    }

    .seg-btn {
      appearance: none;
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: var(--text-sm);
      font-weight: 500;
      padding: 0.3rem 0.65rem;
      border-radius: 4px;
      cursor: pointer;
      white-space: nowrap;
      transition: background-color 160ms var(--ease-out), color 160ms var(--ease-out);
    }

    .seg-btn:hover {
      color: var(--text);
    }

    .seg-btn[aria-pressed="true"],
    .seg-btn[aria-selected="true"] {
      background: var(--surface);
      color: var(--text);
      font-weight: 600;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
    }

    .seg-btn:focus-visible,
    .tool-btn:focus-visible,
    .primary-cta:focus-visible,
    .text-input:focus-visible,
    .field-select:focus-visible,
    .drop-zone:focus-visible,
    .split-handle:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    /* Main workspace 2-pane drafting table */
    .view-panel {
      min-height: 0;
      overflow: hidden;
    }

    .workspace-grid {
      display: grid;
      grid-template-columns: 344px 1fr;
      height: 100%;
      min-height: 0;
    }

    .control-rail {
      background: var(--surface);
      border-inline-end: 1px solid var(--border);
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }

    .rail-section {
      padding: 1rem 1.125rem;
      border-block-end: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 0.75rem;
    }

    .rail-section:last-child {
      border-block-end: 0;
      margin-top: auto;
    }

    .section-heading {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 600;
      letter-spacing: -0.015em;
      line-height: 1.3;
    }

    .drop-zone {
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 0.45rem;
      min-height: 158px;
      padding: 0.85rem;
      background: var(--bg);
      border: 1px dashed var(--border);
      border-radius: 6px;
      cursor: pointer;
      text-align: center;
      transition: border-color 180ms var(--ease-out), background-color 180ms var(--ease-out);
    }

    .drop-zone:hover,
    .drop-zone.is-dragover {
      border-color: var(--accent);
      background: color-mix(in srgb, var(--accent) 5%, var(--bg));
    }

    .drop-zone.has-image {
      padding: 0.5rem;
      min-height: 172px;
      border-style: solid;
    }

    .drop-prompt {
      font-size: var(--text-body);
      font-weight: 500;
      color: var(--text);
      margin: 0;
    }

    .drop-hint {
      font-size: var(--text-sm);
      color: var(--muted);
      margin: 0;
    }

    .source-preview-img {
      max-width: 100%;
      max-height: 154px;
      object-fit: contain;
      display: block;
      border-radius: 3px;
    }

    .source-preview-canvas {
      max-width: 100%;
      max-height: 154px;
      object-fit: contain;
      display: block;
      border-radius: 3px;
    }

    .meta-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.4rem 0.5rem;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .field-row {
      display: flex;
      flex-direction: column;
      gap: 0.35rem;
    }

    .field-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.5rem;
      font-size: var(--text-sm);
    }

    .field-label {
      font-weight: 500;
      color: var(--text);
      font-size: var(--text-sm);
    }

    .field-value {
      color: var(--muted);
      font-size: var(--text-sm);
    }

    .field-select,
    .text-input {
      width: 100%;
      min-height: 36px;
      padding: 0.4rem 0.6rem;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 5px;
      font-size: var(--text-sm);
      color: var(--text);
    }

    .field-select-compact {
      width: auto;
      min-height: 32px;
      padding: 0.25rem 0.5rem;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 5px;
      font-size: var(--text-sm);
    }

    .seg-group-full {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      width: 100%;
    }

    .seg-group-full .seg-btn {
      text-align: center;
      padding: 0.38rem 0.35rem;
    }

    .range-input {
      width: 100%;
      margin: 0;
      cursor: pointer;
    }

    .check-row {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      font-size: var(--text-sm);
      color: var(--text);
      cursor: pointer;
    }

    .check-row input[type="checkbox"] {
      width: 16px;
      height: 16px;
      margin: 0;
      cursor: pointer;
    }

    .advanced-box {
      border-top: 1px solid var(--border);
      padding-top: 0.65rem;
    }

    .advanced-summary {
      cursor: pointer;
      font-size: var(--text-sm);
      font-weight: 500;
      color: var(--muted);
      user-select: none;
    }

    .advanced-summary:hover {
      color: var(--text);
    }

    .advanced-fields {
      margin-top: 0.75rem;
      display: flex;
      flex-direction: column;
      gap: 0.7rem;
    }

    .primary-cta {
      width: 100%;
      min-height: 42px;
      border: 0;
      border-radius: 6px;
      background: var(--accent);
      color: var(--accent-text);
      font-size: var(--text-body);
      font-weight: 600;
      cursor: pointer;
      transition: background-color 160ms var(--ease-out), opacity 160ms var(--ease-out);
    }

    .primary-cta:hover:not(:disabled) {
      background: var(--accent-hover);
    }

    .primary-cta:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }

    .primary-cta.is-stop {
      background: var(--danger);
      color: #ffffff;
    }

    .primary-cta.is-stop:hover {
      background: color-mix(in srgb, var(--danger) 85%, #000000);
    }

    .error-banner {
      padding: 0.55rem 0.75rem;
      border-radius: 5px;
      background: var(--danger-bg);
      color: var(--danger);
      font-size: var(--text-sm);
      line-height: 1.4;
      word-break: break-word;
    }

    /* Right Drafting Stage */
    .stage-column {
      display: grid;
      grid-template-rows: auto 1fr auto;
      min-width: 0;
      min-height: 0;
      background: var(--bg);
    }

    .stage-toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.65rem;
      padding: 0.55rem 1rem;
      background: var(--surface);
      border-block-end: 1px solid var(--border);
    }

    .toolbar-cluster {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.5rem;
    }

    .tool-btn {
      appearance: none;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 5px;
      padding: 0.3rem 0.6rem;
      font-size: var(--text-sm);
      font-weight: 500;
      color: var(--text);
      cursor: pointer;
      white-space: nowrap;
      transition: background-color 140ms var(--ease-out), border-color 140ms var(--ease-out);
    }

    .tool-btn:hover:not(:disabled) {
      background: var(--surface-2);
    }

    .tool-btn:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }

    .tool-btn-danger {
      color: var(--danger);
    }

    .zoom-readout {
      min-width: 48px;
      text-align: center;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .canvas-stage {
      position: relative;
      min-height: 0;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
      user-select: none;
    }

    .canvas-stage[data-backdrop="light"] {
      background: #ffffff;
    }

    .canvas-stage[data-backdrop="grid"] {
      background-color: var(--bg);
      background-image:
        linear-gradient(to right, var(--grid-line) 1px, transparent 1px),
        linear-gradient(to bottom, var(--grid-line) 1px, transparent 1px);
      background-size: 24px 24px;
    }

    .canvas-stage[data-backdrop="dark"] {
      background: #0d1117;
    }

    .progress-bar {
      position: absolute;
      inset-block-start: 0;
      inset-inline: 0;
      height: 3px;
      background: transparent;
      z-index: 10;
      overflow: hidden;
    }

    .progress-bar.is-active::after {
      content: "";
      display: block;
      width: 38%;
      height: 100%;
      background: var(--accent);
      animation: stage-progress 1.15s ease-in-out infinite;
    }

    @keyframes stage-progress {
      0% { transform: translateX(-110%); }
      100% { transform: translateX(300%); }
    }

    .stage-empty {
      max-width: 44ch;
      text-align: center;
      padding: 2rem;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 0.55rem;
    }

    .stage-empty-mark {
      width: 56px;
      height: 56px;
      color: var(--muted);
      opacity: 0.72;
      margin-bottom: 0.25rem;
    }

    .stage-empty-title {
      margin: 0;
      font-size: var(--text-heading);
      font-weight: 600;
      color: var(--text);
    }

    .stage-empty-body {
      margin: 0;
      font-size: var(--text-body);
      color: var(--muted);
    }

    .canvas-stage[data-backdrop="light"] .stage-empty-title {
      color: #101720;
    }

    .canvas-stage[data-backdrop="light"] .stage-empty-body {
      color: #4b5869;
    }

    .canvas-stage[data-backdrop="dark"] .stage-empty-title {
      color: #edf2f8;
    }

    .canvas-stage[data-backdrop="dark"] .stage-empty-body {
      color: #9aa8bc;
    }

    .viewport-transform {
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
      transform: translate(var(--pan-x), var(--pan-y)) scale(var(--zoom-scale));
      transform-origin: center center;
      cursor: grab;
      max-width: 90%;
      max-height: 90%;
    }

    .viewport-transform:active {
      cursor: grabbing;
    }

    .stage-img {
      display: block;
      max-width: min(760px, 78vw);
      max-height: 70vh;
      object-fit: contain;
      pointer-events: none;
    }

    /* Split Curtain */
    .split-frame {
      position: relative;
      display: inline-grid;
      place-items: center;
      max-width: min(760px, 78vw);
      max-height: 70vh;
    }

    .split-frame .stage-img-base {
      grid-area: 1 / 1;
      display: block;
      max-width: min(760px, 78vw);
      max-height: 70vh;
      object-fit: contain;
      pointer-events: none;
    }

    .split-frame .stage-img-overlay {
      grid-area: 1 / 1;
      display: block;
      max-width: min(760px, 78vw);
      max-height: 70vh;
      object-fit: contain;
      pointer-events: none;
      clip-path: inset(0 calc(100% - var(--split-pct)) 0 0);
    }

    .split-handle {
      position: absolute;
      inset-block: 0;
      inset-inline-start: var(--split-pct);
      width: 24px;
      margin-inline-start: -12px;
      cursor: ew-resize;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 5;
    }

    .split-handle::before {
      content: "";
      width: 2px;
      height: 100%;
      background: var(--accent);
    }

    .split-knob {
      position: absolute;
      width: 24px;
      height: 24px;
      border-radius: 999px;
      background: var(--accent);
      color: var(--accent-text);
      display: grid;
      place-items: center;
      font-size: var(--text-sm);
      font-weight: 700;
      box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);
    }

    /* Code View */
    .code-stage {
      width: 100%;
      height: 100%;
      display: flex;
      flex-direction: column;
      background: var(--surface);
      min-height: 0;
    }

    .code-bar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      padding: 0.5rem 1rem;
      border-block-end: 1px solid var(--border);
      background: var(--surface-2);
    }

    .code-summary {
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .code-scroll {
      flex: 1;
      margin: 0;
      padding: 1rem 1.25rem;
      overflow: auto;
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      line-height: 1.55;
      color: var(--text);
      white-space: pre-wrap;
      word-break: break-word;
      user-select: text;
    }

    /* Live Trace 3-Panel Triptych + Replay Bar */
    .live-stage {
      width: 100%;
      height: 100%;
      min-height: 0;
      display: grid;
      grid-template-rows: 1fr auto;
    }

    .live-triptych {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr) minmax(0, 1fr);
      min-height: 0;
      overflow: hidden;
    }

    .live-pane {
      display: grid;
      grid-template-rows: auto 1fr;
      min-width: 0;
      min-height: 0;
      border-inline-end: 1px solid var(--border);
    }

    .live-pane:last-child {
      border-inline-end: 0;
    }

    .live-pane-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.5rem;
      padding: 0.45rem 0.8rem;
      background: var(--surface);
      border-block-end: 1px solid var(--border);
      font-size: var(--text-sm);
      font-weight: 600;
      color: var(--muted);
    }

    .live-pane-meta {
      font-weight: 500;
      color: var(--muted);
    }

    .live-pane-canvas {
      position: relative;
      min-width: 0;
      min-height: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 0.75rem;
      overflow: hidden;
    }

    .live-pane-img {
      max-width: 100%;
      max-height: 100%;
      width: auto;
      height: auto;
      object-fit: contain;
      display: block;
      pointer-events: none;
    }

    .live-pane-empty {
      margin: 0;
      font-size: var(--text-sm);
      color: var(--muted);
      text-align: center;
      max-width: 24ch;
    }

    .canvas-stage[data-backdrop="light"] .live-pane-empty {
      color: #4b5869;
    }

    .canvas-stage[data-backdrop="dark"] .live-pane-empty {
      color: #9aa8bc;
    }

    .live-cursor {
      position: absolute;
      inset-block-start: 0;
      inset-inline-start: 0;
      width: 24px;
      height: 24px;
      pointer-events: none;
      z-index: 6;
      transform: translate(var(--cursor-x), var(--cursor-y));
      transition: transform 110ms linear;
      filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.45));
    }

    .live-cursor svg {
      display: block;
      width: 100%;
      height: 100%;
    }

    .live-code-pane {
      background: var(--surface);
    }

    .live-code-scroll {
      margin: 0;
      padding: 0.75rem 0.9rem;
      overflow: auto;
      min-height: 0;
      font-family: var(--font-mono);
      font-size: var(--text-sm);
      line-height: 1.5;
      color: var(--text);
      white-space: pre-wrap;
      word-break: break-word;
      user-select: text;
    }

    .live-caret {
      display: inline-block;
      width: 2px;
      height: 1em;
      vertical-align: text-bottom;
      margin-inline-start: 2px;
      background: var(--accent);
      animation: caret-blink 900ms steps(1) infinite;
    }

    @keyframes caret-blink {
      0%, 49% { opacity: 1; }
      50%, 100% { opacity: 0; }
    }

    .replay-bar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.55rem 0.85rem;
      padding: 0.5rem 0.9rem;
      background: var(--surface);
      border-block-start: 1px solid var(--border);
      font-size: var(--text-sm);
    }

    .replay-scrubber {
      flex: 1 1 180px;
      min-width: 110px;
      margin: 0;
      cursor: pointer;
    }

    .replay-info {
      color: var(--muted);
      min-width: 112px;
    }

    /* Telemetry Strip */
    .telemetry-strip {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.75rem 1.5rem;
      padding: 0.55rem 1rem;
      background: var(--surface);
      border-block-start: 1px solid var(--border);
      font-size: var(--text-sm);
    }

    .metric-pair {
      display: inline-flex;
      align-items: baseline;
      gap: 0.4rem;
    }

    .metric-label {
      color: var(--muted);
    }

    .metric-val {
      font-weight: 600;
      color: var(--text);
    }

    .metric-val[data-state="ok"] {
      color: var(--ok);
    }

    .metric-val[data-state="warn"] {
      color: var(--warn);
    }

    .metric-val[data-state="error"] {
      color: var(--danger);
    }

    /* History & Drive Browser Views */
    .subview-scroll {
      height: 100%;
      overflow-y: auto;
      padding: 1.5rem;
      container-type: inline-size;
    }

    .subview-container {
      max-width: 1200px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 1.25rem;
    }

    .subview-header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      padding-bottom: 0.75rem;
      border-block-end: 1px solid var(--border);
    }

    .history-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
      gap: 1rem;
    }

    .history-item {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }

    .history-thumb-wrap {
      height: 176px;
      background: #ffffff;
      border-block-end: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 0.5rem;
      cursor: pointer;
    }

    .history-thumb {
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }

    .history-body {
      padding: 0.85rem;
      display: flex;
      flex-direction: column;
      gap: 0.5rem;
    }

    .history-name {
      margin: 0;
      font-size: var(--text-body);
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .history-meta {
      margin: 0;
      font-size: var(--text-sm);
      color: var(--muted);
    }

    .history-actions {
      display: flex;
      gap: 0.5rem;
      margin-top: 0.25rem;
    }

    .drive-bar {
      display: flex;
      flex-wrap: wrap;
      gap: 0.65rem;
      align-items: center;
    }

    .drive-bar .text-input {
      flex: 1 1 280px;
    }

    .drive-table-wrap {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
    }

    .drive-table {
      width: 100%;
      border-collapse: collapse;
      font-size: var(--text-sm);
    }

    .drive-table th,
    .drive-table td {
      text-align: left;
      padding: 0.65rem 0.9rem;
      border-block-end: 1px solid var(--border);
    }

    .drive-table th {
      background: var(--surface-2);
      font-weight: 600;
      color: var(--muted);
    }

    .drive-table tr:last-child td {
      border-block-end: 0;
    }

    @container (max-width: 640px) {
      .drive-table thead {
        display: none;
      }
      .drive-table tr {
        display: grid;
        gap: 0.25rem;
        padding: 0.75rem;
        border-block-end: 1px solid var(--border);
      }
      .drive-table td {
        border: 0;
        padding: 0.15rem 0;
      }
    }

    /* Native Modal Dialog */
    dialog.confirm-dialog {
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      color: var(--text);
      padding: 1.25rem;
      max-width: 400px;
      width: calc(100% - 2rem);
      box-shadow: 0 18px 48px rgba(0, 0, 0, 0.28);
    }

    dialog.confirm-dialog::backdrop {
      background: rgba(10, 15, 24, 0.55);
    }

    .dialog-title {
      margin: 0 0 0.45rem;
      font-size: var(--text-heading);
      font-weight: 600;
    }

    .dialog-body {
      margin: 0 0 1.15rem;
      font-size: var(--text-body);
      color: var(--muted);
    }

    .dialog-actions {
      display: flex;
      justify-content: flex-end;
      gap: 0.6rem;
    }

    @media (max-width: 960px) {
      .app-shell {
        height: auto;
        min-height: 100dvh;
        overflow-x: hidden;
      }
      .top-bar {
        flex-wrap: wrap;
        padding: 0.625rem 0.9rem;
        gap: 0.65rem;
      }
      .header-controls {
        width: 100%;
        justify-content: space-between;
      }
      .seg-btn {
        padding: 0.28rem 0.5rem;
      }
      .brand-sep,
      .status-line {
        display: none;
      }
      .view-panel {
        overflow: visible;
        min-width: 0;
      }
      .workspace-grid {
        grid-template-columns: minmax(0, 1fr);
        height: auto;
      }
      .control-rail {
        min-width: 0;
        border-inline-end: 0;
        border-block-end: 1px solid var(--border);
        overflow: visible;
      }
      .rail-section {
        padding: 0.9rem;
      }
      .canvas-stage {
        min-height: 440px;
      }
      .stage-img,
      .split-frame .stage-img-base,
      .split-frame .stage-img-overlay {
        max-width: 92vw;
        max-height: 55vh;
      }
      .live-stage {
        height: auto;
      }
      .live-triptych {
        grid-template-columns: minmax(0, 1fr);
        overflow: visible;
      }
      .live-pane {
        border-inline-end: 0;
        border-block-end: 1px solid var(--border);
        min-height: 220px;
      }
      .live-pane-canvas {
        min-height: 200px;
      }
      .live-code-scroll {
        max-height: 220px;
      }
    }

    @media (prefers-reduced-motion: reduce) {
      .seg-btn,
      .drop-zone,
      .primary-cta,
      .tool-btn,
      .live-cursor {
        transition: none;
      }
      .live-caret {
        animation: none;
      }
      .progress-bar.is-active::after {
        animation: none;
        width: 100%;
      }
    }
  </style>
</head>
<body>
  <div class="app-shell">
    <header class="top-bar">
      <div class="brand-group">
        <svg class="brand-mark" viewBox="0 0 28 28" fill="none" aria-hidden="true">
          <path d="M5 21C5 11.5 11.5 6 23 6" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/>
          <path d="M5 21L13 11L23 6" stroke="currentColor" stroke-width="1.15" stroke-dasharray="2.5 2.5" opacity="0.65"/>
          <rect x="3" y="19" width="4" height="4" fill="currentColor"/>
          <circle cx="13" cy="11" r="2.2" fill="var(--surface)" stroke="currentColor" stroke-width="1.6"/>
          <rect x="21" y="4" width="4" height="4" fill="currentColor"/>
        </svg>
        <h1 class="brand-title">Unlimited SVG Works</h1>
        <span class="brand-sep" aria-hidden="true"></span>
        <p id="status-line" class="status-line" data-state="ok">正在连接模型服务...</p>
      </div>
      <div class="header-controls">
        <nav class="seg-group" aria-label="工作区切换">
          <button type="button" class="seg-btn" data-nav="studio" aria-selected="true">画布工作台</button>
          <button type="button" class="seg-btn" data-nav="history" aria-selected="false">历史记录</button>
          <button type="button" class="seg-btn" data-nav="drive" aria-selected="false">Drive 图片</button>
        </nav>
        <div class="seg-group" role="group" aria-label="界面主题">
          <button type="button" class="seg-btn" data-theme-choice="auto" aria-pressed="true">自动</button>
          <button type="button" class="seg-btn" data-theme-choice="light" aria-pressed="false">浅色</button>
          <button type="button" class="seg-btn" data-theme-choice="dark" aria-pressed="false">深色</button>
        </div>
      </div>
    </header>

    <main id="view-studio" class="view-panel">
      <div class="workspace-grid">
        <aside class="control-rail" aria-label="矢量化参数面板">
          <section class="rail-section">
            <h2 class="section-heading">输入图像</h2>
            <div id="drop-zone" class="drop-zone" tabindex="0" role="button" aria-label="上传或拖放图像文件">
              <input id="file-input" type="file" accept="image/png,image/jpeg,image/webp,image/bmp,image/tiff,image/gif" class="sr-only">
              <img id="source-thumb" class="source-preview-img" alt="源图像预览" hidden>
              <canvas id="padded-preview-canvas" class="source-preview-canvas" width="240" height="240" hidden></canvas>
              <p id="drop-prompt" class="drop-prompt">点击选择、拖放或粘贴图像</p>
              <p id="drop-hint" class="drop-hint">支持 PNG / JPG / WebP，自动白底去透明并对齐 2048 方形输入</p>
            </div>
            <div class="meta-row">
              <span id="input-meta">未加载图像</span>
              <label class="check-row">
                <input id="toggle-padded-preview" type="checkbox">
                <span>2048 灰框预处理预览</span>
              </label>
            </div>
            <div class="field-row">
              <label class="field-label" for="sample-select">内置几何示例</label>
              <select id="sample-select" class="field-select">
                <option value="">选择示例图形立即测试...</option>
                <option value="blueprint">建筑平面草图 (精确几何)</option>
                <option value="chart">多维矢量数据图 (文字与刻度)</option>
                <option value="emblem">几何植物徽章 (透明通道测试)</option>
              </select>
            </div>
          </section>

          <section class="rail-section">
            <h2 class="section-heading">采样与精度预设</h2>
            <div class="seg-group seg-group-full" role="group" aria-label="采样预设">
              <button type="button" class="seg-btn" data-preset="precise" aria-pressed="true">精确几何</button>
              <button type="button" class="seg-btn" data-preset="balanced" aria-pressed="false">平衡矢量</button>
              <button type="button" class="seg-btn" data-preset="artistic" aria-pressed="false">自然写意</button>
            </div>
            <p id="preset-hint" class="drop-hint">温度 0.00，贪心解码，适合 CAD、流程图、图标与文字排版。</p>
            <div class="field-row">
              <div class="field-header">
                <label class="field-label" for="temp-range">Temperature</label>
                <span id="temp-val" class="field-value">0.00</span>
              </div>
              <input id="temp-range" class="range-input" type="range" min="0" max="1" step="0.05" value="0">
            </div>
            <div class="field-row">
              <div class="field-header">
                <label class="field-label" for="tokens-range">最大输出 Token</label>
                <span id="tokens-val" class="field-value">24000</span>
              </div>
              <input id="tokens-range" class="range-input" type="range" min="2048" max="30000" step="1024" value="24000">
            </div>
            <details class="advanced-box">
              <summary class="advanced-summary">高级采样参数</summary>
              <div class="advanced-fields">
                <div class="field-row">
                  <div class="field-header">
                    <label class="field-label" for="top-p-range">Top-P</label>
                    <span id="top-p-val" class="field-value">1.00</span>
                  </div>
                  <input id="top-p-range" class="range-input" type="range" min="0.1" max="1" step="0.05" value="1">
                </div>
                <div class="field-row">
                  <div class="field-header">
                    <label class="field-label" for="top-k-range">Top-K (0 关闭)</label>
                    <span id="top-k-val" class="field-value">0</span>
                  </div>
                  <input id="top-k-range" class="range-input" type="range" min="0" max="100" step="1" value="0">
                </div>
                <div class="field-row">
                  <div class="field-header">
                    <label class="field-label" for="rep-range">Repetition Penalty</label>
                    <span id="rep-val" class="field-value">1.00</span>
                  </div>
                  <input id="rep-range" class="range-input" type="range" min="1" max="1.3" step="0.02" value="1">
                </div>
              </div>
            </details>
            <label class="check-row">
              <input id="save-history-check" type="checkbox" checked>
              <span>完成后保存到历史记录</span>
            </label>
          </section>

          <section class="rail-section">
            <div id="rail-error" class="error-banner" role="alert" hidden></div>
            <button id="convert-btn" type="button" class="primary-cta" disabled>开始矢量化</button>
          </section>
        </aside>

        <section class="stage-column" aria-label="矢量预览画布">
          <div class="stage-toolbar">
            <div class="toolbar-cluster">
              <div class="seg-group" role="group" aria-label="视图模式">
                <button type="button" class="seg-btn" data-stage-mode="live" aria-pressed="true">实时过程</button>
                <button type="button" class="seg-btn" data-stage-mode="svg" aria-pressed="false">矢量预览</button>
                <button type="button" class="seg-btn" data-stage-mode="split" aria-pressed="false">对比卷帘</button>
                <button type="button" class="seg-btn" data-stage-mode="wireframe" aria-pressed="false">线框骨架</button>
                <button type="button" class="seg-btn" data-stage-mode="code" aria-pressed="false">SVG 代码</button>
              </div>
              <div id="backdrop-group" class="seg-group" role="group" aria-label="画布底色">
                <button type="button" class="seg-btn" data-backdrop-choice="light" aria-pressed="false">浅底</button>
                <button type="button" class="seg-btn" data-backdrop-choice="grid" aria-pressed="true">网格</button>
                <button type="button" class="seg-btn" data-backdrop-choice="dark" aria-pressed="false">深底</button>
              </div>
            </div>
            <div class="toolbar-cluster">
              <button id="zoom-out-btn" type="button" class="tool-btn" aria-label="缩小画布">-</button>
              <span id="zoom-readout" class="zoom-readout">100%</span>
              <button id="zoom-in-btn" type="button" class="tool-btn" aria-label="放大画布">+</button>
              <button id="zoom-reset-btn" type="button" class="tool-btn">适应</button>
              <button id="copy-svg-btn" type="button" class="tool-btn" disabled>复制 SVG</button>
              <button id="download-svg-btn" type="button" class="tool-btn" disabled>下载 SVG</button>
              <select id="png-scale-select" class="field-select-compact" aria-label="PNG 导出倍率">
                <option value="1">1x</option>
                <option value="2" selected>2x</option>
                <option value="4">4x</option>
              </select>
              <button id="export-png-btn" type="button" class="tool-btn" disabled>导出 PNG</button>
            </div>
          </div>

          <div id="canvas-stage" class="canvas-stage" data-backdrop="grid">
            <div id="progress-bar" class="progress-bar" aria-hidden="true"></div>

            <div id="stage-empty" class="stage-empty">
              <svg class="stage-empty-mark" viewBox="0 0 64 64" fill="none" aria-hidden="true">
                <rect x="8" y="8" width="48" height="48" rx="4" stroke="currentColor" stroke-width="1.6" stroke-dasharray="4 4"/>
                <path d="M16 44C22 24 38 18 48 22" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
                <circle cx="16" cy="44" r="3" fill="currentColor"/>
                <circle cx="48" cy="22" r="3" fill="currentColor"/>
                <rect x="30" y="16" width="5" height="5" stroke="currentColor" stroke-width="1.6"/>
              </svg>
              <h2 class="stage-empty-title">准备将位图重绘为可编辑矢量</h2>
              <p class="stage-empty-body">在左侧加载图像或选择内置示例，点击开始矢量化即可实时观察路径生成并导出 SVG。</p>
            </div>

            <div id="live-stage" class="live-stage" hidden>
              <div class="live-triptych">
                <div class="live-pane">
                  <div class="live-pane-head">
                    <span>参考原图</span>
                    <span id="live-source-meta" class="live-pane-meta"></span>
                  </div>
                  <div class="live-pane-canvas">
                    <img id="live-source-img" class="live-pane-img" alt="参考输入位图" hidden>
                    <p id="live-source-empty" class="live-pane-empty">等待加载参考图像</p>
                  </div>
                </div>
                <div class="live-pane">
                  <div class="live-pane-head">
                    <span>实时绘制</span>
                    <span id="live-draw-meta" class="live-pane-meta"></span>
                  </div>
                  <div id="live-draw-wrap" class="live-pane-canvas">
                    <img id="live-svg-img" class="live-pane-img" alt="SVG 实时生成画面" hidden>
                    <p id="live-draw-empty" class="live-pane-empty">点击开始矢量化后实时呈现绘制轨迹</p>
                    <div id="live-cursor" class="live-cursor" aria-hidden="true" hidden>
                      <svg viewBox="0 0 24 24">
                        <path d="M2.5 2.5L9.6 20.5L12.6 13.3L19.8 10.3L2.5 2.5Z" fill="#ffffff" stroke="#101720" stroke-width="2" stroke-linejoin="round"/>
                      </svg>
                    </div>
                  </div>
                </div>
                <div class="live-pane live-code-pane">
                  <div class="live-pane-head">
                    <span>SVG 代码流</span>
                    <span id="live-code-meta" class="live-pane-meta"></span>
                  </div>
                  <pre id="live-code-scroll" class="live-code-scroll"><code id="live-code-content"></code><span id="live-caret" class="live-caret" aria-hidden="true" hidden></span></pre>
                </div>
              </div>
              <div id="replay-bar" class="replay-bar" hidden>
                <button id="replay-play-btn" type="button" class="tool-btn">暂停</button>
                <input id="replay-scrubber" class="replay-scrubber" type="range" min="0" max="0" value="0" aria-label="生成过程回放进度">
                <span id="replay-frame-info" class="replay-info">0 / 0 帧</span>
                <select id="replay-speed" class="field-select-compact" aria-label="回放倍速">
                  <option value="1">1x</option>
                  <option value="2" selected>2x</option>
                  <option value="4">4x</option>
                  <option value="8">8x</option>
                </select>
                <button id="replay-export-btn" type="button" class="tool-btn">导出 WebM</button>
              </div>
            </div>

            <div id="viewport-transform" class="viewport-transform" hidden>
              <img id="svg-render-img" class="stage-img" alt="生成的 SVG 矢量预览" hidden>
              <img id="wireframe-render-img" class="stage-img" alt="SVG 线框骨架预览" hidden>
              <div id="split-frame" class="split-frame" hidden>
                <img id="split-source-img" class="stage-img-base" alt="原始输入位图">
                <img id="split-svg-img" class="stage-img-overlay" alt="生成的 SVG 叠加层">
                <div id="split-handle" class="split-handle" role="slider" tabindex="0" aria-label="调整原图与 SVG 对比位置" aria-valuemin="0" aria-valuemax="100" aria-valuenow="50">
                  <span class="split-knob" aria-hidden="true">&lt;|&gt;</span>
                </div>
              </div>
            </div>

            <div id="code-stage" class="code-stage" hidden>
              <div class="code-bar">
                <span id="code-summary" class="code-summary">等待生成 SVG XML...</span>
                <div class="toolbar-cluster">
                  <button id="format-xml-btn" type="button" class="tool-btn" disabled>格式化缩进</button>
                  <button id="code-copy-btn" type="button" class="tool-btn" disabled>复制代码</button>
                </div>
              </div>
              <pre id="code-pre" class="code-scroll"><code id="code-content"></code></pre>
            </div>
          </div>

          <footer class="telemetry-strip" aria-label="生成指标">
            <div class="metric-pair"><span class="metric-label">Tokens</span><span id="m-tokens" class="metric-val">0</span></div>
            <div class="metric-pair"><span class="metric-label">速度</span><span id="m-speed" class="metric-val">0 tok/s</span></div>
            <div class="metric-pair"><span class="metric-label">路径</span><span id="m-paths" class="metric-val">0</span></div>
            <div class="metric-pair"><span class="metric-label">元素</span><span id="m-elements" class="metric-val">0</span></div>
            <div class="metric-pair"><span class="metric-label">体积</span><span id="m-bytes" class="metric-val">0 B</span></div>
            <div class="metric-pair"><span class="metric-label">耗时</span><span id="m-elapsed" class="metric-val">0.0 s</span></div>
            <div class="metric-pair"><span class="metric-label">XML</span><span id="m-xml" class="metric-val" data-state="ok">待机</span></div>
          </footer>
        </section>
      </div>
    </main>

    <section id="view-history" class="view-panel" hidden>
      <div class="subview-scroll">
        <div class="subview-container">
          <div class="subview-header">
            <h2 class="section-heading">矢量化历史记录</h2>
            <button id="refresh-history-btn" type="button" class="tool-btn">刷新列表</button>
          </div>
          <div id="history-empty" class="drop-hint" hidden>暂无已保存的转换记录。在工作台勾选保存后，结果会保存在 Google Drive 或数据目录中。</div>
          <div id="history-grid" class="history-grid"></div>
        </div>
      </div>
    </section>

    <section id="view-drive" class="view-panel" hidden>
      <div class="subview-scroll">
        <div class="subview-container">
          <div class="subview-header">
            <h2 class="section-heading">Google Drive 图像浏览</h2>
          </div>
          <div class="drive-bar">
            <input id="drive-path-input" class="text-input" type="text" placeholder="输入 MyDrive 相对路径（留空浏览根目录）" autocorrect="off" autocapitalize="none" spellcheck="false">
            <label class="check-row">
              <input id="drive-recursive-check" type="checkbox">
              <span>递归子目录</span>
            </label>
            <button id="drive-browse-btn" type="button" class="tool-btn">浏览目录</button>
          </div>
          <div id="drive-error" class="error-banner" role="alert" hidden></div>
          <div class="drive-table-wrap">
            <table class="drive-table">
              <thead>
                <tr>
                  <th>文件名</th>
                  <th>Drive 路径</th>
                  <th>大小</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody id="drive-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  </div>

  <dialog id="confirm-dialog" class="confirm-dialog" aria-labelledby="confirm-title">
    <h3 id="confirm-title" class="dialog-title">确认删除记录</h3>
    <p id="confirm-message" class="dialog-body">删除后将移除该条矢量结果与源图缓存，无法恢复。</p>
    <div class="dialog-actions">
      <button id="confirm-cancel-btn" type="button" class="tool-btn" autofocus>取消</button>
      <button id="confirm-ok-btn" type="button" class="tool-btn tool-btn-danger">确认删除</button>
    </div>
  </dialog>

  <script id="usvg-bootstrap" type="application/json" nonce="__NONCE__">__BOOTSTRAP_JSON__</script>
  <script nonce="__NONCE__">
    (() => {
      const bootstrapEl = document.getElementById('usvg-bootstrap');
      let bootstrap = {};
      try {
        bootstrap = JSON.parse(bootstrapEl ? bootstrapEl.textContent : '{}') || {};
      } catch (_) {
        bootstrap = {};
      }

      const PRESETS = {
        precise: { temp: 0.0, topP: 1.0, topK: 0, rep: 1.0, hint: '温度 0.00，贪心解码，适合 CAD、流程图、图标与文字排版。' },
        balanced: { temp: 0.3, topP: 0.95, topK: 0, rep: 1.0, hint: '温度 0.30，兼顾几何结构与曲线变化，适合插画与海报。' },
        artistic: { temp: 0.65, topP: 0.95, topK: 0, rep: 1.0, hint: '温度 0.65，抑制重复循环并增加笔触表现力，适合自然照片。' },
      };

      const state = {
        nav: 'studio',
        theme: localStorage.getItem('usvg-theme') || 'auto',
        stageMode: 'live',
        backdrop: 'grid',
        zoom: 1,
        panX: 0,
        panY: 0,
        splitPct: 50,
        file: null,
        drivePath: '',
        sourceName: '',
        sourceUrl: '',
        origWidth: 0,
        origHeight: 0,
        svgText: '',
        rawText: '',
        prettySvg: '',
        isFormatted: false,
        svgBlobUrl: '',
        wireBlobUrl: '',
        liveBlobUrl: '',
        liveSwapSeq: 0,
        lastCursorPt: null,
        lastViewBox: [0, 0, 2048, 2048],
        streaming: false,
        abortCtrl: null,
        lastPreviewAt: 0,
        pendingDeleteId: '',
      };

      const replay = {
        frames: [],
        idx: 0,
        playing: false,
        lastTs: 0,
        rafId: 0,
        exporting: false,
        lastSnapAt: 0,
        lastSnapCount: 0,
      };

      const rootEl = document.documentElement;
      const statusLine = document.getElementById('status-line');
      const dropZone = document.getElementById('drop-zone');
      const fileInput = document.getElementById('file-input');
      const sourceThumb = document.getElementById('source-thumb');
      const paddedCanvas = document.getElementById('padded-preview-canvas');
      const togglePadded = document.getElementById('toggle-padded-preview');
      const dropPrompt = document.getElementById('drop-prompt');
      const dropHint = document.getElementById('drop-hint');
      const inputMeta = document.getElementById('input-meta');
      const sampleSelect = document.getElementById('sample-select');
      const presetHint = document.getElementById('preset-hint');
      const tempRange = document.getElementById('temp-range');
      const tempVal = document.getElementById('temp-val');
      const tokensRange = document.getElementById('tokens-range');
      const tokensVal = document.getElementById('tokens-val');
      const topPRange = document.getElementById('top-p-range');
      const topPVal = document.getElementById('top-p-val');
      const topKRange = document.getElementById('top-k-range');
      const topKVal = document.getElementById('top-k-val');
      const repRange = document.getElementById('rep-range');
      const repVal = document.getElementById('rep-val');
      const saveHistoryCheck = document.getElementById('save-history-check');
      const railError = document.getElementById('rail-error');
      const convertBtn = document.getElementById('convert-btn');

      const canvasStage = document.getElementById('canvas-stage');
      const backdropGroup = document.getElementById('backdrop-group');
      const progressBar = document.getElementById('progress-bar');
      const stageEmpty = document.getElementById('stage-empty');
      const liveStage = document.getElementById('live-stage');
      const liveSourceImg = document.getElementById('live-source-img');
      const liveSourceEmpty = document.getElementById('live-source-empty');
      const liveSourceMeta = document.getElementById('live-source-meta');
      const liveDrawWrap = document.getElementById('live-draw-wrap');
      const liveSvgImg = document.getElementById('live-svg-img');
      const liveDrawEmpty = document.getElementById('live-draw-empty');
      const liveDrawMeta = document.getElementById('live-draw-meta');
      const liveCursor = document.getElementById('live-cursor');
      const liveCodeScroll = document.getElementById('live-code-scroll');
      const liveCodeContent = document.getElementById('live-code-content');
      const liveCodeMeta = document.getElementById('live-code-meta');
      const liveCaret = document.getElementById('live-caret');
      const replayBar = document.getElementById('replay-bar');
      const replayPlayBtn = document.getElementById('replay-play-btn');
      const replayScrubber = document.getElementById('replay-scrubber');
      const replayFrameInfo = document.getElementById('replay-frame-info');
      const replaySpeedSelect = document.getElementById('replay-speed');
      const replayExportBtn = document.getElementById('replay-export-btn');
      const viewportTransform = document.getElementById('viewport-transform');
      const svgRenderImg = document.getElementById('svg-render-img');
      const wireframeRenderImg = document.getElementById('wireframe-render-img');
      const splitFrame = document.getElementById('split-frame');
      const splitSourceImg = document.getElementById('split-source-img');
      const splitSvgImg = document.getElementById('split-svg-img');
      const splitHandle = document.getElementById('split-handle');
      const codeStage = document.getElementById('code-stage');
      const codeSummary = document.getElementById('code-summary');
      const codeContent = document.getElementById('code-content');
      const formatXmlBtn = document.getElementById('format-xml-btn');
      const codeCopyBtn = document.getElementById('code-copy-btn');

      const zoomReadout = document.getElementById('zoom-readout');
      const copySvgBtn = document.getElementById('copy-svg-btn');
      const downloadSvgBtn = document.getElementById('download-svg-btn');
      const pngScaleSelect = document.getElementById('png-scale-select');
      const exportPngBtn = document.getElementById('export-png-btn');

      const mTokens = document.getElementById('m-tokens');
      const mSpeed = document.getElementById('m-speed');
      const mPaths = document.getElementById('m-paths');
      const mElements = document.getElementById('m-elements');
      const mBytes = document.getElementById('m-bytes');
      const mElapsed = document.getElementById('m-elapsed');
      const mXml = document.getElementById('m-xml');

      const historyGrid = document.getElementById('history-grid');
      const historyEmpty = document.getElementById('history-empty');
      const drivePathInput = document.getElementById('drive-path-input');
      const driveRecursiveCheck = document.getElementById('drive-recursive-check');
      const driveTbody = document.getElementById('drive-tbody');
      const driveError = document.getElementById('drive-error');

      const confirmDialog = document.getElementById('confirm-dialog');
      const confirmCancelBtn = document.getElementById('confirm-cancel-btn');
      const confirmOkBtn = document.getElementById('confirm-ok-btn');

      function applyTheme(choice) {
        state.theme = choice;
        localStorage.setItem('usvg-theme', choice);
        if (choice === 'auto') {
          rootEl.removeAttribute('data-theme');
        } else {
          rootEl.setAttribute('data-theme', choice);
        }
        document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
          btn.setAttribute('aria-pressed', btn.dataset.themeChoice === choice ? 'true' : 'false');
        });
      }

      function setStatus(text, kind) {
        statusLine.textContent = text;
        statusLine.dataset.state = kind || 'ok';
      }

      function showError(msg) {
        if (!msg) {
          railError.hidden = true;
          railError.textContent = '';
          return;
        }
        railError.textContent = msg;
        railError.hidden = false;
      }

      function formatBytes(n) {
        if (!n || n <= 0) return '0 B';
        if (n < 1024) return n + ' B';
        if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
        return (n / 1048576).toFixed(2) + ' MB';
      }

      function revokeUrl(url) {
        if (url && url.startsWith('blob:')) {
          URL.revokeObjectURL(url);
        }
      }

      function ensureSvgNamespace(svgText) {
        if (!svgText) return '';
        if (/\bxmlns\s*=/.test(svgText)) return svgText;
        return svgText.replace(/<svg\b/i, '<svg xmlns="http://www.w3.org/2000/svg"');
      }

      function makeWireframeSvg(svgText) {
        const namespaced = ensureSvgNamespace(svgText);
        const css = '*{fill:none!important;stroke:#1652f0!important;vector-effect:non-scaling-stroke!important;stroke-width:1.25px!important;}text,tspan{fill:#1652f0!important;stroke:none!important;}';
        const styleTag = '<style>' + css + '</style>';
        const idx = namespaced.indexOf('>');
        if (idx < 0) return namespaced;
        return namespaced.slice(0, idx + 1) + styleTag + namespaced.slice(idx + 1);
      }

      function buildPartialPreview(raw) {
        const start = raw.search(/<svg\b/i);
        if (start < 0) return '';
        const endMatch = raw.slice(start).match(/<\/svg>/i);
        if (endMatch) {
          return raw.slice(start, start + endMatch.index + 6);
        }
        let chunk = raw.slice(start);
        const lastGt = chunk.lastIndexOf('>');
        if (lastGt < 0) return '';
        chunk = chunk.slice(0, lastGt + 1);
        return chunk + '</svg>';
      }

      const DRAW_TAGS = new Set(['path', 'rect', 'circle', 'ellipse', 'line', 'polygon', 'polyline', 'use', 'text']);
      const VOID_SKIP_TAGS = new Set(['script', 'foreignobject']);

      function decodeXmlAttr(str) {
        if (!str || str.indexOf('&') === -1) return str || '';
        return str
          .replace(/&quot;/g, '"')
          .replace(/&apos;/g, "'")
          .replace(/&lt;/g, '<')
          .replace(/&gt;/g, '>')
          .replace(/&amp;/g, '&');
      }

      function getAttr(attrs, name) {
        const re = new RegExp('(?:^|\\s)' + name + '\\s*=\\s*(?:"([^"]*)"|\'([^\']*)\'|([^\\s"\'=<>`]+))', 'i');
        const m = re.exec(attrs || '');
        if (!m) return '';
        return decodeXmlAttr(m[1] !== undefined ? m[1] : (m[2] !== undefined ? m[2] : m[3]));
      }

      function parseViewBoxFromOpenTag(openTag) {
        const vb = getAttr(openTag, 'viewBox');
        if (vb) {
          const nums = vb.trim().split(/[\s,]+/).map(Number);
          if (nums.length === 4 && nums.every(Number.isFinite) && nums[2] > 0 && nums[3] > 0) {
            return nums;
          }
        }
        const w = parseFloat(getAttr(openTag, 'width'));
        const h = parseFloat(getAttr(openTag, 'height'));
        if (Number.isFinite(w) && w > 0 && Number.isFinite(h) && h > 0) {
          return [0, 0, w, h];
        }
        return [0, 0, 2048, 2048];
      }

      function parseTranslate(transformStr) {
        if (!transformStr) return [0, 0];
        const m = /translate\(\s*([-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?)(?:[\s,]+([-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?))?\s*\)/i.exec(transformStr);
        if (!m) return [0, 0];
        return [parseFloat(m[1]) || 0, parseFloat(m[2] || '0') || 0];
      }

      function parsePathLastPoint(d) {
        if (!d) return null;
        const tokens = d.match(/[a-zA-Z]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?/g);
        if (!tokens || !tokens.length) return null;
        let cmd = '';
        let i = 0;
        let cx = 0;
        let cy = 0;
        let sx = 0;
        let sy = 0;
        let hasPt = false;
        const nextNum = () => {
          if (i >= tokens.length || /^[a-zA-Z]$/.test(tokens[i])) return NaN;
          return parseFloat(tokens[i++]);
        };
        while (i < tokens.length) {
          if (/^[a-zA-Z]$/.test(tokens[i])) {
            cmd = tokens[i++];
            if (cmd === 'Z' || cmd === 'z') {
              cx = sx;
              cy = sy;
              continue;
            }
          }
          if (!cmd) { i++; continue; }
          const rel = cmd === cmd.toLowerCase();
          const up = cmd.toUpperCase();
          if (up === 'M') {
            const x = nextNum(), y = nextNum();
            if (!Number.isFinite(x) || !Number.isFinite(y)) break;
            cx = rel ? cx + x : x;
            cy = rel ? cy + y : y;
            sx = cx; sy = cy;
            hasPt = true;
            cmd = rel ? 'l' : 'L';
          } else if (up === 'L' || up === 'T') {
            const x = nextNum(), y = nextNum();
            if (!Number.isFinite(x) || !Number.isFinite(y)) break;
            cx = rel ? cx + x : x;
            cy = rel ? cy + y : y;
            hasPt = true;
          } else if (up === 'H') {
            const x = nextNum();
            if (!Number.isFinite(x)) break;
            cx = rel ? cx + x : x;
            hasPt = true;
          } else if (up === 'V') {
            const y = nextNum();
            if (!Number.isFinite(y)) break;
            cy = rel ? cy + y : y;
            hasPt = true;
          } else if (up === 'C') {
            const x1 = nextNum(), y1 = nextNum(), x2 = nextNum(), y2 = nextNum(), x = nextNum(), y = nextNum();
            if (![x1, y1, x2, y2, x, y].every(Number.isFinite)) break;
            cx = rel ? cx + x : x;
            cy = rel ? cy + y : y;
            hasPt = true;
          } else if (up === 'S' || up === 'Q') {
            const x1 = nextNum(), y1 = nextNum(), x = nextNum(), y = nextNum();
            if (![x1, y1, x, y].every(Number.isFinite)) break;
            cx = rel ? cx + x : x;
            cy = rel ? cy + y : y;
            hasPt = true;
          } else if (up === 'A') {
            const rx = nextNum(), ry = nextNum(), rot = nextNum(), la = nextNum(), sw = nextNum(), x = nextNum(), y = nextNum();
            if (![rx, ry, rot, la, sw, x, y].every(Number.isFinite)) break;
            cx = rel ? cx + x : x;
            cy = rel ? cy + y : y;
            hasPt = true;
          } else {
            i++;
          }
        }
        return hasPt ? [cx, cy] : null;
      }

      function extractElementTipFromAttrs(tagName, attrs) {
        const tag = (tagName || '').toLowerCase();
        const [tx, ty] = parseTranslate(getAttr(attrs, 'transform'));
        let pt = null;
        if (tag === 'path') {
          pt = parsePathLastPoint(getAttr(attrs, 'd'));
        } else if (tag === 'rect') {
          const x = parseFloat(getAttr(attrs, 'x') || '0');
          const y = parseFloat(getAttr(attrs, 'y') || '0');
          const w = parseFloat(getAttr(attrs, 'width') || '0');
          const h = parseFloat(getAttr(attrs, 'height') || '0');
          if (Number.isFinite(x) && Number.isFinite(y)) {
            pt = [x + (Number.isFinite(w) ? w : 0), y + (Number.isFinite(h) ? h : 0)];
          }
        } else if (tag === 'circle' || tag === 'ellipse') {
          const cx = parseFloat(getAttr(attrs, 'cx'));
          const cy = parseFloat(getAttr(attrs, 'cy'));
          if (Number.isFinite(cx) && Number.isFinite(cy)) pt = [cx, cy];
        } else if (tag === 'line') {
          const x2 = parseFloat(getAttr(attrs, 'x2') || getAttr(attrs, 'x1'));
          const y2 = parseFloat(getAttr(attrs, 'y2') || getAttr(attrs, 'y1'));
          if (Number.isFinite(x2) && Number.isFinite(y2)) pt = [x2, y2];
        } else if (tag === 'polygon' || tag === 'polyline') {
          const nums = (getAttr(attrs, 'points') || '').trim().split(/[\s,]+/).map(Number);
          if (nums.length >= 2 && Number.isFinite(nums[nums.length - 2]) && Number.isFinite(nums[nums.length - 1])) {
            pt = [nums[nums.length - 2], nums[nums.length - 1]];
          }
        } else if (tag === 'use' || tag === 'text') {
          const x = parseFloat(getAttr(attrs, 'x') || '0');
          const y = parseFloat(getAttr(attrs, 'y') || '0');
          if (Number.isFinite(x) && Number.isFinite(y)) pt = [x, y];
        }
        return pt ? [pt[0] + tx, pt[1] + ty] : null;
      }

      function extractElementTipFromNode(node) {
        const tag = (node.tagName || '').toLowerCase();
        const [tx, ty] = parseTranslate(node.getAttribute('transform') || '');
        let pt = null;
        if (tag === 'path') {
          pt = parsePathLastPoint(node.getAttribute('d') || '');
        } else if (tag === 'rect') {
          const x = parseFloat(node.getAttribute('x') || '0');
          const y = parseFloat(node.getAttribute('y') || '0');
          const w = parseFloat(node.getAttribute('width') || '0');
          const h = parseFloat(node.getAttribute('height') || '0');
          if (Number.isFinite(x) && Number.isFinite(y)) {
            pt = [x + (Number.isFinite(w) ? w : 0), y + (Number.isFinite(h) ? h : 0)];
          }
        } else if (tag === 'circle' || tag === 'ellipse') {
          const cx = parseFloat(node.getAttribute('cx'));
          const cy = parseFloat(node.getAttribute('cy'));
          if (Number.isFinite(cx) && Number.isFinite(cy)) pt = [cx, cy];
        } else if (tag === 'line') {
          const x2 = parseFloat(node.getAttribute('x2') || node.getAttribute('x1'));
          const y2 = parseFloat(node.getAttribute('y2') || node.getAttribute('y1'));
          if (Number.isFinite(x2) && Number.isFinite(y2)) pt = [x2, y2];
        } else if (tag === 'polygon' || tag === 'polyline') {
          const nums = (node.getAttribute('points') || '').trim().split(/[\s,]+/).map(Number);
          if (nums.length >= 2 && Number.isFinite(nums[nums.length - 2]) && Number.isFinite(nums[nums.length - 1])) {
            pt = [nums[nums.length - 2], nums[nums.length - 1]];
          }
        } else if (tag === 'use' || tag === 'text') {
          const x = parseFloat(node.getAttribute('x') || '0');
          const y = parseFloat(node.getAttribute('y') || '0');
          if (Number.isFinite(x) && Number.isFinite(y)) pt = [x, y];
        }
        return pt ? [pt[0] + tx, pt[1] + ty] : null;
      }

      const liveTracker = {
        svgStart: -1,
        cut: 0,
        stack: [],
        viewBox: [0, 0, 2048, 2048],
        elements: 0,
        paths: 0,
        lastPt: null,
        skipDepth: 0,
        safeChunks: [],
        closed: false,
        reset() {
          this.svgStart = -1;
          this.cut = 0;
          this.stack = [];
          this.viewBox = [0, 0, 2048, 2048];
          this.elements = 0;
          this.paths = 0;
          this.lastPt = null;
          this.skipDepth = 0;
          this.safeChunks = [];
          this.closed = false;
        },
        consume(raw) {
          if (!raw) return false;
          if (this.svgStart < 0) {
            const idx = raw.search(/<svg\b/i);
            if (idx < 0) return false;
            const gt = raw.indexOf('>', idx);
            if (gt < 0) return false;
            const openTag = raw.slice(idx, gt + 1);
            this.svgStart = idx;
            this.cut = gt + 1;
            this.viewBox = parseViewBoxFromOpenTag(openTag);
            this.safeChunks.push(openTag);
          }
          if (this.closed) return false;
          const lastGt = raw.lastIndexOf('>');
          if (lastGt < this.cut) return false;
          const delta = raw.slice(this.cut, lastGt + 1);
          const tagRe = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<(\/?)([a-zA-Z][\w:-]*)((?:"[^"]*"|'[^']*'|[^"'>])*)>/g;
          let m;
          let textFrom = 0;
          let consumed = 0;
          let updated = false;
          while ((m = tagRe.exec(delta)) !== null) {
            const full = m[0];
            if (m.index > textFrom && this.skipDepth === 0) {
              this.safeChunks.push(delta.slice(textFrom, m.index));
            }
            textFrom = tagRe.lastIndex;
            consumed = tagRe.lastIndex;
            if (full.startsWith('<!--') || full.startsWith('<?')) continue;
            const isClose = Boolean(m[1]);
            const name = m[2];
            const low = name.toLowerCase();
            const attrs = m[3] || '';
            const selfClosing = /\/\s*$/.test(attrs);
            if (!isClose) {
              if (VOID_SKIP_TAGS.has(low)) {
                if (!selfClosing) this.skipDepth += 1;
                continue;
              }
              if (this.skipDepth > 0) continue;
              this.safeChunks.push(full);
              this.elements += 1;
              if (low === 'path') this.paths += 1;
              if (DRAW_TAGS.has(low)) {
                const pt = extractElementTipFromAttrs(low, attrs);
                if (pt) this.lastPt = pt;
              }
              if (!selfClosing) {
                this.stack.push(name);
              }
              updated = true;
            } else {
              if (VOID_SKIP_TAGS.has(low)) {
                this.skipDepth = Math.max(0, this.skipDepth - 1);
                continue;
              }
              if (this.skipDepth > 0) continue;
              this.safeChunks.push(full);
              if (low === 'svg') {
                this.stack.length = 0;
                this.closed = true;
                updated = true;
                break;
              }
              for (let k = this.stack.length - 1; k >= 0; k--) {
                if (this.stack[k].toLowerCase() === low) {
                  this.stack.length = k;
                  break;
                }
              }
              updated = true;
            }
          }
          if (consumed > 0) {
            this.cut += consumed;
          }
          return updated;
        },
        buildWellFormedSvg() {
          if (this.svgStart < 0 || !this.safeChunks.length) return '';
          let tail = '';
          if (!this.closed) {
            for (let k = this.stack.length - 1; k >= 0; k--) {
              tail += '</' + this.stack[k] + '>';
            }
            tail += '</svg>';
          }
          return ensureSvgNamespace(this.safeChunks.join('') + tail);
        },
      };

      function positionLiveCursor(pt, viewBox) {
        if (!pt || liveSvgImg.hidden || state.stageMode !== 'live') {
          liveCursor.hidden = true;
          return;
        }
        const wrapRect = liveDrawWrap.getBoundingClientRect();
        const imgRect = liveSvgImg.getBoundingClientRect();
        if (!wrapRect.width || !imgRect.width || !imgRect.height) {
          liveCursor.hidden = true;
          return;
        }
        const vb = viewBox && viewBox.length === 4 ? viewBox : [0, 0, 2048, 2048];
        const natW = liveSvgImg.naturalWidth || vb[2] || 2048;
        const natH = liveSvgImg.naturalHeight || vb[3] || 2048;
        const scale = Math.min(imgRect.width / natW, imgRect.height / natH);
        const drawW = natW * scale;
        const drawH = natH * scale;
        const originX = (imgRect.left - wrapRect.left) + (imgRect.width - drawW) / 2;
        const originY = (imgRect.top - wrapRect.top) + (imgRect.height - drawH) / 2;
        const nx = (pt[0] - vb[0]) / (vb[2] || 2048);
        const ny = (pt[1] - vb[1]) / (vb[3] || 2048);
        const px = originX + Math.max(0, Math.min(1, nx)) * drawW - 2;
        const py = originY + Math.max(0, Math.min(1, ny)) * drawH - 2;
        rootEl.style.setProperty('--cursor-x', px.toFixed(1) + 'px');
        rootEl.style.setProperty('--cursor-y', py.toFixed(1) + 'px');
        liveCursor.hidden = false;
      }

      function swapLiveSvgBlob(svgText, pt, viewBox, cachedUrl) {
        state.lastCursorPt = pt || null;
        state.lastViewBox = viewBox || [0, 0, 2048, 2048];
        if (!svgText) {
          revokeUrl(state.liveBlobUrl);
          state.liveBlobUrl = '';
          liveSvgImg.hidden = true;
          liveSvgImg.removeAttribute('src');
          liveDrawEmpty.hidden = false;
          liveCursor.hidden = true;
          return;
        }
        if (cachedUrl) {
          liveSvgImg.hidden = false;
          liveDrawEmpty.hidden = true;
          liveSvgImg.onload = () => positionLiveCursor(state.lastCursorPt, state.lastViewBox);
          liveSvgImg.src = cachedUrl;
          if (liveSvgImg.complete) positionLiveCursor(state.lastCursorPt, state.lastViewBox);
          return;
        }
        const seq = ++state.liveSwapSeq;
        const nextUrl = URL.createObjectURL(new Blob([ensureSvgNamespace(svgText)], { type: 'image/svg+xml' }));
        const probe = new Image();
        probe.onload = () => {
          if (seq !== state.liveSwapSeq) {
            URL.revokeObjectURL(nextUrl);
            return;
          }
          const prev = state.liveBlobUrl;
          state.liveBlobUrl = nextUrl;
          liveSvgImg.hidden = false;
          liveDrawEmpty.hidden = true;
          liveSvgImg.src = nextUrl;
          requestAnimationFrame(() => positionLiveCursor(state.lastCursorPt, state.lastViewBox));
          if (prev && prev !== nextUrl) revokeUrl(prev);
        };
        probe.onerror = () => {
          URL.revokeObjectURL(nextUrl);
        };
        probe.src = nextUrl;
      }

      function resetReplay() {
        if (replay.rafId) {
          cancelAnimationFrame(replay.rafId);
          replay.rafId = 0;
        }
        replay.playing = false;
        replay.idx = 0;
        replay.lastTs = 0;
        replay.lastSnapAt = 0;
        replay.lastSnapCount = 0;
        for (const fr of replay.frames) {
          if (fr.blobUrl) revokeUrl(fr.blobUrl);
        }
        replay.frames = [];
        replayBar.hidden = true;
        replayScrubber.min = '0';
        replayScrubber.max = '0';
        replayScrubber.value = '0';
        replayFrameInfo.textContent = '0 / 0 帧';
        replayPlayBtn.textContent = '播放';
        liveCaret.hidden = true;
      }

      function formatCodeTail(text, maxChars) {
        if (!text) return '';
        if (text.length <= maxChars) return text;
        const cut = text.indexOf('\n', text.length - maxChars);
        return cut > 0 ? text.slice(cut + 1) : text.slice(text.length - maxChars);
      }

      function pushReplayFrame(svg, codeTail, pt, viewBox, tokens, elements) {
        if (!svg) return;
        const prev = replay.frames[replay.frames.length - 1];
        if (prev && prev.svg === svg) return;
        replay.frames.push({
          svg,
          codeTail: codeTail || '',
          pt: pt || null,
          viewBox: viewBox || [0, 0, 2048, 2048],
          tokens: tokens || 0,
          elements: elements || 0,
          blobUrl: '',
        });
        if (replay.frames.length > 160) {
          const kept = [];
          for (let i = 0; i < replay.frames.length; i += 2) {
            kept.push(replay.frames[i]);
          }
          const last = replay.frames[replay.frames.length - 1];
          if (kept[kept.length - 1] !== last) kept.push(last);
          for (let i = 1; i < replay.frames.length - 1; i += 2) {
            if (replay.frames[i].blobUrl) revokeUrl(replay.frames[i].blobUrl);
          }
          replay.frames = kept;
        }
      }

      function synthesizeReplayFrames(finalSvg) {
        const namespaced = ensureSvgNamespace(finalSvg);
        const parser = new DOMParser();
        const doc = parser.parseFromString(namespaced, 'image/svg+xml');
        if (doc.querySelector('parsererror')) return;
        const svgRoot = doc.documentElement;
        if (!svgRoot || svgRoot.nodeName.toLowerCase() !== 'svg') return;
        const vb = parseViewBoxFromOpenTag(namespaced.slice(0, namespaced.indexOf('>') + 1));
        const prims = Array.from(svgRoot.querySelectorAll('path, rect, circle, ellipse, line, polygon, polyline, text, use'));
        if (!prims.length) return;

        const targetSteps = Math.min(72, prims.length);
        const stepSize = Math.max(1, Math.ceil(prims.length / targetSteps));
        const ser = new XMLSerializer();

        for (let end = stepSize; end < prims.length; end += stepSize) {
          const hiddenNodes = [];
          for (let j = end; j < prims.length; j++) {
            const p = prims[j];
            hiddenNodes.push([p, p.getAttribute('display')]);
            p.setAttribute('display', 'none');
          }
          const frameSvg = ensureSvgNamespace(ser.serializeToString(svgRoot));
          for (const [p, origDisp] of hiddenNodes) {
            if (origDisp === null) p.removeAttribute('display');
            else p.setAttribute('display', origDisp);
          }
          const tipNode = prims[end - 1];
          const pt = extractElementTipFromNode(tipNode);
          const snippet = prims.slice(Math.max(0, end - 18), end).map((n) => ser.serializeToString(n)).join('\n');
          pushReplayFrame(frameSvg, snippet, pt, vb, Math.round((end / prims.length) * (state.lastTotalTokens || 0)), end);
        }
        const finalPt = extractElementTipFromNode(prims[prims.length - 1]);
        pushReplayFrame(namespaced, formatCodeTail(namespaced, 2400), finalPt, vb, state.lastTotalTokens || 0, prims.length);
      }

      function showReplayFrame(index) {
        if (!replay.frames.length) return;
        const idx = Math.max(0, Math.min(replay.frames.length - 1, Math.floor(index)));
        replay.idx = idx;
        const fr = replay.frames[idx];
        if (!fr.blobUrl) {
          fr.blobUrl = URL.createObjectURL(new Blob([fr.svg], { type: 'image/svg+xml' }));
        }
        const isLast = idx === replay.frames.length - 1;
        swapLiveSvgBlob(fr.svg, isLast ? null : fr.pt, fr.viewBox, fr.blobUrl);
        liveDrawMeta.textContent = (fr.elements || 0) + ' 元素';
        liveCodeMeta.textContent = fr.tokens ? (fr.tokens + ' tokens') : ((fr.elements || 0) + ' 元素');
        liveCodeContent.textContent = fr.codeTail || formatCodeTail(fr.svg, 2400);
        liveCodeScroll.scrollTop = liveCodeScroll.scrollHeight;
        liveCaret.hidden = isLast && !replay.playing;
        replayScrubber.value = String(idx);
        replayFrameInfo.textContent = (idx + 1) + ' / ' + replay.frames.length + ' 帧';
      }

      function replayTick(ts) {
        if (!replay.playing || !replay.frames.length) {
          replay.rafId = 0;
          return;
        }
        if (!replay.lastTs) replay.lastTs = ts;
        const dt = (ts - replay.lastTs) / 1000;
        replay.lastTs = ts;
        const speed = parseFloat(replaySpeedSelect.value || '2') || 2;
        const nextFloat = replay.idx + dt * 10 * speed;
        if (nextFloat >= replay.frames.length - 1) {
          replay.idx = 0;
        } else {
          replay.idx = nextFloat;
        }
        showReplayFrame(replay.idx);
        replay.rafId = requestAnimationFrame(replayTick);
      }

      function setReplayPlaying(shouldPlay) {
        replay.playing = shouldPlay && replay.frames.length > 1;
        replayPlayBtn.textContent = replay.playing ? '暂停' : '播放';
        if (replay.playing) {
          replay.lastTs = 0;
          if (!replay.rafId) replay.rafId = requestAnimationFrame(replayTick);
        } else if (replay.rafId) {
          cancelAnimationFrame(replay.rafId);
          replay.rafId = 0;
        }
      }

      function activateReplay(finalSvg) {
        if (replay.frames.length < 6 && finalSvg) {
          for (const fr of replay.frames) {
            if (fr.blobUrl) revokeUrl(fr.blobUrl);
          }
          replay.frames = [];
          synthesizeReplayFrames(finalSvg);
        } else if (finalSvg) {
          pushReplayFrame(
            ensureSvgNamespace(finalSvg),
            formatCodeTail(finalSvg, 2400),
            liveTracker.lastPt,
            liveTracker.viewBox,
            0,
            liveTracker.elements
          );
        }
        if (!replay.frames.length) return;
        replayBar.hidden = false;
        replayScrubber.min = '0';
        replayScrubber.max = String(replay.frames.length - 1);
        const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (reduceMotion || replay.frames.length < 2) {
          showReplayFrame(replay.frames.length - 1);
          setReplayPlaying(false);
        } else {
          showReplayFrame(0);
          setReplayPlaying(state.stageMode === 'live');
        }
      }

      function drawArrowCursorOnCanvas(ctx, x, y) {
        ctx.save();
        ctx.translate(x, y);
        ctx.shadowColor = 'rgba(0, 0, 0, 0.42)';
        ctx.shadowBlur = 4;
        ctx.shadowOffsetY = 1.5;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(7, 17);
        ctx.lineTo(10, 10);
        ctx.lineTo(17, 7);
        ctx.closePath();
        ctx.fillStyle = '#ffffff';
        ctx.fill();
        ctx.shadowColor = 'transparent';
        ctx.strokeStyle = '#101720';
        ctx.lineWidth = 1.6;
        ctx.lineJoin = 'round';
        ctx.stroke();
        ctx.restore();
      }

      async function exportReplayWebM() {
        if (!replay.frames.length || replay.exporting) return;
        if (typeof MediaRecorder === 'undefined' || !HTMLCanvasElement.prototype.captureStream) {
          showError('当前浏览器不支持 MediaRecorder WebM 录制导出');
          return;
        }
        replay.exporting = true;
        const wasPlaying = replay.playing;
        setReplayPlaying(false);
        replayExportBtn.disabled = true;
        replayExportBtn.textContent = '录制中...';

        const W = 1280;
        const H = 440;
        const canvas = document.createElement('canvas');
        canvas.width = W;
        canvas.height = H;
        const ctx = canvas.getContext('2d');

        const stream = canvas.captureStream(30);
        const mime = MediaRecorder.isTypeSupported('video/webm;codecs=vp9') ? 'video/webm;codecs=vp9' : 'video/webm';
        const recorder = new MediaRecorder(stream, { mimeType: mime });
        const chunks = [];
        recorder.ondataavailable = (ev) => { if (ev.data && ev.data.size) chunks.push(ev.data); };
        const stopped = new Promise((resolve) => { recorder.onstop = resolve; });

        const loadImg = (src) => new Promise((resolve) => {
          const im = new Image();
          im.onload = () => resolve(im);
          im.onerror = () => resolve(null);
          im.src = src;
        });

        let srcImg = null;
        if (state.sourceUrl) {
          srcImg = await loadImg(state.sourceUrl);
        }

        const renderPanelFrame = (fr, svgImg, idx) => {
          const isDark = rootEl.getAttribute('data-theme') === 'dark' ||
            (!rootEl.hasAttribute('data-theme') && window.matchMedia('(prefers-color-scheme: dark)').matches);
          ctx.fillStyle = isDark ? '#0b1017' : '#f3f5f7';
          ctx.fillRect(0, 0, W, H);
          const panels = [
            { x: 0, w: 340, title: '参考原图' },
            { x: 340, w: 480, title: '实时绘制' },
            { x: 820, w: 460, title: 'SVG 代码流' },
          ];
          for (const p of panels) {
            ctx.fillStyle = isDark ? '#121923' : '#ffffff';
            ctx.fillRect(p.x, 0, p.w, 34);
            ctx.fillStyle = isDark ? '#9aa8bc' : '#4b5869';
            ctx.font = '600 13px sans-serif';
            ctx.fillText(p.title, p.x + 14, 22);
            ctx.strokeStyle = isDark ? '#273244' : '#d5dce4';
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(p.x, 34.5);
            ctx.lineTo(p.x + p.w, 34.5);
            ctx.stroke();
            if (p.x > 0) {
              ctx.beginPath();
              ctx.moveTo(p.x + 0.5, 0);
              ctx.lineTo(p.x + 0.5, H);
              ctx.stroke();
            }
          }
          // Left: source image
          if (srcImg && srcImg.naturalWidth) {
            const pad = 16;
            const aw = 340 - pad * 2;
            const ah = H - 34 - pad * 2;
            const sc = Math.min(aw / srcImg.naturalWidth, ah / srcImg.naturalHeight);
            const dw = srcImg.naturalWidth * sc;
            const dh = srcImg.naturalHeight * sc;
            ctx.drawImage(srcImg, pad + (aw - dw) / 2, 34 + pad + (ah - dh) / 2, dw, dh);
          }
          // Center: live SVG + cursor
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(341, 35, 478, H - 35);
          if (svgImg && svgImg.naturalWidth) {
            const pad = 16;
            const aw = 480 - pad * 2;
            const ah = H - 34 - pad * 2;
            const vb = fr.viewBox || [0, 0, 2048, 2048];
            const natW = svgImg.naturalWidth || vb[2] || 2048;
            const natH = svgImg.naturalHeight || vb[3] || 2048;
            const sc = Math.min(aw / natW, ah / natH);
            const dw = natW * sc;
            const dh = natH * sc;
            const ox = 340 + pad + (aw - dw) / 2;
            const oy = 34 + pad + (ah - dh) / 2;
            ctx.drawImage(svgImg, ox, oy, dw, dh);
            if (fr.pt && idx < replay.frames.length - 1) {
              const nx = Math.max(0, Math.min(1, (fr.pt[0] - vb[0]) / (vb[2] || 2048)));
              const ny = Math.max(0, Math.min(1, (fr.pt[1] - vb[1]) / (vb[3] || 2048)));
              drawArrowCursorOnCanvas(ctx, ox + nx * dw, oy + ny * dh);
            }
          }
          // Right: code lines
          ctx.fillStyle = isDark ? '#121923' : '#ffffff';
          ctx.fillRect(821, 35, 459, H - 35);
          ctx.fillStyle = isDark ? '#edf2f8' : '#101720';
          ctx.font = '12px monospace';
          const lines = (fr.codeTail || '').split('\n').slice(-20);
          let y = 56;
          for (const ln of lines) {
            ctx.fillText(ln.slice(0, 56), 836, y);
            y += 18;
          }
        };

        try {
          recorder.start(150);
          for (let i = 0; i < replay.frames.length; i++) {
            const fr = replay.frames[i];
            const url = fr.blobUrl || URL.createObjectURL(new Blob([fr.svg], { type: 'image/svg+xml' }));
            const im = await loadImg(url);
            if (!fr.blobUrl) URL.revokeObjectURL(url);
            renderPanelFrame(fr, im, i);
            await new Promise((r) => setTimeout(r, 70));
          }
          await new Promise((r) => setTimeout(r, 350));
          recorder.stop();
          await stopped;
          const outBlob = new Blob(chunks, { type: 'video/webm' });
          const base = (state.sourceName || 'unlimited-svg').replace(/\.[^.]+$/, '');
          downloadBlob(outBlob, base + '-timelapse.webm');
          setStatus('已导出生成过程 WebM 视频', 'ok');
        } catch (err) {
          showError('导出 WebM 失败: ' + (err && err.message ? err.message : err));
        } finally {
          replay.exporting = false;
          replayExportBtn.disabled = false;
          replayExportBtn.textContent = '导出 WebM';
          if (wasPlaying) setReplayPlaying(true);
        }
      }

      function analyzeSvgClient(svgText) {
        const bytes = new Blob([svgText]).size;
        if (!svgText) {
          return { paths: 0, elements: 0, bytes, valid: false, label: '待机', state: 'ok' };
        }
        const parser = new DOMParser();
        const doc = parser.parseFromString(ensureSvgNamespace(svgText), 'image/svg+xml');
        const hasErr = Boolean(doc.querySelector('parsererror'));
        const root = doc.documentElement;
        if (hasErr || !root || root.nodeName.toLowerCase() !== 'svg') {
          const pathApprox = (svgText.match(/<path\b/gi) || []).length;
          return { paths: pathApprox, elements: pathApprox, bytes, valid: false, label: '预览片段', state: 'warn' };
        }
        const paths = root.querySelectorAll('path').length;
        const elements = root.querySelectorAll('*').length;
        return { paths, elements, bytes, valid: true, label: '有效 XML', state: 'ok' };
      }

      function prettyFormatXml(xml) {
        const cleaned = xml.replace(/>\s*</g, '><').trim();
        const tokens = cleaned.replace(/(>)(<)(\/*)/g, '$1\n$2$3').split('\n');
        let indent = 0;
        const out = [];
        for (const line of tokens) {
          if (/^<\/\w/.test(line)) {
            indent = Math.max(0, indent - 1);
          }
          out.push('  '.repeat(indent) + line);
          if (/^<\w[^>]*[^/]>.*$/.test(line) && !/<\/\w+>$/.test(line)) {
            indent += 1;
          }
        }
        return out.join('\n');
      }

      function applyZoomPan() {
        rootEl.style.setProperty('--zoom-scale', String(state.zoom));
        rootEl.style.setProperty('--pan-x', state.panX.toFixed(1) + 'px');
        rootEl.style.setProperty('--pan-y', state.panY.toFixed(1) + 'px');
        zoomReadout.textContent = Math.round(state.zoom * 100) + '%';
      }

      function resetViewTransform() {
        state.zoom = 1;
        state.panX = 0;
        state.panY = 0;
        applyZoomPan();
      }

      function setSplitPct(pct) {
        const clamped = Math.max(0, Math.min(100, pct));
        state.splitPct = clamped;
        rootEl.style.setProperty('--split-pct', clamped.toFixed(2) + '%');
        splitHandle.setAttribute('aria-valuenow', String(Math.round(clamped)));
      }

      function setStageMode(mode) {
        state.stageMode = mode;
        document.querySelectorAll('[data-stage-mode]').forEach((btn) => {
          btn.setAttribute('aria-pressed', btn.dataset.stageMode === mode ? 'true' : 'false');
        });
        backdropGroup.hidden = mode === 'code';
        if (mode !== 'live' && replay.playing) {
          setReplayPlaying(false);
        }
        renderStage();
      }

      function setBackdrop(kind) {
        state.backdrop = kind;
        canvasStage.dataset.backdrop = kind;
        document.querySelectorAll('[data-backdrop-choice]').forEach((btn) => {
          btn.setAttribute('aria-pressed', btn.dataset.backdropChoice === kind ? 'true' : 'false');
        });
      }

      function updateTelemetry(stats, usage, elapsedMs, tokPerSec) {
        const completionTokens = (usage && (usage.completion_tokens || usage.tokens)) || 0;
        mTokens.textContent = String(completionTokens);
        mSpeed.textContent = (tokPerSec ? tokPerSec.toFixed(1) : '0.0') + ' tok/s';
        mPaths.textContent = String(stats.paths || 0);
        mElements.textContent = String(stats.elements || 0);
        mBytes.textContent = formatBytes(stats.bytes || 0);
        mElapsed.textContent = ((elapsedMs || 0) / 1000).toFixed(1) + ' s';
        mXml.textContent = stats.label || '待机';
        mXml.dataset.state = stats.state || 'ok';
      }

      function renderStage() {
        const hasSvg = Boolean(state.svgText);
        const hasRaw = Boolean(state.rawText);
        copySvgBtn.disabled = !hasSvg;
        downloadSvgBtn.disabled = !hasSvg;
        exportPngBtn.disabled = !hasSvg;
        formatXmlBtn.disabled = !hasSvg;
        codeCopyBtn.disabled = !(hasSvg || hasRaw);

        if (state.stageMode === 'live') {
          codeStage.hidden = true;
          viewportTransform.hidden = true;
          const showLive = Boolean(state.sourceUrl || state.drivePath || hasSvg || hasRaw || state.streaming || replay.frames.length);
          stageEmpty.hidden = showLive;
          liveStage.hidden = !showLive;
          if (state.sourceUrl) {
            liveSourceImg.hidden = false;
            liveSourceEmpty.hidden = true;
            if (liveSourceImg.getAttribute('src') !== state.sourceUrl) {
              liveSourceImg.src = state.sourceUrl;
            }
            liveSourceMeta.textContent = state.origWidth ? (state.origWidth + 'x' + state.origHeight) : '';
          } else {
            liveSourceImg.hidden = true;
            liveSourceEmpty.hidden = false;
            liveSourceMeta.textContent = state.drivePath ? 'Drive' : '';
          }
          requestAnimationFrame(() => positionLiveCursor(state.lastCursorPt, state.lastViewBox));
          return;
        }

        liveStage.hidden = true;
        if (state.stageMode === 'code') {
          stageEmpty.hidden = true;
          viewportTransform.hidden = true;
          codeStage.hidden = false;
          const displayText = state.isFormatted && state.prettySvg ? state.prettySvg : (state.svgText || state.rawText || '');
          codeContent.textContent = displayText;
          codeSummary.textContent = state.svgText
            ? 'SVG XML (' + formatBytes(new Blob([state.svgText]).size) + ')'
            : (state.rawText ? '正在接收模型输出字符...' : '等待生成 SVG XML...');
          return;
        }

        codeStage.hidden = true;
        if (!hasSvg) {
          stageEmpty.hidden = false;
          viewportTransform.hidden = true;
          return;
        }

        stageEmpty.hidden = true;
        viewportTransform.hidden = false;
        svgRenderImg.hidden = state.stageMode !== 'svg';
        wireframeRenderImg.hidden = state.stageMode !== 'wireframe';
        splitFrame.hidden = state.stageMode !== 'split';

        if (state.stageMode === 'split' && state.sourceUrl) {
          splitSourceImg.src = state.sourceUrl;
        }
      }

      function setSvgResult(svgText, rawText, { final = false, usage = null, elapsedMs = 0, tokPerSec = 0 } = {}) {
        state.svgText = svgText || '';
        state.rawText = rawText || svgText || '';
        state.isFormatted = false;
        state.prettySvg = '';
        formatXmlBtn.textContent = '格式化缩进';

        if (state.svgText) {
          const namespaced = ensureSvgNamespace(state.svgText);
          const nextSvgUrl = URL.createObjectURL(new Blob([namespaced], { type: 'image/svg+xml' }));
          const nextWireUrl = URL.createObjectURL(new Blob([makeWireframeSvg(namespaced)], { type: 'image/svg+xml' }));
          revokeUrl(state.svgBlobUrl);
          revokeUrl(state.wireBlobUrl);
          state.svgBlobUrl = nextSvgUrl;
          state.wireBlobUrl = nextWireUrl;
          svgRenderImg.src = nextSvgUrl;
          splitSvgImg.src = nextSvgUrl;
          wireframeRenderImg.src = nextWireUrl;
        }

        const clientStats = analyzeSvgClient(state.svgText);
        if (final && !state.svgText && state.rawText) {
          clientStats.label = '未闭合 SVG';
          clientStats.state = 'error';
        }
        updateTelemetry(clientStats, usage, elapsedMs, tokPerSec);
        renderStage();
      }

      function drawPaddedPreview(img) {
        const ctx = paddedCanvas.getContext('2d');
        const size = paddedCanvas.width;
        ctx.fillStyle = '#7f7f7f';
        ctx.fillRect(0, 0, size, size);
        const iw = img.naturalWidth || img.width || 1;
        const ih = img.naturalHeight || img.height || 1;
        const scale = Math.min(size / iw, size / ih);
        const w = iw * scale;
        const h = ih * scale;
        const x = (size - w) / 2;
        const y = (size - h) / 2;
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(x, y, w, h);
        ctx.drawImage(img, x, y, w, h);
      }

      function updateSourcePreviewVisibility() {
        const hasSource = Boolean(state.sourceUrl);
        dropZone.classList.toggle('has-image', hasSource);
        dropPrompt.hidden = hasSource;
        dropHint.hidden = hasSource;
        if (!hasSource) {
          sourceThumb.hidden = true;
          paddedCanvas.hidden = true;
          return;
        }
        const showPadded = togglePadded.checked;
        sourceThumb.hidden = showPadded;
        paddedCanvas.hidden = !showPadded;
      }

      function loadSourceBlob(blobOrFile, name, drivePath) {
        showError('');
        const isUrlString = typeof blobOrFile === 'string';
        state.file = (drivePath || isUrlString) ? null : blobOrFile;
        state.drivePath = drivePath || '';
        state.sourceName = name || 'image.png';
        const url = isUrlString ? blobOrFile : URL.createObjectURL(blobOrFile);
        revokeUrl(state.sourceUrl);
        state.sourceUrl = url;
        sourceThumb.onload = () => {
          state.origWidth = sourceThumb.naturalWidth;
          state.origHeight = sourceThumb.naturalHeight;
          inputMeta.textContent = state.sourceName + ' · ' + state.origWidth + 'x' + state.origHeight;
          drawPaddedPreview(sourceThumb);
          updateSourcePreviewVisibility();
        };
        sourceThumb.src = url;
        splitSourceImg.src = url;
        convertBtn.disabled = false;
        renderStage();
      }

      function createSampleGraphic(kind) {
        const canvas = document.createElement('canvas');
        canvas.width = 768;
        canvas.height = 768;
        const ctx = canvas.getContext('2d');
        if (kind === 'emblem') {
          ctx.clearRect(0, 0, 768, 768);
        } else {
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, 768, 768);
        }
        if (kind === 'blueprint') {
          ctx.strokeStyle = '#14213d';
          ctx.lineWidth = 6;
          ctx.strokeRect(96, 128, 576, 460);
          ctx.strokeStyle = '#1652f0';
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(96, 360);
          ctx.lineTo(420, 360);
          ctx.lineTo(420, 588);
          ctx.moveTo(420, 128);
          ctx.lineTo(420, 290);
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(420, 360, 88, Math.PI, Math.PI * 1.5);
          ctx.stroke();
          ctx.fillStyle = '#14213d';
          ctx.font = 'bold 28px sans-serif';
          ctx.fillText('STUDIO WING A', 132, 232);
          ctx.fillText('GALLERY 12.4m', 452, 472);
        } else if (kind === 'chart') {
          ctx.strokeStyle = '#1f2937';
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.moveTo(110, 110);
          ctx.lineTo(110, 620);
          ctx.lineTo(660, 620);
          ctx.stroke();
          const bars = [
            { x: 160, h: 210, c: '#1652f0', lbl: 'Q1' },
            { x: 280, h: 340, c: '#0f766e', lbl: 'Q2' },
            { x: 400, h: 280, c: '#d97706', lbl: 'Q3' },
            { x: 520, h: 430, c: '#1652f0', lbl: 'Q4' },
          ];
          ctx.font = 'bold 26px sans-serif';
          for (const b of bars) {
            ctx.fillStyle = b.c;
            ctx.fillRect(b.x, 620 - b.h, 76, b.h);
            ctx.fillStyle = '#111827';
            ctx.fillText(b.lbl, b.x + 18, 662);
          }
        } else {
          ctx.translate(384, 384);
          ctx.strokeStyle = '#0f766e';
          ctx.lineWidth = 10;
          ctx.beginPath();
          ctx.arc(0, 0, 250, 0, Math.PI * 2);
          ctx.stroke();
          for (let i = 0; i < 6; i++) {
            ctx.save();
            ctx.rotate((Math.PI / 3) * i);
            ctx.fillStyle = i % 2 === 0 ? '#157a47' : '#1652f0';
            ctx.beginPath();
            ctx.moveTo(0, -28);
            ctx.quadraticCurveTo(96, -110, 0, -200);
            ctx.quadraticCurveTo(-96, -110, 0, -28);
            ctx.fill();
            ctx.restore();
          }
          ctx.fillStyle = '#ffffff';
          ctx.beginPath();
          ctx.arc(0, 0, 38, 0, Math.PI * 2);
          ctx.fill();
        }
        canvas.toBlob((blob) => {
          if (blob) {
            loadSourceBlob(blob, 'sample-' + kind + '.png', '');
          }
        }, 'image/png');
      }

      async function runConvert() {
        if (state.streaming) {
          if (state.abortCtrl) state.abortCtrl.abort();
          return;
        }
        if (!state.file && !state.drivePath) {
          showError('请先选择本地图像、内置示例或 Drive 图片');
          return;
        }
        showError('');
        resetReplay();
        liveTracker.reset();
        swapLiveSvgBlob('', null, [0, 0, 2048, 2048]);
        liveDrawMeta.textContent = '';
        liveCodeMeta.textContent = '';
        liveCodeContent.textContent = '';
        liveCaret.hidden = false;
        setStageMode('live');

        state.streaming = true;
        state.abortCtrl = new AbortController();
        state.lastPreviewAt = 0;
        convertBtn.textContent = '停止生成';
        convertBtn.classList.add('is-stop');
        progressBar.classList.add('is-active');
        setStatus('正在预处理并生成矢量路径...', 'busy');
        setSvgResult('', '', { final: false, usage: null, elapsedMs: 0, tokPerSec: 0 });

        const form = new FormData();
        if (state.drivePath) {
          form.append('drive_path', state.drivePath);
        } else if (state.file) {
          form.append('file', state.file, state.sourceName || 'image.png');
        }
        form.append('temperature', tempRange.value);
        form.append('top_p', topPRange.value);
        form.append('top_k', topKRange.value);
        form.append('repetition_penalty', repRange.value);
        form.append('max_tokens', tokensRange.value);
        form.append('save_to_drive', saveHistoryCheck.checked ? 'true' : 'false');

        const startedAt = performance.now();
        let rawAcc = '';
        let estTokens = 0;
        let finished = false;

        try {
          const resp = await fetch('/api/convert/stream', {
            method: 'POST',
            body: form,
            signal: state.abortCtrl.signal,
          });
          if (!resp.ok) {
            const errText = await resp.text();
            let detail = errText;
            try {
              const parsed = JSON.parse(errText);
              detail = parsed.error || errText;
            } catch (_) {}
            throw new Error(detail || ('HTTP ' + resp.status));
          }
          const reader = resp.body.getReader();
          const decoder = new TextDecoder();
          let buf = '';

          const handleEvent = (eventName, dataStr) => {
            if (!dataStr) return;
            const payload = JSON.parse(dataStr);
            if (eventName === 'delta') {
              rawAcc += payload.delta || '';
              estTokens = payload.tokens || (estTokens + 1);
              const elapsedMs = performance.now() - startedAt;
              const tps = elapsedMs > 0 ? (estTokens / (elapsedMs / 1000)) : 0;

              liveTracker.consume(rawAcc);
              const codeTail = formatCodeTail(rawAcc, 2600);
              liveCodeContent.textContent = codeTail;
              liveCodeScroll.scrollTop = liveCodeScroll.scrollHeight;
              liveCodeMeta.textContent = estTokens + ' tokens';
              liveDrawMeta.textContent = liveTracker.elements + ' 元素';

              const now = performance.now();
              if (now - state.lastPreviewAt > 120) {
                state.lastPreviewAt = now;
                const partial = liveTracker.buildWellFormedSvg() || buildPartialPreview(rawAcc);
                if (partial) {
                  swapLiveSvgBlob(partial, liveTracker.lastPt, liveTracker.viewBox);
                  if (now - replay.lastSnapAt >= 180 || liveTracker.elements - replay.lastSnapCount >= 3) {
                    replay.lastSnapAt = now;
                    replay.lastSnapCount = liveTracker.elements;
                    pushReplayFrame(partial, codeTail, liveTracker.lastPt, liveTracker.viewBox, estTokens, liveTracker.elements);
                  }
                }
                setSvgResult(partial, rawAcc, {
                  final: false,
                  usage: { completion_tokens: estTokens },
                  elapsedMs,
                  tokPerSec: tps,
                });
              } else {
                mTokens.textContent = String(estTokens);
                mSpeed.textContent = tps.toFixed(1) + ' tok/s';
                mElapsed.textContent = (elapsedMs / 1000).toFixed(1) + ' s';
                if (state.stageMode === 'code') {
                  codeContent.textContent = rawAcc;
                }
              }
            } else if (eventName === 'done') {
              finished = true;
              const finalRaw = payload.raw || rawAcc;
              liveTracker.consume(finalRaw);
              const finalSvg = payload.svg || liveTracker.buildWellFormedSvg() || buildPartialPreview(finalRaw);
              liveCaret.hidden = true;
              liveCodeContent.textContent = formatCodeTail(finalSvg || finalRaw, 2600);
              liveCodeScroll.scrollTop = liveCodeScroll.scrollHeight;
              if (finalSvg) {
                swapLiveSvgBlob(finalSvg, null, liveTracker.viewBox);
              }
              setSvgResult(finalSvg, finalRaw, {
                final: true,
                usage: payload.usage || { completion_tokens: estTokens },
                elapsedMs: payload.elapsed_ms || (performance.now() - startedAt),
                tokPerSec: payload.tokens_per_sec || 0,
              });
              state.lastTotalTokens = (payload.usage && payload.usage.completion_tokens) || estTokens;
              if (finalSvg) {
                activateReplay(finalSvg);
              }
              if (payload.complete && payload.xml_valid) {
                setStatus('矢量化完成', 'ok');
              } else if (payload.svg) {
                setStatus('生成完成但 XML 校验异常', 'warn');
              } else {
                setStatus('输出未包含完整 </svg>，可适当提高 Max Tokens', 'warn');
              }
            } else if (eventName === 'error') {
              throw new Error(payload.error || '生成失败');
            }
          };

          while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            let sepIdx;
            while ((sepIdx = buf.indexOf('\n\n')) >= 0) {
              const frame = buf.slice(0, sepIdx);
              buf = buf.slice(sepIdx + 2);
              let ev = 'message';
              const dataLines = [];
              for (const line of frame.split(/\r?\n/)) {
                if (line.startsWith('event:')) ev = line.slice(6).trim();
                else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart());
              }
              if (dataLines.length) {
                handleEvent(ev, dataLines.join('\n'));
              }
            }
          }
          if (!finished && rawAcc) {
            const partial = buildPartialPreview(rawAcc);
            setSvgResult(partial, rawAcc, {
              final: true,
              usage: { completion_tokens: estTokens },
              elapsedMs: performance.now() - startedAt,
              tokPerSec: 0,
            });
          }
        } catch (err) {
          if (err && err.name === 'AbortError') {
            setStatus('已中止生成', 'warn');
          } else {
            const msg = (err && err.message) ? err.message : String(err);
            showError(msg);
            setStatus('生成失败', 'error');
          }
        } finally {
          state.streaming = false;
          state.abortCtrl = null;
          liveCaret.hidden = true;
          convertBtn.textContent = '开始矢量化';
          convertBtn.classList.remove('is-stop');
          progressBar.classList.remove('is-active');
        }
      }

      function downloadBlob(blob, filename) {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }

      function exportPng() {
        if (!state.svgText) return;
        const scale = Number(pngScaleSelect.value || '2');
        const namespaced = ensureSvgNamespace(state.svgText);
        const blobUrl = URL.createObjectURL(new Blob([namespaced], { type: 'image/svg+xml' }));
        const img = new Image();
        img.onload = () => {
          const w = Math.max(1, (img.naturalWidth || 1024) * scale);
          const h = Math.max(1, (img.naturalHeight || 1024) * scale);
          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(img, 0, 0, w, h);
          URL.revokeObjectURL(blobUrl);
          canvas.toBlob((pngBlob) => {
            if (pngBlob) {
              const base = (state.sourceName || 'vector').replace(/\.[^.]+$/, '');
              downloadBlob(pngBlob, base + '@' + scale + 'x.png');
            }
          }, 'image/png');
        };
        img.onerror = () => {
          URL.revokeObjectURL(blobUrl);
          showError('PNG 栅格化失败，请确认当前 SVG 结构有效');
        };
        img.src = blobUrl;
      }

      async function loadHistory() {
        try {
          const resp = await fetch('/api/history');
          const data = await resp.json();
          const items = data.items || [];
          historyEmpty.hidden = items.length > 0;
          const nodes = [];
          for (const item of items) {
            const card = document.createElement('article');
            card.className = 'history-item';

            const thumbWrap = document.createElement('div');
            thumbWrap.className = 'history-thumb-wrap';
            const img = document.createElement('img');
            img.className = 'history-thumb';
            img.alt = item.source_name || item.id;
            img.src = '/api/history/' + encodeURIComponent(item.id) + '/svg';
            thumbWrap.appendChild(img);
            thumbWrap.addEventListener('click', () => openHistoryItem(item.id));

            const body = document.createElement('div');
            body.className = 'history-body';
            const title = document.createElement('h3');
            title.className = 'history-name';
            title.textContent = item.source_name || item.id;

            const meta = document.createElement('p');
            meta.className = 'history-meta';
            const stats = item.stats || {};
            meta.textContent = (stats.paths || 0) + ' 路径 · ' + formatBytes(stats.bytes || 0) + ' · ' + ((item.elapsed_ms || 0) / 1000).toFixed(1) + 's';

            const actions = document.createElement('div');
            actions.className = 'history-actions';

            const loadBtn = document.createElement('button');
            loadBtn.type = 'button';
            loadBtn.className = 'tool-btn';
            loadBtn.textContent = '载入画布';
            loadBtn.addEventListener('click', () => openHistoryItem(item.id));

            const dlBtn = document.createElement('button');
            dlBtn.type = 'button';
            dlBtn.className = 'tool-btn';
            dlBtn.textContent = '下载';
            dlBtn.addEventListener('click', async () => {
              const r = await fetch('/api/history/' + encodeURIComponent(item.id));
              const d = await r.json();
              if (d.svg) {
                downloadBlob(new Blob([d.svg], { type: 'image/svg+xml' }), (d.source_name || item.id).replace(/\.[^.]+$/, '') + '.svg');
              }
            });

            const delBtn = document.createElement('button');
            delBtn.type = 'button';
            delBtn.className = 'tool-btn tool-btn-danger';
            delBtn.textContent = '删除';
            delBtn.addEventListener('click', () => {
              state.pendingDeleteId = item.id;
              confirmDialog.returnValue = '';
              confirmDialog.showModal();
            });

            actions.append(loadBtn, dlBtn, delBtn);
            body.append(title, meta, actions);
            card.append(thumbWrap, body);
            nodes.push(card);
          }
          historyGrid.replaceChildren(...nodes);
        } catch (err) {
          historyEmpty.hidden = false;
          historyEmpty.textContent = '加载历史记录失败: ' + (err.message || err);
        }
      }

      async function openHistoryItem(id) {
        try {
          const resp = await fetch('/api/history/' + encodeURIComponent(id));
          if (!resp.ok) throw new Error('HTTP ' + resp.status);
          const data = await resp.json();
          if (data.has_source) {
            const srcUrl = '/api/history/' + encodeURIComponent(id) + '/source';
            if (data.drive_path) {
              loadSourceBlob(srcUrl, data.source_name || (id + '.png'), data.drive_path);
            } else {
              const srcResp = await fetch(srcUrl);
              if (srcResp.ok) {
                const srcBlob = await srcResp.blob();
                loadSourceBlob(srcBlob, data.source_name || (id + '.png'), '');
              }
            }
          }
          resetReplay();
          liveTracker.reset();
          setSvgResult(data.svg || '', data.raw || data.svg || '', {
            final: true,
            usage: data.usage || {},
            elapsedMs: data.elapsed_ms || 0,
            tokPerSec: data.tokens_per_sec || 0,
          });
          if (data.svg) {
            liveTracker.consume(data.svg);
            liveCodeContent.textContent = formatCodeTail(data.svg, 2600);
            liveDrawMeta.textContent = liveTracker.elements + ' 元素';
            swapLiveSvgBlob(data.svg, null, liveTracker.viewBox);
            activateReplay(data.svg);
          }
          switchNav('studio');
          setStatus('已载入历史记录 ' + id, 'ok');
        } catch (err) {
          showError('载入历史失败: ' + (err.message || err));
        }
      }

      async function browseDrive() {
        driveError.hidden = true;
        try {
          const resp = await fetch('/api/drive-list', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              inputs: [drivePathInput.value.trim() || '.'],
              recursive: driveRecursiveCheck.checked,
            }),
          });
          const data = await resp.json();
          if (!resp.ok) throw new Error(data.error || ('HTTP ' + resp.status));
          const files = data.files || [];
          const rows = [];
          if (!files.length) {
            const tr = document.createElement('tr');
            const td = document.createElement('td');
            td.colSpan = 4;
            td.textContent = '目录中没有找到受支持的图像文件';
            tr.appendChild(td);
            rows.push(tr);
          } else {
            for (const f of files) {
              const tr = document.createElement('tr');
              const tdName = document.createElement('td');
              tdName.textContent = f.name || '';
              const tdPath = document.createElement('td');
              tdPath.textContent = f.relative_path || f.path || '';
              const tdSize = document.createElement('td');
              tdSize.textContent = formatBytes(f.size || 0);
              const tdAct = document.createElement('td');
              const btn = document.createElement('button');
              btn.type = 'button';
              btn.className = 'tool-btn';
              btn.textContent = '载入矢量化';
              btn.addEventListener('click', () => {
                state.file = null;
                state.drivePath = f.path;
                state.sourceName = f.name || 'drive-image';
                revokeUrl(state.sourceUrl);
                state.sourceUrl = '';
                sourceThumb.hidden = true;
                paddedCanvas.hidden = true;
                dropZone.classList.remove('has-image');
                dropPrompt.hidden = false;
                dropHint.hidden = false;
                inputMeta.textContent = 'Drive: ' + (f.relative_path || f.path);
                convertBtn.disabled = false;
                switchNav('studio');
              });
              tdAct.appendChild(btn);
              tr.append(tdName, tdPath, tdSize, tdAct);
              rows.push(tr);
            }
          }
          driveTbody.replaceChildren(...rows);
        } catch (err) {
          driveError.textContent = err.message || String(err);
          driveError.hidden = false;
        }
      }

      function switchNav(name) {
        state.nav = name;
        document.querySelectorAll('[data-nav]').forEach((btn) => {
          btn.setAttribute('aria-selected', btn.dataset.nav === name ? 'true' : 'false');
        });
        document.getElementById('view-studio').hidden = name !== 'studio';
        document.getElementById('view-history').hidden = name !== 'history';
        document.getElementById('view-drive').hidden = name !== 'drive';
        if (name === 'history') loadHistory();
        if (name === 'drive' && !driveTbody.children.length) browseDrive();
      }

      async function pollHealth() {
        try {
          const resp = await fetch('/health');
          const data = await resp.json();
          if (data.ok && data.vllm_ready) {
            setStatus((data.gpu || 'GPU') + ' · vLLM 就绪', 'ok');
          } else {
            setStatus('vLLM 引擎启动中...', 'warn');
          }
        } catch (_) {
          setStatus('无法连接后端健康检查', 'error');
        }
      }

      /* Event Wiring */
      document.querySelectorAll('[data-nav]').forEach((btn) => {
        btn.addEventListener('click', () => switchNav(btn.dataset.nav));
      });
      document.querySelectorAll('[data-theme-choice]').forEach((btn) => {
        btn.addEventListener('click', () => applyTheme(btn.dataset.themeChoice));
      });
      document.querySelectorAll('[data-preset]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const key = btn.dataset.preset;
          const p = PRESETS[key];
          if (!p) return;
          document.querySelectorAll('[data-preset]').forEach((b) => {
            b.setAttribute('aria-pressed', b.dataset.preset === key ? 'true' : 'false');
          });
          tempRange.value = String(p.temp);
          topPRange.value = String(p.topP);
          topKRange.value = String(p.topK);
          repRange.value = String(p.rep);
          tempVal.textContent = p.temp.toFixed(2);
          topPVal.textContent = p.topP.toFixed(2);
          topKVal.textContent = String(p.topK);
          repVal.textContent = p.rep.toFixed(2);
          presetHint.textContent = p.hint;
        });
      });

      tempRange.addEventListener('input', () => { tempVal.textContent = Number(tempRange.value).toFixed(2); });
      tokensRange.addEventListener('input', () => { tokensVal.textContent = tokensRange.value; });
      topPRange.addEventListener('input', () => { topPVal.textContent = Number(topPRange.value).toFixed(2); });
      topKRange.addEventListener('input', () => { topKVal.textContent = topKRange.value; });
      repRange.addEventListener('input', () => { repVal.textContent = Number(repRange.value).toFixed(2); });

      togglePadded.addEventListener('change', updateSourcePreviewVisibility);
      sampleSelect.addEventListener('change', () => {
        if (sampleSelect.value) {
          createSampleGraphic(sampleSelect.value);
        }
      });

      dropZone.addEventListener('click', () => fileInput.click());
      dropZone.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          fileInput.click();
        }
      });
      fileInput.addEventListener('change', () => {
        if (fileInput.files && fileInput.files[0]) {
          loadSourceBlob(fileInput.files[0], fileInput.files[0].name, '');
        }
      });
      dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('is-dragover');
      });
      dropZone.addEventListener('dragleave', () => dropZone.classList.remove('is-dragover'));
      dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('is-dragover');
        if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
          loadSourceBlob(e.dataTransfer.files[0], e.dataTransfer.files[0].name, '');
        }
      });
      window.addEventListener('paste', (e) => {
        const items = (e.clipboardData && e.clipboardData.items) || [];
        for (const item of items) {
          if (item.type && item.type.startsWith('image/')) {
            const f = item.getAsFile();
            if (f) {
              loadSourceBlob(f, f.name || 'clipboard.png', '');
              break;
            }
          }
        }
      });

      convertBtn.addEventListener('click', runConvert);

      document.querySelectorAll('[data-stage-mode]').forEach((btn) => {
        btn.addEventListener('click', () => setStageMode(btn.dataset.stageMode));
      });
      document.querySelectorAll('[data-backdrop-choice]').forEach((btn) => {
        btn.addEventListener('click', () => setBackdrop(btn.dataset.backdropChoice));
      });

      document.getElementById('zoom-in-btn').addEventListener('click', () => {
        state.zoom = Math.min(8, state.zoom * 1.25);
        applyZoomPan();
      });
      document.getElementById('zoom-out-btn').addEventListener('click', () => {
        state.zoom = Math.max(0.2, state.zoom / 1.25);
        applyZoomPan();
      });
      document.getElementById('zoom-reset-btn').addEventListener('click', resetViewTransform);

      canvasStage.addEventListener('wheel', (e) => {
        if (state.stageMode === 'code' || viewportTransform.hidden) return;
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.12 : 0.89;
        state.zoom = Math.max(0.2, Math.min(8, state.zoom * factor));
        applyZoomPan();
      }, { passive: false });

      let draggingPan = false;
      let panStartX = 0;
      let panStartY = 0;
      viewportTransform.addEventListener('pointerdown', (e) => {
        if (e.target.closest('#split-handle')) return;
        draggingPan = true;
        panStartX = e.clientX - state.panX;
        panStartY = e.clientY - state.panY;
        viewportTransform.setPointerCapture(e.pointerId);
      });
      viewportTransform.addEventListener('pointermove', (e) => {
        if (!draggingPan) return;
        state.panX = e.clientX - panStartX;
        state.panY = e.clientY - panStartY;
        applyZoomPan();
      });
      viewportTransform.addEventListener('pointerup', () => { draggingPan = false; });

      let draggingSplit = false;
      splitHandle.addEventListener('pointerdown', (e) => {
        e.stopPropagation();
        draggingSplit = true;
        splitHandle.setPointerCapture(e.pointerId);
      });
      splitHandle.addEventListener('pointermove', (e) => {
        if (!draggingSplit) return;
        const rect = splitFrame.getBoundingClientRect();
        if (rect.width > 0) {
          setSplitPct(((e.clientX - rect.left) / rect.width) * 100);
        }
      });
      splitHandle.addEventListener('pointerup', () => { draggingSplit = false; });
      splitHandle.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowLeft') { e.preventDefault(); setSplitPct(state.splitPct - 5); }
        else if (e.key === 'ArrowRight') { e.preventDefault(); setSplitPct(state.splitPct + 5); }
      });

      async function copyCurrentSvg() {
        const text = state.isFormatted && state.prettySvg ? state.prettySvg : (state.svgText || state.rawText);
        if (!text) return;
        await navigator.clipboard.writeText(text);
        setStatus('已复制 SVG 到剪贴板', 'ok');
      }
      copySvgBtn.addEventListener('click', copyCurrentSvg);
      codeCopyBtn.addEventListener('click', copyCurrentSvg);

      formatXmlBtn.addEventListener('click', () => {
        if (!state.svgText) return;
        if (!state.prettySvg) state.prettySvg = prettyFormatXml(state.svgText);
        state.isFormatted = !state.isFormatted;
        formatXmlBtn.textContent = state.isFormatted ? '显示原始代码' : '格式化缩进';
        renderStage();
      });

      downloadSvgBtn.addEventListener('click', () => {
        if (!state.svgText) return;
        const base = (state.sourceName || 'vector').replace(/\.[^.]+$/, '');
        downloadBlob(new Blob([ensureSvgNamespace(state.svgText)], { type: 'image/svg+xml' }), base + '.svg');
      });

      exportPngBtn.addEventListener('click', exportPng);
      replayPlayBtn.addEventListener('click', () => {
        if (!replay.frames.length) return;
        if (replay.playing) {
          setReplayPlaying(false);
        } else {
          if (replay.idx >= replay.frames.length - 1) replay.idx = 0;
          setReplayPlaying(true);
        }
      });
      replayScrubber.addEventListener('input', () => {
        setReplayPlaying(false);
        showReplayFrame(parseInt(replayScrubber.value, 10) || 0);
      });
      replayExportBtn.addEventListener('click', exportReplayWebM);
      window.addEventListener('resize', () => {
        if (state.stageMode === 'live') {
          positionLiveCursor(state.lastCursorPt, state.lastViewBox);
        }
      });
      document.getElementById('refresh-history-btn').addEventListener('click', loadHistory);
      document.getElementById('drive-browse-btn').addEventListener('click', browseDrive);

      confirmCancelBtn.addEventListener('click', () => confirmDialog.close('cancel'));
      confirmOkBtn.addEventListener('click', () => confirmDialog.close('confirm'));
      confirmDialog.addEventListener('close', async () => {
        const res = confirmDialog.returnValue;
        confirmDialog.returnValue = '';
        if (res === 'confirm' && state.pendingDeleteId) {
          const targetId = state.pendingDeleteId;
          state.pendingDeleteId = '';
          await fetch('/api/history/' + encodeURIComponent(targetId), { method: 'DELETE' });
          loadHistory();
        } else {
          state.pendingDeleteId = '';
        }
      });

      applyTheme(state.theme);
      setSplitPct(50);
      applyZoomPan();
      if (bootstrap.gpu) {
        setStatus(bootstrap.gpu + ' · ' + (bootstrap.vllm_ready ? 'vLLM 就绪' : '初始化中...'), bootstrap.vllm_ready ? 'ok' : 'warn');
      }
      pollHealth();
      setInterval(pollHealth, 15000);
    })();
  </script>
</body>
</html>
"""


def render_ui_html(nonce: str, bootstrap: dict | None = None) -> str:
    """Render the self-contained Unlimited-SVG Studio HTML with per-request nonce."""
    payload = json.dumps(bootstrap or {}, ensure_ascii=False).replace("</", "<\\/")
    return HTML_TEMPLATE.replace("__NONCE__", nonce).replace("__BOOTSTRAP_JSON__", payload)
