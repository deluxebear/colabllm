<!-- Generated from docs/granite-docling.md; edit the source and run tools/sync_runtime_docs.py. -->

# Granite Docling V2 2B：高精度 DocLang 文档解析、版面坐标与多格式导出（Workbench Web UI + API）

默认 **L4**（支持 `--gpu A100` / `--gpu H100` / `--gpu G4`；不支持 T4 与 CPU，需 Compute Capability >= 8.0 的 BF16 GPU），Caddy Basic Auth / Bearer 认证；运行 **`ibm-granite/granite-docling-v2-2b`**（Apache 2.0 协议，2.2B active BF16 视觉语言模型，内置 3 层 MTP 投机解码头，可将任意 PDF 与页面图像解析为带 512×512 坐标、OTSL 合并单元格表格、LaTeX 公式、代码块及图片描述的 DocLang 结构，并通过 `docling-core` 导出 Markdown、HTML 与 JSON）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型能力与提示词规范

- **vLLM + MTP 投机解码**：默认启用 `--model-impl transformers` 与 `--speculative-config '{"method": "mtp", "num_speculative_tokens": 3}'`（单张 H100 最高约 10.1 页/秒）；可通过 `--mtp-tokens 0` 关闭 MTP。
- **保留特殊标签**：DocLang XML 标签与 `<location value="..."/>`（512×512 坐标系）均为分词器特殊 token，因此服务端与 `/v1/chat/completions` 代理默认设置 `skip_special_tokens=False` 并自动剥离末尾 EOS 标记。
- **受支持的任务与提示词**：模型仅接受 `<doclang>` 或 `<doclang> [<task1>, <task2>]` 格式的严格任务提示词（可选任务：`ocr`、`table`、`formula`、`picture`、`code`、`layout`、`detailed`），不支持自由文本对话：

| 预设 / `--preset` | 规范提示词 | 用途说明 |
| --- | --- | --- |
| `full`（默认） | `<doclang>` | 解析整页标题、正文、表格、公式、代码、图片标题、阅读顺序与坐标 |
| `detailed` | `<doclang> [<detailed>]` | 全页解析并在 `<picture>` 内附加图像内容详细描述 |
| `tables` | `<doclang> [<table>]` | 仅提取页面中的 OTSL 表格与表注 |
| `formulas` | `<doclang> [<formula>]` | 仅提取数学/物理 LaTeX 公式 |
| `code` | `<doclang> [<code>]` | 仅提取代码块及语言标签 |
| `pictures` | `<doclang> [<picture>, <detailed>]` | 仅提取图片/图表及详述 |
| `ocr-layout` | `<doclang> [<ocr>, <layout>]` | 仅输出带 512×512 边界框的文本识别结果 |
| `ocr` | `<doclang> [<ocr>]` | 仅输出纯文本内容 |

## 启动与参数

```bash
colabllm granite-docling up                            # 默认 L4（24GB VRAM，vLLM nightly + transformers==5.23.0）
colabllm granite-docling up --gpu A100                 # 使用 A100 提升高并发与多页 PDF 吞吐
colabllm granite-docling up --mtp-tokens 0             # 如有需要可关闭 MTP 投机解码
colabllm granite-docling up --max-num-seqs 32          # 调整 vLLM 并发序列上限
colabllm granite-docling up --gpu-mem-util 0.85        # 调整显存占用比例（默认 0.85）
colabllm granite-docling status --json
colabllm granite-docling down
```

- 模型权重（约 5.4 GB）下载到本地 SSD（`/content/granite-docling/model/`），vLLM 与 `docling-core`/`pypdfium2` 拆分为两个独立 `uv` 虚拟环境并行安装；vLLM / Triton / FlashInfer / Inductor 编译缓存按 GPU 架构归档至 `MyDrive/colab-llm/granite-docling/cache-archives/`。
- 启动过程中会自动执行一次内置学术示例页解析预热并校验 Caddy Basic/Bearer 鉴权后才输出 `CT_READY`。

## 命令行操作（CLI）

```bash
colabllm granite-docling models
colabllm granite-docling parse ./paper.pdf -o ./paper.md
colabllm granite-docling parse ./paper.pdf --pages 1-5 --dpi 144 --preset detailed --format all -O ./parsed
colabllm granite-docling parse ./scans --preset tables --save-drive -O ./tables-md
colabllm granite-docling parse 'drive://docs/report.pdf' --drive-output-dir 'OCR/granite' -O ./out
colabllm granite-docling history --limit 20
colabllm granite-docling ls-drive 'docs'
colabllm granite-docling parse --help
```

