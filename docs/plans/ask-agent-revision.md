# Ask agent revision

Authorized scope: revise MacroLens's agent tools, rules, constraints, runtime skills and system prompts, following the live failures in `docs/evidence/ask-dogfood.md`. Keep the existing app, data services and provider; introduce no agent framework, database or arbitrary execution.

## Evaluation and design

The former system forced an unrelated comparison before planning, duplicated large catalogs and raw evidence in model requests, ignored the model's final narrative, replayed completed templates and erased chat on context changes. These are agent-harness failures, not problems a longer prompt alone can repair.

Use distinct discovery, country resolution and analysis tools. Analysis computes verified trend/recovery/summary/aligned comparison facts once and optionally creates a requested chart with the same selection. Full source observations remain inspectable in UI evidence; model results contain compact facts and references. Explicit user instructions override conversational defaults, then dashboard defaults. Preserve request/resolved context separately.

The model writes conversational prose around standalone numerical fact markers. The server expands each marker into a complete statement binding indicator, country, period, unit and evidence; numerical literals outside markers are rejected except selected interval years. Reject unknown markers, fabricated citations and unsupported numerical literals. Stream verified paragraphs from the actual model response, ignoring private reasoning. Do not animate completed text. Do not create unsolicited charts or present an unrelated selection as successful fallback analysis. Numerical membership checks do not prove country attribution, chronology or causal claims, so inspect the actual prose in live semantic tests.

Server-owned, runtime-loaded skills cover trends/recovery, comparisons, chart requests and discovery. Load only relevant short modules. System instructions define evidence boundaries and context precedence; tool descriptions define input/output contracts and recovery. Skills cannot grant network, code or secret access.

Bound each serialized provider request to 10,000 UTF-8 bytes plus a limited completion budget, trim older conversational context and compact tool results, and keep existing round/call/concurrency/time guards. A request-size rejection is not a reason to retry the same oversized request. Respect bounded rate-limit retry delays and expose a safe, actionable failure category. All numerical claims still come from registered calculations.

## Implementation slices and verification

1. Deterministic facts: correct periods, minimum plus next calendar period/recovery, rates versus percentage points, readable units and aligned comparisons; focused unit tests.
2. Prompt/skill files: concise core and task instructions, no final-text-discard rule, no country dumps, no private reasoning.
3. Agent loop: compact tools, grounded narrative validation, provider SSE, validated fallback and structured context. Test injection/unknown tools, malformed responses, budgets, cancellation, payload size and actual question semantics.
4. Client integration: retain conversation/draft, forward resolved/request context, cancel stale work, paint actual deltas, improve tool status and retry feedback.
5. Replay live audit prompts in the browser. Record actual question/selection, answer, chart type/range, facts/citations, provider usage/failure class and timings. Fixture/HTTP success does not count as live acceptance.

