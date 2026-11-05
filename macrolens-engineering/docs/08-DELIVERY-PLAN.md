# 08 — Delivery Plan / Backlog

## Four-sprint example (adjust to real deadline)
### Sprint 0 — Foundations (1–2 days)
- Create monorepo, Python/Node toolchains, Docker, standardized lockfiles and CI.
- Establish canonical observation model and 5-country × 6-indicator verified dataset snapshot.
- Render free web service setup and environment management.
**Exit:** deployable hello-world full-stack, fixture health ready endpoint.

### Sprint 1 — Data ingestion & processing
- World Bank client, HTTP parsing, pagination, catalog, source metadata, in-memory cache.
- Transformation algorithms, aligned comparisons, downloadable CSV and unit tests.
**Exit:** user can retrieve and treat real economic data without AI.

### Sprint 2 — Dashboard & comparisons
- Implement original UI inspired by attached image, responsive KPIs, charts, selectors, provenance inspector.
- E2E flows and static fallback on outage.
**Exit:** professor can compare two countries on live site.

### Sprint 3 — Groq agent + quality
- Server-side Groq tool calling, bounded orchestrator, source citations, chart spec.
- Failure simulations, latency/memory profiling and CI-driven Render deployment validation.
**Exit:** bounded Ask analysis works or fails gracefully, all acceptance flows tested.

### Stretch sprint
- One verified ECB monthly/daily series.
- Advanced analytics (rolling correlation, KPSS/ADF, PCA, regime switching), with clear methodology.
- Profiled Rust extension with benchmarked speedup and Python fallback.

## Prioritized backlog
P0: Data contract, fixtures, source adapter, transforms, comparison, KPI cards, chart, CI, free hosting, read-only Ask agent.\
P1: ECB adapter, chart export, rolling correlations, improved UX/AI evaluation.\
P2: Rust, auth, scheduled ETL and persistent database, more countries, sophisticated regimes.

## Risk register
| Risk | Severity | Mitigation |
|---|---|---|
| Render cold start | High | disclose delay, demo open early, preloaded snapshot |
| Source outage/changed schema | High | fixture fallback, strict parser and contract tests |
| Groq quota / model churn | High | configurable model, disabled/mock mode, controlled retry |
| Invalid macro comparisons | High | explicit period/frequency/units and transform rules |
| Rust ABI/compile trouble | Medium | optional feature, CPU benchmark gate, Python fallback |
| Overambitious scope | High | freeze P0 and stop at working product before extras |
| Screenshot-inspired originality | Medium | original branding/layout implementation, no copied assets |

## Definition of Done
Each feature: tested data contract; source/units verified; clear loading/error state; accessible UI; no secret leakage; reviewed CI and deployed URL; accepted through instructor-like click path.
