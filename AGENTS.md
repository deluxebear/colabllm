# ColabLLM

All service, notebook, Web UI, gateway, and packaging contracts are enforced by `tools/lint_repo.py`, `tools/sync_runtime_docs.py`, `tools/check_distribution.py`, and `tests/`.

Run after changes:
- `python3 templates/build_notebooks.py`
- `python3 tools/sync_runtime_docs.py`
- `python3 tools/lint_repo.py`
- `python3 -m unittest discover -s tests`
- `uv build --no-sources --quiet && python3 tools/check_distribution.py dist/colabllm-*.whl`
