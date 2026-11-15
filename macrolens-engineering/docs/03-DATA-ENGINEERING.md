# 03 — Data Engineering Specification

## Official source strategy
**World Bank v2:** first P0 source; simple authenticated-free indicator endpoint. Example `https://api.worldbank.org/v2/country/FRA/indicator/NY.GDP.MKTP.KD.ZG?format=json&per_page=200`. Parse the two-element JSON (pagination metadata + records); values may be null; annual records can arrive descending. Never mistake `date` for fetch date. Official: https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures

**ECB SDMX:** P1 high-frequency extension. `https://data-api.ecb.europa.eu/service/data/{flowRef}/{key}?startPeriod=...&format=csvdata`; keys depend on each published dataflow and must be verified against official metadata before use. Do not guess series IDs. Official: https://data.ecb.europa.eu/help/api/data

## Initial P0 catalog
- GDP growth (annual %): `NY.GDP.MKTP.KD.ZG` World Bank.
- Consumer price inflation (annual %): `FP.CPI.TOTL.ZG` World Bank.
- Unemployment, ILO modeled (annual % total labor force): `SL.UEM.TOTL.ZS` World Bank.
- GDP per capita (current US$): `NY.GDP.PCAP.CD` World Bank.
- Total population: `SP.POP.TOTL` World Bank.
- Exports of goods & services (% GDP): `NE.EXP.GNFS.ZS` World Bank.
- Geography MVP: FRA, DEU, USA, GBR (Tunisia dropped 2026-11-15). World Bank identifiers should be validated through API contract tests before release.

## Canonical observation schema
```
Observation {
  series_id: string, source: 'world_bank'|'ecb',
  source_series_code: string, country_code: string,
  period: string, frequency: 'A'|'Q'|'M'|'D', value: number|null,
  unit: string, observation_status?: string,
  retrieved_at: ISO_UTC_timestamp, source_url: HTTPS_URL,
  data_mode: 'live'|'snapshot', snapshot_version?: string, is_fallback: boolean,
  transform: 'level'|'pct_change'|'yoy'|'index_100',
  quality_flags: string[]
}
```
`period` is a year string `2023`, quarter `2023-Q4`, month `2023-12`, or ISO day; ensure canonical sort using typed period parsing, not lexicographic shortcuts across frequencies.

Keep provider identity separate from delivery mode: a bundled World Bank observation remains `source: 'world_bank'` with `data_mode: 'snapshot'`. Snapshot-first delivery need not imply an upstream failure; `is_fallback` records actual fallback behavior. See [live API feasibility](13-DATA-API-FEASIBILITY.md) for tested World Bank coverage and ECB mappings. Do not use a legacy inflation flow merely because it still returns HTTP 200; verify its observation horizon and current metadata.

## Ingestion pipeline
1. Validate requested series/countries against allowlisted registry (prevents arbitrary remote URL fetch).
2. Check bounded memory cache; on miss request source with e.g. 4-second connect and 7-second read timeouts; two bounded exponential backoff retries ONLY for transient 429/5xx; honor Retry-After when feasible.
3. Validate HTTP status/content type/response size; parse provider metadata and null values.
4. Normalize identifier, timestamp, period, units and source lineages. Validate uniqueness `(source, series_code, geography, period)` and monotonic periodic index. Explicitly surface revisions if available.
5. Apply transformations after range filtering with at least one preceding observation where necessary. Trim every annual series to the panel window (catalog `panel.start_year`, 1991, through the last closed calendar year) and report how many observed values were trimmed. Classify each missing period by reason, then complete it in this order: (a) an official estimate from a second provider listed in the indicator's `estimate_sources`, accepted only if it matches the primary series within `consistency_tolerance` over the window; (b) shape-preserving PCHIP interpolation for interior gaps (no kinks, no overshoot, monotone stretches stay monotone); (c) the conditional mean of an AR(1) fitted to the series, with persistence clipped to [0, 0.99], for remaining leading or trailing gaps. Level indicators (`kind: level`) are filled in logs and extended on log growth. Never forward-fill, mean-fill or use unconstrained cubic splines. Every filled value carries `estimate:<provider>` or `imputed:<method>` quality flags and is excluded from descriptive statistics and correlation. Daily series are not completed: non-observation days are not gaps.
6. Return arrays in ascending order plus `coverage_start`, `coverage_end`, `last_observed_period`, `retrieved_at`, `source_url`, `is_fallback`, `transform_def`.
7. On failure, read pinned snapshot and mark stale/fallback; if no snapshot exists, emit structured 503 with retriable reason.

## Statistical transform rules
- `pct_change`: `100 * (x_t/x_{t-1}-1)` if denominator finite and non-zero and periods adjacent. No percentage-change of an already percent growth rate without explicit special definition.
- `yoy`: compare `x_t` with same quarter/month previous year, or annual prior year for annual **levels**. Never apply YoY automatically to an existing YoY growth statistic.
- `index_100`: `100*x_t/x_base`; only on suitable positive level values, requires observed base period; reject nominal rate indicators and invalid bases.
- Comparison: same indicator and same unit; align on the shared panel window; filled periods are marked and excluded from descriptive statistics.
- Descriptive stats: sample size, period range, mean, standard deviation, min/max; correlation only >=5 paired finite observations and compatible series (warn about spurious levels).
- Chart must include annotations for provider, snapshot date, unit, source name, period and transformation.

## Data freshness / caching
Public snapshot generated from verified provider responses and committed with `manifest.json` (SHA256, fetched timestamp, exact query, license note). Render ephemeral disk means no durable server-side SQLite/cache. For live remote requests use process-scoped TTL: annual World Bank 12–24h, ECB monthly 1–6h, configurable. On restart bundled snapshots still work. Optional GitHub Actions scheduled snapshot regeneration can commit a PR (avoid unattended main data mutations).

## Data-quality tests
Distinct geographies, no duplicate periods, valid code mappings, plausible numerical types, ordered periods, safe NULL handling, correct unit strings, transform edge cases, compatible frequency constraints, correct provenance and pagination parsing.
