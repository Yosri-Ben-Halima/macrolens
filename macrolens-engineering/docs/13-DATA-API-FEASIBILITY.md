# 13 — World Bank and ECB API feasibility

Checked **5 November 2026** through bounded, credential-free HTTPS requests. Tunisia (TUN) was dropped from scope on 15 November 2026; its probe results below are kept as a historical record. See [granular data sources](14-GRANULAR-DATA-SOURCES.md) for monthly and quarterly coverage. Both APIs are technically usable. This report validates selected access and mappings, not production adapters, verified snapshot bundles, exhaustive coverage or service-level guarantees.

## Decision

| Source | MacroLens use | Verified scope | Limitation |
|---|---|---|---|
| World Bank Indicators v2 | P0 baseline | All six catalog indicators × FRA/DEU/USA/GBR/TUN, 2015–2025 | Annual observations; recent missing values are filled from verified official estimates and flagged; revisions must remain visible |
| ECB HICP | Focused P1 inflation extension | Monthly annual-rate HICP for France/Germany | Separate definition from World Bank CPI; current `HICP` flow replaces legacy `ICP` |
| ECB EXR | Optional P1 FX view | Daily USD per EUR | Currency-pair data requires a domain extension; not a five-country macro series |

Keep source acquisition on FastAPI's side of the same-origin application for normalization, caching and bounded requests. No LLM provider or model is needed to fetch or chart these data. Neither source alone reproduces the reference's US payroll, housing, sentiment and Treasury panels.

## World Bank: live findings

The [probe](../research/sherlock-2026-11-05/wb_probe.py) made six indicator requests, one country-metadata request and two small pagination requests. All nine returned HTTP 200. Each indicator response contained 55 rows: 11 annual periods for five countries. All 30 country/indicator combinations had non-null observations; duplicates were zero, indicator IDs matched, and all requested rows fit in one page. [Timestamped results](../research/sherlock-2026-11-05/wb-live-results.json).

| Catalog indicator | Verified provider code | Coverage qualification |
|---|---|---|
| GDP growth | `NY.GDP.MKTP.KD.ZG` | Five countries, annual |
| CPI inflation | `FP.CPI.TOTL.ZG` | USA 2025 null; latest non-null within probe window 2024 |
| Modeled unemployment | `SL.UEM.TOTL.ZS` | Five countries, annual |
| GDP per capita | `NY.GDP.PCAP.CD` | Five countries, current USD |
| Population | `SP.POP.TOTL` | Five countries, annual |
| Exports share | `NE.EXP.GNFS.ZS` | USA 2025 null; latest non-null within probe window 2024 |

These are technical coverage findings, not independent validation of every published value. Metadata reported `lastupdated=2026-10-08`; that is not each observation's period. The six indicator requests took approximately 0.30–0.72 seconds in this single run; this is not a latency benchmark.

Example tested query:

```text
https://api.worldbank.org/v2/country/FRA;DEU;USA;GBR;TUN/indicator/NY.GDP.MKTP.KD.ZG?format=json&date=2015:2025&per_page=1000
```

Country metadata confirmed the requested ISO3 IDs. The pagination probe used France population for 2020–2024 with `per_page=2`: metadata reported three pages; pages 1 and 2 returned distinct period pairs. Page 3 was not requested in that probe. Production adapters must follow declared pages and validate response envelopes, including errors delivered in otherwise successful HTTP responses. Preserve nulls and sort normalized periods explicitly.

The API requires no key. JSON must be requested explicitly; country/indicator lists use semicolons, ranges use colons, and multi-indicator calls require a common source. The root catalog is enough to construct one bounded request per indicator; an additional bulk-query optimization is unnecessary for P0. [Official access documentation](https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation), [query syntax](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures).

World Bank observation `unit` fields may be empty. Preserve reviewed indicator metadata and catalog units rather than treating blank fields as unitless. No browser CORS test, numeric rate ceiling, full historical range or uptime guarantee was established. Cache responsibly, retain attribution/license metadata, and bundle verified public snapshots for the demonstration.

## ECB: live findings and migration

The [detailed ECB report](../research/sherlock-2026-11-05/ecb-feasibility.md) records exact formats, dimensions, units and official references. The [initial probe](../research/sherlock-2026-11-05/ecb-probe-results.json) retains an FX timeout; its [selected retry](../research/sherlock-2026-11-05/ecb-fx-retry.json) succeeded. Four other initial checks returned HTTP 200. Successful access did not require credentials.

```text
https://data-api.ecb.europa.eu/service/data/HICP/M.FR+DE.N.000000.4D0.ANR?startPeriod=2025-01&endPeriod=2025-03&format=csvdata
https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?startPeriod=2025-01-02&endPeriod=2025-01-08&format=csvdata
```

The first request returned six monthly HICP observations across France/Germany; the second returned five daily FX observations. Current HICP metadata uses dimensions frequency, reference area, adjustment, item, data provider and suffix. Map `FRA→FR` and `DEU→DE`; `4D0` identifies Eurostat in these series. Preserve `OBS_STATUS`, `UNIT`, `UNIT_MULT` and `TIME_PERIOD`. Monthly `ANR` is an already-computed annual rate, not a monthly percentage change; reject another automatic YoY transform.

**Use current `HICP`, not legacy `ICP`.** ECB documents replacement on 4 February 2026. The tested legacy request still returned 200 but stopped at December 2025. Current HICP returned September/October 2026, with October flagged estimated (`E`). Do not equate a working endpoint with current observations. [ECB replacement notice](https://data.ecb.europa.eu/data/datasets/ICP/data-information?showDatasetModal=false).

SDMX structure requests need a supported metadata media type; the tested structure used SDMX XML. CSV data requests used named-column parsing. Explicit bounds or per-series `lastNObservations` keep requests small. Successful responses included wildcard CORS headers for a localhost Origin, but browser preflight was not tested. [ECB API](https://data.ecb.europa.eu/help/api/data).

Only these specific mappings were verified. USA/GBR/TUN inflation coverage and other ECB indicators require separate discovery. FX belongs to a currency pair rather than a country. Daily FX also has non-observation days; chart gaps must not become synthetic values. Both integrations need timeouts, bounded retries for transient failures, response-size limits and snapshots.

## Reproduce

From repository root, using Python 3.12+ and its standard library:

```powershell
python macrolens-engineering/research/sherlock-2026-11-05/wb_probe.py
python macrolens-engineering/research/sherlock-2026-11-05/ecb_probe.py
```

These scripts refresh their adjacent research JSON files and perform read-only remote requests. They are not deterministic CI tests or production snapshot generators. Store original response bytes, exact queries, hashes, metadata, license notes and fetch timestamps when building release snapshots; the feasibility summaries alone do not satisfy that manifest contract.

## Implementation sequence

1. Implement World Bank normalization and pinned fixtures for the six verified catalog codes; keep annual comparison and transformations independent of AI.
2. Expose accurate observation periods, missingness and source lineage through REST, cards, charts and agent evidence.
3. Add current HICP as a distinct P1 indicator after monthly-period and status tests; start with the verified France/Germany mappings.
4. Add FX only when the catalog can represent currency-pair dimensions. Preserve ECB flow/version metadata so future migrations are detectable.
