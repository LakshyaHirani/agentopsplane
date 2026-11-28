# Contributing

Thanks for helping improve AgentOpsPlane.

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pytest
ruff check .
```

## Pull requests

- Keep changes focused and explain the user-visible behavior.
- Add tests for success, failure and tenant-boundary behavior.
- Treat authorization, tenant isolation, approvals and audit history as security-sensitive.
- Never add real API keys, customer traces, private prompts or credentials to fixtures.
- Update the architecture, security notes or roadmap when guarantees change.
- Be precise about delivery semantics: do not claim exactly-once execution across external systems.

## Commit style

Prefer conventional commit messages, for example `feat(policy): add scoped resource rules` or `fix(workflow): recover exhausted attempts safely`.
