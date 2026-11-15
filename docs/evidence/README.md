# MVP verification

## Current local revision

Ask's current implementation and acceptance limits are recorded in [the agent revision report](ask-agent-revision.md). **156 backend, 53 frontend and 10 desktop browser tests pass**; lint/type checks and production build pass. Live answer quality remains a separate, open acceptance gate: do not interpret fixture success or candidate heuristic passes as proof of consistently good economic analysis. The configured model's daily quota is nearly exhausted, and the smaller-model candidate was rejected after manual review.

Full-history correction: bundled data now contains **96,637 source observations** (including missing values). World Bank records span 1960–2025; ECB history starts in 1986 across the catalog, with country-specific starts. France: population/CPI 1960, GDP growth 1961, unemployment 1991 and HICP January 1997. The manifest and catalog carry per-country observed availability, which drives slider bounds. Provider cutoffs and the 60-year API/agent restriction are removed. **96 Pytest and 46 Vitest checks pass**; hashes remain verified. Older verification totals below are historical baselines.

Explore now merges variable exploration and country comparison in one desktop workspace. Verified: **44 Vitest checks**, **7 desktop Playwright journeys**, ESLint, TypeScript and production build. Mouse-driven browser verification moved both year handles to 2019–2024, retained three variables across navigation and found no page errors or horizontal overflow. [Desktop screenshot](explore-desktop.png). Each plot keeps its own units, source coverage, transformations, aligned comparison, CSV/PNG and Ask context. The separate Compare tab is removed; old `/compare` links redirect to Explore. Work is tracked in [issue #21](https://github.com/Yosri-Ben-Halima/macrolens/issues/21). Mobile remains secondary and was not re-audited for this merged revision.

### Country expansion baseline

Country expansion and streaming checks: **95 Pytest cases**, **38 Vitest cases**, Ruff, ESLint, TypeScript and production build pass. The existing 12 desktop/mobile journeys pass; two additional country-picker journeys pass after correcting an overly strict search-result-count assertion (a code substring can match multiple country names). Browser checks cover 217 World Bank economies, 27 ECB HICP countries, searching by ISO3, seven-country comparison and no horizontal overflow. All 217 economies are accepted by the offline data-service selection test. Bundles contain 14,910 observations including missing values, with raw responses and verified hashes.

The local stale-server Ask failure was reproduced as HTTP 405 on `/api/v1/ask/stream`, then resolved by restarting the backend. A real browser replay of the reported GDP prompt returned HTTP 200 `text/event-stream`, tool activity and inspectable evidence with no page errors. This replay used labelled guided fallback and does not establish successful live-model execution. See [recovered Ask](ask-live-fixed.png), [country picker](countries-chromium.png), [mobile picker](countries-mobile.png), and [Ask UX audit](ask-ux-audit.md); the audit's open defects remain tracked in issue #20.

## Original MVP baseline

Verified locally on 5 November 2026 on `feat/working-mvp`.

- Backend: **80 Pytest cases passed**, covering source parsing, verified snapshots, cache/deduplication/fallback, calculations, API/CSV validation, agent tools/budgets and request boundaries.
- Frontend: **16 Vitest cases passed**; ESLint and TypeScript checks passed. Tests include stale response cancellation, selection/context, compatible transforms, unique assistant labels, chart-to-evidence matching and percentage-point semantics.
- Browser: **4 Playwright scenarios passed** across desktop and mobile against the real local API with explicitly labelled deterministic agent mode. Comparison, base-100, source inspection, CSV, Ask context/citations and explicit chart opening were exercised.
- Visual: desktop 1440px and mobile 390px rendered with no page errors or horizontal overflow. [Desktop](mvp-desktop.png) and [mobile](mvp-mobile.png) images use actual official-data observations; their assistant is explicitly in fixture mode.
- Live services: [recorded verification](live-verification.json) refreshed World Bank and current ECB HICP, then received HTTP 200 responses from Groq with a successful model-selected chart tool and `fallback=false`. No API key, authorization header or private reasoning is stored.
- Dependency audit: no reported production npm vulnerabilities. Lockfile sync is unchanged; Ruff passes.
- Independent review: four defects were fixed and regression-tested: referenced chart evidence, percentage-point formatting, absent interior period gaps and indexed indicator changes. Focused re-review found no remaining issue in those fixes.

These checks establish local behavior. They do not assert public deployment or permanent provider availability. Render account access is not configured in this environment. Docker Desktop is installed but its Linux daemon was unavailable during local checks; CI separately builds and starts the container. Check the PR's actual workflow result before treating the container as verified.

The UI decision issue remains available for the owner's reaction to the real rendered result; assistant review is not presented as a prior user prototype review.
