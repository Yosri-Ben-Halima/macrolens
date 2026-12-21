# Repository Guidelines

## Project Structure & Module Organization

MacroLens serves a React/TypeScript dashboard and FastAPI API from one origin. `apps/web/src/` owns the interface and TradingView Lightweight Charts; `apps/api/app/` owns REST/SSE, CSV, health checks and static hosting. `packages/data/` owns catalogs, provider parsing, caching and verified snapshots; `packages/analytics/` owns calculations; `packages/agent/` owns bounded OpenRouter tool calling.

Python tests live in `tests/unit/` and `tests/integration/`; frontend tests and Playwright scenarios live under `apps/web/`. `scripts/snapshot_data.py` regenerates public-data bundles. Root Docker/Render/CI files are executable; `macrolens-engineering/` preserves specifications, research and legacy templates.

## Build, Test, and Development Commands

- `uv sync --locked`: install Python 3.12+ dependencies from `uv.lock`.
- `npm --prefix apps/web ci`: install frontend dependencies with Node 22.12+.
- `npm --prefix apps/web run build`: typecheck and compile the UI.
- `uv run python main.py`: serve the built UI and API at port 8000.
- `npm --prefix apps/web run dev`: start Vite, proxying API requests to port 8000.
- `uv run ruff check apps/api packages tests scripts` and `uv run pytest -q`: check backend style and behavior.
- Frontend scripts: `lint`, `typecheck`, `test -- --run`, `test:e2e`.
- `docker build -t macrolens .`: build the deployment container.

## Coding Style & Naming Conventions

Use four-space Python indentation, snake_case functions/modules and PascalCase classes. Follow existing TypeScript conventions. Ruff and ESLint check style. Reuse shared selection and series contracts; keep provider, analytics, API and agent responsibilities in their modules.

## Testing Guidelines

Use Pytest for backend contracts and numerical edge cases, Vitest for frontend behavior, and Playwright for the user journey. Name Python tests `test_*.py`. Cover missing periods, invalid transforms, source failures, provenance, stale UI responses and agent validation/budgets. Mock remote services in CI; check live data and live OpenRouter calls separately. Fixture/fallback output never proves live model execution.

## Commits, Reviews & Configuration

Use concise imperative commit subjects. PRs describe behavior, link issues, report checks and limitations, and include screenshots for UI changes. Keep credentials local; shared examples contain placeholders. Preserve provider identity, periods, units, estimates and provenance. Review manifests and hashes when updating snapshots.

Use [tracker operations](docs/agents/issue-tracker.md) and [domain documentation](docs/agents/domain.md) for planning and decisions.
