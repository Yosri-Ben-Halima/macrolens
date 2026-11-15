# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Current interaction decision

Merge Compare into Explore. Users select multiple variables and countries through searchable dropdowns, set years with two handles on one scale, and inspect one plot per variable. Country comparison is available inside each plot. Desktop takes priority over mobile refinement. Confirmed by the owner on 2026-11-05.

## Users

Economics students and analysts exploring official macroeconomic series, including a graded live demonstration focused on correct app behavior.

## Product Purpose

Explore observations, compare countries, apply valid transformations, inspect sources/calculations and obtain evidence-backed assistant answers.

## Capabilities and Constraints

Six World Bank annual indicators across five countries; current ECB monthly HICP for France/Germany. Snapshot-first automatic refresh, explicit missingness and source lineage, CSV/PNG downloads, bounded guided/free-text AI with labelled fallback. Preserve Explore/Compare, responsive access and keyboard controls. No fabricated US payroll, Treasury, housing or unsupported series.

## Brand Commitments

MacroLens keeps its own identity. The user explicitly requested the supplied Sherlock dashboard's compact structure with a different palette, confirmed existing verified data, and selected TradingView Lightweight Charts. Layout is reference-led; no unrelated concept exploration is needed.

## Evidence on Hand

`macrolens-engineering/research/sherlock-2026-11-05/reference-dashboard.png` is the user's structural reference. Verified observations/manifests live under `packages/data/snapshots/`; app checks and live-tool evidence live under `docs/evidence/`.

## Product Principles

- Correct observation semantics outrank visual imitation.
- Compact scanning and direct exploration replace marketing-style page furniture.
- Keep sources, periods and fallback status inspectable.
- Use original branding and retain chart-library attribution.
