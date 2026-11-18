# Data Foundry: design

Brainstormed autonomously at the user's request ("brainstorm yourself without me"); every decision below is Claude's call unless quoted.

## Intent

A third workspace tab beside Overview and Explore, where a user assembles a custom dataset from MacroLens's official series. They turn the knobs ("variable selection, interval, duration etc."), run a **transparent check** that says exactly what is feasible and why, and then download the result as **CSV or Parquet** (user's choice). It should look polished ("make it look fancy").

## Goals

- One recipe → one dataset, built only from the same `DataService.series` path Explore uses, so provenance, gaps and estimate flags are identical.
- The check is honest: every rule it applies is listed with pass / warn / fail and a plain sentence. Nothing is silently dropped, filled or aggregated.
- Build refuses what the check blocks.

## Non-goals / anti-goals

- No interpolation, forward fill or annual→monthly disaggregation (contradicts the project's "gaps stay gaps" rule).
- No saved recipes, no server-side job queue, no new data sources.
- Anti-goal: a file whose provenance is weaker than the Explore CSV.

## Knobs (the recipe)

| Knob | Values | Notes |
|---|---|---|
| Variables | 1–7 catalog indicators, each with an allowed transform (+ base period for index_100) | transforms reuse `allowed_transforms` |
| Countries | 1–217 ISO3, presets: G7, Euro area (ECB HICP coverage), All | unsupported pairs are reported, not errors |
| Duration | start year – end year | |
| Interval | Annual or Monthly | Annual: monthly series become the calendar-year mean, only for years with all 12 months observed. Monthly: annual series are blocked (no disaggregation). |
| Layout | Long (tidy, one row per country·period·variable, full provenance columns) or Wide (one row per country·period, one column per variable) | |
| Missing | Keep gaps or Drop incomplete rows | |
| Format | CSV or Parquet | chosen at build time |

## Approaches considered

1. **Server-side assemble + check, file streamed back (chosen).** `packages/data/foundry.py` assembles rows from `DataService.series`, computes the report; API exposes `POST /api/v1/foundry/check` and `POST /api/v1/foundry/build?format=`. One code path for check and build, testable in Pytest, Parquet via `pyarrow`.
2. Client-side assembly from `/series` calls and in-browser Parquet (parquet-wasm). Duplicates transform/provenance logic in TS, heavy WASM bundle, harder to test. Rejected.
3. Build a hand-written Parquet writer to avoid a dependency. Risky binary format code for no user benefit. Rejected; `pyarrow` is the standard and is the one new dependency.

## Check rules

1. Recipe valid (known variables, allowed transforms, years ascending) — fail.
2. Interval compatibility — fail for annual variables at monthly interval; pass-with-note for monthly→annual mean.
3. Country coverage per variable — warn for unsupported pairs; fail if a variable covers none of the countries.
4. Observations in window per variable × country — warn for empty pairs; fail when the whole dataset has no observation.
5. Completeness — warn under 50 % observed cells.
6. Size guard — fail above 250 000 rows.
7. Provenance — warn on snapshot fallback; note provider estimates (status E).

Verdict: `blocked` if any fail, else `warnings` if any warn, else `ready`. Report also carries stats (rows, columns, observed cells, completeness), a variable × country coverage matrix, the column schema with units, lineage per variable and an 8-row preview.

## UI

Route `/foundry`, nav label "Data Foundry". Left: numbered recipe steps with variable "cards", country presets, year range, segmented controls. Right: inspection bay — check list animating in, verdict banner, stat tiles with a completeness ring, coverage heatmap, schema and preview, then "Forge dataset" with the CSV/Parquet toggle. Any recipe change marks the check stale and disables the forge until rerun.

## Left to the builder

Styling details within the existing tokens (`--forest`, `--emerald`, `--line`, `--surface`), column naming in wide layout (`<variable>` or `<variable>__<transform>`).
