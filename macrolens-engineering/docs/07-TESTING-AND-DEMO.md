# 07 — Test Plan, CI Gates and Grading Demo

## Automated test pyramid
### Unit (Python Pytest)
- Country/indicator catalog validation, pagination and nulls from provider fixture.
- Annual periods sorting, duplicate checks, missingness, frequency/unit semantics.
- Transform formulas with zero denominator and non-adjacent periods; sample n and aligned comparison.
- Agent tool Pydantic validation, tool limits, source citation generation and quota fallback.

### Contract/integration
- Mock World Bank responses (200/429/502/bad JSON/timeout/pagination) and ECB future adapter.
- `/api/v1/overview` responds from snapshots without internet.
- `/health/live`, `/health/ready`, `/api/v1/catalog`, `/api/v1/series` return expected shapes.
- Groq SDK mocked with multi-turn tool outputs, invalid tool request, repeated calls, no tools, exhausted budget.

### Frontend tests
- Selector changes network call and chart input.
- Chart displays units, periods, filled-value markers, source attribution.
- Disabled AI leaves rest of app functional.
- Responsive viewport smoke and accessibility checks.

### E2E Playwright
1. Open `/`, wait for loaded snapshot header, verify six cards (only if six fixtures configured).
2. Select `France`, GDP growth, verify dates and chart.
3. Add Germany, assert two distinct country series and source link.
4. Choose valid transform, verify y-axis/values change or explicit disabled reason.
5. Ask supported question in mock mode, assert at least one tool trace and evidence link.
6. Test mobile and narrow widths.

### Performance and reliability
- Baseline small dashboard from snapshot (warm server) target p95 < 2 s; *measure, do not promise*.
- Cold start may approach ~1 minute; avoid professor running into it by opening well before session; no artificial keep-alive or prohibited abuse.
- Memory bound within Render 512 MiB limit with 1 worker; measure with synthetic 20+ series and cache.
- Fail-open for AI only, not for falsely sourced data.

## Delivery CI gate
PR: lint, typecheck, Python unit tests, frontend unit tests, API integration, Docker build, E2E against local container. Merge main: same gates then Render Git-connected auto-deploy. Deployment status should be verified through health endpoint; GitHub green CI != proof deployed Render instance is healthy.

## Instructor live demo checklist
- Public URL and commit SHA available.
- Browser fresh/incognito, no saved user session required.
- Source and last observation visible.
- Core analysis works with provider internet off using fixture fallback.
- Ask panel works live if Groq configured; deterministic fallback demonstrable if not.
- Show CI log green and successful image build.
- Be prepared to explain one numerical computation from code and one data quality policy.

## Full demo script (approx 5 min; flexible)
0:00 Open homepage: indicators and sources.\
0:40 France GDP series; inspect unit and period.\
1:30 Add Germany; compare and switch legal transformations.\
2:30 Ask a grounded question; show tool trace and source citations.\
3:35 Show failure simulation: provider down and bundled snapshot still works.\
4:20 Show GitHub Actions green + Render latest deployed commit.

## Manual release gates
No unhandled 500 on happy path. No exposed secrets. No invented current values. No mixed frequencies without explicit alignment. No autonomous paid APIs or external actions. AI errors must not crash dashboard. `GET /health/ready` must check fixture availability.

## Research-informed acceptance cases (planned)

- Send a two-country selection with a legal transform to Ask; assert countries, periods, transform and base survive unchanged. Change selection while a request is pending; its response must not replace the new chart.
- Open evidence for a computed difference; verify exact source observations, percentage-point versus percentage semantics, method and snapshot lineage. Reject chart artifacts with missing evidence IDs or incompatible units.
- Generate topic suggestions with sparse fixtures; unsupported indicators, frequencies and transforms cannot produce executable requests.
- Simulate AI quota failure and provider outage independently; verify deterministic fallback labels and continued dashboard use. Cover keyboard source inspection and a readable narrow-screen layout.
- Keep recorded API feasibility probes separate from deterministic CI fixtures. Live network success is not a substitute for mock-based pagination, null, timeout and malformed-envelope tests.
