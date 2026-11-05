# ECB API feasibility

Checked on **5 November 2026** with bounded HTTPS requests, TLS verification, and no account, cookies, API key, or bearer token. This is research evidence, not an implemented application adapter.

## Decision

**Feasible for a focused P1 extension:** daily euro reference exchange rates and monthly France/Germany HICP inflation both returned usable CSV. Keep World Bank as the broad annual-country baseline. Treat ECB HICP as a separate indicator with its own methodology and frequency, rather than silently substituting it for World Bank annual CPI inflation.

**Important migration:** the old `ICP` endpoint still returns HTTP 200 but its tested inflation series end in December 2025. ECB documents its replacement by `HICP` on 4 February 2026. A successful HTTP status therefore does not establish current coverage. [ECB legacy dataset notice](https://data.ecb.europa.eu/data/datasets/ICP/data-information?showDatasetModal=false), [current HICP methodology](https://data.ecb.europa.eu/data/concepts/hicp/data-information?layerType=AL&page=3&showDatasetModal=false&tags_array%5B0%5D=HICP).

## Directly tested requests

| Purpose | Exact dataflow/key | Result |
|---|---|---|
| Historical USD per euro | `EXR/D.USD.EUR.SP00.A` | HTTP 200, five daily observations, 2–8 January 2025; 1.0321 on 2 January |
| Monthly HICP annual rate, France/Germany | `HICP/M.FR+DE.N.000000.4D0.ANR` | HTTP 200, six observations for January–March 2025; France 1.8%, 0.9%, 0.9%; Germany 2.8%, 2.6%, 2.3% |
| Recent HICP observations | Same current key, `lastNObservations=2` | September and October 2026 for each country; October marked `OBS_STATUS=E` (estimated) |
| Legacy inflation comparison | `ICP/M.FR+DE.N.000000.4.ANR` | HTTP 200, latest tested period December 2025; unsuitable as a current-data mapping |
| Current structure metadata | `datastructure/ECB/ECB_ICP3/1.0?references=none` | HTTP 200 SDMX XML; dimensions verified below |

Data requests used `format=csvdata` plus either bounded `startPeriod`/`endPeriod` or `lastNObservations`. Successful CSV responses include `TIME_PERIOD`, `OBS_VALUE`, `FREQ`, `UNIT`, `UNIT_MULT`, `OBS_STATUS`, and `TITLE_COMPL`; no null values occurred in these small samples. This does not establish complete historical coverage or absence of missing values elsewhere.

The current HICP key order is **frequency, reference area, adjustment, item, data provider, suffix**. `4D0` is Eurostat in these returned series; `ANR` is an annual rate of change observed monthly; `PCCH` is percentage change and multiplier `0` means units. Map MacroLens `FRA`/`DEU` to ECB `FR`/`DE` explicitly. Exact keys were confirmed through the returned series and official structure metadata, not assumed from the legacy scheme.

## Integration implications

- Parse CSV by named columns; preserve observation status and source/provider metadata. Current HICP uses `DATA_PROVIDER`; legacy ICP uses `STS_INSTITUTION`.
- Preserve monthly period labels and seasonal-adjustment meaning. `ANR` is already a growth rate: do not apply another automatic YoY transform or base-100 indexing to it.
- Model FX by currency pair, not as a country macro statistic. Five observations in a seven-day interval demonstrate that a daily series need not contain every calendar day; render gaps without fabricating values.
- These requests establish France/Germany inflation and USD/EUR FX feasibility only. USA/GBR/TUN indicator coverage, other economic categories, and full historical ranges need separate catalog verification. A shared ECB geographic codelist does not prove every dataset contains every country.
- Keep timeouts, bounded response sizes, caching, snapshots, and visible stale-data labels. One 25-second FX timeout occurred; a single selected retry succeeded in 0.3 seconds. Preserve both outcomes.
- Responses requested with `Origin: http://localhost:5173` included `Access-Control-Allow-Origin: *`. This is observed header evidence, not a full browser CORS/preflight test or a promise for all endpoints. Server-side ingestion remains appropriate for normalization and caching.

The official API documents CSV/JSON/SDMX formats, date bounds, metadata discovery, and per-series observation limits. No numerical rate ceiling or service-level guarantee was established in this investigation. [ECB API syntax](https://data.ecb.europa.eu/help/api/data), [request examples](https://data.ecb.europa.eu/help/api/data-examples).

## Reproduce and inspect evidence

Run from this directory:

```powershell
python ecb_probe.py --output ecb-probe-results.json
python ecb_probe.py --only daily_fx_historical --output ecb-fx-retry.json
```

The stdlib-only probe makes five bounded read-only requests, records timestamps, statuses, response hashes, column names, and sample observations, and exits nonzero for failures. The committed research reports retain the initial timeout and successful selected retry. They are inspection records, not production snapshots: raw response bodies and licensing manifests are not bundled.

An initial metadata request incorrectly asking for CSV returned 406; changing `Accept` to SDMX structure XML succeeded. An exploratory `ICPT` dataflow lookup returned 404; `DOM_SER_IDS` was not a usable ECB API mapping. A standalone organization codelist request timed out. The verified current mapping is `HICP` above.
