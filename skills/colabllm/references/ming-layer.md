<!-- Generated from docs/ming-layer.md; edit the source and run tools/sync_runtime_docs.py. -->

# Ming-Image-0.2-Design-Layer：交互式设计图层拆解与 PSD 导出工作室（Studio Web UI + API）

默认 **G4**（96 GB Blackwell；支持 `--gpu H100` / `--gpu A100` 等 80+ GiB BF16 GPU；显存不足 76 GiB 的 T4 / L4 / CPU 不支持），通过 Caddy Basic Auth / Bearer 认证；运行 **`inclusionAI/Ming-Image-0.2-Design-Layer`**（MIT License，65.19 GB BF16，6B Diffusion Transformer + BailingMoeV2 MLLM + 4 通道 RGBA VAE，基于 `vllm==0.34.0` + `vllm-omni==0.34.0` 双阶段推理流水线），支持：

1. **通用设计拆层（`design`）**：将海报、电商主图、UI 视觉稿拆分为文字标题、承载卡片、主体商品与环境背景等透明 RGBA 图层。
2. **2D 角色绑定拆层（`rigging`）**：将 2D 人物立绘按从前到后的真实遮挡顺序拆分为前发、五官、头颈底色、上衣、手臂、裙装/腿鞋、后发与背景。
3. **框选目标提取（`bbox`）**：无需提示词改写，直接在画布上按归一化 `0-999` `xyxy` 坐标框选多个前景对象，精准提取为独立透明图层。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 启动与参数

```bash
colabllm ming-layer up                                   # 默认 G4（96 GB VRAM，自动区域编译）
colabllm ming-layer up --gpu H100                        # 使用 80 GB H100（自动启用 Stage 1 eager）
colabllm ming-layer up --cpu-offload                     # 80 GB 显存紧张时开启 DiT CPU offload
colabllm ming-layer up --attn-backend TORCH_SDPA         # 切换注意力后端（AUTO / CUDNN_ATTN / FLASHINFER_ATTN / FLASH_ATTN / TORCH_SDPA）
colabllm ming-layer up --cache-backend tea_cache         # 可选 TeaCache / Cache-DiT 步间加速
colabllm ming-layer status --json
colabllm ming-layer down
```

- 权重（约 65.19 GB）下载至本地 NVMe SSD（`/content/ming-layer/model/`），`vllm==0.34.0` + `vllm-omni==0.34.0` 安装于独立 `uv` 虚拟环境；Triton / FlashInfer / TorchInductor / vLLM 编译缓存按 GPU 架构归档至 `MyDrive/colab-llm/ming-layer/cache-archives/`。
- 启动阶段会以内置海报示例完成一次实机拆层预热并验证 Caddy Basic/Bearer 鉴权后再输出 `CT_READY`。

## 命令行操作（CLI）

```bash
colabllm ming-layer models
colabllm ming-layer decompose ./poster.png --mode design --num-layers 6 --psd -O ./out
colabllm ming-layer decompose ./character.png --mode rigging --rigging-preset standard-11 --psd -O ./rigging-out
colabllm ming-layer decompose ./desk.png --mode bbox \
  --bbox "491,546,624,813:The cat figurine" \
  --bbox "292,548,383,756:The vase" \
  --resolution 1024 --psd --zip -O ./bbox-out
colabllm ming-layer decompose 'drive://designs/hero.png' --save-drive --drive-output-dir 'Layers/hero' -O ./out
colabllm ming-layer history --limit 20
colabllm ming-layer history --get <HISTORY_ID> --psd -O ./restored
colabllm ming-layer ls-drive 'designs'
colabllm ming-layer decompose --help
```

- `decompose`（别名 `split`、`layers`）默认通过 `/api/decompose/stream` SSE 流式推送进度并在本地保存每个透明图层的 `layer_01.png`..`layer_NN.png`、`composite.png` 与 `layers.json`；传 `--psd` 可下载原生多层 `.psd` 文件，传 `--zip` 可下载完整归档包。
- 工作分辨率桶 `--resolution` 支持 `512`（默认）或 `1024`，服务端按原图纵横比对齐至 16 的倍数。

