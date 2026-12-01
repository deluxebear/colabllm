<!-- Generated from docs/unlimited-svg.md; edit the source and run tools/sync_runtime_docs.py. -->

# Unlimited-SVG：2048×2048 高精度图像转可编辑 SVG（Studio Web UI + API）

默认 **L4**（支持 `--gpu A100` / `--gpu H100` / `--gpu G4`；不支持 T4 与 CPU，需 Compute Capability ≥ 8.0 的 BF16 GPU），Caddy Basic Auth / Bearer 认证；运行 **`baidu/Unlimited-SVG`**（总参数 ~3.3B、每 token 激活 ~0.5B 的 MoE 架构，DeepEncoder 将 2048×2048 全局画面压缩为 1024 个视觉 token，支持最高 30,000+ token 的复杂长程 SVG 生成，MIT 协议）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型能力与预处理规范

- **2048×2048 全局无切片推理**：服务端严格遵循官方预处理配方，先执行 EXIF 方向校正，将透明通道（`RGBA` / `LA` / `PA` / `transparency`）合成至纯白底避免透明变黑，再以 `ImageOps.pad`（`BICUBIC`）等比缩放至长边 2048 像素并居中填充至 `2048×2048` 灰色画布（`#7f7f7f`），vLLM 侧同步配置 `BASE_SIZE=2048`、`IMAGE_SIZE=2048`、`CROP_MODE=False`。
- **采样温度建议**：
  - **CAD 图纸、流程图、UI 图标、数据图表、带小文字的截图**：保持低温度（`0.0–0.3`，CLI 默认 `--preset precise`，`temperature=0.0`），确保几何坐标与文字严格一致。
  - **自然风景、摄影照片、复杂插画**：提高温度（`0.5–0.8`，可用 `--preset artistic`，`temperature=0.65`），减少重复循环并丰富矢量笔触。

## 启动与参数

```bash
colabllm unlimited-svg up                              # 默认 L4（约 24GB 显存，vLLM 0.33.0 BF16）
colabllm unlimited-svg up --gpu A100                   # 使用 A100 获得更快长序列解码吞吐
colabllm unlimited-svg up --gpu-mem-util 0.85          # 调整 vLLM --gpu-memory-utilization（默认 0.80）
colabllm unlimited-svg up --max-model-len 32768        # 调整最大上下文长度（默认 32768）
colabllm unlimited-svg status --json
colabllm unlimited-svg down
```

- 模型权重（约 6.7 GB）下载到本地 NVMe SSD（`/content/unlimited-svg/model/`），vLLM / Triton / FlashInfer / Inductor 编译缓存按 GPU 架构归档至 `MyDrive/colab-llm/unlimited-svg/cache-archives/`。
- 启动过程中会自动完成一次 `256×256` 合成图形的真实 `2048×2048` 预热编译并校验 Caddy Basic/Bearer 鉴权后才输出 `CT_READY`。

## 命令行操作（CLI）

```bash
colabllm unlimited-svg models
colabllm unlimited-svg convert ./diagram.png -o ./diagram.svg
colabllm unlimited-svg convert ./photo.jpg --preset artistic --max-tokens 28000 -O ./svg-out
colabllm unlimited-svg convert ./icons --preset precise --save-drive -O ./svg-icons
colabllm unlimited-svg convert 'drive://designs/floorplan.png' --drive-output-dir 'SVG/outputs' -o ./floorplan.svg
colabllm unlimited-svg history --limit 20
colabllm unlimited-svg ls-drive 'designs'
colabllm unlimited-svg convert --help
```

- `convert`（别名 `svg`、`trace`）默认走 `/api/convert/stream` SSE 流式接口并在 stderr 实时打印生成 token 进度；如需单次等待 JSON 可传 `--no-stream`。
- 支持本机单个文件、本机目录（递归扫描 `.png` / `.jpg` / `.jpeg` / `.webp` / `.bmp` / `.tif` / `.tiff` / `.gif`）或 `drive://...` 路径；`--save-raw` 会将原始模型输出保存为同名 `.txt`。
- `--save-drive` 会将源图与 SVG 写入服务端历史目录；`--drive-output-dir` 可直接把 `.svg` 保存到 Google Drive 指定目录。

