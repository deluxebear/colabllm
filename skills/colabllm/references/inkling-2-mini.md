<!-- Generated from docs/inkling-2-mini.md; edit the source and run tools/sync_runtime_docs.py. -->

# Inkling-2-Mini：G4 满血 1M 原生上下文、Looped MoE、DSpark 推测解码与多模态视觉服务

默认 **G4**（NVIDIA RTX PRO 6000 Blackwell `sm_120`，`~95.6 GiB` VRAM），兼容 `--gpu H100`、`--gpu A100`、`--gpu L4` 与 `--gpu T4`。通过上游 `ggml-org/llama.cpp`（`b12948`，含 `inkling2_loop` 与 `draft-dspark`）原生 `--api-key-file` Bearer 认证部署 `huihui-ai/Huihui-Inkling-2-Mini-abliterated-GGUF`（Apache 2.0，26.4B 总参数 / 约 `3.4B–5.4B` 激活参数的 `Inkling-2` 循环 MoE 架构，3 次核心循环 `[6, 18)` 将 `24` 层物理权重展开为 `48` 层逻辑解码器，原生 **`1,048,576`（1M）** 上下文），在 G4 上默认全显存加载 **`unsloth-UD-Q8_K_XL`** + **DSpark** 马尔可夫草稿侧车（`--spec-type draft-dspark`）+ **BF16 多模态视觉投影器（`mmproj-BF16.gguf`）** 并直接跑满 **1M 上下文**。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## Looped MoE 显存与 1M 上下文规划

`Inkling-2-Mini`（`inkling2_loop` 架构）`24` 层物理参数在 3-pass 核心循环后形成 `48` 个逻辑 KV 槽位：仅 **`8` 层全局全注意力槽位** 随上下文线性增长，其余 **`40` 层滑动窗口注意力（`SWA=1024`）** 仅占固定常数显存（`q8_0` KV 时约 `85.0 MiB`，开启 DSpark 时约 `89.2 MiB`）；若启用 DSpark 草稿模型，额外增加 `1` 个全局槽位（全注意力仅增加 `~12.5%` KV 占用）。

| Colab GPU | 默认 `--quant auto` | DSpark 推测解码 | BF16 视觉 | `q8_0` KV 自动上下文 | 预估权重 / KV 占用 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **G4 (默认) / H100 / A100-80G** | `unsloth-UD-Q8_K_XL` | 自动启用 (`auto`) | 启用 | **`1,048,576` (1M)** | `22,903 MiB` / `19,673.2 MiB` |
| **A100-40G** (`40 GiB`) | `unsloth-UD-Q4_K_XL` | 自动启用 (`auto`) | 启用 | **`1,048,576` (1M)** | `17,908 MiB` / `19,673.2 MiB` |
| **L4** (`22.5 GiB`) | `unsloth-UD-IQ4_XS` | 自动启用 (`auto`) | 启用 | `229,376` (`224K`) | `16,099 MiB` / `4,373.2 MiB` |
| **T4** (`15 GiB`) | `GSQ-RCO-IQ3_XXS` | 自动关闭 (`auto`) | 启用 | `114,688` (`112K`) | `10,741 MiB` / `1,989.0 MiB` |

可在本地离线预览各 GPU 档位或自定义量化、上下文与 DSpark 的显存规划：

```bash
colabllm inkling-2-mini plan
colabllm inkling-2-mini plan --preset G4
colabllm inkling-2-mini plan --preset G4 --parallel 4
colabllm inkling-2-mini plan --preset A100-40G
colabllm inkling-2-mini plan --preset L4
colabllm inkling-2-mini plan --preset T4
```

## 启动与凭据

```bash
# 默认 G4 + unsloth-UD-Q8_K_XL + DSpark 推测解码 + 满血 1M (1,048,576) q8_0 KV + BF16 视觉
colabllm inkling-2-mini up --ready-timeout 2400

# 绑定项目固定子域名（默认别名 inkling.<base-domain>）
colabllm inkling-2-mini up --domain

# G4 高并发 4 路模式（4-bit 提速 + 4 路合计 1M KV 池，每路 256K）
colabllm inkling-2-mini up --domain --quant unsloth-UD-IQ4_XS --parallel 4 --context 1m

# 省配额 A100 / L4 / T4 兼容模式
colabllm inkling-2-mini up --gpu A100 --domain
colabllm inkling-2-mini up --gpu L4 --domain
colabllm inkling-2-mini up --gpu T4 --domain

# 可选关闭 DSpark 或关闭 BF16 视觉
colabllm inkling-2-mini up --domain --no-dspark
colabllm inkling-2-mini up --domain --no-vision
colabllm inkling-2-mini status --json
colabllm inkling-2-mini models
colabllm inkling-2-mini info --json
colabllm inkling-2-mini info --json --show-secrets
colabllm inkling-2-mini logs -n 100
```

API Base URL 为返回的 `url` 后加 `/v1`；不要把网页地址误当成模型 ID。
`colabllm inkling-2-mini models`（或 `GET /v1/models`）返回实际 alias（默认 `inkling-2-mini`）、`context_allocated` 与 `modalities.vision`。`/health` 可无需认证返回 200，校验 API Key 应使用 `/v1/models`：无密钥/错误密钥须返回 `401`。

## 调用聊天、推理与视觉 API

服务端按 Inkling-2 官方建议配置 `--temp 1.0 --top-p 1.0 --top-k 0 --min-p 0.0 --jinja --reasoning on`；以下示例使用 Python 标准库调用 OpenAI 兼容对话与视觉接口，不打印密钥并拒绝重定向：

```python
import json
import subprocess
import urllib.request

info = json.loads(subprocess.check_output(
    ["colabllm", "inkling-2-mini", "info", "--json", "--show-secrets"], text=True))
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
    "messages": [{"role": "user", "content": "解释 looped transformers 如何在不增加参数量的情况下提高推理深度。"}],
    "max_tokens": 512,
    "stream": False,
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

也可直接通过内置 Web UI（在浏览器打开 `PUBLIC_URL` 后输入 `api_token`）、或经本机 `colabllm gateway` 统一入口访问 OpenAI `/v1/chat/completions` 与 Anthropic `/v1/messages`。
`IMAGE_BASE64` 为占位值；流式调用请设置 `"stream": true` 并按 SSE 解析。

## 多实例与存储

```bash
colabllm inkling-2-mini up -i 2
colabllm inkling-2-mini info -i 2 --json
colabllm inkling-2-mini ps --json
colabllm inkling-2-mini down -i 2
```

模型主权重、DSpark 草稿权重与 BF16 `mmproj` 均暂存在本地 NVMe SSD（`/content/inkling-2-mini/models/`，关闭 `HF_XET_CHUNK_CACHE_SIZE_BYTES` 避免双份缓存），并按 `sm_<arch>` 将 `llama.cpp`（`b12948`）编译产物归档到 Drive（`/content/drive/MyDrive/models/.runtimes/llama.cpp/`），后续启动可在数秒内恢复运行时；停止 VM 会释放本地 SSD 文件。
