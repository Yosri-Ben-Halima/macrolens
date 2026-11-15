# Ask UX audit

Date: 2026-11-05. Scope: the current local redesign, before committing. Method: Playwright-driven Chrome, desktop 1280×720 and iPhone 13 emulation (390×664 CSS pixels), plus numeric-card checks at 1440, 1155, 1024, 768 and 390px. Responses use the explicitly labelled, deterministic fixture backend; these measurements do not establish live-model latency or quality.

## Verdict

The core conversation works, but Ask is not yet a polished chat experience. Preserve mobile state first, then make answers easier to read and reduce tool-log prominence. The Sherlock-inspired composition is coherent with MacroLens's selection/context/source workflow. Impeccable's source detector returned `[]`; that does not establish WCAG compliance.

| Dimension | Score | Evidence |
| --- | --- | --- |
| Accessibility | 2/4 | Labelled composer and native dialogs; dialogs lack accessible names, small controls need improvement. |
| Performance | 3/4 | Progressive updates observed in the DOM; no page errors in the completed chat journey. No formal performance benchmark. |
| Theming | 2/4 | Consistent midnight/cyan appearance, but assistant styles contain repeated literal colors. |
| Responsive behavior | 3/4 | No horizontal overflow or numeric-card overlap at tested widths; several mobile controls are small. |
| Implementation integrity | 3/4 | Real tool events and inspectable evidence; mobile chat lifecycle loses user work. |
| **Total** | **13/20** | **Acceptable; significant UX work remains.** |

These are audit judgments, not automated compliance scores. Findings: **0 P0, 2 P1, 4 P2**.

## Findings in priority order

### P1 — Closing mobile Ask destroys the conversation and draft

Location: `apps/web/src/App.tsx:1124`, with component-local state in `Assistant.tsx`.

Reproduce: open Ask, complete two turns, type a draft, close Ask, reopen. Playwright recorded `turnsAfterReopen: 0` and `draftAfterReopen: ""`. Closing the drawer unmounts its Assistant instance. The separate desktop instance also prevents one shared conversation across layouts.

Recommendation: keep one session conversation/draft state across drawer visibility and responsive layouts. Explicitly changing analysis context can retain its existing reset semantics. Add a regression test requiring two turns and the draft after reopen. Suggested action: **Impeccable harden**.

### P1 — Dialogs have no accessible name

Location: `apps/web/src/App.tsx:115` and `:1118`.

Both source inspection and the mobile assistant use native `<dialog>` elements without `aria-labelledby` or `aria-label`. Visible headings do not automatically name a dialog. This impairs screen-reader orientation; relevant standard: WCAG 4.1.2.

Recommendation: associate each dialog with its heading, verify its accessible name, Escape handling and return focus. Suggested action: **Impeccable harden**.

### P2 — Answer typography is too small for sustained reading

Location: `apps/web/src/redesign.css:27`, `assistant-stream.css`.

Computed answer text is **12px on desktop and mobile**. Tool text is 10px; composer instructions and request identifiers are 8px. The dense dashboard treatment has carried into the reading surface. This is a usability finding, not a claim that 12px alone violates WCAG.

Recommendation: use 14–16px answer text, retain generous line height, and keep diagnostic metadata secondary. Suggested action: **Impeccable typeset**.

### P2 — Completed tool logs compete with the answer

Location: `apps/web/src/Assistant.tsx:236`, `:481`.

Every turn opens its activity details and leaves them open after completion. In the narrow rail, completed statuses and raw names such as `compare_series` consume substantial answer space. The summary also says “1 calls”.

Recommendation: show concise live progress, then collapse completed activity into a friendly tool summary. Preserve manual expansion and access to actual tool results. Suggested action: **Impeccable distill**.

### P2 — Numbers and codes increase reading effort

Location: `packages/agent/service.py:288`, `:303`.

The fixture/guided answer displays `FRA: 6.87203e+07 persons` and similarly formatted differences. This is accurate but harder to interpret than “France: 68.72 million people”. This observation concerns the deterministic renderer; live model wording was not audited here.

Recommendation: use country names and readable unit-aware formatting, keeping exact observations available through citations. Suggested action: **Impeccable clarify**.

### P2 — Several mobile controls are undersized

Playwright measured Send **28×28px**, Close **31×31px**, tool summary **15px high**, and standalone Inspect source **21.5px high**. Most meet neither the preferred 44px touch size nor comfortable mobile ergonomics. Small inline citation markers have an inline-target exception; do not blanket-report all of these as WCAG AA failures without checking spacing exceptions.

Recommendation: enlarge hit areas while retaining compact visual icons; prioritize Send, Close and source inspection. Suggested action: **Impeccable adapt**.

## Verified strengths and checks

Final verification: **12/12 Playwright checks passed (34.9s)**, plus ESLint passed. The suite includes observational evidence of the mobile retention defect; passing behavioral checks do not mean the open audit findings are resolved. Follow-up work is tracked in [GitHub issue #20](https://github.com/Yosri-Ben-Halima/macrolens/issues/20).

- Empty Send is disabled; Enter sends and Shift+Enter inserts a newline.
- Selected countries are sent to Ask; follow-up requests include prior turns.
- Actual tool activity is displayed, and multiple progressive answer DOM states were observed.
- Stop cancels an outstanding request and preserves the next-question draft.
- A controlled HTTP 429 produces an actionable error and Retry control.
- Citations open Sources & calculations; generated charts can open in Explore.
- Scrolling up reveals Jump to latest; using it preserves the composer draft.
- Numeric values remain within cards at all five tested widths.

Screenshots: [desktop](ask-desktop.png), [mobile](ask-mobile.png). Reproduce with `npm run test:e2e` in `apps/web`; audit cases are in `e2e/ask-ux.spec.ts`. The Playwright test server explicitly trusts loopback forwarded headers only to isolate simulated clients while keeping production request limits intact.

## Limits and next steps

Physical-device touch/keyboard behavior, Safari/WebKit, screen-reader output, full contrast compliance, slow-network streaming and live AI latency remain untested. Reduced-motion styling currently uses a global animation-duration override; assess its actual feedback before claiming motion accessibility. No dark-mode requirement is assumed.

Fix the two P1 findings, apply the four targeted refinements, then run **Impeccable polish** and repeat the same journeys. This audit adds tests/evidence and records defects; it does not silently change the audited UI behavior.
