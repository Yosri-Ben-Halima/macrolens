# 02 — System Architecture & ADRs

## Architecture overview
```mermaid
flowchart LR
  Browser[React / TS / Tailwind / Plotly] -->|same-origin /api/v1| FastAPI[FastAPI + Pydantic]
  FastAPI --> Catalog[Indicator registry]
  FastAPI --> Analytics[Python analytics / Polars]
  FastAPI --> AI[Agent coordinator]
  FastAPI --> Cache[In-memory LRU + bundled snapshots]
  Catalog --> WorldBank[World Bank Indicators API]
  Catalog --> ECB[ECB SDMX API — P1]
  Analytics -. optional FFI .-> Rust[PyO3 Rust kernels]
  AI --> Groq[Groq API]
  AI -->|allowlisted validated calls| Analytics
  AI -->|allowlisted validated calls| Catalog
  WorldBank --> Cache
  ECB --> Cache
  Actions[GitHub Actions tests] --> Render[Render free Docker web service]
  Render --> FastAPI
```

## Modules
`apps/web`: React Vite client, views, state, typed API client, charts, AI panel.\
`apps/api`: FastAPI routes, contracts, request validation, security middleware and static UI mount.\
`packages/data`: registry, HTTP adapters, normalization, caching, fixture loader and provenance.\
`packages/analytics`: transforms, alignment, descriptive stats, regressions, tests.\
`packages/agent`: Groq adapter, prompt/skills/tool schemas, loop controller and evaluation.\
`packages/rust_kernels`: optional Rust extension with fallback to NumPy/Polars.

## Request lifecycle
- Initial GET `/` serves compiled React; GET `/api/v1/overview` reads bundled versioned snapshot.
- UI selects indicator/countries; API normalizes selections through indicator registry; cache lookup; then optional remote API query using strict allowlisted host and read timeout.
- Processor returns observation arrays with units, periods, flags and lineage; analytics service applies transformation and validates frequency requirements.
- AI receives only user intent + catalog context; tool calls run on the backend with checked args, read-only data tools and budget limits; LLM writes grounded explanation from returned facts.

## Architecture Decision Records
**ADR-001 One free Render web service** — accept one sleeping server and no distributed state; simpler same-origin UI/API, no CORS. Alternatives: static frontend + separate API; defer for MVP.

**ADR-002 Snapshot first, remote refresh second** — Render free disk ephemeral and source APIs may fail. Commit small versioned public data snapshots generated offline with provenance; use in-memory TTL for best effort. No user-state persistence.

**ADR-003 No managed DB in MVP** — Render free Postgres currently expires after 30 days. A DB is not justified for public read-only data and is a demo SPOF. Optional persistent PostgreSQL later on stable funded tier.

**ADR-004 Python-first analytics, Rust opt-in** — first get correct stats, benchmark realistic loads, then optimize validated hotspots. Avoid Rust compile and ABI risk for no measurable gain.

**ADR-005 Tool calling instead of unrestricted agent** — predictable resource budgets and grounded responses; no arbitrary Python/SQL execution, browsing or side-effecting tools.

**ADR-006 Source-first statistical precision** — never silently mix frequencies, use annual growth on correct observation definitions, label latest observed period, distinguish revisions from fresh data.

## Deployment resource budget
Single service, one process, conservative memory; prefer `uvicorn ... --workers 1` and low cardinality cache. Render free docs describe 512 MiB and 0.1 CPU in current Blueprint reference, and sleep after 15 minutes. Do not promise always-on or instantaneous cold starts.

## Suggested monorepo layout
```
apps/web/src/{components,pages,features,lib}
apps/api/app/{main.py,routes,schemas,services}
packages/data/{catalog,providers,normalization,snapshots}
packages/analytics/{transforms,statistics}
packages/agent/{orchestrator,tools,skills,prompts}
packages/rust_kernels/{Cargo.toml,src/lib.rs}
tests/{unit,integration,e2e,contracts,fixtures}
.github/workflows/ci.yml
render.yaml
Dockerfile
```