References: [Groq tool use](https://console.groq.com/docs/tool-use/overview), [Groq API/streaming](https://console.groq.com/docs/api-reference), [Groq reasoning controls](https://console.groq.com/docs/reasoning), [writing effective agent tools](https://www.anthropic.com/engineering/writing-tools-for-agents). These support compact, clearly differentiated tools and model-specific streaming/budget configuration; numerical validation and scope rules are MacroLens's application design.

## Remaining answer-quality work

The configured-model quota recheck (`docs/evidence/agent-quota-recheck.json`) completed successfully, but human review rejects the response: duplicated numerical phrases/citations, an unsupported pre-pandemic unemployment comparison, and output-recovery language based only on growth rates. Its automated PASS is a mechanical result, not quality acceptance. Track completion in issue #20.

Execute these slices in order:

1. **Strengthen the evaluator before optimizing answers.** Add the observed defects as regressions. Score task completion, numerical/country/period correctness, useful interpretation, uncertainty and readable prose. A correct number appearing somewhere in evidence is insufficient. Review actual transcripts as well as automated scores; any invented benchmark, wrong attribution, contradictory chronology or malformed repeated value fails acceptance.
2. **Fix claim rendering and validation.** Use one canonical representation for numerical claims rather than mixing copied values with expanded markers. Bind each claim to its indicator, country, period, unit and evidence; validate those relationships before publishing. Keep natural prose and progressively rendered validated sections. Do not patch each duplicated phrase with another regex.
3. **Improve the evidence gathered.** Return a compact period-by-period trajectory and relevant turning points, not only first/latest values. Economic assessment should inspect inflation peaks, growth contractions/rebounds and labour-market changes over aligned windows. Country comparisons need all selected countries, comparable periods, trajectory differences and explicitly calculated gaps. Retrieve any benchmark before comparing against it.
4. **Make task planning and follow-ups reliable.** Distinguish summary, chart interpretation, country assessment, comparison and explanatory questions. Maintain an explicit analysis scope and resolve changes such as “and Germany?”, “why?”, “since 2008?” and “compare all three”. Fetch additional evidence when the question changes rather than repeating a previous summary.
5. **Support explanations with context.** Add a bounded read-only retrieval tool for relevant official ECB/World Bank publications, with publication dates and inspectable citations. Keep observed changes, source-supported explanations and conditional hypotheses distinct. With numerical series alone, acknowledge that a cause cannot be established. No arbitrary URL execution or general agent framework is required.
6. **Run a budgeted acceptance suite.** Maintain roughly 25 realistic conversations covering the user's four journeys, follow-ups, missing data and provider failures. Start with six golden cases per candidate to conserve quota, then run the full suite and repeat the key journeys. Require zero fabricated figures/benchmarks or wrong units, correct scope throughout the golden conversations, and at least 90% human-rated useful answers before calling the agent decent. Record model/config/source hashes, actual prose, latency, failures and token usage; keep fixture checks separate from live quality scores.

Reuse the current application and provider integration. Prioritize correctness and useful synthesis before adding more tools. Public deployment and broad model benchmarking are outside this quality slice.

## Current quality slice: scoped claims and year follow-ups

Implemented locally: mandatory standalone numerical statements replace global number-membership validation and regex-based duplicate cleanup. Economy evidence now includes intermediate observed trajectories, with long windows explicitly sampled. Regression checks cover wrong country/period/unit assignments, duplicated numerical phrases, unsupported pre-pandemic benchmarks and output-level recovery claims. These are targeted checks, not a proof of all qualitative interpretations.

A simple contextual year follow-up such as “what about 1979?” retains the previous indicator/country/transform and retrieves that year before requesting model synthesis. If AI is limited, the UI labels the result AI unavailable, shows verified data separately and provides a provider-derived retry countdown. No reset guarantee or successful AI interpretation is implied.

Implemented next: bounded World Bank publication retrieval via `find_publications`; an explanation skill; inspectable dates, abstract excerpts and original links; preservation of publication evidence during analysis compaction; per-country shared-period gaps beyond the first pair; compact memory of recently analysed countries; a 25-turn branching suite with six golden cases and quota-aware early stopping. Clear matching GDP summaries bypass redundant model planning and still use real LLM synthesis. Provider-reported usage and allowlisted quota categories/counts are recorded without saving private provider bodies.

Real API probes found two dated Tunisia report abstracts and no relevant France abstract in the 1979 window. This establishes retrieval behavior, not live narrative quality. World Bank API contract: https://documents.worldbank.org/en/publication/documents-reports/api. ECB publication retrieval is not implemented.

Still outstanding: live prose acceptance, full conversational replay and manual usefulness review. The daily model allowance is nearly exhausted; a real failure identified tokens_per_day with limit 200000, used 199545 and requested 1399. A preceding planning call consumed 2230 tokens before synthesis failed, motivating the direct-summary optimization. The expanded suite exists but has not passed live acceptance.

## Current answer assembly and evaluation

`compose_answer` separates model interpretation from selected fact IDs and citations. Completed sections stream as they arrive. Unbound measurements are removed as whole assertions when the section supplies verified replacement facts; exact inline observations can stay when their source country, indicator, period and units match. Observed years are permitted. Identical claims render once across sections. A dated World Bank excerpt can be selected as a source-context fact, with publication attribution kept separate from plotted data.

The previous 6,000-byte limit rejected legitimate multi-country and source-context requests before synthesis. The 10,000-byte ceiling retains the 30-second wall budget, four model rounds, six data-tool calls and two provider slots. Compact question metadata and evidence still limit payloads. A single provider cooldown of up to ten seconds may be retried when time remains; longer waits are shown to the user.

Qwen 3.8 is a candidate under live replay, not an approved replacement. OpenRouter alternatives were researched, but no OpenRouter key is configured and no inference has been run there. Acceptance still requires reading the live answers and verifying the full branching suite.