- `parse`（别名 `ocr`、`convert`）默认走 `/api/parse/stream` SSE 流式接口并在 stderr 实时打印页码与解码 token 进度；如需单次等待 JSON 可传 `--no-stream`。
- 支持本机 PDF/图像、本机目录（`.pdf` / `.png` / `.jpg` / `.jpeg` / `.webp` / `.bmp` / `.tif` / `.tiff` / `.gif`）或 `drive://...` 路径；`--format` 可选 `markdown`（默认）、`html`、`json`、`doclang` 或 `all`。
- `--pages` 支持 1-based 页码范围（例如 `1-3,5`，单次上限 50 页）；`--dpi` 支持 `72–300`（默认 `144`）。

## Workbench 浏览器 Web UI

在 `colabllm web` 中点击 **打开 Web UI**，或直接访问 `<公网地址>`（使用 `colabllm granite-docling info --show-secrets` 中的 Basic Auth 用户名与密码登录）：

- **任务模式切换栏**：支持 `全文 DocLang`、`图文详述`、`仅表格`、`仅公式`、`仅代码`、`纯文本+框` 与 7 项组合 `自定义` 提示词构造器，以及 DPI、PDF 页码范围、存入 Drive 开关。
- **双栏同步工作台**：
  - **左栏（文档画布与版面框选）**：支持点击/拖拽上传 PDF 与图像、剪贴板粘贴（`Ctrl+V`）、Drive 文件浏览器与内置示例页；支持翻页、缩放与 `框选 / 序号 / 标签` 图层开关。
  - **右栏（流式解析与多格式富预览）**：
    - **阅读视图**：流式解码实时刷新页内区块，内置浏览器原生 **MathML 公式排版**（支持切换查看原始 LaTeX）、OTSL 表格自动识别数值列并提供 **表格 / SVG 分组柱状图图表** 切换、`<picture>`/`<chart>` 区块自动按 512×512 坐标裁剪出对应区域嵌图并支持点击放大。
    - **Markdown 与 HTML 预览/源码切换**：`Markdown` 与 `HTML` 标签页默认显示 **预览** 效果（支持一键切回 **源码**），Markdown 预览内置 GFM 表格与交互式 SVG 图表、块级/行内 MathML 公式与正文对应位置自动嵌入的裁剪图像；HTML 预览通过零脚本 CSP 沙盒 `iframe` 展示含内置样式、`base64` 嵌图与 MathML 的独立网页，均可一键复制或下载（同时导出至 Drive 时也会保存 `figures/` 裁剪图像）。
- **历史记录管理**：支持查看任意历史任务分页图像与导出文件，删除时弹出原生 `<dialog>` 二次确认框。

## HTTP API 与 OpenAI / Gateway 兼容

所有 HTTP 请求均需携带 `Authorization: Bearer <api_token>`（或浏览器 Basic Auth）：

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 检查 vLLM 引擎就绪状态 |
| `GET /api/info` | 返回模型、MTP 配置、GPU 信息、预设与支持任务 |
| `GET /api/sample` | 返回离线示例页 PNG 图像 |
| `POST /api/parse` | 同步解析（`multipart/form-data` 或 JSON `image`/`drive_path`/`use_sample`） |
| `POST /api/parse/stream` | 流式 SSE 接口，依次推送 `start`、`page_start`、`delta`、`page_done`、`done` / `error` |
| `GET /api/history` / `GET /api/history/{id}` / `DELETE /api/history/{id}` | 历史记录列表、详情、分页图片、`/crop/{page}/{idx}.png` 裁剪图、`/preview.html` 沙盒预览与删除 |
| `POST /api/drive-list` | 列出 `MyDrive` 指定目录下的受支持 PDF 与图像 |
| `GET /v1/models` / `POST /v1/chat/completions` | 标准 OpenAI 多模态接口（默认 `skip_special_tokens=False`，兼容 `colabllm gateway`） |

```bash
URL=$(colabllm granite-docling info --json | jq -r '.url')
TOKEN=$(colabllm granite-docling info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/api/parse" -H "Authorization: Bearer $TOKEN" \
  -F 'file=@page.png' -F 'preset=full'
```

使用 `colabllm gateway` 时，可通过模型名 `Granite-Docling-V2-2B@granite-docling`（或 `ibm-granite/granite-docling-v2-2b@granite-docling`）调用 `/v1/chat/completions`（网关屏蔽所有 Drive 字段）。

## 许可与排查

- **开源协议**：`ibm-granite/granite-docling-v2-2b` 采用 **Apache 2.0 License**。
- **日志排查**：`colabllm granite-docling logs -f`；远端日志位于 `/content/ct/vllm.log` 与 `/content/ct/service.log`，环境安装与模型下载日志位于 `/content/granite-docling/*.log`。
- **释放资源**：使用完毕后执行 `colabllm granite-docling down` 释放 Colab GPU 实例。
