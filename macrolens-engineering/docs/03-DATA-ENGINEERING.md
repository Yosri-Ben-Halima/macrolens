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
- Geography: 217 World Bank countries/economies, excluding regional/income aggregates; 27 countries in the current ECB HICP window. `packages/data/countries.json` records official metadata sources and retrieval time. Country selection may use an indicator's full coverage; missing observations remain explicit.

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
5. Apply transformations after range filtering with at least one preceding observation where necessary. Do not forward-fill annual missing periods automatically. Every missing row carries a `missing_reason` (`before_first_observation`, `after_latest_observation`, `interior_gap`, `no_observation_day`, `no_data_in_range`, `provider_unavailable`) from `packages/data/missingness.py`. No values are imputed. Unused gap-filling prototypes (`estimates.py`, `gap_filling.py`, `alignment.py`) were removed; restore them from git history if an imputation policy is adopted. See the [gap audit](../research/gap-audit-2026-11-15/README.md).
6. Published values confirmed not to be measurements stay as published, with a `quality_flag` (`provider_placeholder`, `carried_forward`, `model_backfill`) and a `quality_note`. They are listed in `packages/data/quality.py`: Venezuela's exports of 0% of GDP for 1991-2011, 13 GDP-growth and 2 CPI-inflation zeros whose underlying level or index is identical to the previous year's, and Qatar's ILO-modelled unemployment of 0.87% for 1991-2005. A flag applies only while the provider still publishes the inspected value. Statistics, comparisons, overview cards and Ask's facts skip flagged values, and transforms pass the flag to values computed from them. The unverified GDP-growth zeros for Angola 1982, American Samoa 2011 and Fiji 1966 are not flagged.
6. Return arrays in ascending order plus `coverage_start`, `coverage_end`, `last_observed_period`, `retrieved_at`, `source_url`, `is_fallback`, `transform_def`.
7. On failure, read pinned snapshot and mark stale/fallback; if no snapshot exists, emit structured 503 with retriable reason.

## Statistical transform rules
- `pct_change`: `100 * (x_t/x_{t-1}-1)` if denominator finite and non-zero and periods adjacent. No percentage-change of an already percent growth rate without explicit special definition.
- `yoy`: compare `x_t` with same quarter/month previous year, or annual prior year for annual **levels**. Never apply YoY automatically to an existing YoY growth statistic.
- `index_100`: `100*x_t/x_base`; only on suitable positive level values, requires observed base period; reject nominal rate indicators and invalid bases.
- Comparison: same indicator and same unit; align on strict periods; show missing as gaps; optional intersection sample must disclose removed periods.
- Descriptive stats: sample size, period range, mean, standard deviation, min/max; correlation only >=5 paired finite observations and compatible series (warn about spurious levels).
- Chart must include annotations for provider, snapshot date, unit, source name, period and transformation.

## Data freshness / caching
Public snapshot generated from verified provider responses and committed with `manifest.json` (SHA256, fetched timestamp, exact query, license note). Render ephemeral disk means no durable server-side SQLite/cache. For live remote requests use process-scoped TTL: annual World Bank 12–24h, ECB monthly 1–6h, configurable. On restart bundled snapshots still work. Optional GitHub Actions scheduled snapshot regeneration can commit a PR (avoid unattended main data mutations).

## Data-quality tests
Distinct geographies, no duplicate periods, valid code mappings, plausible numerical types, ordered periods, safe NULL handling, correct unit strings, transform edge cases, compatible frequency constraints, correct provenance and pagination parsing.
