# Working MacroLens MVP

Revision, 2026-11-05: the owner requested expanded country coverage and streamed Ask. Current coverage is 217 World Bank countries/economies and 27 ECB HICP countries; the original five-country selection limit below is superseded by each indicator's catalog coverage. Ask additionally exposes `/api/v1/ask/stream` with actual tool activity and progressive answer text. The original scope below records the initial implementation agreement.

Approved in chat on 2026-11-05. Ponytail ultra: deliver the agreed functionality with one backend process and no unnecessary infrastructure.

## Scope

Public no-login app and documented local startup. Six World Bank annual indicators for FRA/DEU/USA/GBR/TUN, complemented by monthly ECB HICP for FRA/DEU. Bundled verified data appear first; stale data automatically refresh. Dashboard, Explore/Compare, sources/calculations, CSV/PNG exports and guided/free-text tool-backed Ask. Render free deployment. No database, accounts, persistent history, FX, Rust or streaming.

## Integration contracts

`packages.data.service.DataService`: `catalog()` returns catalog dict; async `series(indicator_id, countries, start_period=None, end_period=None, transform='level', base_period=None, refresh=False)` returns the series envelope below. Construct with optional provider HTTP client for tests. Data failures raise a domain exception with code/message/status. `packages.analytics` implements pure transforms and summary/comparison with executed input evidence. Backend owns data/analytics code and its tests; root owns API integration.

Catalog: `{indicators: [{id,label,definition,category,unit,frequency,source,source_code,countries,allowed_transforms}], countries: [{code,label}]}`. ECB id: `hicp_annual_rate`; World Bank IDs use the existing catalog. `level` means as published, including already-computed growth rates.

Series envelope: `{indicator: <catalog item>, countries: [ISO3], transform, base_period, observations: [{country,period,value,status?}], lineage: [{country,source,source_code,source_url,retrieved_at,data_mode,snapshot_version,is_fallback}], coverage: {ISO3: {start,end,last_observed_period}}, warnings: [string], calculation?: {method,formula,inputs}}`. Original provider remains separate from snapshot delivery mode. Source periods ascending, nulls remain gaps. Rates are not re-indexed or re-grown. Calculations carry exact operands/periods.

Shared selection: `{indicator_id,countries,start_period?,end_period?,transform,base_period?}`. API validation: 1–5 countries, known catalog IDs, compatible periods/frequency, maximum 60 years. `context_revision` is a nonnegative client selection correlation counter. Client drops obsolete responses. Missing periods and unsupported transforms are explained.

GET `/health/live`, `/health/ready`, `/api/v1/catalog`, `/api/v1/overview?country=FRA&refresh=false`, `/api/v1/series/{id}?countries=FRA,DEU&start=2015&end=2025&transform=level&refresh=false`, `/api/v1/series/{id}/export.csv` (same query), `/api/v1/runtime/capabilities`.

POST `/api/v1/analytics/compare` and `/api/v1/analytics/transform` take shared selection. Compare envelope `{series:<series>,summary:[{country,n,start,end,mean,min,max,stddev,latest,latest_period}], comparison:{period,countries,values,difference,unit}, warnings}`. Root may calculate this from returned normalized observations. A no-overlap comparison returns no endpoint difference and a warning.

POST `/api/v1/ask`: `{message,context:<selection>,context_revision,conversation:[]}`. `packages.agent.service.answer(message, context, conversation, context_revision, service)` returns `{request_id,context_revision,answer_markdown,evidence:[{evidence_id,...series envelope or summary evidence}],chart_spec:null|{type:'line'|'bar',...selection,evidence_ids:[id],missing_value_policy:'gap'},tool_trace:[{name,ok}],fallback,warnings}`. Evidence shape should expose series/summary fields through an evidence `data` field for predictable rendering. Every numerical claim references an existing evidence ID. Agent worker owns `packages/agent` and its tests only. Use HTTPX local tool-calling against Groq; tools: list_indicators/get_series/compare_series/compute_summary/make_chart_spec. Runtime/env configuration only, no credentials in client. Defaults 3 rounds, 6 calls, 20 seconds, 2 concurrent model requests. `AGENT_MODE=fixture` is an explicit server-only test mode, labelled in capabilities/results; it never proves live AI success. Tests mock transport. Do not print credential values.

Errors: `{error:{code,message,retryable,request_id}}`, 422 invalid selection, 404 unknown id, 429 request limit, 503 unavailable without snapshot. Static routes serve SPA only outside `/api` and health paths. Snapshot ready check independent of external APIs/LLM.

## UI direction

Original MacroLens forest-green/emerald, warm neutral canvas, compact category cards, large chart with accessible data table, desktop right assistant panel, mobile assistant drawer. React/TS/Vite/Tailwind/Plotly. Overview cards use available data, not empty promised categories. Default France, GDP growth; base-100 example uses population. Shared selection survives navigation and carries full context to Ask. Suggested questions reflect available series. Sources and calculation inspector, CSV and labelled PNG export. Refresh cached content automatically on selected-view open with cancellation/selection revision checks. Distinguish loading, refresh, result, partial, snapshot fallback and error. Keyboard interactions and clear focus. English UI.

## Delivery and checks

1. Reproducible workspace + executable API/SPA skeleton.
2. Verified snapshot bundles + catalog/provider implementations and meaningful parser/edge-case tests.
3. Pure analytics + API/CSV checks.
4. Dashboard/explorer/compare + component tests.
5. Bounded agent + mocked tool/failure tests, then integrated assistant.
6. Real browser E2E, local container when available, live data checks and one real Groq tool execution if configured.
7. CI gates + Render `checksPass`, publish feature branch/PR and track actual deployment accessibility.

Current checkout is reused on `feat/working-mvp` to avoid disrupting the approved repository. The implementation plan supersedes Wayfinder's charting-only session limit; approved decisions may be recorded together. UI prototype remains open until visual evidence is reviewed; no false claim of prior review.

## Progress

- Initial repo has only specifications and research probes. Implementation started on feature branch.
- Runtime ruling: Python 3.12 unifies installed tooling and container baseline. Node 22 satisfies Vite. Standard-library analytics avoid a heavyweight numerical dependency for this bounded scope.
- Validate all work before committing; no secret publication. External service account/permission limitations must be reported accurately.
