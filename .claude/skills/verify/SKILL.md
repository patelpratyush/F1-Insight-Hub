---
name: verify
description: Run the same checks CI runs (Python lint/format/types/tests, JS lint/typecheck/tests, API contract drift) and report what fails. Use before opening a PR or when asked to verify changes.
---

Run from the repo root. Docker must be running (pytest uses testcontainers). Load env first: `set -a && . ./.env && set +a`.

Run each step, keep going on failure, then report a pass/fail table with the first relevant error lines for each failure:

1. `uv run ruff check .`
2. `uv run ruff format --check .`
3. `uv run mypy packages apps`
4. `uv run pytest --cov=f1_core --cov-fail-under=90 packages/core-py`
5. `uv run pytest apps packages/db-py`
6. `pnpm lint`
7. `pnpm typecheck`
8. `pnpm test`
9. Contract drift: `pnpm contract && git diff --exit-code packages/contract` (a diff means the regenerated `schema.d.ts` must be committed with the API change).

If `$ARGUMENTS` is `quick`, run only steps 1, 2, 6, 7. Do not fix anything unless asked; just report.
