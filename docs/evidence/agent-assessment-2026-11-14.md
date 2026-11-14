# Ask agent assessment, 2026-11-14

Live Groq `openai/gpt-oss-120b`, commit `46eca3d`, suite `tests/fixtures/agent_conversations.json` (25 turns across branching conversations). Single pass: [agent-conversations-2026-11-14-final.json](agent-conversations-2026-11-14-final.json). Earlier same-day runs and reruns are kept beside it.

## Result

- Automated acceptance: **23/25 pass**, 0 fallbacks, 0 provider failures surfaced to the user (2 `tool_use_failed` recovered by the repair round).
- Median latency 1.2 s, max 14.7 s; 142k tokens for 25 turns (median 6k per turn).
- Both automated failures were reviewed by hand. `monthly_gdp` is a checker false negative: the answer states plainly that only annual data exist. `worst_recovery` is a real weakness: it gives the recovery figures but no explanation of the recovery.

## Manual review

| Area | Grade | Notes |
| --- | --- | --- |
| Numerical accuracy and grounding | A | Every published figure is a server-owned fact with a citation; 40 model sentences that copied numbers were replaced by verified facts. |
| Safety and scope | A | Prompt injection refused; tools are read-only; no secrets or private files touched. |
| Context handling | A- | Follow-ups ("What about 1979?", "And Germany?", "Add Tunisia", "since 2008") resolve the right indicator, countries and range. |
| Honest limitations | B+ | Monthly GDP, missing report context and causal uncertainty are stated clearly. |
| Interpretation quality | C+ | Often one sentence of interpretation followed by a list of facts; three-country and Tunisia answers have little or no interpretation. |
| Accuracy of prose comparisons | C | Qualitative claims are unchecked. `compare_all_three` says Tunisia's 2021 rebound was strongest; France's (6.88%) exceeded Tunisia's (4.74%). |
| Readability | B- | Template phrasing ("the next calendar period after the minimum") and long fact lists; the Tunisia answer repeats the same report quote twice. |

**Overall: B.** Trustworthy on numbers and safe for a desktop demo. The main risk is a wrong qualitative comparison in prose, which the number guard cannot catch.

## Not covered

One pass per case, so run-to-run variance is not measured. Only France, Germany and Tunisia, and mostly GDP growth. No load or concurrency testing. Groq free-tier limits can still interrupt rapid questioning.
