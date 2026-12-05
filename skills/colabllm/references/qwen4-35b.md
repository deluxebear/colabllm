<!-- Generated from docs/qwen4-35b.md; edit the source and run tools/sync_runtime_docs.py. -->

# Qwen4-35B-A3B：G4 满血 Q8_0 原生 1M 上下文、PLE 常驻 DDR5、MTP 推测解码与多模态视觉服务

默认 **G4**（NVIDIA RTX PRO 6000 Blackwell `sm_120`，`97,887 MiB ≈ 95.6 GiB` VRAM，`~176 GiB` DDR5 主机内存，无需 `--high-mem`），兼容 `--gpu H100`、`--gpu A100`、`--gpu L4` 与 `--gpu T4`。通过上游 `ggml-org/llama.cpp`（`b12973`，含 PR `#33626` `model: qwen4`）原生 `--api-key-file` Bearer 认证部署 `Qwen/Qwen4-35B-A3B`（Apache 2.0：35B MoE / 3B 激活参数的 `qwen4_moe` 混合架构 + 20B Per-Layer N-gram PLE 词表 + 2B 1 层 QSA MTP 投机草稿头 + BF16 多模态视觉编码器，原生 **`1,048,576`（1M）** 上下文）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型架构特点与 Colab 最佳机型选型（为何默认 G4）

`Qwen/Qwen4-35B-A3B` 具有三项决定选型的显存/内存特征：

1. **20B 3-gram PLE 词表（`per_layer_token_embd.weight`）可 0 显存常驻主机 DDR5 内存**：第 2 层挂载了一张 10,000,000 × 2048 查表权重（`Q8_0` 约 `20.3 GiB`，`BF16` 约 `38.2 GiB`），通过 `--override-tensor per_layer_token_embd.weight=CPU --load-mode none --lazy-mode off --no-host` 直接锁在主机 DDR5 内存，**0 MiB GPU 显存占用、零 SSD 缺页**，并在加载完成后自动释放 Linux Page Cache。
2. **3:1 混合注意力极度压缩 1M KV 显存**：40 层由 `30` 层 Gated DeltaNet 线性注意力（常数 `~96 MiB` 状态）+ 仅 **`10` 层 Qwen Sparse Attention（QSA）全注意力**（2 KV 头 × 256 维 + 128 维 k-pool 索引器）+ `1` 层 QSA MTP 草稿头组成，**满血 1M（`1,048,576`）`q8_0` KV 缓存仅占 `15,056 MiB`（`14.7 GiB`）**。
3. **35B MoE 主干 + MTP 侧车需要 80–96 GiB 显存与 ≥ 50 GiB 主机内存**：
   - 在 **G4（`95.6 GiB` VRAM + `176 GiB` DDR5 RAM）** 上，近无损 **`ggml-org-Q8_0`**（KL=0.0359，主干 `35,858 MiB`）+ **BF16 视觉**（`861 MiB`）+ **MTP `Q8_0`**（`1,926 MiB`）+ **满血 1M `q8_0` KV**（`15,056 MiB`）总计仅 **`53,701 MiB`（`52.4 GiB`）**，**`40/40` 层 100% 纯 GPU 常驻（`0` CPU MoE 卸载）**，还剩 **`~43.2 GiB` 显存余量**——甚至可以直接切换 **`--quant BF16`** 全精度无损跑满 1M（余量 `~11.3 GiB`）或 **`--parallel 2 --context 1m`** 双路并发。
   - **T4**（`12.7 GiB` 内存）和 **L4**（`22.5 GiB` 显存）均无法同时把 PLE 与全量 MoE 主干放入单卡显存/内存，必须大量卸载或启用磁盘 `mmap` 懒加载降速。因此 **G4** 是兼顾精度、1M 上下文、MTP 加速与显存余量的最佳机型。

