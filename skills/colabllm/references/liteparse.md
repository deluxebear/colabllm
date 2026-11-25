<!-- Generated from docs/liteparse.md; edit the source and run tools/sync_runtime_docs.py. -->

# LiteParse + OCRia-1 / OCRia-nano-1：多引擎文档解析（Web UI + HTTP API）

默认 **A100**（支持 `--gpu L4/H100/G4`，纯 `ocria-nano` 模式可 `--gpu none` 仅用 CPU），Caddy Basic Auth / Bearer 认证；同时集成 **`llamaindex/OCRia-nano-1`**（8.1M CPU ONNX + LayoutNet）与 **`llamaindex/OCRia-1`**（4B Qwen3.5 VLM，via `vllm==0.32.0` BF16），支持手动二选一、按页复杂度 `auto` 智能路由、同页双模型 `compare` 对比以及 LibreOffice Office 文档转 PDF 解析。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型选型与架构

同一服务通过 `127.0.0.1:8000` 对外（经 Caddy `:18080` 鉴权）提供统一的 Web UI 与 HTTP API，内部按需运行：

| 组件 | 硬件 / 进程 | 核心能力 | 适用场景 |
| --- | --- | --- | --- |
| **`ocria-nano`** (`llamaindex/OCRia-nano-1`) | CPU（LiteParse Rust 核心 + ONNX Runtime，0 显存） | ~426 ms/页（单核），多语种行检测与路由 + LayoutNet，输出精确 72-DPI 版面框 `blocks` | 数字化原生 PDF、普通合同/发票/报告、批量初筛、纯 CPU 部署 |
| **`ocria-1`** (`llamaindex/OCRia-1`) | GPU（`vllm==0.32.0` BF16 on `127.0.0.1:8090`） | 4B 端到端 VLM（ParseBench-2 开源第一），复杂合并单元格 HTML `<table>`、图表转数据表、Mermaid 流程图、手写/LaTeX 公式 | 复杂财报、扫描件、图表密集页、公式与手写内容 |
| **`auto` 路由** | `is_complex()` + 双引擎调度 | 先用 LiteParse `is_complex()` 逐页评估文本层信号，原生数字页走 `ocria-nano`，复杂/扫描页并发发往 `ocria-1` | 混合 PDF 的成本与精度最优解 |

> **关键推理约束（已内置处理）：** `OCRia-1` 基于 Qwen3.5，服务端每次调用都会自动传入官方 `prompt.txt` 系统提示词、将渲染图按官方基准缩放至 `max_pixels`（默认 `4,100,000`）、开启 `temperature=0.0` 贪心解码并显式传入 `chat_template_kwargs={"enable_thinking": false}` 关闭思考模式。

## 启动与参数

```bash
colabllm liteparse up                               # 默认 A100，同时启用 ocria-1 与 ocria-nano + LibreOffice
colabllm liteparse up --model ocria-nano --gpu none # 纯 CPU 极速模式（约 1 分钟就绪，不装 vLLM / 不下 10GB 权重）
colabllm liteparse up --model ocria-1 --gpu L4      # 仅启用 OCRia-1（L4 24GB 显存）
colabllm liteparse up --no-office --gpu A100        # 跳过安装 LibreOffice（仅解析 PDF/图片，加快冷启动）
colabllm liteparse status --json
colabllm liteparse down
```

- 默认安装 LibreOffice（`libreoffice-core/writer/calc/impress` + 中英字体），支持直接上传 `.docx/.xlsx/.pptx/.odt/.csv` 等 Office 文档并自动转 PDF 解析；如不需要可通过 `--no-office` 关闭。
- `OCRia-1` 权重（约 10.35 GB）与 `ocria-nano` 权重（约 75 MB）均下载到本地 NVMe SSD（`/content/liteparse/models/`）；vLLM / Triton / FlashInfer / Inductor 编译缓存按 GPU 架构归档到 `MyDrive/colab-llm/liteparse/cache-archives/`。
- `ocria-1` BF16 需要 Compute Capability ≥ 8.0（A100 / L4 / H100 / G4），不支持 T4；若仅跑 `--model ocria-nano` 则可直接 `--gpu none`。

## 命令行操作（CLI）