## Ming Layer Studio 浏览器 Web UI

在 `colabllm web` 中点击 **打开 Web UI**，或直接访问 `<公网地址>`（使用 `colabllm ming-layer info --show-secrets` 中的 Basic Auth 用户名与密码登录）：

- **三合一拆层编辑器**：左侧栏支持切换 `通用设计`（可视化层数与描述排序 / 原始 Spec 编辑）、`2D 角色拆层`（内置 `11 层全身` / `7 层半身` / `8 层 Q 版` 绑定模板与一键复制 VLM 提示词）与 `框选提取`（直接在原图舞台用鼠标拖拽绘制彩色 `0-999` `xyxy` 矩形框）。
- **四视图实时互动舞台**：
  - **原图与框选**：高对比度透明背景底纹切换（`棋盘格` / `深灰` / `纯白`），实时交互式框选与坐标反馈。
  - **交互合成画布**：基于 HTML5 Canvas 实时从后到前合成全部可见图层，支持直接用鼠标在画布上**按像素命中并拖拽移动单个图层位置**。
  - **前后对比**：平滑拖拽中线卷帘，对比原始设计稿与分层重建效果。
  - **平铺检视**：平铺展示全部 RGBA 透明图层与非透明像素覆盖率，点击任意图层放大预览或单张下载。
- **右侧图层栈与多层导出**：支持单层显隐、独显、调整前/后层序、调节单层不透明度，并支持一键**导出多层 Adobe Photoshop `.psd`**、**导出 `.zip`** 或直接**导出包含当前位移与显隐修改的合成画布 `.png`**。

## HTTP API 与 OpenAI / Gateway 兼容

所有 HTTP 请求均需携带 `Authorization: Bearer <api_token>`（或浏览器 Basic Auth）：

| 接口 | 说明 |
| --- | --- |
| `GET /health` | 检查 vLLM-Omni 双阶段引擎就绪状态 |
| `GET /api/info` | 返回模型、GPU 信息、分辨率桶与角色预设 |
| `GET /api/sample` | 返回离线内置海报 PNG |
| `POST /api/decompose` | 同步拆层（`multipart/form-data` 或 JSON `image`/`drive_path`/`use_sample`） |
| `POST /api/decompose/stream` | 流式 SSE 接口，依次推送 `start`、`stage`、`heartbeat`、`done` / `error` |
| `GET /api/history` / `/api/history/{id}` / `DELETE /api/history/{id}` | 历史拆层列表、详情与删除 |
| `GET /api/history/{id}/source.png`、`/composite.png`、`/layer/{n}.png` | 读取原图、模型重建图与第 N 个透明图层 |
| `GET /api/history/{id}/export.psd` / `/export.zip` | 下载原生 8-bit RGBA 多图层 PSD 或 ZIP 压缩包 |
| `POST /api/drive-list` / `GET /api/drive-preview` | 浏览与安全预览 `MyDrive` 内的受支持图像 |
| `GET /v1/models` / `POST /v1/chat/completions` | 标准 OpenAI `vLLM-Omni` 多模态代理（兼容 `colabllm gateway`） |

```bash
URL=$(colabllm ming-layer info --json | jq -r '.url')
TOKEN=$(colabllm ming-layer info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/api/decompose" -H "Authorization: Bearer $TOKEN" \
  -F 'file=@poster.png' -F 'mode=design' -F 'num_layers=6' -F 'resolution=512'
```

使用 `colabllm gateway` 时，可通过模型名 `Ming-Image-0.2-Design-Layer@ming-layer`（或 `inclusionAI/Ming-Image-0.2-Design-Layer@ming-layer`）调用 `/v1/chat/completions`（网关屏蔽所有 Drive 字段）。

## 许可与排查

- **开源协议**：`inclusionAI/Ming-Image-0.2-Design-Layer` 采用 **MIT License**。
- **日志排查**：`colabllm ming-layer logs -f`；远端日志位于 `/content/ct/vllm.log` 与 `/content/ct/service.log`，环境安装与权重下载日志位于 `/content/ming-layer/*.log`。
- **释放资源**：使用完毕后执行 `colabllm ming-layer down` 释放 Colab GPU 实例。
