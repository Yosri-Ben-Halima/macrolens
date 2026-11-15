# Ask agent v2: specification (draft)

Status: **draft**, assembled from closed decisions on the Wayfinder map [Ask agent: reliable analyst that can see and drive the app](https://github.com/Yosri-Ben-Halima/macrolens/issues/22). Sections marked **open** wait on a ticket that is still open. Each decision lives in its ticket; this document only assembles them.

## Goal

Ask has two jobs. As an **analyst** it explains what the official data shows, with every figure and comparison verified. As a **guide** it sees the app state and changes the view when the user asks. Desktop web only. Data tools stay read-only.

Starting point: [agent assessment, 2026-11-14](../evidence/agent-assessment-2026-11-14.md), overall B (numbers A, safety A, interpretation C+, prose comparisons C).

## 1. What Ask sees: app state

Decided in [Define the app state the agent sees](https://github.com/Yosri-Ben-Halima/macrolens/issues/29).

- Sent with every question, captured at send time. Settings only, never figures.
- Every page: the page and the theme.
- Explore: shared countries (at most 12 named, then "and N more") and year range; per plot: variable, transform, base period, chart type, Compare open, load error; the focused plot.
- Overview: selected country and card names. About: the page only. Sources panel: open, and for what.
- "This" means the focused plot (Explore) or the selected country's overview (Overview). With nothing on screen, Ask says so.
- Ask is available on every page and in every state. Whole state under about 1.5 KB.

## 2. What Ask can do: app actions

Decided in [Define the app action list, validation and Undo](https://github.com/Yosri-Ben-Halima/macrolens/issues/30) and [How an agent-driven view change looks and feels](https://github.com/Yosri-Ben-Halima/macrolens/issues/31).

| Action | Sets |
| --- | --- |
| Show a view | Whole Explore view: variables, countries, years, per-plot transform, base period and chart type, focused plot |
| Go to a page | Overview, Explore, About |
| Set the Overview country | Overview's country |
| Open or close sources | Sources panel for a named plot |
| Open or close Compare | A named plot's Compare panel |
| Switch theme | Light or dark |
| Undo | View before Ask's last change |

- Triggered only by the user's own message (or a clicked next step). Retrieved text never triggers an action.
- Unmentioned settings are kept; "only", "instead", "switch to" replace. Ambiguity: pick the default, say so, offer the alternative.
- Validated fully on the server; the browser does not report back. One model request per turn.
- Partly invalid: run the valid part, state what was left out and why, offer the closest alternative. At most 12 countries per action.
- Order: view change first, then the analysis about the new view.
- Stale view: if the user changed the view after sending, pending actions are cancelled and the answer says which view it is about.
- Undo: one step, whole turn, restores the full Explore view; "undo that" typed does the same. Available until the next change.
- Look: a receipt card at the top of the answer lists each change, with Undo. The changed plot is outlined and tagged "Set by Ask" until touched. One "Changing the view…" line while it runs.
- Manual parity: every agent power has an on-screen control; each plot gains a line/bar switch.

## 3. How answers read

Decided in [How an answer reads with inline verified figures](https://github.com/Yosri-Ben-Halima/macrolens/issues/25) and [Which comparisons the agent may assert and how they are checked](https://github.com/Yosri-Ben-Halima/macrolens/issues/28).

- The model writes sentences with figure slots; the server fills each with the verified value and adds a source marker. No separate fact list.
- Each comparison is declared by the model and checked. Kinds: two values, ranking, direction over time, size of a change, about the same.
- Both sides need a verified figure. Across indicators: direction only. Same period, or both periods named. Near-tie: under 0.2 percentage points (2% for levels) is "about the same". "Steadily" needs every step. Describing words sit beside their figure.
- A narrow detector flags undeclared comparisons: a ranking or ordering word plus two or more figures or countries.
- A failing sentence goes back to the model once with the reason; if the rewrite fails, its verified figures are shown as plain statements.

## 4. Suggested next steps

Decided in [How suggested next steps are produced](https://github.com/Yosri-Ben-Halima/macrolens/issues/32).

- Model proposes; server keeps valid ones and fills gaps by rule. Up to three chips: follow-up question, view change, open sources.
- Fallback answers show only Retry; refusals and pure view changes show none.

## 5. Model and provider (decided 2026-11-15)

Decided in [Choose the agent's model and provider](https://github.com/Yosri-Ben-Halima/macrolens/issues/27), from the [final v2 model race](../evidence/race-v2-2026-11-15.md).

**Default:** Nemotron 3 Ultra on OpenRouter's paid endpoint, `nvidia/nemotron-3-ultra-550b-a55b`.

**Race result against gpt-oss-120b:**
- Both scored 27/36.
- Nemotron gave the better answers.
- It was faster: median 4.2 s.
- It cost about $0.0045 per answer.

**Not chosen:**
- Free endpoints (Nemotron `:free`, Groq gpt-oss) were not reliable enough for a live demo.
- No backup model.

`AGENT_PROVIDER` and `AGENT_MODEL` still switch the model.

**Demo model:** Claude Sonnet 5.5 (`AGENT_MODEL=anthropic/claude-sonnet-5.5`). The owner decided this after the race extension:
- Sonnet scored 33/36 (91.7%), the only model to pass the 90% bar.
- Its median answer took 9.7 s.
- It costs about $0.025 per answer.

Nemotron stays the development default to save credit.

## 6. Retry and fallback (open)

[Set the retry and fallback policy](https://github.com/Yosri-Ben-Halima/macrolens/issues/33). Standing rule from charting: retry within a time budget, then an honest fallback with verified data; app actions that need no model still work.

## 7. Acceptance (open)

[Define the acceptance suite that fits three runs in a day](https://github.com/Yosri-Ben-Halima/macrolens/issues/34). Bar from charting: three runs, at least 90% pass, zero wrong numbers, zero wrong comparisons, hand-graded interpretation B+ or better.

## Build slices (draft order)

Each slice is one implementation issue and one reviewable change. Order follows dependencies.

1. **Provider configuration.** Done in `7084227`.
2. **Controlled Explore view.** Lift Explore's state into one view object the app can read, set and snapshot; add the per-plot line/bar switch. No agent change. Prerequisite for app state, actions and Undo.
3. **App state in every request.** Client builds the app state; server accepts it in place of the single selection and uses it for "this"; size cap and country truncation. Ask enabled everywhere.
4. **Answer format v2.** Slotted sentences, declared comparisons, server fill, one rewrite then plain facts; drop the fact list.
5. **Comparison checker.** The five kinds, near-ties, trends, cross-indicator rule, undeclared detector, missing-benchmark rule.
6. **App actions, server side.** Action tools, intent gate, validation, partial validity, 12-country cap, `app_action` stream event before analysis.
7. **App actions, client side.** Executor, receipt card, Undo with full snapshot, "undo that", "Set by Ask" highlight, stale-view cancellation, "Show this chart" offers.
8. **Suggested next steps.** Model proposal, server validation and rule fill, chips.
9. **Retry and fallback.** After [Set the retry and fallback policy](https://github.com/Yosri-Ben-Halima/macrolens/issues/33).
10. **Acceptance suite v2.** After [Define the acceptance suite that fits three runs in a day](https://github.com/Yosri-Ben-Halima/macrolens/issues/34); app-driving cases and comparison checks; three-run harness.

Not yet sliced (fog on the map): prompt and per-question-type skill changes; server-side diagnostics logging.
