<!-- Generated from docs/paddleocr-vl.md; edit the source and run tools/sync_runtime_docs.py. -->

# PaddleOCR-VL 1.8：PP-DocLayoutV4 版面分析与 0.9B VLM 文档解析（Web UI + API）

默认 **L4**（支持 `--gpu T4` / `--gpu A100` / `--gpu H100` / `--gpu G4`；不支持 CPU），Caddy Basic Auth / Bearer 认证；运行 **`PaddlePaddle/PaddleOCR-VL-1.8`**（Apache 2.0 协议，两阶段文档解析：第一阶段由 **`PP-DocLayoutV4`** 预测四边形区域边界、页面几何畸变参数与 `D²RO` 阅读顺序，第二阶段由 **`PaddleOCR-VL-1.8-0.9B`** 通过 `vllm==0.34.0` 识别正文、OTSL/HTML 表格、LaTeX 公式、图表与印章，并支持多页跨页表格合并与标题层级重组）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型能力与运行模式

- **全文版面解析（`document`，默认）**：由 `PaddleOCRVL(pipeline_version="v1.8", vl_rec_backend="vllm-server")` 串联 `PP-DocLayoutV4` 与本地 vLLM `0.9B` 识别器，支持：
  - `--deform`（`use_layout_deform=True`）：启用页面卷曲/倾斜/透视畸变矫正（默认关闭）。
  - `--chart`（`use_chart_recognition=True`）：将图表区域转写为结构化表格数据（默认关闭，保留图像）。
  - `--seal`（`use_seal_recognition=True`）：启用印章文字识别（默认关闭）。
  - `--restructure` / `--no-restructure`：多页 PDF 默认启用 `restructure_pages` 跨页表格合并与标题层级重组。
- **单区域专项（`element`）**：直接调用 `127.0.0.1:8090` 上的 `PaddleOCR-VL-1.8-0.9B` vLLM 服务，支持 6 种官方任务提示词（传 `--vlm-only 1` 启动时仅装 vLLM 与图像渲染依赖，省去 PaddlePaddle 版面环境）：

| `--task` | 官方提示词 | 用途说明 |
| --- | --- | --- |
| `ocr`（默认） | `OCR:` | 通用中英多语种与生僻字文本识别 |
| `table` | `Table Recognition:` | 表格识别（OTSL/HTML 自动转结构化表格与 Markdown） |
| `formula` | `Formula Recognition:` | 数学与物理公式转 LaTeX |
| `chart` | `Chart Recognition:` | 图表结构化解析 |
| `spotting` | `Spotting:` | 自动 2 倍 Lanczos 放大并输出带 8 个 `<|LOC_n|>` 四边形坐标的文本定位结果 |
| `seal` | `Seal Recognition:` | 印章文字定位与识别 |

## 启动与参数

```bash
colabllm paddleocr-vl up                           # 默认 L4（vLLM 0.34.0 + PaddleOCR 3.8.0）
colabllm paddleocr-vl up --gpu T4                  # T4 使用 float16 兼容运行
colabllm paddleocr-vl up --gpu A100                # 使用 A100 提升高并发与多页 PDF 吞吐
colabllm paddleocr-vl up --layout-device cpu       # 将 PP-DocLayoutV4 放至 CPU，节省显存
colabllm paddleocr-vl up --vlm-only 1              # 仅启动 0.9B VLM 专项模式，跳过 PaddlePaddle 环境
colabllm paddleocr-vl up --gpu-mem-util 0.65       # 调整 vLLM 显存占用比例（默认 0.65，预留版面模型显存）
colabllm paddleocr-vl status --json
colabllm paddleocr-vl down
```

- 模型权重下载到本地 SSD（`/content/paddleocr-vl/model/`），vLLM 0.34.0 与 PaddleOCR 3.8 拆分为两个独立 `uv` 虚拟环境并行安装；vLLM / Triton / FlashInfer / Inductor 编译缓存按 GPU 架构归档至 `MyDrive/colab-llm/paddleocr-vl/cache-archives/`。
- 启动过程中会自动执行一次内置示例页解析预热并校验 Caddy Basic/Bearer 鉴权后才输出 `CT_READY`。

## 命令行操作（CLI）

```bash
colabllm paddleocr-vl models
colabllm paddleocr-vl parse ./paper.pdf -o ./paper.md
colabllm paddleocr-vl parse ./paper.pdf --pages 1-5 --dpi 144 --deform --chart --format all -O ./parsed
colabllm paddleocr-vl parse ./crop.png --mode element --task table -o ./table.md
colabllm paddleocr-vl spot ./scene.png --format json -o ./spots.json
colabllm paddleocr-vl parse 'drive://docs/report.pdf' --drive-output-dir 'OCR/paddleocr-vl' -O ./out
colabllm paddleocr-vl history --limit 20
colabllm paddleocr-vl ls-drive 'docs'
colabllm paddleocr-vl parse --help
```

