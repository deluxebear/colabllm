# Inference runtimes

- [Qwen Flash](qwen-flash.md): authenticated OpenAI-compatible text/vision inference.
- [DeepSeek Coder](deepseek-coder.md): `DeepSeek-V4.1-Flash-1017` uncensored GSQ-RCO Coder + host-RAM/SSD Engram + vision, thinking on by default with per-request client `enable_thinking` control, and hardware-adaptive max context up to 1M.
- [Nemotron-3-Embed](nemotron-embed.md): `nvidia/Nemotron-3-Embed-1B-BF16` multilingual dense text embeddings on L4 (`vllm==0.25.0`, OpenAI `/v1/embeddings` with Matryoshka `dimensions` slicing + Cohere `/v2/embed`).
- [Nemotron-3.5-Rerank](nemotron-rerank.md): `nvidia/Nemotron-3.5-Rerank-8B-BF16` multimodal text + image reranker on A100 (`vllm==0.32.0`, `/v1/rerank` + `/classify`).
- [Nemotron-3.5-Lightning](nemotron-lightning.md): `nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16` Mamba-2 + MoE hybrid reasoning & tool-calling LLM on G4 (`vllm==0.27.1`, 256K context, OpenAI `/v1/*` + Anthropic `/v1/messages`).
- [Ollama](ollama.md): auto-pulled Ollama/HF GGUF models, selectable `ollama`/`openai`/`anthropic` compatible APIs, and `OLLAMA_*` server tuning.
- [Unsloth Studio](unsloth-studio.md): UI training, inference and export.

Read the selected runtime guide; CLI and authentication differ between these services.