```bash
colabllm liteparse models
colabllm liteparse inspect ./report.pdf
colabllm liteparse parse ./document.pdf -O ./parsed
colabllm liteparse parse ./scans --model ocria-1 --formats md,json,txt -O ./parsed
colabllm liteparse parse ./contract.docx --model ocria-nano --pages 1-5
colabllm liteparse compare ./report.pdf --page 2 -O ./cmp-out
colabllm liteparse parse --help
```

- `parse` 支持本地文件或目录（递归扫描 PDF、PNG/JPG/WEBP/TIFF/BMP/GIF/SVG 及常见 Office 格式），默认 `--model auto`，可显式指定 `--model ocria-1` 或 `--model ocria-nano`。
- `inspect` 调用 `/api/is-complex` 输出每页的 `needs_ocr`、判定原因（`scanned` / `sparse-text` / `embedded-images` / `garbled` 等）及推荐模型。
- `compare` 对指定页同时运行 `ocria-nano` 与 `ocria-1`，输出双方耗时、块数量与完整 Markdown 供对照评估。

## 浏览器 Web UI

在 `colabllm web` 中点 **打开 Web UI**，或直接打开 `<公网地址>`（使用 `info --show-secrets` 中的 Basic Auth 用户名/密码登录）：

- **顶部模型切换**：直接在 `Auto 智能路由` / `OCRia-1 (4B VLM)` / `OCRia-nano-1 (CPU)` / `双模型对比` 间切换。
- **拖拽上传与 Drive 读取**：支持本机拖拽上传 PDF/图片/Office 文档，或输入 `MyDrive` 内路径（服务端严格校验路径不越界）。
- **左右对照工作区**：左侧逐页展示渲染预览与可开关的 `ocria-nano` 彩色版面框（点击框体联动右侧 JSON 块）；右侧支持安全渲染后的 **Markdown 预览**（含复杂跨行跨列表格）、**Markdown 源码**、**版面 / JSON**、**纯文本** 及一键复制/下载。
- **双模型对比视图**：同页左右并排展示 `OCRia-nano-1` 与 `OCRia-1` 的输出效果与耗时差异。

## HTTP API

所有 API 需携带 `Authorization: Bearer <api_token>`（或浏览器 Basic Auth）：

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 汇总 `ocria-nano`、`ocria-1`、LibreOffice 与 GPU 状态 |
| `GET /api/models` | 返回当前实例已启用模型与能力说明 |
| `POST /api/parse`（别名 `POST /parse`） | 同步解析，支持 `multipart/form-data`（`file` + `model=auto\|ocria-1\|ocria-nano`、`target_pages`、`dpi`、`keep_headers_footers`、`extract_blocks`、`max_pixels`、`max_tokens`）或 JSON `drive_path` |
| `POST /api/is-complex`（别名 `POST /is-complex`） | 返回每页复杂度检测结果与推荐模型 |
| `POST /api/screenshots`（别名 `POST /screenshots`） | 渲染指定页码为 base64 PNG |
| `POST /api/compare` | 对单页并行运行双模型对比 |
| `POST /api/jobs` / `GET /api/jobs` / `GET /api/jobs/{id}` / `DELETE /api/jobs/{id}` | 异步任务队列、逐页预览图（`/pages/{n}/image`）与结果下载（`/download?format=md\|json\|text`） |

```bash
URL=$(colabllm liteparse info --json | jq -r '.url')
TOKEN=$(colabllm liteparse info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/api/parse" -H "Authorization: Bearer $TOKEN" \
  -F 'file=@document.pdf' -F 'model=auto'
```

本服务不是 OpenAI 兼容聊天接口，`colabllm gateway` 不代理它；请直接使用实例公网地址与 API Token。

## 许可与排查

- **许可说明**：`LiteParse` 本身为 Apache-2.0 开源协议；`OCRia-1` 与 `OCRia-nano-1` 模型权重遵循各自的 Modified Open RAIL-M 许可（允许研究、个人使用及满足营收/融资阈值下的商业使用，禁止直接用于与 LlamaParse / LlamaCloud 竞争的商用解析服务，详见 Hugging Face 仓库 `LICENSE`）。
- **日志查看**：`colabllm liteparse logs -f`；远端进程日志位于 `/content/ct/service.log` 与 `/content/ct/vllm.log`，安装日志在 `/content/liteparse/*.log`。
- **释放资源**：不用时执行 `colabllm liteparse down` 释放 Colab GPU/CPU 实例。
