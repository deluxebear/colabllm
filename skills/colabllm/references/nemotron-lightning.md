<!-- Generated from docs/nemotron-lightning.md; edit the source and run tools/sync_runtime_docs.py. -->

# NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16：高吞吐混合架构推理与工具调用

默认 **G4**（RTX PRO 6000 Blackwell 96 GB），Bearer / `x-api-key` 认证（`auth="builtin"`）；通过 `vllm==0.27.1` + `fastokens` 提供标准 OpenAI 兼容接口（`/v1/models`、`/v1/chat/completions`、`/v1/completions`、`/v1/responses`）与 Anthropic 兼容接口（`POST /v1/messages`）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型与 GPU 规格

- **默认模型**：`nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16`（30B 总参数 / 3B 激活参数的 Mamba-2 + MoE + Attention 混合架构，全精度 BF16 权重约 `65.8 GB`）。
- **推理与工具调用**：默认开启 `--reasoning-parser nemotron_v3`（将 `<think>` 推理过程结构化输出至 `reasoning_content`，可通过 `chat_template_kwargs.enable_thinking` 按请求开关）与 `--enable-auto-tool-choice --tool-call-parser qwen3_coder`。
- **硬件要求**：全精度 BF16 需要 ≥ 80 GiB 显存且算力 ≥ sm80，默认 **G4（96 GB）** 或 `--gpu H100`（80 GB），单卡默认开放 **262,144（256K）** 上下文窗口与 `float16` Mamba SSM 缓存。

```bash
colabllm nemotron-lightning up
colabllm nemotron-lightning up --context 262144 --max-num-seqs 128
colabllm nemotron-lightning status --json
```

首次启动在本地 NVMe SSD（`/content/nemotron-lightning/`）并行安装 `vllm==0.27.1` + `fastokens` 并下载约 65.8 GB BF16 分片权重；编译缓存归档到 `MyDrive/colab-llm/nemotron-lightning/cache-archives/`。

## 命令行操作

```bash
colabllm nemotron-lightning models
colabllm nemotron-lightning chat "Explain Mamba-2 MoE architectures concisely."
colabllm nemotron-lightning chat --no-thinking "What is the capital of Japan?"
colabllm nemotron-lightning chat --stream "Write a haiku about GPUs."
```

## 标准 HTTP API 与 SDK 调用

同时注册了规范仓库名 `nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16` 与短别名 `nemotron-lightning`；推荐使用官方采样参数 `temperature=1.0`、`top_p=0.95`。

```bash
URL=$(colabllm nemotron-lightning info --json | jq -r '.url')
TOKEN=$(colabllm nemotron-lightning info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/v1/chat/completions" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nemotron-lightning",
    "messages": [{"role": "user", "content": "Explain speculative decoding in two sentences."}],
    "temperature": 1.0,
    "top_p": 0.95,
    "max_tokens": 512,
    "chat_template_kwargs": {"enable_thinking": true}
  }'
```

Python OpenAI SDK（含工具调用与 Coding Agent 推荐参数 `force_nonempty_content: true`）：

```python
from openai import OpenAI

client = OpenAI(base_url="https://lightning.example.com/v1", api_key="sk-example")
resp = client.chat.completions.create(
    model="nemotron-lightning",
    messages=[{"role": "user", "content": "Write a haiku about GPUs."}],
    max_tokens=1024,
    temperature=1.0,
    top_p=0.95,
    extra_body={"chat_template_kwargs": {"enable_thinking": False}},
)
print(resp.choices[0].message.content)
```

## 网关（`colabllm gateway`）与 Web 控制台（`colabllm web`）

- **本地网关**：`colabllm gateway` 自动发现就绪实例并代理 OpenAI `/v1/*` 与 Anthropic `/v1/messages`；请求模型写为 `nemotron-lightning@nemotron-lightning` 或 `nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16@nemotron-lightning`。
- **Web 控制台**：`colabllm web` 的 **Chat 演练场** 与 **AI 演练场** 直接支持对话流式调试与推理参数测试。

## 注意事项与排查

- 启用思考模式时请提供充足的 `max_tokens`（建议 ≥ 512），避免思考未结束被截断导致最终 `content` 为空。
- 查看远端日志执行 `colabllm nemotron-lightning logs -f`；不用时执行 `colabllm nemotron-lightning down` 释放 G4 GPU。
