# MacroLens

Explore official macroeconomic data, compare countries, inspect calculations and sources, download charts as PNG, and ask an evidence-backed assistant.

## Run locally

On Linux, one command installs everything without sudo and starts the app at [localhost:8000](http://localhost:8000):

```bash
./install.sh
```

It needs only `curl` or `wget`. It installs uv if missing, lets uv fetch Python 3.12, and downloads Node 22 into `.node/` when the system Node is missing or older than 22.12. Run it again to restart; use `PORT=9000 ./install.sh` if port 8000 is taken. To enable the assistant, add `OPENROUTER_API_KEY` to the `.env` it creates.

Manual setup requires Python 3.12+, uv and Node 22.12+.

```powershell
uv sync --locked
npm --prefix apps/web ci
npm --prefix apps/web run build
uv run python main.py
```

Open [localhost:8000](http://localhost:8000). Verified bundled snapshots load immediately; selected data automatically refresh from official providers. No key is needed for exploration, calculations, downloads or labelled deterministic assistant fallback.

Explore combines multi-variable exploration and country comparison. Use the searchable Variables/Countries dropdowns and the two handles on the year scale. Each variable gets a separate plot with its own units, transformation, source inspection, downloads and country comparison. “Use in Ask” focuses the assistant on that plot. There is no separate Compare tab; old `/compare` links open Explore. Desktop is the primary interface.

For frontend development, run `uv run uvicorn apps.api.app.main:app --port 8000` and `npm --prefix apps/web run dev` in separate terminals. Vite proxies the API to port 8000.

## Assistant configuration

Ask runs on OpenRouter only. Locally, settings live in one file: copy `macrolens-engineering/.env.example` to the ignored `macrolens-engineering/.env` (`install.sh` does this) and set `OPENROUTER_API_KEY`; there is no root `.env`. Real environment variables win over the file, which is how Render supplies them (`render.yaml`, with the key entered in the dashboard). The default model is Nemotron 3 Ultra on OpenRouter's paid endpoint (`nvidia/nemotron-3-ultra-550b-a55b`), chosen in the [v2 model race](docs/evidence/race-v2-2026-11-15.md); `AGENT_MODEL` overrides it. For the demo, set `AGENT_MODEL=anthropic/claude-sonnet-5.5`: it gave the best answers in the race (33/36), at about five times the cost. Keys never reach the browser. Missing credentials display a configuration notice; provider failures display a labelled partial result when verified facts are available.

`AGENT_MODE=fixture` is a server-only, explicitly labelled deterministic test mode. Use `AGENT_MODE=live` for real integration. Conversation context stays in the current browser session; there are no accounts or persistent chat database.

Ask can summarize a series, interpret the focused chart, compare countries and assess a country across growth, inflation and unemployment. Try “Analyse France's economy”, “Interpret this chart” or “Compare that with Germany and Tunisia”. It executes registered read-only tools, calculates facts on the server, and streams the model's explanation with inspectable evidence. Follow-ups retain the resolved country and period; changing workspace selections preserves the conversation. Broad assessments use a recent comparable five-year window unless dates are supplied. These indicators cannot establish causes or provide a complete economic diagnosis.

Free provider quotas apply across the account, including development evaluations. A successful data tool does not guarantee that the provider can finish the explanation. Live checks are opt-in: `uv run python scripts/evaluate_agent.py --live`; use `--suite tests/fixtures/agent_analyst_journeys.json` for broader analyst tasks. Reports record source hashes, actual prose, evidence and failures; fixture tests do not measure LLM quality.

## Data and calculations

- World Bank annual GDP growth, CPI inflation, modeled unemployment, GDP per capita, population and exports share across 217 countries/economies. Regional and income aggregates are excluded; individual indicators can contain missing values.
- ECB monthly HICP annual inflation across 27 countries, with full available history and country-specific coverage, distinct from World Bank CPI. FX is deferred.
- Search the country picker by name or ISO3 code. Selection is bounded by each indicator's available countries rather than the former five-country limit.
- Provider requests retrieve full history. Slider bounds come from observed coverage for the selected countries and variables; “All available years” restores that range. World Bank series commonly begin in 1960; actual starts vary by indicator and country. The catalog exposes this as `availability[country].start/end`. Missing years remain gaps.
- Source definitions, observation periods, retrieval time, estimates and snapshot delivery remain inspectable. Missing observations are gaps.
- Percent change and base-100 apply to suitable levels. Comparisons use shared periods; rate differences are percentage points.
- PNG exports include labels and source attribution.

`packages/data/snapshots/` retains raw provider bytes and a query/hash/timestamp/attribution manifest. Update geography deliberately with `uv run python scripts/sync_countries.py`, then regenerate data with `uv run python scripts/snapshot_data.py`; review changes and rerun checks before committing. Country catalog sources and retrieval time are recorded in `packages/data/countries.json`. Older research probes are feasibility records, not application snapshot generators.

## Verify

```powershell
uv run ruff check apps/api packages tests scripts
uv run pytest -q
npm --prefix apps/web run lint
npm --prefix apps/web run typecheck
npm --prefix apps/web run test -- --run
npm --prefix apps/web run test:e2e
```

E2E uses controlled responses rather than live model calls. Release evidence separately demonstrates real source refresh and live model-selected tool execution.

## Container and Render

```powershell
docker build -t macrolens .
docker run --rm -p 10000:10000 --env-file macrolens-engineering/.env macrolens
```

Root `render.yaml` is a Render Blueprint with two free services from this repository. Both use `/health/ready` and deploy only after CI passes (`checksPass`).

| Service | Branch | Model (`AGENT_MODEL`) | Address |
| --- | --- | --- | --- |
| `macrolens-app` (production) | `main` | `anthropic/claude-sonnet-5.5` | <https://macrolens-app.onrender.com> |
| `dev-macrolens` (development) | `dev` | `nvidia/nemotron-3-ultra-550b-a55b` | <https://dev-macrolens.onrender.com> |

Merge work into `dev` first and check it on the dev service, then merge `dev` into `main` to release to production. Each merge redeploys its service once CI passes; a failed check leaves the previous version running. The Blueprint reads `render.yaml` from `main`, so service configuration changes apply only after they reach `main`. `OPENROUTER_API_KEY` is set in Render, not in the repository.

To recreate the services, open Render and choose **New → Blueprint**. Connect this repository and enter `OPENROUTER_API_KEY` for each service when prompted. Render appends a suffix when a service name is already taken, so record the address it assigns.

Free services share 750 instance hours a month and sleep after 15 idle minutes, so the first request after a sleep takes about a minute. Wake the production service before a demo.

CI checks backend/frontend/browser behavior and builds and starts the container. Green CI does not establish public deployment or live model availability. Verify readiness and the complete public journey after deployment.

## Monitoring

Both services report to one Grafana Cloud dashboard: whether the app is up, visits, errors, CPU, memory, and how long Ask takes and what it costs. Prometheus holds the metrics, Loki the logs, and Langfuse traces each Ask answer step by step. Email alerts cover production going down, server errors, failing Ask answers and low OpenRouter credits.

![MacroLens monitoring dashboard in Grafana](docs/monitoring-dashboard.jpg)

Production never stores the text of questions or answers. The [observability guide](docs/observability.md) covers setup, alerts and what is stored; without its settings, the app only writes logs to the console.

## Project and planning

- [Implementation epic](https://github.com/Yosri-Ben-Halima/macrolens/issues/9) and [approved contract](docs/plans/mvp-implementation.md).
- [Engineering blueprint](macrolens-engineering/README.md), [research](macrolens-engineering/docs/12-SHERLOCK-RESEARCH.md), [API feasibility](macrolens-engineering/docs/13-DATA-API-FEASIBILITY.md).
- [Contributor guide](AGENTS.md) and [domain glossary](CONTEXT.md).

`apps/` and `packages/` contain the executable application. Root Docker/Render/CI files are authoritative; `macrolens-engineering/` preserves specifications and legacy templates.

### Agent quality evaluation

Official explanation context uses dated World Bank report abstracts; inspect each publication's date and source link in Ask. Empty searches are explicit. This is a bounded public-report tool, not general browsing; ECB report retrieval is not implemented.

Run six golden cases before the full 25-turn branching suite (real model quota is consumed):

```powershell
uv run python scripts/evaluate_agent.py --live --suite tests/fixtures/agent_conversations.json --golden
uv run python scripts/evaluate_agent.py --live --suite tests/fixtures/agent_conversations.json
```

A provider cooldown stops the batch and preserves partial results. Reports record source hashes, exact prose, scopes, failures and provider-reported token usage when available. Automated PASS does not establish useful economic interpretation; manual review remains required.

## Contributors

- [Yosri Ben Halima](https://github.com/Yosri-Ben-Halima): application and project report
- [Dina Yengui](https://github.com/dinayengui): project report ([`rapport` branch](https://github.com/Yosri-Ben-Halima/macrolens/tree/rapport))

## License

The code is available under the [MIT License](LICENSE). Bundled data stays under the terms of its providers, such as the World Bank, ECB and OECD.
