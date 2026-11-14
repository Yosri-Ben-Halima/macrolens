# Ask revision: verification and limits

5 November 2026. Local revision on `feat/working-mvp`; no public deployment is claimed.

## What changed

The assistant now uses the LLM's answer instead of discarding it for a statistical template. Three validated, read-only tools support discovery, country resolution and analysis. Calculations produce inspectable facts; evidence retains observations, provenance and calculation rules. Runtime skills cover summaries, comparisons, charts, interpretation and a three-indicator economic assessment.

Economic assessments gather GDP growth, CPI inflation and unemployment over a comparable recent window. An explicitly named country matching the UI can run this fixed checklist without spending a model call on redundant planning. Other requests retain model-selected tool use. Explicit dates and changes of country still take precedence. No web/news tool or aggregate benchmark is available; interpretations cannot establish causes or overall economic health.

Real provider SSE replaces template playback. Published paragraphs survive one bounded repair of an invalid tail. Context changes retain conversation and drafts, cancel stale work, and keep submitted and resolved scopes distinct. Source inspection includes calculation facts. Provider failures report a safe reason; rate limits disclose their retry delay.

## Deterministic verification

- 156 backend tests pass, including streaming before provider completion, cancellation, input budgets, compound tool use, evidence validation, macro checklists and narrative repairs.
- 53 frontend tests, ESLint, TypeScript and production build pass.
- All 10 desktop Playwright journeys pass: history, source inspection, retry, cancellation, focused chart context, country/variable controls and dense card bounds.
- Current desktop page has no page errors or horizontal overflow. [Interface capture](ask-current-interface.png).

## Live answer quality

The original [live audit](ask-dogfood.md) demonstrated the defect: eight fallbacks and two rate limits. Subsequent candidate transcripts are retained with source hashes. Passing a numeric heuristic is not proof of a good explanation.

The smaller `openai/gpt-oss-20b` candidate was tested but is **not accepted as an equivalent substitute**: manual review caught unsupported benchmarks, GDP-level claims and weak interpretations even in responses passing automated checks. The configured `openai/gpt-oss-120b` remains selected. Its free account token allowance was nearly exhausted by development testing; quota failures are recorded explicitly rather than counted as successful analysis.

The final configured-model [compact-request check](agent-economy-configured-compact.json) executed all three data analyses successfully but received a provider quota failure before synthesis, with a 357-second retry interval. The earlier scheduled [cooldown recheck](agent-economy-configured-recheck.json) was also rate-limited. The synthesis payload now consolidates repeated metadata while preserving facts and source inspection.

Configured-model quality acceptance remains incomplete; issue #20 stays open. There is no claim that all analyst journeys consistently produce good answers. Remaining risks include qualitative misinterpretation, provider quotas and limited indicator coverage. Fixtures establish application behavior, not live AI quality. The local server was restarted with the final code; changes are not deployed.

## Scoped numerical claims and historical follow-up revision

The new contract rejects copied figures even when they occur elsewhere in the evidence. Numerical findings render from standalone markers as complete country/indicator/period/unit statements. Tests first reproduced acceptance of a France value attributed to Germany, the wrong year and the wrong unit, then verified repair before publication. Economy evidence now exposes intermediate observations and peaks, rather than endpoints alone.

The reported “what about 1979?” failure was a provider rate limit before tool execution. A contextual year-only follow-up now loads the exact historical selection before synthesis. A real bundled-data regression confirms one France GDP-growth observation for 1979, with the resolved interval set to that year. If Groq is unavailable, data is explicitly separated from unavailable AI interpretation. The UI replaces “Guided fallback” with “AI unavailable”, hides the misleading zero-call heading and provides a countdown/retry action. The browser cooldown test uses an intercepted provider response, not a live AI answer; [capture](ask-provider-cooldown.png).

Live checks of the scoped-claim revision remain quota-limited: [initial incomplete suite](agent-scoped-claims-live.json), [single-case retry](agent-scoped-claims-economy.json), and [latest retry](agent-scoped-claims-economy-recheck.json). The latest request executed all three analyses, then received a 492-second provider retry delay. None is counted as live quality acceptance. Do not infer a full quota-reset time from this delay. Broad agent improvement remains active in issue #20.

## Official context, conversational coverage and quota diagnostics

Added `find_publications` for explanatory requests: fixed World Bank endpoint, country/date filtering, no redirects, eight-second timeout and 128 KiB response cap. At most two dated abstracts remain inspectable; compact excerpts reach the model. The explanation skill separates series observations, attributed report context and conditional mechanisms. [Real API check](official-context-api-check.json) found two relevant Tunisia abstracts and none for France in the narrow 1979 window. This does not establish causal coverage for every country; ECB report retrieval is not implemented.

Analysis compaction now preserves non-series evidence and its tool protocol. Comparisons compute first-country gaps against every other selected country at one shared period, subject to compact output limits. Recent analysis-country context survives history trimming. A short “since 2008?” follow-up changes the start period while retaining the previous country, indicator and valid end period. A clear matching GDP summary or year follow-up preloads its selection and spends one model call on synthesis; other requests retain planning.

The new `agent_conversations.json` suite contains 25 turns across branching conversations, with six golden cases. The runner keeps transitive prerequisites/history, records source hashes and provider-reported token usage when available, and stops on rate limits rather than burning the remaining batch. Opt-in evaluation can record rejected public drafts separately from published answers; private reasoning is never captured. Production responses expose only rejection reasons, not rejected drafts.

The latest golden attempt showed the actual blocking category: tokens_per_day, limit 200000, used 199545, requested 1399. Planning had consumed 2230 tokens before synthesis was rejected; [artifact](agent-context-golden-live.json). The [direct-summary check](agent-direct-summary-live.json) then needed a validation rewrite and was rate-limited; its missing usage is not recorded as zero. Live prose acceptance remains unproven. No public deployment is claimed.
