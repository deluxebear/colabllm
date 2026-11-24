<!-- Generated from docs/nemotron-embed.md; edit the source and run tools/sync_runtime_docs.py. -->

# NVIDIA Nemotron-3-Embed-1B-BF16：文本向量嵌入与语义检索

默认 **L4**（24 GiB），Bearer API Key 认证（`auth="builtin"`）；通过 `vllm==0.25.0` 同时提供标准 OpenAI 兼容接口（`GET /v1/models`、`POST /v1/embeddings`）与 Cohere 兼容检索接口（`POST /v2/embed`）。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型与 GPU 规格

- **默认模型**：`nvidia/Nemotron-3-Embed-1B-BF16`（约 1.14B 参数，基于 `Ministral-3-3B-Instruct-2512` 剪枝蒸馏的双向注意力编码器 + 平均池化 + L2 归一化）。
- **输出维度**：原生 **2048 维** L2 归一化向量，支持 **Matryoshka 动态切片**（如 `dimensions=512` 或 `1024`，由服务端中间件在 `/v1/embeddings` 响应阶段自动截断前 `dimensions` 维并重新 L2 归一化，同时兼容 `float` 与 `base64` 格式）。
- **序列长度**：默认 `--max-model-len 32768`（支持至 32K tokens），支持 **34 种语言**（含中/英/日/韩/法/德/西/阿/印地语等）。
- **硬件要求**：BF16 需要 Ampere 及以上架构（compute capability ≥ 8.0，不支持 T4 跑 BF16；如需 T4 可改用 `--dtype float16`）。默认 **L4（24 GiB）** 权重仅占约 2.28 GB，留出充足显存用于大批量并发（默认 `max_num_seqs=64`）；Ada / Hopper / Blackwell（`sm >= 8.9`，如 L4 / H100 / G4）还可选 `--quantization fp8`（`fp8_per_tensor`）。

```bash
colabllm nemotron-embed up
colabllm nemotron-embed up --quantization fp8
colabllm nemotron-embed up --max-num-seqs 128 --gpu-mem-util 0.90
colabllm nemotron-embed status --json
```

首次启动在本地 NVMe SSD（`/content/nemotron-embed/`）并行安装 `vllm==0.25.0` 并下载约 2.3 GB 权重；TorchInductor / Triton / FlashInfer / vLLM 编译缓存按 GPU 架构归档到 `MyDrive/colab-llm/nemotron-embed/cache-archives/`。只有 `/v1/models` 鉴权检查与 `/v1/embeddings`、`/v2/embed` 真实预热全部通过后，`up` 才返回就绪。

## 命令行操作

```bash
colabllm nemotron-embed models
colabllm nemotron-embed embed "What is dense retrieval?" --input-type query
colabllm nemotron-embed embed --file ./passages.txt --input-type document -d 512 -o ./embeddings.json
colabllm nemotron-embed similarity -q "What is RAG?" "RAG combines retrieval with generation." "Bananas are yellow."
colabllm nemotron-embed similarity --endpoint openai -q "如何配置同源代理？" --docs-file ./corpus.txt -k 3 --json
```

- `embed` 默认调用 `/v1/embeddings`（可通过 `--endpoint v2` 切换为 `/v2/embed`）；指定 `--input-type query` 或 `document`/`passage` 时自动附加对应检索前缀（`"query: "` / `"passage: "`）。
- `similarity` 默认调用 `/v2/embed`，自动为 `--query` 与文档分别施加 `query` / `document` 提示词并输出余弦相似度 Top-K 排序。

## 标准 HTTP API 与 SDK 调用

同时注册了规范仓库名 `nvidia/Nemotron-3-Embed-1B-BF16` 与短别名 `nemotron-embed`；所有接口均需携带 `Authorization: Bearer <api_token>`（或 `X-API-Key`）。

```bash
URL=$(colabllm nemotron-embed info --json | jq -r '.url')
TOKEN=$(colabllm nemotron-embed info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/v1/embeddings" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nemotron-embed",
    "input": ["query: Write a Python frequency counter.", "passage: def freq(xs): ..."],
    "dimensions": 1024
  }'

curl --fail-with-body "$URL/v2/embed" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nemotron-embed",
    "input_type": "query",
    "texts": ["Write a Python frequency counter."],
    "embedding_types": ["float"],
    "truncate": "END"
  }'
```

Python OpenAI SDK 示例（标准 `/v1/embeddings`；也可额外传 `extra_body={"input_type": "query"}` 由服务端中间件自动补全 `"query: "` 前缀）：

```python
from openai import OpenAI

client = OpenAI(base_url="https://embed.example.com/v1", api_key="sk-example")
resp = client.embeddings.create(
    model="nemotron-embed",
    input=["query: What symptoms distinguish eczema?", "passage: Eczema causes itchy, dry, inflamed skin."],
)
print(len(resp.data[0].embedding))
```

## 网关（`colabllm gateway`）与 Web 控制台（`colabllm web`）

- **本地网关**：`colabllm gateway` 自动发现就绪的 `nemotron-embed` 实例并暴露 `POST /v1/embeddings`；请求模型写为 `nemotron-embed@nemotron-embed` 或 `nvidia/Nemotron-3-Embed-1B-BF16@nemotron-embed`（多实例时附加 `:<instance_id>`）。
- **Web 控制台**：`colabllm web` 的 **AI 演练场 → 向量嵌入（Embeddings Studio）** 支持多行文本实时计算、Query Top-K 排序与余弦相似度热力矩阵。

## 注意事项与排查

- 加载权重时若日志出现 `[transformers] Unrecognized keys in rope_parameters ... {'apply_yarn_scaling'}` 属于模型卡注明的预期提示，勿删除 `config.json` 中的该字段。
- 无凭据或错误 Token 访问 `/v1/models`、`/v1/embeddings`、`/v2/embed`、`/health`、`/api/ct/info` 均返回 HTTP `401`；不要只凭根路径连通判断服务状态。
- 查看远端日志执行 `colabllm nemotron-embed logs -f`；不用时执行 `colabllm nemotron-embed down` 释放 L4 GPU。