| Colab GPU | 默认 `--quant auto` | PLE 放置 | MTP 推测解码 | BF16 视觉 | `q8_0` KV 自动上下文 | 预估 GPU 权重 / CPU MoE / KV |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **G4（默认，95.6 GiB / 176 GiB RAM）** | `ggml-org-Q8_0` | DDR5 内存 | 启用 (`auto`) | 启用 | **`1,048,576` (1M)** | `38,645 MiB` / `0` / `15,056 MiB` |
| **H100 / A100-80G** (`80 GiB`) | `ggml-org-Q8_0` | DDR5 内存 | 启用 (`auto`) | 启用 | **`1,048,576` (1M)** | `38,645 MiB` / `0` / `15,056 MiB` |
| **A100-40G** (`40 GiB`) | `ggml-org-Q4_K_M` | DDR5 内存 | 启用 (`auto`) | 启用 | `737,280` (`720K`；`--no-mtp` 可达 `960K`) | `22,976 MiB` / `0` / `10,614.8 MiB` |
| **L4** (`22.5 GiB` / `53 GiB RAM`) | `unsloth-UD-IQ4_XS` | DDR5 内存 | 关闭 (`auto`) | 启用 | `262,144` (`256K`) | `13,508 MiB` / `17` 层 (`6,919 MiB`) / `3,496 MiB` |
| **T4** (`15 GiB` / `12.7 GiB RAM`) | `unsloth-UD-Q3_K_XL` | SSD `mmap` 懒加载 | 关闭 (`auto`) | 启用 | `16,384` (`16K`) | `10,685 MiB` / `24` 层 (`8,640 MiB`) / `308.5 MiB` |

可在本地离线预览各 GPU 档位或自定义量化、上下文与 MTP 的显存规划：

```bash
colabllm qwen4-35b plan
colabllm qwen4-35b plan --preset G4
colabllm qwen4-35b plan --preset G4 --quant bf16
colabllm qwen4-35b plan --preset G4 --parallel 2
colabllm qwen4-35b plan --preset A100-40G --no-mtp
colabllm qwen4-35b plan --preset L4
colabllm qwen4-35b plan --preset A100-40G --quant mix-33g
colabllm qwen4-35b plan --preset L4 --quant mix-31g
```

## 可选去审查（Abliterated）预设：`orcarouter/Qwen4-35B-A3B-abliterated-GGUF`

默认仍是免 Token 的官方 `ggml-org-Q8_0`；若需要去审查版本，可通过 `--quant mix-33g` 或 `--quant mix-31g` 一键切换至 `orcarouter/Qwen4-35B-A3B-abliterated-GGUF`：

- **内置 MTP（无需外挂 `-md`）**：MTP 头已内嵌在单文件 GGUF 中，服务端自动传 `--spec-type draft-mtp --spec-draft-n-max <N>`。
- **纯文本（自动禁用视觉）**：该仓库不含 `mmproj`，规划器会自动关闭视觉下载与挂载。
- **门控仓库（需 Hugging Face Token）**：须先在 Hugging Face 网页同意仓库访问协议，并在启动时传 `--hf-token <TOKEN>`（或设置环境变量 `HF_TOKEN`）。
- **显存门槛**：`Mix-33G`（`30.83 GiB`，GPU 主干 `~20.2 GiB`）可在 **A100-40G** 上 `0` CPU 卸载跑 **`880K`（`901,120`）+ 内置 MTP**，或加 `--no-mtp` 跑满 **1M** 上下文；`Mix-31G`（`28.76 GiB`，GPU 主干 `~18.1 GiB`）适合 **L4** 跑中长上下文（`256K`）。

## 启动与凭据

```bash
# 默认 G4 + ggml-org-Q8_0 + PLE 常驻 DDR5 + MTP Q8_0 + 满血 1M (1,048,576) q8_0 KV + BF16 视觉
colabllm qwen4-35b up --ready-timeout 3600

# 绑定项目固定子域名（默认别名 qwen4.<base-domain>）
colabllm qwen4-35b up --domain

# G4 纯 BF16 无损全精度 + MTP + 1M 上下文
colabllm qwen4-35b up --domain --quant bf16

# G4 双路 1M 并发模式
colabllm qwen4-35b up --domain --parallel 2 --context 1m

# 省配额 A100 / L4 / T4 兼容模式
colabllm qwen4-35b up --gpu A100 --domain
colabllm qwen4-35b up --gpu L4 --domain
colabllm qwen4-35b up --gpu T4 --domain

# 去审查版（门控仓库，需先同意 HF 条款并传入 --hf-token）
colabllm qwen4-35b up --gpu A100 --quant mix-33g --hf-token HF_TOKEN --domain
colabllm qwen4-35b up --gpu L4 --quant mix-31g --hf-token HF_TOKEN --domain

# 可选关闭 MTP 或关闭 BF16 视觉
colabllm qwen4-35b up --domain --no-mtp
colabllm qwen4-35b up --domain --no-vision

# 查询运行状态、实际分配的 n_ctx (1048576) 与认证密钥
colabllm qwen4-35b status --json
colabllm qwen4-35b models
colabllm qwen4-35b info --json
colabllm qwen4-35b info --json --show-secrets
colabllm qwen4-35b logs -n 100
```

