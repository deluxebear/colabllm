<!-- Generated from docs/nemotron-rerank.md; edit the source and run tools/sync_runtime_docs.py. -->

# NVIDIA Nemotron-3.5-Rerank-8B-BF16：多模态重排序（文本与页面图像）

默认 **A100**（40 GiB / 80 GiB），Bearer API Key 认证（`auth="builtin"`）；通过 `vllm==0.32.0` + `transformers==5.19.0` 同时提供标准 Cohere 兼容重排序接口（`POST /v1/rerank`、`/v2/rerank`、`/rerank`）与原生 `POST /classify`。

共享的安装前置、域名、认证、超时和停止行为见 [运行时通用操作](runtime-common.md)。以下命令均在本机执行。

## 模型与 GPU 规格

- **默认模型**：`nvidia/Nemotron-3.5-Rerank-8B-BF16`（8.38B 参数，Pixtral 视觉编码器 + 双向 Ministral3 Cross-Encoder）。
- **多模态输入**：支持纯文本、页面图像（每条文档最多 1 张图片，最长边默认 1,120 px，支持至 1,540 px）及图文混合文档；联合上下文窗口 `32,768` tokens。
- **输出**：相关性原始 logit（`use_activation=false`，越高越相关）或经 Sigmoid 映射后的 `[0, 1]` 分数（`--sigmoid`）。
- **硬件要求**：BF16 需要 Ampere 及以上架构（compute capability ≥ 8.0，不支持 T4 跑 BF16）；默认 **A100**（40 GB / 80 GB，权重约 16.8 GB），也可 `--gpu H100` / `--gpu G4` 或降低并发 `--gpu L4 --max-num-seqs 2`。

```bash
colabllm nemotron-rerank up
colabllm nemotron-rerank up --max-num-seqs 8 --gpu-mem-util 0.85
colabllm nemotron-rerank status --json
```

首次启动在本地 NVMe SSD（`/content/nemotron-rerank/`）并行安装 `vllm==0.32.0` + `transformers==5.19.0` 并下载约 16.8 GB 权重；编译缓存按 GPU 架构归档到 `MyDrive/colab-llm/nemotron-rerank/cache-archives/`。只有 `/v1/models` 鉴权检查与 `/classify`、图文 `/v1/rerank` 预热通过后，`up` 才返回就绪。

## 命令行操作

```bash
colabllm nemotron-rerank models
colabllm nemotron-rerank rerank -q "What is NVIDIA NeMo?" "NeMo Framework develops LLMs." "Bananas are yellow."
colabllm nemotron-rerank rerank -q "Architecture diagram?" --image ./page.png "Text fallback"
colabllm nemotron-rerank classify -q "What is NVIDIA NeMo?" --text "NeMo Framework develops LLMs."
```

- `rerank` 支持位置参数文档、`--docs-file`（`.txt` 每行一条，或 `.json`/`.jsonl` 含 `text`/`image` 字段）以及可重复 `--image` 本地图片（自动编码为 `data:image/...;base64,...`）。
- `classify` 直接针对单条 Query + 文本/图片发送原生 `/classify` 评分请求。

## 标准 HTTP API 与 SDK 调用

同时注册了规范仓库名 `nvidia/Nemotron-3.5-Rerank-8B-BF16` 与短别名 `nemotron-rerank`；所有接口均需携带 `Authorization: Bearer <api_token>`。

`POST /v1/rerank`（及 `/v2/rerank`、`/rerank`）由服务端中间件安全适配并并发调度至 `vLLM /classify`，避免原生 `/score`/`/rerank` 在多模态图像占位符上的兼容问题，支持文本、图像 URL/`data:image/...;base64,...` URI 与图文混合文档：

```bash
URL=$(colabllm nemotron-rerank info --json | jq -r '.url')
TOKEN=$(colabllm nemotron-rerank info --json --show-secrets | jq -r '.api_token')

curl --fail-with-body "$URL/v1/rerank" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "nemotron-rerank",
    "query": "What is NVIDIA NeMo Framework?",
    "documents": [
      "NeMo Framework offers comprehensive functionalities for developing LLMs and Multimodal Models.",
      "A biological foundation model designed to analyze DNA sequences."
    ],
    "top_n": 2,
    "return_documents": true
  }'
```

Python `httpx` 原生 `/classify` 多模态打分示例：

```python
import httpx

resp = httpx.post(
    "https://rerank.example.com/classify",
    headers={"Authorization": "Bearer sk-example"},
    json={
        "model": "nemotron-rerank",
        "messages": [
            {"role": "query", "content": [{"type": "text", "text": "What is NVIDIA NeMo?"}]},
            {
                "role": "document",
                "content": [
                    {"type": "text", "text": "NeMo Framework overview"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
                ],
            },
        ],
        "add_special_tokens": False,
        "use_activation": False,
    },
    timeout=120.0,
)
print(resp.json()["data"][0]["probs"][0])
```

## 网关（`colabllm gateway`）与注意事项

- **本地网关**：`colabllm gateway` 自动发现就绪实例并暴露 `POST /v1/rerank`；请求模型写为 `nemotron-rerank@nemotron-rerank` 或 `nvidia/Nemotron-3.5-Rerank-8B-BF16@nemotron-rerank`。通过网关传递多模态图像请使用 `data:image/...;base64,...` 内联 URI（网关阻止外链 `http(s)://` 与 Drive 路径）。
- 每条文档最多包含 1 张图片；超过 `32,768` tokens 会返回 HTTP 400。
- 查看日志执行 `colabllm nemotron-rerank logs -f`；不用时执行 `colabllm nemotron-rerank down` 释放 A100 GPU。
