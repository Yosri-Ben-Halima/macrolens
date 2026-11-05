# MVP verification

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
