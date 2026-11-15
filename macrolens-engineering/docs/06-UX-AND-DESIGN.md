# 06 — UI / UX Design Specification

## Design direction
Inspired by the reference screenshot's **white/soft-neutral canvas, forest-green analytical header, bright emerald accents, card grids and right-side Ask panel**. Do not reuse Sherlock logo, trademarks or copy UI assets. Original product identity: **MacroLens**.

## Desktop layout (≥ 1200px)
- Header: MacroLens logo, navigation (Overview, Explore, Compare), search indicator, snapshot age + connection status.
- Main 12-column grid: analytics panel spans 8–9; assistant spans 3–4.
- Summary band: 4–6 KPI tiles; each shows a metric, the last *observed period*, difference vs prior available period if valid, unit and source.
- Primary area: large interactive time-series line chart + geography and time-range filters; comparison chart/table.
- Secondary cards: GDP, inflation, labor, trade, population, monetary indicators (only if mapped).
- AI panel: suggestion chips, chat timeline, provenance badges, generated chart actions, request progress and error state.

## Mobile (< 768px)
Stack header, KPI grid (2 columns), chart, analytics controls, assistant as separate drawer/tab. Avoid unreadable tiny graphs. Responsive overflow and table fallback.

## Design tokens (proposed)
- Dark forest `#133B2F`; emerald `#05B881`; mint wash `#E6F7F0`; ink `#17211D`; muted `#677870`; canvas `#F7F9F7`; warning `#AD6B16`; negative `#C44965`.
- Typography: Inter or system UI; default 14–16 px, KPI 26–30 px; consistent focus rings, tabular numerals.
- Positive/negative colors only for semantically appropriate metrics; rising inflation is not automatically “good”.

## Key interaction specs
| Component | Behavior | Failure/empty state |
|---|---|---|
| Country selector | typed ISO country filters; searchable | unsupported country explains supported set |
| Indicator selector | searchable catalog + definition tooltip | no mapped series shown explicitly |
| Transform selector | only legal transforms enabled | disabled reason shown |
| Time range | fixed 1991–last closed year; filled values drawn as hollow markers with source in tooltip | no overlap annotation |
| Interactive chart | hover with unit/date/source, zoom/pan/export PNG | clear message for no observations |
| Source inspector | source URL, fetch timestamp, actual last observation | snapshot fallback badge |
| Ask panel | streaming optional P1; predefined questions | no key/quota shows deterministic tips |
| Loading states | skeletons for cards and chart, progress indicator | per-card retries without blocking dashboard |

## Screens
`/` — Overview: hero metrics, trend charts, categories, assistant.\
`/explore` — series explorer: selection, transformations, metadata and graph.\
`/compare` — cross-country comparison and statistics.\
`/about` — methodology, source catalog, GitHub revision link, data limitations.

## Accessibility
Keyboard navigable selectors, minimum contrast WCAG AA where achievable, aria-labels on charts, tabular data alternative, reduced motion, visible focus, explanatory trend text. Avoid sole reliance on green/red.

## Visual integrity
Do not fill cards with made-up live values. If data absent show `—` and source-error or unavailable label. All demo screenshots use actual pinned fixtures or prominently labeled sample data.

## Research-informed interaction requirements

The [Sherlock investigation](12-SHERLOCK-RESEARCH.md) distinguishes supplied screenshot details from live observations. Preserve MacroLens branding and supported data semantics when adapting its category strip, chart hierarchy and contextual questions.

- Selecting a KPI or topic updates one shared analysis context: indicator, countries, period range, transform and optional base period. The assistant shows that context before submission.
- Generate suggestion chips from catalog capabilities and actual coverage. Annual World Bank data must not present monthly US release questions or unsupported Treasury curves.
- Each numerical answer links to a source/calculation inspector showing observation period, retrieval time, provider, snapshot state, unit, input values and executed formula where applicable.
- Generated charts offer an explicit “Open in Explore” action using the validated response artifact. A delayed response cannot overwrite a changed country/period selection.
- Assistant states are idle, loading, result, partial result, deterministic fallback and error. Show bounded retry availability; keep selectors and charts usable during AI errors. Streaming is P1.
- At narrow widths retain readable charts, keyboard-accessible controls and the tabular alternative. History/Notes and dense stock-market navigation shown in the reference are not P0 requirements.