## Studio 浏览器 Web UI

在 `colabllm web` 中点击 **打开 Web UI**，或直接访问 `<公网地址>`（使用 `colabllm unlimited-svg info --show-secrets` 中的 Basic Auth 用户名与密码登录）：

- **画布工作台**：支持点击、拖拽、剪贴板粘贴（`Ctrl+V`）或从 **Drive 图片** 页浏览载入图像，并提供 3 个离线内置示例图形直接体验；支持开关 **2048 灰框预处理预览** 查看模型实际视觉输入。
- **实时生成三联画布与过程回放**：生成期间自动在 **实时过程** 视图中并排展示 **参考原图 / 实时矢量绘制（含跟随当前绘制端点的矢量光标）/ 自动滚动的 SVG 代码流**；生成完成后可直接在底部时间轴拖拽、切换 `1x–8x` 倍速循环回放绘制过程，或一键 **导出 WebM** 延时视频。
- **多视图检查与多格式导出**：支持 **矢量预览**、**对比卷帘**（可拖拽及键盘左右键控制 `clip-path` 分割线）、**线框骨架**（非缩放描边拓扑检查）与 **SVG 代码**（支持 XML 缩进格式化与复制），并提供画布滚轮缩放、拖拽平移、底色切换（浅底 / 网格 / 深底）、SVG 下载、1x/2x/4x PNG 栅格导出及带二次确认弹窗的 **历史记录** 管理。

## HTTP API 与 OpenAI / Gateway 兼容

所有 HTTP 请求均需携带 `Authorization: Bearer <api_token>`（或浏览器 Basic Auth）：

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 检查 vLLM 引擎状态、GPU 信息与历史条数 |
| `GET /api/info` | 返回模型、预设参数与长度上限 |
| `POST /api/convert` | 同步转换，支持 `multipart/form-data`（`file`、`temperature`、`top_p`、`top_k`、`repetition_penalty`、`max_tokens`、`save_to_drive`、`save_drive_path`）或 JSON（`image` base64 / `drive_path`） |
| `POST /api/convert/stream` | 流式 SSE 接口，依次推送 `start`、`delta`、`done` / `error` 事件 |
| `GET /api/history` / `GET /api/history/{id}` / `DELETE /api/history/{id}` | 历史记录列表、详情、`/svg` 沙盒预览、`/source` 原图与删除 |
| `POST /api/drive-list` | 列出 `MyDrive` 指定目录下的受支持图像 |
| `GET /v1/models` / `POST /v1/chat/completions` | 标准 OpenAI 多模态聊天补全接口（兼容 `colabllm gateway`） |

```bash
URL=$(colabllm unlimited-svg info --json | jq -r '.url')
TOKEN=$(colabllm unlimited-svg info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/api/convert" -H "Authorization: Bearer $TOKEN" \
  -F 'file=@diagram.png' -F 'temperature=0' -F 'max_tokens=24000'
```

使用 `colabllm gateway` 时，可通过模型名 `Unlimited-SVG@unlimited-svg`（或 `baidu/Unlimited-SVG@unlimited-svg`）发起标准 `/v1/chat/completions` 请求（需自行将图像按 2048×2048 灰底填充并发送内联 `data:image/png;base64,...`，网关屏蔽所有 Drive 字段）。

## 许可与排查

- **开源协议**：`baidu/Unlimited-SVG` 模型与推理代码均采用 **MIT License**。
- **日志排查**：`colabllm unlimited-svg logs -f`；远端日志位于 `/content/ct/vllm.log` 与 `/content/ct/service.log`，环境安装与模型下载日志位于 `/content/unlimited-svg/*.log`。
- **释放资源**：使用完毕后执行 `colabllm unlimited-svg down` 释放 Colab GPU 实例。
