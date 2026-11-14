# MacroLens visual system

## Direction

Reference-led analytical dashboard. The user chose Sherlock's dense composition and approved midnight blue/cyan with existing data. This replaces the former forest-green, tall-page layout. Use the source screenshot for relative density and hierarchy, not product assets or unsupported indicators.

## Color and type

- Canvas `#F2F4F8`, white cards, ink `#172C45`, muted `#53647C`.
- Midnight KPI band `#172D4B`, selected cyan tile `#37D4E8`, selected text `#102C48`.
- Assistant rail petrol blue `#087A97`, cyan-wash chips `#CBF1F7`, white answer/question surfaces.
- Charts cyan `#079AB8`, comparative blue `#6176D7`, neutral axes and genuine gaps.
- Retain locally hosted Inter; tabular numerals, 12–13px analytical text, 25–30px KPI values. Use readable contrast and avoid economic-good/bad colors without semantic justification.

## Composition

Desktop: slim floating navigation, approximately 71% analytics / 29% assistant with a 16px gutter. The analytics grid has a single-row six-metric strip, two equal chart cards and four category cards in a two-by-two grid. Keep the overview within approximately one desktop viewport. Sources and chart-detail actions sit in compact card headers. The existing detailed selection workspace belongs in Explore/Compare.

Assistant: unified colored rail, compact header/context, actual topic controls, greeting, suggested questions and an input pinned to the bottom. No unsupported History/Notes controls. Responses remain inspectable.

Mobile: two-column metric strip, stacked charts and category cards, assistant drawer. No horizontal document overflow; touch targets retain usable hit areas.

## Charting

Explore is one desktop workspace for exploration and comparison: searchable variable/country multiselect dropdowns, a two-handle shared year scale, and a two-column grid with one variable per plot. Country comparison lives inside each plot. Keep selections when navigating away and back. Each plot identifies its units, source coverage and explicit Ask context; do not combine different variables on one axis. The former Compare navigation entry is removed.

TradingView Lightweight Charts replaces Plotly. Use calendar periods, exact observed values, visible missing-period gaps, real source attribution and PNG export. Keep the TradingView attribution/logo. Do not smooth values or imply interpolated observations.
