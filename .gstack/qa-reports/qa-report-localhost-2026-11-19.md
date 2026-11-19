# QA report: MacroLens dev + Data Foundry (2026-11-19)

- **Target:** `origin/dev` at d6944ef, served locally at http://localhost:8002 (built UI + API)
- **Branch with fixes:** `qa/dev-foundry`
- **Tier:** Standard (critical, high, medium)
- **Pages covered:** Overview, Explore, Data Foundry, About, history navigation, light and dark themes, 1440x900 and 375x812 viewports

## Health score

| | Before | After |
|---|---|---|
| Score | 72 | 94 |
| Open issues | 5 | 0 |

Ship-ready for dev: yes.

## Issues

| ID | Severity | Area | Problem | Fix | Status |
|---|---|---|---|---|---|
| ISSUE-004 | High | API performance | The all-country Foundry check took about 4.7 s because `DataService.series` rescanned every row for each country (O(countries × rows)) | Index the rows by country once (8640bbd) | Verified: 1.6–1.9 s |
| ISSUE-002 | Medium | Foundry form | A mistyped or wrong-frequency index base sent the request anyway and showed the API's raw regex error | Validate the base for each frequency on the client and give a plain explanation such as "must be a monthly period such as 2007-01", with `aria-invalid` (7e86542) and a regression test (1be9f46) | Verified |
| ISSUE-003 | Medium | Foundry form | With 12 variables chosen, the other cards still looked clickable and did nothing | Disable the unchosen cards and add the title "Up to 12 variables per dataset" (de79965) | Verified |
| ISSUE-005 | Medium | Mobile nav | At 375 px the "Data Foundry" tab label wrapped onto two lines and was clipped | Keep the labels on one line, with an 11 px size on mobile (3aa14c4) | Verified |
| ISSUE-001 | Medium | Foundry form | The base-period field cut off YYYY-MM and YYYY-Qn values | Widen it to 9ch (884072d) | Verified |

Not a bug: the dark-mode variable-card text first read as #172c45, but that sample was taken mid theme transition. Once the transition settles, the text is #e4edf7 on the dark card.

## Checks after the fixes

- `uv run pytest -q`: 366 passed
- `npm run test -- --run`: 102 passed
- `npm run build` and `npm run lint`: clean
- Console: no errors on Overview, Explore, Foundry or About. All Explore requests return 200.

## Limitations

- Snapshot data only. No live provider refresh or live Groq calls were tested.
- Real file downloads were checked through the API response (headers and row count), not by opening the saved files in a spreadsheet.
