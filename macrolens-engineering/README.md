# MacroLens — Engineering Blueprint

**Status:** original specification/research package. The executable MVP is now in the root `apps/` and `packages/`; use the [current README](../README.md) and [approved implementation contract](../docs/plans/mvp-implementation.md). Legacy deployment templates in this package are reference only.\
**Target:** MoSEF Master 2 graded live demonstration.\
**Reference visual:** user-provided Sherlock-style macroeconomic dashboard; inspired layout, original identity and UI.

## Product definition
MacroLens provides official macroeconomic indicators, inspectable statistical transformations, interactive analytics, and a grounded tool-using AI assistant. Its principal proof is that a user can **fetch or select a dataset, transform it, compare series, and get a reproducible chart and interpretation**.

## Read this package in order
1. `docs/01-PRD.md` — product requirements, MVP, demo acceptance criteria.
2. `docs/02-ARCHITECTURE.md` — module boundaries, C4-like diagram, deployment, ADRs.
3. `docs/03-DATA-ENGINEERING.md` — source catalog, canonical schema, ingestion and transformations.
4. `docs/04-API-CONTRACT.md` — REST endpoints, error and response contracts.
5. `docs/05-AGENT-DESIGN.md` — Groq tool agent, skills, system rules, operational guardrails.
6. `docs/06-UX-AND-DESIGN.md` — screens, design tokens, interactions, accessibility.
7. `docs/07-TESTING-AND-DEMO.md` — test strategy, CI gates, grading walkthrough and failure modes.
8. `docs/08-DELIVERY-PLAN.md` — milestones, priorities, risk register, Definition of Done.
9. `docs/09-RUST-PERFORMANCE.md` — what to optimize and when.
10. `docs/10-SECURITY-OPERATIONS.md` — secrets, rate controls, reliability, observability.
11. `docs/11-SOURCES.md` — official references and links, checked 2026-11-05.
12. `docs/12-SHERLOCK-RESEARCH.md` — public-site, client and supplied-screenshot findings, with evidence limits and relevant refinements.
13. `docs/13-DATA-API-FEASIBILITY.md` — live World Bank/ECB probes, verified sample mappings and integration constraints.

## Recommended execution path
Implement Python baseline first. Bundle verified snapshot files, build statistics and charts, then tool-calling agent, then add optional Rust only after profiling. Run `pytest`, `vitest`, `playwright` and smoke tests before deployment. Keep `GROQ_API_KEY` on the server only.

## Included scaffolding
- `render.yaml` — single free web service configured as Docker.
- `Dockerfile` — single-container React static build + FastAPI reference deployment. **Requires application source to be implemented**.
- `.github/workflows/ci.yml` — **workflow template** for test/build; source targets must exist before enabling.
- `specs/indicator-catalog.json` — MVP canonical catalog with documented source mappings and intentionally unverified ECB mappings.
- `specs/agent-tools.json` — allowlisted tool schema sketch.
- `.env.example` — secrets and service settings.

## Scope guardrails
The reference screenshot is visual inspiration, not a requirement to implement its full feature set. No stock market terminal, open-web research crawler, authentication, user accounts, long-lived chat persistence, automated trading, or paid market-data API in MVP.
