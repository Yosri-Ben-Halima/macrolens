# 01 — Product Requirements Document

## 1. Problem / audience
Students, economics researchers and curious analysts need one accessible interface to access official macroeconomic data, compare transformations on common time axes, inspect the sources, and ask evidence-grounded questions without manually stitching different APIs.

**Primary persona:** economics/financial engineering student in a live classroom demo.\
**Secondary persona:** analyst comparing European and global trends.\
**Job-to-be-done:** “Compare inflation and growth in France and Germany, understand data periods and units, and show my calculations.”

## 2. Core experience

The owner's confirmed working-app acceptance decision is [Define the working-app acceptance journey](https://github.com/Yosri-Ben-Halima/macrolens/issues/2). Consult its resolution for the authoritative access, journey and failure-handling requirements; remaining details are settled through the map's other decision tickets.

Dashboard with top navigation, category cards and indicators, Plotly trend chart, comparison panel and right-hand AI analysis assistant. All figures must indicate geography, exact unit, frequency, reference period and last source update or snapshot date. Every series is shown as a complete annual panel from 1991 to the last closed year. Values that are not provider observations (official estimates from a second source, or statistical fills) are visibly marked and attributed, never presented as observed.

## 3. MVP functional requirements
| ID | Requirement | Priority | Observable acceptance |
|---|---|---|---|
| F01 | Browse/search official indicators by name/country | P0 | Country and indicator selectors update available series |
| F02 | Read bundled snapshot without any external API | P0 | Dashboard renders offline and after process cold start |
| F03 | Refresh from World Bank on supported indicators | P0 | Backend validates API response, tags source, degrades to snapshot on failure |
| F04 | Explore interactive time series | P0 | Hover gives period/value/unit, zoom and reset work |
| F05 | Compare two countries for one indicator | P0 | Same 1991–last-closed-year window, filled values marked, units compatible |
| F06 | Apply transformations | P0 | Levels, percent change, year-over-year, indexing to 100 where meaningful |
| F07 | Show provenance and processing | P0 | Source URL, latest year, period, normalization, missing-data policy shown |
| F08 | AI Ask with supported tool calls | P0 | Agent calls catalog/series/statistics tools; outputs citation/source cards |
| F09 | Live CI/CD | P0 | Push/merge to main builds tests and automatically deploys to Render |
| F10 | Forecast/regime analysis | P1 | Clearly labeled analytical method and limitations |
| F11 | ECB high frequency series | P1 | A verified ECB series can be fetched with correct SDMX key |
| F12 | Compare multiple indicators with mixed frequencies | P1 | Explicit resampling method; disallow incompatible naive comparisons |
| F13 | Saved views/account | P2 | Not required for graded MVP |

## 4. Explicit non-goals
Not a Bloomberg clone, not personalized financial advice, not a real-time market ticker, not a general autonomous internet agent, not a backtesting/trading execution platform.

## 5. Success criteria (targets, to measure)
- Homepage resolves and offers the snapshot in a cold-started instance (Render wake may take ~1 minute).
- Data API + transformations pass reproducibility and schema tests.
- A deterministic demo route uses no paid account or unstated local environment.
- ≥ 95% successful requests on the seeded test journey in CI under mocked provider failures.
- Cached small-series charts ideally render within 2 seconds after backend wake (nonbinding engineering target, measure before grading).
- Tool-calling agent never fabricates unavailable data; informs user when Groq is down/quota-exhausted.

## 6. Demo story
1. Open `/` → cached snapshot populates six macro category cards.
2. Select France, GDP growth → show provenance and the raw annual series.
3. Add Germany → compare correctly aligned annual values.
4. Switch to period change or base-100 where mathematically valid, chart visibly changes.
5. Ask: “Compare GDP growth in France and Germany from 2015 to 2023 using available observations.”
6. Agent calls `get_series` and `compute_summary`/`compare_series`; response cites exact sources/periods and produces inspectable chart config.
7. Show test result and recent successful Render deploy commit SHA.

## 7. Scope flags / approvals
Confirm professor requires particular data source? Number of team members? Deadline? Hosted publicly with no authentication? These are configurable, not blockers for blueprint.
