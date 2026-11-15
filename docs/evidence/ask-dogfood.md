# Ask: live user acceptance audit

2026-11-05. Desktop Chrome, 1536×1000, local app at port 8000. Used the configured live Groq model (`openai/gpt-oss-120b`) through the actual interface, official-data tools and SSE endpoint. No model responses, provider data or request limits were mocked. This is an audit, not an implementation change.

## Verdict

**Ask is not yet a useful conversational analyst.** Transport success and inspectable evidence do not establish that a question was answered. Across ten submitted prompts, eight returned HTTP 200 but all eight were labelled fallback; two were rate-limited. No completed live conversational analysis was demonstrated. Some calculated facts were correct, particularly the explicitly selected two-country inflation gap, but the requested explanations were absent.

The earlier fixture-based tests establish mechanics, not live answer quality. Their passing results should not be used as acceptance evidence for this feature.

## What I actually asked

| Task | Actual behavior | Assessment |
| --- | --- | --- |
| Summarize French GDP growth, **2019–2024**, “not just the last number” | Returned France's **2025** value, 0.84095%, and a 1960–2025 line chart | Wrong task and period |
| Follow up: worst year and recovery the next year | Repeated the same latest-value fallback | Did not resolve the follow-up |
| “Compare that with Germany and explain the difference” | Still France only; same fallback | Comparison instruction ignored |
| Monthly GDP growth for 2024 | Same annual 2025 fallback; no direct explanation that monthly GDP is unavailable | Unsupported request not explained |
| GDP bar chart, 2019–2024 | HTTP 429 | User could not complete task |
| Plain-language explanation in two sentences | HTTP 429 | User could not complete task |
| Population, “readable units, not scientific notation” | `6.87203e+07 persons`; added sample statistics in scientific notation | Explicit formatting request ignored |
| Population **bar chart**, **2019–2024** | **Line chart**, **1960–2025**, fallback | Wrong chart type and period |
| HICP France/Germany, 2025, gap and explanation | Correct December gap, −1.3 percentage points, from the preselected context; no plain-language explanation; fallback banner says requested analysis could not complete | Numerical partial success, conversational failure |
| “What data are you using for this answer?” | Generic latest population values, gap and provenance | Source information present; no tailored explanation |

The original ten-case findings are recorded above; their raw JSON was overwritten during a subsequent test and is unavailable. A later six-case candidate run is retained as [intermediate retest](ask-intermediate-retest.json), not as the original transcript. Screenshots: [trend answer](ask-dogfood-trend.png), [later answer](ask-dogfood-answer.png), [conversation lost after navigation](ask-dogfood-navigation.png).

## Confirmed defects

### P1: Application model requests can exceed the configured token budget

A separate sanitized diagnostic used the actual agent and credentials. The first model call returned HTTP 200; a subsequent call returned **HTTP 413**, `rate_limit_exceeded`: **12,755 requested tokens; 8,000-token limit**. A minimal direct completion using the same configured model/key returned HTTP 200. This distinguishes an application request-size failure from a wholly unavailable model or invalid key.

The prompts include the global catalog, tool schemas and tool results. Country arrays, source metadata and nested evidence are carried into model messages; `_compact` caps observations but does not sufficiently bound the total input. The UI hides the specific cause behind “AI is unavailable or returned an invalid response.” This diagnostic proves one request-size failure; the generic warnings do not prove that every fallback had the same cause.

Relevant implementation: `packages/agent/service.py`, `_compact`, `_messages`, `_model_loop` and `answer`.

### P1: The response architecture cannot provide normal conversational answers

The system prompt explicitly tells the model its final text is not displayed. `_Run.render()` emits fixed latest-value/summary templates. As a result, writing style, explanation, worst-year identification and follow-up questions cannot be handled by ordinary model narration—even when a model-selected tool succeeds. In the population case, `compute_summary` executed successfully but the user still received the fixed scientific-notation template.

Keep calculations grounded in executed evidence, but render an answer that addresses the actual question. Formatting changes alone cannot repair this architecture.

### P1: Fallback answers the current selection rather than the requested question

The initial tool always compares the UI selection. When requested analysis fails, this seed is rendered and charted anyway, regardless of explicit dates, countries, frequency or chart type in the question. The fallback warning is honest, but the long replacement answer and automatic chart are irrelevant to the requested task.

Ask should explain the specific failed request and offer a useful recovery. It should not present an unrelated full-history chart as the result of a requested 2019–2024 bar chart.

### P1: Desktop navigation deletes the conversation and unsent draft

After six visible turns, typed `Keep this unsent draft`, opened About, then returned to Explore. Measured state: **six turns → zero; draft → empty**. Explore reactivates the focused context; `App.focus` increments its revision even when the selection is unchanged; Assistant's context effect clears both turns and composer. This extends the previous mobile retention finding to desktop.

### P2: Rate-limit recovery is unhelpful

Two prompts received HTTP 429. The UI says “Please wait before trying again” and offers Retry without an actionable countdown. The server supplies `Retry-After`, but the client drops it. An earlier instrumentation attempt consumed one limiter slot, so this run does **not** establish a four-request limit; the configured limit is five Ask requests per minute per client.

### P2: Streaming is completed-template playback

In the first four completed cases, all `answer_delta` events arrived in roughly **6–10ms**, with `result` immediately after. The backend finishes its template before emitting deltas; the frontend reveals received text in 96-character increments every 24ms. Real tool status events are useful, but this is not progressive generation of a model-written answer. No private reasoning is exposed or needed.

### P2: Reading space is consumed by diagnostics and unsolicited charts

The rendered answers repeat ISO3 codes, internal labels (`A`, `level`), precise retrieval timestamps, raw tool names, repeated evidence markers and warnings. Single-country questions trigger “Select at least two countries for an endpoint difference.” Every completed answer also creates a chart by default. The narrow rail devotes substantial space to these elements while failing to answer the question.

## What worked

- Source inspection opened with both countries' source records.
- The explicit HICP context produced the correct aligned December 2025 difference.
- Stop responded in about **160ms** and retained `Keep my next question`; a subsequent request could be submitted.
- No browser page errors occurred in these journeys.
- Public tool activity and evidence references were available; these are useful foundations to retain.

## Repair order and acceptance

1. Bound and measure model input size; report provider failures accurately. Demonstrate one non-fallback live answer through the browser.
2. Generate question-specific narrative from verified tool evidence. Test explicit date/country overrides, multi-turn references, worst-year/recovery questions and unsupported frequencies.
3. Preserve threads and drafts across navigation and context changes; make intentional context transitions visible.
4. Stream the actual answer as it is generated, and show concise tool progress. Generate charts when requested; respect type and period.
5. Improve number formatting, answer readability and rate-limit recovery, then polish visual details.

Retest the same prompts for semantic correctness. Do not replace these acceptance checks with HTTP-200 assertions or fixture responses. Suggested Impeccable work: harden lifecycle/errors, clarify response presentation, typeset answers, then polish; the agent/prompt repair is an engineering prerequisite.

Limitations: this is a small scripted user session, not a population study. Mobile, screen readers, long-duration use and production deployment were not retested. The sanitized provider probe establishes a failure mode without storing credentials, authorization headers, organization identifiers or private model reasoning. Findings remain open; this audit does not fix them.