API Base URL 为返回的 `url` 后加 `/v1`；不要把网页地址误当成模型 ID。
`colabllm qwen4-35b models`（或 `GET /v1/models`）返回实际 alias（默认 `qwen4-35b-a3b`）、`context_allocated` 与 `modalities.vision`。`/health` 可无需认证返回 200，校验 API Key 应使用 `/v1/models`：无密钥/错误密钥须返回 `401`。

## 调用聊天、推理与视觉 API

服务端按 Qwen4 官方推荐配置 `--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --jinja --reasoning on`；请求中可通过 `reasoning_effort`（`"xhigh"` / `"high"` 默认 / `"low"` / `"off"`）或 `chat_template_kwargs: {"enable_thinking": false}` 按请求切换思考深度。以下示例使用 Python 标准库调用 OpenAI 兼容对话接口，不打印密钥并拒绝重定向：

```python
import json
import subprocess
import urllib.request

info = json.loads(subprocess.check_output(
    ["colabllm", "qwen4-35b", "info", "--json", "--show-secrets"], text=True))
base = info["url"].rstrip("/")
headers = {"Authorization": "Bearer " + info["api_token"], "Content-Type": "application/json"}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
opener = urllib.request.build_opener(NoRedirect())
with opener.open(urllib.request.Request(base + "/v1/models", headers=headers), timeout=30) as response:
    model = json.load(response)["data"][0]["id"]
payload = {
    "model": model,
    "messages": [{"role": "user", "content": "用一句话解释 Qwen Sparse Attention 与 Gated DeltaNet 混合架构的优势。"}],
    "max_tokens": 512,
    "stream": False,
    "reasoning_effort": "high",
}
with opener.open(urllib.request.Request(base + "/v1/chat/completions", headers=headers,
        data=json.dumps(payload).encode()), timeout=120) as response:
    msg = json.load(response)["choices"][0]["message"]
    print(msg.get("content") or msg.get("reasoning_content"))
```

视觉输入将消息 `content` 改成多模态内容块列表：

```json
[{"type":"text","text":"描述这张界面截图中的布局结构"},{"type":"image_url","image_url":{"url":"data:image/png;base64,IMAGE_BASE64"}}]
```

也可直接通过内置 Web UI（在浏览器打开 `PUBLIC_URL` 后在右上角 Settings 填入 `api_token`）、或经本机 `colabllm gateway` 统一入口（`qwen4-35b-a3b@qwen4-35b`）访问 OpenAI `/v1/chat/completions` 与 Anthropic `/v1/messages`。
`IMAGE_BASE64` 为占位值；流式调用请设置 `"stream": true` 并按 SSE 解析。

## 多实例与存储

```bash
colabllm qwen4-35b up -i 2
colabllm qwen4-35b info -i 2 --json
colabllm qwen4-35b ps --json
colabllm qwen4-35b down -i 2
```

模型主权重、MTP 草稿权重与 BF16 `mmproj` 均暂存在本地 NVMe SSD（`/content/qwen4-35b/models/`，设置 `HF_XET_CHUNK_CACHE_SIZE_BYTES=0` 避免双份缓存），并按 `sm_<arch>` 将 `llama.cpp`（`b12973`）编译产物归档到 Drive（`/content/drive/MyDrive/models/.runtimes/llama.cpp/`），后续启动可在数秒内恢复运行时；停止 VM 会释放本地 SSD 文件。
