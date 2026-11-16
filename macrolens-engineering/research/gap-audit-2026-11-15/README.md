# Gap audit: all catalog countries (15 November 2026)

Input: the committed snapshots in `packages/data/snapshots` (217 World Bank economies, 27 ECB HICP countries), classified with `packages.data.missingness`. Script: [`gap_audit.py`](gap_audit.py). Full per-series output: [`gap-audit.json`](gap-audit.json). No network requests; nothing is filled.

## Findings

| Indicator | Countries with data | Series with interior gaps | Interior missing values | Latest = 2025 |
|---|---|---|---|---|
| GDP growth | 214 / 217 | 1 (New Caledonia, 17-year run) | 17 | 186 |
| CPI inflation | 193 / 217 | 8 (longest: Djibouti 13, Iraq 12) | 39 | 169 |
| Unemployment (ILO modeled) | 187 / 217 | 0 | 0 | 182 (all start 1991) |
| GDP per capita | 214 / 217 | 5 (runs of 1–4 years) | 12 | 186 |
| Population | 217 / 217 | 0 | 0 | 217 |
| Exports % GDP | 194 / 217 | 8 (longest: Lesotho 25, Somalia 21, Micronesia 11) | 73 | 138 |
| HICP (monthly) | 27 / 27 | 0 | 0 | 21 at 2026-10, 6 at 2026-09 |

Gaps in the middle of a series are rare: 141 values in 22 series across all 1,302 annual country/indicator series. Most of what is missing comes from three other things:

- **Late starts.** First observed years run from 1960 to 2018 (CPI). Only unemployment and population share a start year.
- **Stale ends.** 30 annual series stop before 2020. Examples: Liechtenstein GDP growth (2009), Venezuela CPI (2016), Nigeria exports share (a single 1960 value), Yemen across indicators (2014–2018).
- **No data at all.** 83 series are empty (for example 30 countries have no modeled unemployment). Imputation cannot create these.

## Cost of a common window for every country

Values that would have to be invented for every annual series to cover the window. The no-data series are included at full length; they cannot be imputed.

| Window | Cells | Values to invent | Of which in the 83 empty series |
|---|---|---|---|
| 1991–2025 | 45,570 | ~5,134 (11%) | 2,905 |
| 2000–2025 | 33,852 | ~3,416 (10%) | 2,158 |
| 2010–2025 | 20,832 | ~2,098 (10%) | 1,328 |

For the four countries studied earlier (FRA, DEU, USA, GBR), 1991–2025 needs exactly two values (USA CPI and exports 2025), both available as verified official estimates.
