# Repository Guidelines

## Project Structure & Module Organization
Agora is a local FastAPI application that streams model deliberations over Server-Sent Events and stores sessions in SQLite.
- `app.py`: API routes, orchestration, persistence, and the inline HTML/CSS/JavaScript UI.
- `agora/security.py`: local trust boundary, strict request schemas, and shared image validation.
- `templates.py`: curated council definitions and member overrides.
- `notify.py`: optional Telegram notifications; `verify_models.py`: live provider connectivity probes.
- `tests/`: automated tests and shared fake-client fixtures in `conftest.py`.
- `preview/redesign.html`: standalone UI preview; `README.md`, `DEMO.md`, and `IMPROVEMENTS.md`: usage, demonstrations, and design research.

## Build, Test, and Development Commands
- `uv venv .venv`: create a local environment if needed.
- `uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt`: install pinned runtime and test dependencies. The existing environment uses uv and has no pip.
- `./.venv/bin/python app.py`: serve the application at `http://127.0.0.1:8765`.
- `./.venv/bin/python -m pytest`: run the offline test suite.
- `./.venv/bin/python -m pytest tests/test_stream.py`: run a focused test module.
There is no separate build step. `verify_models.py` makes real cloud calls and consumes quota; run it only for intentional connectivity checks.

## Coding Style & Naming Conventions
Use four-space Python indentation, `snake_case` functions and variables, `PascalCase` classes, and `UPPER_CASE` constants. Follow nearby code, add type hints where useful, and keep council/template IDs stable (`code-review`, `essay-grade`). No formatter or linter is configured. UI edits belong in the inline strings in `app.py`; account for both Python quoting and JavaScript syntax.

## Testing Guidelines
Use pytest and pytest-asyncio; async mode is automatic. Name files `test_*.py` and functions `test_*`. Preserve the fixtures that set `AGORA_DB_PATH` before importing `app` and replace the LLM client: tests must avoid the live database and network. Add regression coverage for changed behavior. No numerical coverage threshold is configured. Install Node.js to enable the suite's inline JavaScript syntax check, which otherwise skips.

## Commit & Pull Request Guidelines
History uses prefixes such as `feat(ui):`, `chore(ui):`, and `docs:`. Write concise, descriptive subjects and keep changes focused. PRs should explain behavior changes, link relevant issues, report test results, and include screenshots for UI changes.

## Security & Configuration Tips
Credentials load from `~/.hermes/.env`; configure `OLLAMA_API_KEY` and optionally `OLLAMA_BASE_URL`. Never commit secrets, `agora.db`, or database backups. Keep the server bound to localhost; external deployment requires authentication. Preserve output escaping and Markdown sanitization when changing rendering.
