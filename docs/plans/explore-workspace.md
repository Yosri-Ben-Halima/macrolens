# Desktop exploration workspace

Approved direction: user's 2026-11-05 request for dropdown country/variable multiselect, dual-handle year range, and multiple plots. Desktop is the priority; retain usable responsive behavior without a separate mobile redesign.

1. Add searchable checkbox dropdowns and two native range inputs sharing one visual year track. Preserve keyboard labels, min<=max and at least one selected item. Verify their observable behavior with Vitest.
2. Give Explore a dedicated workspace: default to two indicators, add/remove variables through the dropdown, render one independent TradingView plot per variable in a two-column grid. Shared country/year filters apply to every plot; preserve each provider's frequency, units, missing observations, errors and lineage. Unsupported countries must be explained rather than silently substituted.
3. Give each plot source inspection, CSV/PNG and an explicit Ask action. Ask follows the chosen plot; per-variable transforms remain valid and independent. Guard late asynchronous responses and keep snapshots visible during refresh failures.
4. Merge Compare into Explore, per the user's subsequent correction. Remove its navigation tab and redirect the former `/compare` route to `/explore`. Put comparison statistics inside each variable plot. Keep Overview's reference layout.
5. Verify desktop variable selection, two-plus plots, dropdown country selection, slider keyboard/crossing behavior, sources/downloads, Ask context, integrated comparison and route compatibility with Playwright. Record screenshots and update the canonical issue tracker.

Earlier completed groundwork: 217 World Bank economies / 27 ECB countries, verified snapshots and removal of the five-country limit. The screenshot's Ask HTTP 405 was an older running backend; restarting restored SSE. Open chat-audit defects remain tracked separately in #20.

Historical coverage correction: retrieve full provider history, remove the 2015/2025 retrieval cutoffs and the 60-year validation cap. The manifest/catalog must expose first/last non-null periods per country and indicator. The shared slider uses the union of those observed bounds for selected countries/variables, adjusts when selection changes, and offers an explicit full-range reset. Missing observations remain gaps; no history is fabricated.
