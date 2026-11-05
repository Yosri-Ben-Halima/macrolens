# MacroLens

Explore official macroeconomic data, compare countries, inspect calculations and sources, download CSV/PNG, and ask an evidence-backed assistant.

## Run locally

Requires Python 3.12+, uv and Node 22.12+.

```powershell
uv sync --locked
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run python main.py
```

Open [localhost:8000](http://localhost:8000). Verified bundled snapshots load immediately; selected data automatically refresh from official providers. No key is needed for exploration, calculations, downloads or labelled deterministic assistant fallback.

For frontend development, run `uv run uvicorn apps.api.app.main:app --port 8000` and `npm --prefix apps/web run dev` in separate terminals. Vite proxies the API to port 8000.

## Assistant configuration

Copy `.env.example` to the ignored root `.env` and set `GROQ_API_KEY` for live server-side tool calling. The default model is `openai/gpt-oss-120b`. Keys never reach the browser. Missing credentials or provider failures produce an explicitly labelled calculated fallback, which is not live AI proof.

`AGENT_MODE=fixture` is a server-only, explicitly labelled deterministic test mode. Use `AGENT_MODE=live` for real integration. Conversation context stays in the current browser session; there are no accounts or persistent chat database.

## Data and calculations

- World Bank annual GDP growth, CPI inflation, modeled unemployment, GDP per capita, population and exports share for France, Germany, USA, UK and Tunisia.
- Current ECB monthly HICP annual inflation for France/Germany, distinct from World Bank CPI. FX is deferred.
- Source definitions, observation periods, retrieval time, estimates and snapshot delivery remain inspectable. Missing observations are gaps.
- Percent change and base-100 apply to suitable levels. Comparisons use shared periods; rate differences are percentage points.
- CSV exports contain displayed values and provenance; PNG exports include labels and source attribution.

`packages/data/snapshots/` retains raw provider bytes and a query/hash/timestamp/attribution manifest. Regenerate deliberately with `uv run python scripts/snapshot_data.py`; review changes and rerun checks before committing. Older research probes are feasibility records, not application snapshot generators.

## Verify

```powershell
uv run ruff check apps/api packages tests scripts
uv run pytest -q
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web run test -- --run
npm --prefix apps/web run test:e2e
```

E2E uses controlled responses rather than live Groq quota. Release evidence separately demonstrates real source refresh and live model-selected tool execution.

## Container and Render

```powershell
docker build -t macrolens .
docker run --rm -p 10000:10000 --env-file .env macrolens
```

Root `render.yaml` configures one free service, `/health/ready` and `checksPass` deployment. Connect this private repository in Render, choose the release branch and enter the server-side Groq secret there. Free services can sleep; disclose the wake delay before a demo.

CI checks backend/frontend/browser behavior and builds and starts the container. Green CI does not establish public deployment or live Groq availability. Verify readiness and the complete public journey after deployment.

## Project and planning

- [Implementation epic](https://github.com/Yosri-Ben-Halima/macrolens/issues/9) and [approved contract](docs/plans/mvp-implementation.md).
- [Engineering blueprint](macrolens-engineering/README.md), [research](macrolens-engineering/docs/12-SHERLOCK-RESEARCH.md), [API feasibility](macrolens-engineering/docs/13-DATA-API-FEASIBILITY.md).
- [Contributor guide](AGENTS.md) and [domain glossary](CONTEXT.md).

`apps/` and `packages/` contain the executable application. Root Docker/Render/CI files are authoritative; `macrolens-engineering/` preserves specifications and legacy templates.
