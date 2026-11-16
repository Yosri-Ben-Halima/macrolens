# 14 — Granular (monthly, quarterly, daily) data sources

Checked **15 November 2026** with bounded, credential-free HTTPS requests from a stdlib-only [probe](../research/granular-sources-2026-11-15/probe_granular.py). Every period, status, difference and failure below comes from the [timestamped results](../research/granular-sources-2026-11-15/granular-probe-results.json) (`R` below) unless an official documentation link is given. Scope: FRA, DEU, USA, GBR. This is research evidence, not a production adapter, a snapshot bundle or a licence review.

"Verified live" means a request in `R` returned HTTP 200 and parsed. "Docs only" means the claim comes from the linked provider page and was not exercised.

## Decision summary

Periods are the first and latest observations seen in `R` for the primary series. "Last closed period" on 15 Nov 2026: month 2026-10, quarter 2026-Q3, day 2026-11-14.

| Family | Country | Primary (exact key) | Fallback | Freq | First | Latest |
|---|---|---|---|---|---|---|
| Real GDP growth | all four | OECD `DF_QNA_EXPENDITURE_GROWTH_OECD` `Q.Y.{C}.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102` (QoQ, SA); `GY` for YoY | FRA/DEU Eurostat `namq_10_gdp` CLV_PCH_PRE SCA; USA FRED `A191RL1Q225SBEA` (SAAR); GBR ONS `ihyq/pn2` | Q | FRA/DEU 1960-Q2, USA 1947-Q2, GBR 1955-Q2 | 2026-Q3 all |
| CPI inflation (national definition) | FRA | INSEE BDM idbank `011814632` (CPI base 2025, YoY) | IMF `CPI` `FRA.CPI._T.YOY_PCH_PA_PT.M` | M | 1997-01 | 2026-10 |
| | DEU | OECD `DF_PRICES_ALL` `DEU.M.N.CPI.PA._T.N.GY` | IMF CPI | M | 1956-01 | 2026-10 |
| | USA | BLS v1 `CUUR0000SA0` (recent ≤10 y); history FRED `CPIAUCNS` (YoY derived) | OECD `USA.M.N.CPI.PA._T.N.GY` | M | 1913-01 index (YoY 1914-01) | 2026-10 |
| | GBR | ONS `d7g7/mm23` (CPI 12-month rate) | IMF CPI (≈CPIH, see below) | M | 1989-01 | 2026-09 |
| HICP inflation (separate indicator) | FRA, DEU | Eurostat `prc_hicp_minr` unit=RCH_A coicop18=TOTAL | ECB `HICP/M.{FR,DE}.N.000000.4D0.ANR` | M | 1997-01 | 2026-10 |
| Unemployment rate (ILO, SA) | all four | OECD `DF_IALFS_UNE_M` `{C}.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M` | FRA/DEU Eurostat `une_rt_m`; USA BLS `LNS14000000`/FRED `UNRATE`; GBR ONS `mgsx/lms` | M | FRA 1983-01, DEU 1991-01, USA 1955-01, GBR 1983-01 | FRA/DEU 2026-09, USA 2026-10, GBR 2026-07 |
| Exports % GDP | all four | OECD `DF_QNA` `Q.Y.{C}.S1.S1.P6._Z._Z._Z.XDC.V.N.T0102` ÷ same key with `B1GQ` | FRA/DEU Eurostat `namq_10_gdp` PC_GDP P6 SCA; USA FRED `EXPGS`/`GDP`; GBR ONS `ikbh/mret` ÷ `ybha/pn2` | Q | FRA 1980-Q1, DEU 1991-Q1, USA 1947-Q1, GBR 1955-Q1 | DEU 2026-Q2, others 2026-Q3 |
| Exports level, monthly | GBR only | ONS `ikbh/mret` (GBP m, CP, SA) | — | M | 1997-01 | 2026-09 |
| Policy rate | FRA, DEU | ECB `FM/D.U2.EUR.4F.KR.DFR.LEV` (deposit facility) | BIS `WS_CBPOL/D.XM` | D | 1999-01-01 | 2026-11-15 |
| | USA | FRED `DFEDTARU`+`DFEDTARL` midpoint | BIS `WS_CBPOL/D.US` | D | 2008-12-16 (range) | 2026-11-15 |
| | GBR | BoE IADB `IUDBEDR` | BIS `WS_CBPOL/D.GB` | D | 1975-01-02 | 2026-11-12 |
| 10-year yield (monthly avg) | all four | OECD `DF_FINMARK` `{C}.M.IRLT.PA._Z._Z._Z._Z.N` | FRA/DEU ECB `IRS/M.{FR,DE}.L.L40.CI.0000.EUR.N.Z`; USA FRED `GS10`; GBR BoE `IUMAMNPY` | M | FRA 1960-01, DEU 1956-05, USA 1953-04, GBR 1960-01 | 2026-10 all |
| 10-year yield (daily) | USA, GBR | FRED `DGS10`; BoE `IUDMNPY` | — | D | USA 1962-01-02; GBR not established | USA 2026-11-12; GBR 2026-11-11 |
| Industrial production | FRA, DEU, USA | OECD `DF_KEI` `{C}.M.PRVM.IX.BTE.Y._Z` | Eurostat `sts_inpr_m` PRD B-D SCA I21; FRED `INDPRO` | M | FRA 1956-01, DEU 1958-01, USA 1919-01 | 2026-09 |
| | GBR | ONS `k222/diop` | OECD (one month behind) | M | 1948-01 | 2026-09 |
| Retail sales volume | FRA, DEU, USA | OECD `DF_KEI` `{C}.M.TOVM.IX.G47.Y._Z` | Eurostat `sts_trtu_m` VOL_SLS G47 SCA I21; USA FRED `RRSFS` (deflated, flagged) | M | FRA 1975-01, DEU 1955-01, USA 1955-01 | FRA/DEU 2026-09, USA 2026-08 |
| | GBR | ONS `j5ek/drsi` | OECD (definition gap, below) | M | 1996-01 | 2026-09 |
| Consumer confidence | all four | OECD `DF_CLI` `{C}.M.CCICP.IX._Z.AA.IX._Z.H` (standardised, LTA=100) | FRA/DEU Eurostat `ei_bsco_m` BS-CSMCI SA; OECD `DF_KEI` CCICP | M | FRA/DEU 1973-01, USA 1960-01, GBR 1974-01 | 2026-10 |
| House prices | all four | OECD `DF_HOUSE_PRICES` `{C}.Q.HPI.IX` (nominal) | FRA/DEU Eurostat `prc_hpi_q` TOTAL I15_Q; USA FRED `USSTHPI` (FHFA); all BIS `WS_SPP/Q.{FR,DE,US,GB}.N.628` | Q | FRA/DEU/USA 1970-Q1, GBR 1968-Q2 | 2026-Q2 |

