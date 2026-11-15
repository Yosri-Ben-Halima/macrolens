# Repository Guidelines

## Project Structure & Module Organization

MacroLens currently contains a Python starter and a specification package, not a working dashboard.

- `main.py`: executable starter entry point.
- `pyproject.toml` and `.python-version`: project metadata and Python 3.14 requirement.
- `macrolens-engineering/docs/`: product, architecture, API, analytics, agent, security, and delivery specifications. Read the relevant document before implementing a feature.
- `macrolens-engineering/specs/`: indicator catalog and agent tool schemas.
- `macrolens-engineering/`: Docker, Render, and CI templates; these require application sources before use.

The proposed layout is `apps/web` for React/TypeScript, `apps/api` for FastAPI, `packages/{data,analytics,agent}` for shared logic, and `tests/{unit,integration,e2e,contracts,fixtures}`. Only `packages/data/macrolens_data` (missing-value classification, gap filling and 1991–last-closed-year panel alignment) and `tests/unit` exist so far. Implement Python analytics first; add Rust only after profiling.

## Build, Test, and Development Commands

- `python main.py`: run the current starter using Python 3.14.
- `python -m venv .venv`: create a local virtual environment.

Run `uv run pytest` for the existing unit tests and `ruff check packages tests` to lint (configured in `pyproject.toml`). Once the planned application and dependencies exist, the CI template expects:

- `ruff check apps/api packages tests`: lint Python.
- `pytest -q tests/unit tests/integration`: run backend checks.
- From `apps/web`, `npm ci`, followed by `npm run lint`, `npm run typecheck`, `npm run test -- --run`, and `npm run build`.

Reconcile the templates' Python 3.12 setting with the root's 3.14 requirement before enabling CI or Docker builds.

## Coding Style & Naming Conventions

Use four-space Python indentation, `snake_case` for functions/modules, and `PascalCase` for classes. Keep provider adapters, statistical transformations, API handlers, and agent orchestration in their designated modules. Ruff is planned; no formatter configuration currently exists.

## Testing Guidelines

The blueprint specifies Pytest, Vitest, and Playwright; only Pytest is configured so far (dev dependency via uv). Name Python tests `test_*.py`. Cover missing observations, invalid transforms, provider failures, snapshot fallback, and agent tool limits. Mock external services for deterministic checks. No numeric coverage threshold is defined.

## Commit & Pull Request Guidelines

There is no commit history establishing a convention. Use concise imperative subjects, such as `Add indicator catalog validation`. PRs should describe behavior, link relevant specifications or issues, report verification results and limitations, and include screenshots for UI changes.

## Security & Configuration

Keep `GROQ_API_KEY` server-side. Use placeholders in shared environment examples and keep local credentials out of version control. Preserve source attribution, observation periods, units, and provenance in data outputs.

## Agent Skills

Use GitHub issues for planning; follow [tracker operations](docs/agents/issue-tracker.md). For terminology and decision records, follow [domain documentation](docs/agents/domain.md).