- `parse`（别名 `ocr`、`spot`，其中 `spot` 自动使用 `--mode element --task spotting`）默认走 `/api/parse/stream` SSE 流式接口并在 stderr 实时打印页码与阶段进度；如需单次等待 JSON 可传 `--no-stream`。
- 支持本机 PDF/图像、本机目录（`.pdf` / `.png` / `.jpg` / `.jpeg` / `.webp` / `.bmp` / `.tif` / `.tiff` / `.gif`）或 `drive://...` 路径；`--format` 可选 `markdown`（默认）、`html`、`json`、`text` 或 `all`。
- `--pages` 支持 1-based 页码范围（例如 `1-3,5`，单次上限 50 页）；`--dpi` 支持 `72–300`（默认 `144`）。

## 浏览器 Web UI

在 `colabllm web` 中点击 **打开 Web UI**，或直接访问 `<公网地址>`（使用 `colabllm paddleocr-vl info --show-secrets` 中的 Basic Auth 用户名与密码登录）：

- **模式与任务控制栏**：支持在 **全文版面解析 (PP-DocLayoutV4)** 与 **单区域专项 (VLM Direct)** 之间切换，提供 `畸变矫正`、`图表转表`、`印章识别`、`跨页重组`、PDF 页码范围、DPI、保存到 Drive 开关，以及 6 项专项任务选择器。
- **左栏（文档画布与四边形框选）**：支持点击/拖拽上传 PDF 与图像、剪贴板粘贴（`Ctrl+V`）、Drive 文件浏览与内置双语示例页；支持基于 `PP-DocLayoutV4` 四边形顶点与 `Spotting:` `<|LOC_n|>` 坐标的 `<svg>` 多边形叠加、鼠标悬停/点击与右侧区块双向定位、**原图 / 矫正图** 切换、翻页、缩放与 `边界框 / 阅读序 / 类别` 图层开关。
- **右栏（多视图结构化输出）**：
  - **阅读视图**：按 `D²RO` 阅读顺序展示标题、正文、结构化表格、离线 MathML 公式排版（可展开查看原始 LaTeX）以及图片/图表/印章裁剪预览（点击放大）。
  - **Markdown / HTML / JSON / 区块清单**：`Markdown` 与 `HTML` 均支持 **预览 / 源码** 切换（HTML 预览运行在零脚本沙盒 `iframe` 中）以及一键复制或下载；`区块清单` 提供响应式数据表与画布联动。
- **历史记录与主题设置**：支持载入历史解析记录，删除记录时弹出原生 `<dialog>` 确认框；设置弹窗内支持切换 **跟随系统 / 浅色 / 深色** 主题与默认 Drive 输出目录。

## HTTP API 与 OpenAI / Gateway 兼容

所有 HTTP 请求均需携带 `Authorization: Bearer <api_token>`（或浏览器 Basic Auth）：

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 检查 vLLM 引擎与版面引擎就绪状态 |
| `GET /api/info` | 返回模型、能力开关、GPU 信息、模式与专项任务 |
| `GET /api/sample` | 返回离线双语示例页 PNG 图像 |
| `POST /api/parse` | 同步解析（`multipart/form-data` 或 JSON `image`/`drive_path`/`use_sample`） |
| `POST /api/parse/stream` | 流式 SSE 接口，依次推送 `start`、`page_start`、`stage`、`delta`、`page_done`、`done` / `error` |
| `GET /api/history` / `GET /api/history/{id}` / `DELETE /api/history/{id}` | 历史记录列表、详情、`/page/{n}.png`、`/rectified/{n}.png`、`/crop/{p}/{idx}.png`、`/preview.html` 沙盒预览与删除 |
| `POST /api/drive-list` | 列出 `MyDrive` 指定目录下的受支持 PDF 与图像 |
| `GET /v1/models` / `POST /v1/chat/completions` | 标准 OpenAI 多模态接口（兼容 `colabllm gateway`） |

```bash
URL=$(colabllm paddleocr-vl info --json | jq -r '.url')
TOKEN=$(colabllm paddleocr-vl info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/api/parse" -H "Authorization: Bearer $TOKEN" \
  -F 'file=@page.png' -F 'mode=document' -F 'use_layout_deform=true'
```

使用 `colabllm gateway` 时，可通过模型名 `PaddleOCR-VL-1.8-0.9B@paddleocr-vl`（或 `PaddlePaddle/PaddleOCR-VL-1.8@paddleocr-vl`）调用 `/v1/chat/completions`（网关屏蔽所有 Drive 字段）。

## 许可与排查

- **开源协议**：`PaddlePaddle/PaddleOCR-VL-1.8` 采用 **Apache 2.0 License**。
- **日志排查**：`colabllm paddleocr-vl logs -f`；远端日志位于 `/content/ct/vllm.log` 与 `/content/ct/service.log`，环境安装与模型下载日志位于 `/content/paddleocr-vl/*.log`。
- **释放资源**：使用完毕后执行 `colabllm paddleocr-vl down` 释放 Colab GPU 实例。