`{C}` is the ISO3 code (`FRA+DEU+USA+GBR` in one request). Eurostat, ECB and BIS use ISO2 (`FR`, `DE`, `GB`/`UK`, `US`); BIS/ECB euro-area aggregates are `XM`/`U2`. Map explicitly.

**Why OECD as the default spine.** For GDP growth, unemployment, exports share, 10-year yields, industrial production and retail volume, OECD covers all four countries in one request and matched the national/Eurostat/FRED series to within 0.05 pp or exactly over the last 24 months / 8 quarters, with the same latest period (except the UK lags noted below) (`R`, `consistency`). Two exceptions force national sources for inflation: OECD France CPI stops at 2025-12, and OECD "national CPI" for the UK is CPIH, not CPI.

## Per-source findings

### OECD SDMX (`sdmx.oecd.org/public/rest/data/…`), keyless — verified live
- CSV via `format=csvfile` (`csvfilewithlabels` adds labels). `startPeriod`, `lastNObservations` and `firstNObservations` all worked. Multi-country keys with `+` worked.
- **Rate limit hit.** After roughly 60 OECD requests across two runs within about an hour, requests returned HTTP 429 ("You have exceeded the number of requests currently permitted in the OECD Data API"), and one returned a Cloudflare challenge page with 429 (`R`, `superseded_requests`). Production refresh must batch countries (one request per measure), cache, and back off. The official [API page](https://www.oecd.org/en/data/insights/data-explainers/2024/09/api.html) returned 403 to both our fetchers, so the numeric limit is not documented here.
- France CPI (`FRA.M.N.CPI.*`) ends at **2025-12**, the same month the INSEE base-2015 series `001759970` ends (`R`). INSEE now publishes base 2025 (`IPC-2025` dataflow); OECD had not picked it up on the check date.
- GBR `CPI` methodology `N` equals ONS CPIH `L55O` exactly over 24 months (max diff 0.0), while it differs from ONS CPI `D7G7` by up to 1.0 pp (`R`). Treat OECD GBR as CPIH.
- KEI `CCICP` with unit `PB` is a balance for FRA/DEU/GBR but USA values (~51.6) are on a different scale (5.6 pp max diff vs Michigan `UMCSENT`) (`R`). Use the standardised `DF_CLI` series for cross-country charts.
- Status flags seen: `A` normal, `E` estimated, `P` provisional (e.g. Germany GDP).
- Germany series before 1991 extend back to 1950s–60s; check OECD metadata for West-Germany splicing before charting pre-1991 values. Not verified here.

### Eurostat dissemination API (`ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}`), keyless — verified live
- JSON-stat 2.0 only; filters as repeated `dim=value`; one time parameter per query (`lastTimePeriod`, or `sinceTimePeriod`+`untilTimePeriod`); large extractions may return 413 asynchronously; no authentication mentioned ([API Statistics guide](https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-detailed-guidelines/api-statistics)). Full single-series history per filter was 9–46 KB (`R`).
- **HICP migration.** `prc_hicp_manr`/`prc_hicp_midx` are labelled "(1997-2025)" / "(1996-2025)", updated 2026-02-06, and end at 2025-12. The current table is `prc_hicp_minr` ("ECOICOP ver.2"), dimension `coicop18`, units `I25`, `I15`, `RCH_M`, `RCH_A`, `RCH_MV12MAVR` (`R`). This mirrors the ECB `ICP`→`HICP` switch in [doc 13](13-DATA-API-FEASIBILITY.md).
- **UK after Brexit:** HICP ends 2020-11, unemployment 2020-09, house prices 2020-Q3, convergence bond yield 2025-04; IP and retail return no UK data (`R`). Do not use Eurostat for GBR.
- Eurostat `une_rt_m` carries USA (matches FRED `UNRATE` exactly) (`R`).
- Flags: `p` provisional, `e` estimated, `b` break, `d` definition differs (seen on FR/DE unemployment). Preserve them.

### ECB Data Portal (`data-api.ecb.europa.eu/service/data`), keyless — verified live
- `FM/D.U2.EUR.4F.KR.DFR.LEV` (deposit facility) and `…MRR_FR.LEV` (MRO) return daily levels including weekends to 2026-11-15; `B` frequency keys return change dates only. `firstNObservations=1` worked (1999-01-01) (`R`).
- `IRS/M.{FR,DE}.L.L40.CI.0000.EUR.N.Z` (convergence long-term rate) equals Eurostat `irt_lt_mcby_m` and OECD IRLT; no GB series returned for this key (`R`).
- Response times 0.8–4 s, slower than other providers (`R`). [API docs](https://data.ecb.europa.eu/help/api/data).

### BIS (`stats.bis.org/api/v1/data/{flow}/{key}/all`), keyless — verified live
- `WS_CBPOL` daily/monthly policy rates for GB, US, XM; `WS_SPP` residential property prices (`N`=nominal, `R`=real, unit `628` = index 2010=100) for all four. CSV via `format=csv`; `firstNObservations` worked (`R`).
- BIS US policy rate equals the FOMC target-range midpoint; BIS euro-area rate equals the ECB deposit facility rate (MRO differs by 0.15 pp) (`R`). Latest daily observation 2026-11-10, a few days behind ECB/FRED/BoE.
- Long histories: GB from 1946, US from 1954-07, XM from 1999 (`R`). [API docs](https://stats.bis.org/api-doc/v1/) not read in this run.

### FRED graph CSV (`fred.stlouisfed.org/graph/fredgraph.csv?id=…`), keyless — verified live
- Returned CSV with `observation_date,<ID>`; `cosd`/`coed` bound dates; missing values are `.` (`R`). The documented FRED API requires a key: "All web service requests require an API key" ([FRED API key docs](https://fred.stlouisfed.org/docs/api/api_key.html)). The keyless graph endpoint is therefore undocumented as an API: treat it as a fallback mirror, cache aggressively, and expect possible change.
- FRED is first-party for Federal Reserve series (FOMC target range, H.15 rates, G.17 `INDPRO`); for BLS/BEA/Census/FHFA series it is a mirror. `CPIAUCNS` equalled BLS `CUUR0000SA0` exactly (`R`).
- `UMCSENT` (University of Michigan) is not an official statistic and ended at 2026-09 while others reached 2026-10 (`R`). `RRSFS` is a deflated advance estimate, not a volume index.

### BLS public API v1 (`api.bls.gov/publicAPI/v1/timeseries/data/`), keyless — verified live
- One POST with four series and `startyear=2023`, `endyear=2026` succeeded; latest 2026-10 for CPI, unemployment and earnings (`R`). Footnote code `12` on `LNS14000000` 2026-01 and `P` (preliminary) on earnings are preserved in `R`.
- Unregistered v1 limits: 25 daily queries, 25 series per query, 10 years per query; v2 requires registration ([BLS API FAQ](https://www.bls.gov/developers/api_faqs.htm)). Use v1 only for the recent window; take history from FRED or snapshots.

### BEA — key required
- `apps.bea.gov/api/data?method=GETDATASETLIST` without `UserID` returned HTTP 200 with an **empty body** (`R`). Not usable keyless; use OECD or FRED mirrors of BEA GDP/exports.

### ONS time series (`www.ons.gov.uk/{topic path}/timeseries/{cdid}/{dataset}/data`), keyless — verified live
- One JSON request per CDID returns full history (`years`, `quarters`, `months`) plus `description.releaseDate` and `nextRelease` (`R`). The short path `/timeseries/ihyq/qna/data` returned 404; the topic path is required.
- **Pick the dataset carefully.** `ihyq/qna` ended 2026-Q2 (QNA release 2026-09-30) while `ihyq/pn2` (first quarterly estimate, released 2026-11-12) had 2026-Q3 (`R`). Same CDID, different vintage; prefer the latest release dataset and re-check on each publication.
- `mgsx/lms` monthly values are rolling three-month LFS averages labelled by the final month; latest 2026-07, next release 17 Nov 2026 (`R`).
- Bot rules: 120 requests/10 s and 200/min for all assets, 15/10 s for high-demand assets, honour `Retry-After` on 429, and identify the bot with name/version and a non-personal contact in the User-Agent ([ONS bot guidance](https://developer.ons.gov.uk/bots/)). Our UA had no contact; add a project URL before production.
- `api.beta.ons.gov.uk/v1/datasets` answered (338 datasets) but was not used for series (`R`).

### Bank of England IADB CSV — verified live, with a User-Agent quirk
- `_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=DD/Mon/YYYY&Dateto=now&SeriesCodes=…&CSVF=TN&UsingCodes=Y` returned `DATE,<codes>` CSV; parameters are as documented, up to 300 codes per request ([IADB help](https://www.bankofengland.co.uk/boeapps/database/Help.asp)).
- **The same URL returned 403 "Access Denied" when the User-Agent contained `python-urllib`** and 200 otherwise (`R`: `boe_ua_python_urllib_check`).
- A `Datefrom` before series start (01/Jan/1960) returned an HTML error page **with HTTP 200** (`R`, `superseded_requests`). Validate the `DATE` header, not the status.
- `IUDBEDR` from 1975-01-02; `IUMAMNPY` (monthly 10y nominal par yield) from 1993-12 in this window; the first `IUDMNPY` daily observation is after 1985 and was not established (`R`). OECD GBR IRLT equals `IUMAMNPY` exactly.

### IMF (`api.imf.org/external/sdmx/2.1/data/IMF.STA,CPI/…`), keyless — verified live
- SDMX-ML returned YoY CPI for all four without credentials; FRA reached 2026-09 (past OECD's 2025-12), USA/GBR 2026-09, DEU 2026-10 (`R`). Periods use `2026-M09`. The IMF [API page](https://data.imf.org/en/Resource-Pages/IMF-API) says to sign in to a portal account for the Swagger explorer; data access itself did not need it in this run. An earlier exploratory USA food-index request returned an `Obs` with no `OBS_VALUE`; handle valueless observations.

### INSEE BDM (`bdm.insee.fr/series/sdmx/data/SERIES_BDM/{idbank}`), keyless — verified live
- Both `bdm.insee.fr/series/sdmx` and `api.insee.fr/series/BDM` returned the same SDMX-ML without credentials (`R`). Observations carry `OBS_STATUS`, `OBS_QUAL` (`DEF`), `OBS_REV` and publication date `DATE_JO`.
- Base-2015 CPI `001759970` ends 2025-12. Base-2025 dataflow `IPC-2025`: France (`REF_AREA=FE`) YoY idbank `011814632`, 1997-01 to 2026-10 (`R`). A wildcard data query on `IPC-2025` returned 413 (too large); use idbanks.

### Destatis GENESIS — failed
- `www-genesis.destatis.de/genesisWS/rest/2020/data/table` failed TLS verification from Python 3.12 on Windows (`CERTIFICATE_VERIFY_FAILED`) before any HTTP exchange (`R`). Whether the API needs registration was not established (the [web-services guide](https://genesis.destatis.de/datenbank/online/docs/GENESIS-Webservices_Introduction.pdf) was fetched but its text was not readable). Not needed: OECD and Eurostat cover Germany at equal freshness.

### HM Land Registry UK HPI — failed
- A guessed CSV download URL returned HTTP 400 (`R`). The official UK HPI was therefore not verified; GBR house prices rely on OECD/BIS.

## Cross-source consistency

Last 24 months / 8 quarters / 60 days of overlap, absolute differences in the series' units (pp for rates). Full list in `R` (`consistency`).

| Comparison | Max abs diff | Note |
|---|---|---|
| US CPI YoY: OECD vs BLS v1 vs FRED vs IMF | 0.0 | Same CPI-U NSA |
| US unemployment: OECD vs BLS vs FRED vs Eurostat | 0.0 | |
| FR/DE HICP YoY: Eurostat vs ECB | 0.0 | |
| FR CPI YoY: INSEE base 2025 vs OECD (to 2025-12) / vs IMF | 0.050 / 0.048 | Rounding |
| **FR CPI vs HICP** (INSEE vs Eurostat) | **0.50** | Definitional |
| **DE CPI vs HICP** (OECD vs Eurostat) | **0.50** | Definitional |
| **UK CPI YoY: OECD vs ONS D7G7** | **1.00** | OECD = CPIH (diff vs `L55O` 0.0) |
| FR/DE/UK unemployment: OECD vs Eurostat / ONS | 0.0 | |
| GDP QoQ: OECD vs Eurostat FR/DE, ONS UK | 0.046 / 0.034 / 0.045 | Revisions/rounding |
| US GDP QoQ: OECD vs FRED de-annualised | 0.011 | BEA publishes SAAR |
| Exports % GDP: OECD derived vs Eurostat FR/DE; ONS; FRED | 0.046 / 0.048 / 0.0 / 0.0 | |
| 10y yields: OECD vs ECB (FR/DE), FRED GS10, BoE IUMAMNPY | ≤0.0015 | |
| Policy: BIS vs ECB DFR / BoE / FOMC midpoint | 0.0 | BIS vs MRO 0.15 |
| US effective fed funds vs target midpoint | 0.005 | Different concept |
| IP YoY: OECD vs Eurostat FR / DE, FRED | 0.13 / 0.0 / 0.0 | |
| UK IP YoY: OECD vs ONS K222 | 0.50 | Single month (2026-08), vintage |
| **UK retail YoY: OECD vs ONS J5EK** | **1.10** | Likely different series/vintage; not resolved |
| US retail YoY: OECD vs FRED RRSFS | 0.45 | RRSFS is CPI-deflated, incl. food services |
| Consumer confidence: OECD KEI vs Eurostat (FR/DE) | 0.0 | Same EC survey |
| US consumer confidence: OECD KEI vs UMCSENT | 5.6 | Scale differs |
| House prices YoY: OECD vs Eurostat FR / DE | 0.40 / 0.09 | |
| House prices YoY: BIS vs Eurostat (FR); OECD vs BIS (UK) | 0.064 / 0.35 | |
| US house prices YoY: OECD vs FHFA `USSTHPI` | 1.58 | Different US index |
| **US house prices YoY: BIS vs FHFA `USSTHPI`** | **2.78** | BIS/OECD US source differs from FHFA all-transactions; not resolved |

## Common panel window

Rule: start = latest first period across the four countries for the chosen primary; end = min(last closed period, earliest latest period across countries). Computed in `R` (`panel_window`) from the primary mapping in the probe.

| Freq | Families | Common start (binding series) | Common latest | Last closed |
|---|---|---|---|---|
| Q | GDP growth, exports % GDP, house prices | **1991-Q1** (DEU exports % GDP) | **2026-Q2** (DEU exports, house prices) | 2026-Q3 |
| M | CPI, unemployment, 10y yield, IP, retail, confidence | **1997-01** (FRA INSEE CPI base 2025) | **2026-07** (GBR unemployment, LFS lag) | 2026-10 |
| D | Policy rates | **2008-12-16** (FOMC range); 1999-01-01 if BIS US is used | **2026-11-12** (BoE) | 2026-11-14 |

Implications: a single monthly panel that includes UK unemployment ends three months before the last closed month. Prefer per-family windows (e.g. CPI ends 2026-09 because GBR/OECD-USA stop there; BLS/INSEE/Eurostat reach 2026-10) and show each country's own latest period instead of truncating everything to the slowest series. Germany pre-1991 values from OECD must not be silently mixed with unified-Germany Eurostat values.

## Gaps and risks

- OECD rate limiting (429) at modest volumes; OECD France CPI stale since the INSEE rebase. Monitor `latest_period_seen` per series, not HTTP status.
- Two HICP/CPI table migrations in 2026 (ECB `ICP`→`HICP`, Eurostat `prc_hicp_manr`→`prc_hicp_minr`) and an INSEE rebase: legacy endpoints still answer 200 with data ending 2025-12.
- FRED graph CSV is keyless but undocumented as an API; BEA and FRED APIs need keys. BLS v1 has 25 queries/day.
- BoE blocks `python-urllib` User-Agents and returns HTML errors with HTTP 200.
- No keyless official UK house price index verified; no daily FR/DE 10-year yield verified; monthly exports only for GBR.
- Definitions differ by design: national CPI vs HICP vs CPIH; ONS LFS three-month averages; BEA SAAR vs non-annualised QoQ; consumer-confidence scales; Michigan sentiment is not official.
- Licence and attribution terms were not reviewed in this run. Check before redistribution: [Eurostat copyright](https://ec.europa.eu/eurostat/about-us/policies/copyright), [ONS/OGL](https://www.ons.gov.uk/methodology/geography/licences), [OECD terms](https://www.oecd.org/en/about/terms-conditions.html), [BIS terms](https://www.bis.org/terms_conditions.htm), [FRED legal](https://fred.stlouisfed.org/legal/), [BoE legal](https://www.bankofengland.co.uk/legal), [ECB reuse](https://data.ecb.europa.eu/help/api/data).

## Recommended catalog additions

**In the catalog since 16 November 2026:** seven OECD monthly series, served for every country OECD publishes (30–48 each; aggregates such as EA20, G7 and OECD are excluded): `unemployment_monthly`, `cpi_monthly`, `yield_10y`, `industrial_production`, `retail_volume`, `consumer_confidence` and `business_confidence` (`packages/data/catalog.py`, snapshot bundles regenerated with `scripts/snapshot_data.py --only …`). Quarterly periods (`YYYY-Qn`) followed: `gdp_growth_quarterly` (year on year), `gdp_growth_qoq`, `exports_pct_gdp_quarterly` (MacroLens divides OECD `P6` by `B1GQ`, both current prices in national currency; OECD publishes no ratio) and `house_prices`. Concepts available at several frequencies share a catalog `family`, and Explore shows one variable per family with an Annual / Quarterly / Monthly switch. Daily policy rates and the national sources below are still not wired in.

Keys exactly as verified in `R` (`{C}` = `FRA+DEU+USA+GBR` unless noted).

```text
oecd  OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1  Q.Y.{C}.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102   gdp_qoq
oecd  same                                                         Q.Y.{C}.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102   gdp_yoy
oecd  OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1                          Q.Y.{C}.S1.S1.P6._Z._Z._Z.XDC.V.N.T0102     exports_cp
oecd  same                                                         Q.Y.{C}.S1.S1.B1GQ._Z._Z._Z.XDC.V.N.T0102   gdp_cp
oecd  OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0                      {C}.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M  unemployment
oecd  OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0                    {C}.M.N.CPI.PA._T.N.GY                      cpi_yoy (DEU, USA; not FRA/GBR)
oecd  OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0                        {C}.M.IRLT.PA._Z._Z._Z._Z.N                 yield_10y
oecd  OECD.SDD.STES,DSD_KEI@DF_KEI,4.0                             {C}.M.PRVM.IX.BTE.Y._Z                      industrial_production
oecd  same                                                         {C}.M.TOVM.IX.G47.Y._Z                      retail_volume
oecd  OECD.SDD.STES,DSD_STES@DF_CLI,4.1                            {C}.M.CCICP.IX._Z.AA.IX._Z.H                consumer_confidence_std
oecd  OECD.ECO.MPD,DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES,1.0         {C}.Q.HPI.IX                                house_prices
estat prc_hicp_minr  unit=RCH_A&coicop18=TOTAL&geo=FR&geo=DE                                                   hicp_yoy
estat namq_10_gdp    unit=CLV_PCH_PRE&s_adj=SCA&na_item=B1GQ | unit=PC_GDP&s_adj=SCA&na_item=P6               fallbacks
estat une_rt_m age=TOTAL&sex=T&unit=PC_ACT&s_adj=SA; sts_inpr_m indic_bt=PRD&nace_r2=B-D&s_adj=SCA&unit=I21
estat sts_trtu_m indic_bt=VOL_SLS&nace_r2=G47&s_adj=SCA&unit=I21; ei_bsco_m indic=BS-CSMCI&s_adj=SA&unit=BAL; prc_hpi_q purchase=TOTAL&unit=I15_Q
ecb   FM/D.U2.EUR.4F.KR.DFR.LEV ; IRS/M.FR+DE.L.L40.CI.0000.EUR.N.Z ; HICP/M.FR+DE.N.000000.4D0.ANR
bis   WS_CBPOL/D.GB+US+XM ; WS_SPP/Q.FR+DE+US+GB.N.628
insee SERIES_BDM/011814632                                                                                     FRA cpi_yoy (base 2025)
bls   v1 POST seriesid CUUR0000SA0, LNS14000000, CES0500000003                                                 USA recent
fred  CPIAUCNS UNRATE A191RL1Q225SBEA EXPGS GDP DFEDTARU DFEDTARL DFF DGS10 GS10 INDPRO RRSFS USSTHPI CES0500000003
ons   economy/grossdomesticproductgdp/timeseries/ihyq/pn2 ; .../ybha/pn2 ; economy/inflationandpriceindices/timeseries/d7g7/mm23 ; .../l55o/mm23 ; .../dko8/mm23
ons   employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms ; economy/nationalaccounts/balanceofpayments/timeseries/ikbh/mret
ons   economy/economicoutputandproductivity/output/timeseries/k222/diop ; businessindustryandtrade/retailindustry/timeseries/j5ek/drsi
boe   IUDBEDR IUMABEDR IUDMNPY IUMAMNPY
```

Other keyless extras verified: OECD core CPI `{C}.M.N.CPI.PA._TXCP01_NRG.N.GY` (FRA stale at 2025-12, USA at 2026-08 flagged `E`); ONS core CPI `dko8/mm23` and CPIH `l55o/mm23`; ONS average weekly earnings `kab9/lms` (to 2026-08); BLS/FRED average hourly earnings `CES0500000003` (to 2026-10); BIS real property prices `WS_SPP/…R.628`.

## Reproduce

From repository root, Python 3.12+ standard library:

```powershell
python -I macrolens-engineering/research/granular-sources-2026-11-15/probe_granular.py              # ~110 requests
python -I macrolens-engineering/research/granular-sources-2026-11-15/probe_granular.py --only oecd_house_prices   # re-run cases, merge
python -I macrolens-engineering/research/granular-sources-2026-11-15/probe_granular.py --recompute  # no network
```

The full run sends about 30 OECD requests; space runs at least an hour apart to avoid 429. Results record per-request URL, attempts, status, elapsed time, bytes, SHA-256, parsed series (first/latest period, status flags, last 24–90 observations) and errors. Earlier failed attempts replaced by `--only` re-runs stay in `superseded_requests`. These are read-only inspection records, not release snapshots.
