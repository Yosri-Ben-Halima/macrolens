# Free-tier model shortlist for the Ask agent

Research for [issue #23](https://github.com/Yosri-Ben-Halima/macrolens/issues/23). All pages were read on **2026-11-14**. Sources are provider documentation, pricing and limit pages, and OpenRouter's public model API. Nothing here was tested with a live inference call; every candidate still needs the head-to-head run.

## What the agent needs

`packages/agent/service.py` sends OpenAI-style chat completions with `stream: true`, `stream_options.include_usage`, function tools, `tool_choice: "required"` or a named function (`compose_answer`), `parallel_tool_calls: false`, and a model-specific `reasoning_effort`. It does not use `response_format`; the structured answer is the arguments of the `compose_answer` function. So the hard requirements are: function tools, forced tool choice (both `required` and named), and streamed tool-call arguments. JSON-schema `response_format` is optional.

Load: requests of about 2k to 9k tokens, about 142k tokens for the 25-turn evaluation. Each turn makes at least two model requests (tool round, then `compose_answer`), so one evaluation run is at least 50 requests. That count is an inference from the code, not a measurement.

## Shortlist

Test these three against the current `openai/gpt-oss-120b` on Groq.

| # | Candidate | Why | New key |
| --- | --- | --- | --- |
| 1 | `qwen/qwen3.8-27b` on Groq | Same endpoint and key, documented strict tool schemas and parallel tool use, and the only alternative with earlier evidence in this repo (5 of 6 golden cases). Zero integration cost. | None |
| 2 | `gemini-3.8-flash` on Google's OpenAI-compatible endpoint | Marked stable, free of charge, streaming and function tools documented. The only candidate from a different model family with first-party hosting. | Google AI Studio API key |
| 3 | `nvidia/nemotron-3-ultra-550b-a55b:free` on OpenRouter | Largest free OpenRouter model that lists both `tools` and `tool_choice`, served by NVIDIA itself, 1M context. Answers the owner's request to check OpenRouter. | OpenRouter API key |

Each has a caveat that can disqualify it; see "Decision-relevant caveats" below.

## Candidates in detail

### Groq (current provider)

| Fact | Value | Source |
| --- | --- | --- |
| Chat models listed | Production: `llama-3.1-8b-instant`, `llama-3.3-70b-versatile`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`. Preview: `qwen/qwen3.8-27b`, `minimaxai/minimax-m2.7`, `meta-models/muse-spark-open`, `openai/gpt-oss-safeguard-20b` | [models](https://console.groq.com/docs/models) |
| Context / max output | gpt-oss-120b 131,072 / 65,536; qwen3.8-27b 131,072 / 16,384 | [models](https://console.groq.com/docs/models) |
| Limits for gpt-oss-120b, gpt-oss-20b, qwen3.8-27b | 30 RPM, 1K RPD, 8K TPM, 200K TPD each | [rate limits](https://console.groq.com/docs/rate-limits) |
| Tool use | "All models hosted on Groq support tool use." Parallel tool use: qwen3.8-27b, minimax-m2.7, muse-spark-open and the Llama models; not the gpt-oss models | [tool use](https://console.groq.com/docs/tool-use) |
| Forced tool choice | `none`, `auto`, `required`, and the named-function object are all documented | [API reference](https://console.groq.com/docs/api-reference) |
| Structured outputs | Strict `json_schema`: gpt-oss-20b, gpt-oss-120b, qwen3.8-27b, muse-spark-open. "Streaming and tool use are not currently supported with Structured Outputs." | [structured outputs](https://console.groq.com/docs/structured-outputs) |
| Reasoning effort | gpt-oss accepts only `low`, `medium`, `high`; unsupported values return 400 | [API reference](https://console.groq.com/docs/api-reference) |
| Data | No retention of inference data by default; inputs and outputs may be logged up to 30 days for reliability or abuse; Zero Data Retention can be enabled by any customer; data stored in the US | [your data](https://console.groq.com/docs/your-data) |

Caveats:

- **The limits table is ambiguous about plan.** The page has "Free Plan" and "Developer Plan" tabs, and its text says "the limits shown below are the base limits for the Developer plan". The 200K TPD figure does match the free-plan error this repo recorded (`tokens_per_day, limit 200000`, in `docs/evidence/ask-agent-revision.md`), so the table is very likely the free plan. The account's own [limits page](https://console.groq.com/settings/limits) is the authority.
- **8K TPM is smaller than the agent's largest request.** A 9k-token request cannot fit in one minute's budget, which explains the per-minute failures independent of the model. "Cached tokens do not count towards your rate limits" ([rate limits](https://console.groq.com/docs/rate-limits)), so a stable prompt prefix helps.
- 200K TPD covers about 1.4 evaluation runs per day. Limits apply per organization. Whether each model has its own 200K bucket is not stated on the page; the table lists limits per model, which suggests so, but confirm on the limits page before relying on it.
- `llama-3.3-70b-versatile`, `minimax-m2.7` and `muse-spark-open` are on the models page but absent from the limits table, so their free-plan availability is unconfirmed.
- Preview models "may be discontinued at short notice" ([models](https://console.groq.com/docs/models)). That applies to qwen3.8-27b.
- `tool_use_failed` and `output_parse_failed` are not documented on the [errors page](https://console.groq.com/docs/errors) or the tool-use page. No official mitigation was found.

### Google Gemini API, OpenAI-compatible endpoint

Base URL `https://generativelanguage.googleapis.com/v1beta/openai/` ([OpenAI compatibility](https://aistudio.google.com/docs/openai); `ai.google.dev/gemini-api/docs/*` now redirects to `aistudio.google.com/docs/*`).

| Fact | Value | Source |
| --- | --- | --- |
| Free-of-charge text models | `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3-flash-preview`, Gemma 4. Not free: `gemini-4-carbon`, `gemini-4-argon`, `gemini-3.1-pro-preview`. `gemini-2.5-pro` and `gemini-2.5-flash` are deprecated and reroute on 2026-12-01 | [pricing](https://aistudio.google.com/docs/pricing) |
| Status | `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` carry a "Stable" badge; `gemini-4-hydrogen` has no label, 1M context | [models](https://aistudio.google.com/docs/models) |
| Tools and streaming | Function tools and `stream=True` are supported; examples use `tool_choice: "auto"`. Native API has an `any` mode that forces a call | [OpenAI compatibility](https://aistudio.google.com/docs/openai), [function calling](https://aistudio.google.com/docs/function-calling) |
| Streamed tool arguments | "Tool arguments can be streamed as partial arguments"; the client must aggregate deltas | [function calling](https://aistudio.google.com/docs/function-calling) |
| Structured output | `response_format` with a schema is shown through the OpenAI SDK `parse` helper | [OpenAI compatibility](https://aistudio.google.com/docs/openai) |
| Reasoning | `reasoning_effort` maps to thinking levels. "Reasoning cannot be turned off for Gemini 2.5 Pro, Gemini 3, or Gemini 4 models." | [OpenAI compatibility](https://aistudio.google.com/docs/openai) |
| Free-tier limits | Measured as RPM, input TPM and RPD, "applied per project, not per API key"; RPD resets at midnight Pacific. "Specified rate limits are not guaranteed and actual capacity may vary." | [rate limits](https://aistudio.google.com/docs/rate-limits) |

Caveats:

- **Free-tier numbers are not published.** The rate-limit page says limits "can be viewed in Google AI Studio" and lists no free RPM, TPM or RPD for any chat model. The owner must read them in AI Studio after creating a key.
- **Forced tool choice on the compatibility endpoint is undocumented.** The page shows only `"auto"`. Whether `"required"` and the named-function object are honoured, rejected or ignored could not be confirmed. Probe this first; the agent depends on it.
- The compatibility layer is "still in beta". For image generation it states unknown parameters are "silently ignored"; no equivalent statement was found for chat.
- `"any"` mode: "very large or deeply nested schemas may be rejected" ([function calling](https://aistudio.google.com/docs/function-calling)). `compose_answer` has nested sections.
- **Terms** ([Gemini API terms](https://aistudio.google.com/docs/terms)): on unpaid services Google uses prompts and responses to improve its products and "human reviewers may read, annotate, and process your API input and output". "Do not submit sensitive, confidential, or personal information to the Unpaid Services." Users must be 18 or older. "You may use only Paid Services when making API Clients available to users in the European Economic Area", Switzerland or the UK. If the demo is served to users in France, the free tier does not fit the terms as written. The Ask agent sends public macro data and user questions, so the training clause is low risk; the EEA clause is the one to decide on.

### OpenRouter

One key, OpenAI-compatible, many models. Free variants carry the `:free` suffix.

| Fact | Value | Source |
| --- | --- | --- |
| Free-model limits | 20 RPM. 50 requests per day if the account has purchased fewer than 10 credits in total; 1,000 per day after purchasing at least 10 credits once | [limits](https://openrouter.ai/docs/api-reference/limits), [FAQ](https://openrouter.ai/docs/faq) |
| Token limits | None published for free models; limits are per request | [limits](https://openrouter.ai/docs/api-reference/limits) |
| Forced tool choice | `none`, `auto`, `required`, and the named-function object are documented API parameters; `parallel_tool_calls` is supported | [parameters](https://openrouter.ai/docs/api/reference/parameters) |
| Unsupported parameters | By default a provider that lacks a parameter "can still receive the request, but will ignore unknown parameters". Set `provider.require_parameters: true` to prevent that | [provider selection](https://openrouter.ai/docs/guides/routing/provider-selection) |
| Structured outputs | `json_schema` works with streaming; support is per endpoint | [structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs) |
| Retention | "OpenRouter does not store your prompts or responses" unless logging is switched on. Provider policies vary; providers that may train are not used "unless the model training toggle is switched on" in privacy settings, and "there are separate settings for paid and free models" | [data collection](https://openrouter.ai/docs/guides/privacy/data-collection), [FAQ](https://openrouter.ai/docs/faq), [provider logging](https://openrouter.ai/docs/guides/privacy/provider-logging) |
| Reliability | Free models are "usually not suitable for production use" | [FAQ](https://openrouter.ai/docs/faq) |

Free models that list `tools` on 2026-11-14, from the public [models API](https://openrouter.ai/api/v1/models) and each model's `/endpoints` record:

| Model id | Served by | Context / max output | `tool_choice` | `structured_outputs` |
| --- | --- | --- | --- | --- |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | Nvidia | 1,000,000 / 65,536 | yes | no |
| `nvidia/nemotron-3.5-super-vl:free` | Nvidia | 1,000,000 / 131,072 | yes | yes |
| `nvidia/nemotron-3.5-lightning:free` | Nvidia | 1,000,000 / 65,536 | yes | no |
| `google/gemma-4-31b-it:free` | Google AI Studio | 262,144 / 32,768 | yes | no (`response_format` only) |
| `google/gemma-4-26b-a4b-it:free` | Google AI Studio | 262,144 / 32,768 | yes | no |
| `inclusionai/ling-3.2-flash:free` | Ant Digital | 1,048,576 / 262,144 | yes | yes |
| `baidu/ernie-5.5-flash-preview:free` | Baidu | 1,024,000 / 921,600 | yes | yes |
| `particle-ai/particle-1:free` | Particle AI | 1,048,576 / 131,072 | yes | yes |
| `cohere/north-mini-code:free` | Cohere | 256,000 / 64,000 | yes | no |
| `thinkingmachines/inkling-2-small:free` | not checked | 1,048,576 / 131,072 | **no** | no |
| `recursive/flint-v1.0:free` | not checked | 262,144 / 235,929 | **no** | no |

Also listed: `liquid/lfm-3-1.7b:free` (too small), `dots-studio/dots-3-note-preview:free` (expires 2026-12-31), and the `openrouter/free` router, which picks an arbitrary free model and so is unsuitable for a comparison. There is no `:free` variant of `openai/gpt-oss-120b`.

Caveats:

- **50 requests per day does not cover one evaluation run** (at least 50 requests). OpenRouter is only practical after a one-time purchase of 10 credits, which is a small cost but not strictly free. That is the owner's call.
- The per-provider training and retention policy of each free endpoint (Nvidia, Ant Digital, Baidu, Particle AI) is shown on each model's page and was **not confirmed**; the fetched pages did not expose it. Free endpoints commonly require the "allow training" privacy toggle for free models; check before enabling. `google/gemma-4-31b-it:free` runs on Google AI Studio, so Google's unpaid-service terms above presumably apply.
- "Supports `tool_choice`" in the API metadata does not prove that `required` and named-function forcing behave correctly on a given endpoint. Send `provider.require_parameters: true` and probe.
- Nemotron 3 Ultra is described by OpenRouter as a 550B-total, 55B-active MoE "frontier-reasoning and orchestration model". NVIDIA's [model reference](https://docs.api.nvidia.com/nim/reference/nvidia-nemotron-3-ultra-550b-a55b) shows a tool-calling example with `tool_choice="required"`, but against a self-hosted endpoint, not the hosted one.
- Free listings change without notice; one already carries an expiry date.

### Rejected or unavailable

| Provider | Finding | Source |
| --- | --- | --- |
| GitHub Models | Retired on 2026-07-30; playground, catalog and inference API are gone | [GitHub docs](https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models) |
| Mistral | Free mode "doesn't include API access"; API use needs billing activation and pay-as-you-go. The API-key quickstart lists "a plan with API access" and a payment method as prerequisites. A help article still describes a free mode with "the lowest limits" but gives no numbers. Treat as not free for the API | [usage limits](https://docs.mistral.ai/admin/billing-usage/usage-limits), [quickstart](https://docs.mistral.ai/en/getting-started/quickstarts/studio/activate-and-generate-api-key), [help](https://help.mistral.ai/en/articles/698531-why-am-i-hitting-api-rate-limits-and-how-do-i-increase-them) |
| Cerebras | No permanent free tier. A free trial gives a one-time $5 credit that needs a payment method and expires after 30 days. During the trial `gpt-oss-120b` gets 5 RPM, 30K uncached TPM, 1M TPD and a 65k context; `qwen-3.8-27b` gets 300 RPM, 150K TPM, no daily cap. Tool choice `none`/`auto`/`required`/named and strict tool schemas are documented | [rate limits](https://inference-docs.cerebras.ai/support/rate-limits), [pricing](https://www.cerebras.ai/pricing), [models](https://inference-docs.cerebras.ai/models/overview), [tool use](https://inference-docs.cerebras.ai/capabilities/tool-use) |
| SambaNova | Free tier without a payment method, but 20 requests per day per model (20 RPM, 200K TPD). Too few requests for one evaluation run | [rate limits](https://docs.sambanova.ai/docs/en/models/rate-limits) |
| Cloudflare Workers AI | 10,000 neurons per day free. For `@cf/qwen/qwen3.8-27b` that is roughly 244k input tokens or 34k output tokens, no better than Groq; larger models "require a paid billing method" | [pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) |
| Hugging Face Inference Providers | Free users get no monthly credits | [pricing](https://huggingface.co/docs/inference-providers/pricing) |
| NVIDIA API catalog (direct) | Free for Developer Program members "for prototyping, research, development and testing purposes only"; no rate limits published. The same Nemotron models are reachable through OpenRouter, so a separate key adds little | [NIM docs](https://docs.api.nvidia.com/nim/docs/product) |

Cerebras is worth one note outside the shortlist: because it hosts the same `gpt-oss-120b`, a short trial run would show whether `tool_use_failed` comes from the model or from Groq's serving. It is a diagnostic, not a durable free option.

## Decision-relevant caveats

1. **Groq's 8K TPM is below the agent's 9k-token peak request**, and 200K TPD is about 1.4 evaluation runs. Switching model on Groq does not lift either limit; only cutting request size, prompt caching, or another provider does.
2. **OpenRouter's free tier is 50 requests per day** until 10 credits have been purchased once (then 1,000 per day). Without that purchase a single 25-turn run will not finish.
3. **Gemini's free limits are not public** and its terms restrict the unpaid tier for apps offered to EEA, Swiss and UK users, require users to be 18 or older, and allow training and human review of prompts.
4. **Forced tool choice is confirmed in documentation only for Groq, Cerebras and OpenRouter's API surface.** For Gemini's compatibility endpoint and for each individual OpenRouter free endpoint it must be probed with one request before running the suite.

## Could not confirm from a primary source

- Which Groq plan the published limits table describes, and whether TPD is counted per model.
- Free-plan availability on Groq of `llama-3.3-70b-versatile`, `minimaxai/minimax-m2.7` and `meta-models/muse-spark-open`.
- Any official explanation or mitigation for Groq's `tool_use_failed` and `output_parse_failed`.
- Gemini free-tier RPM, TPM and RPD for every chat model; `tool_choice: "required"` and named-function support on the OpenAI-compatible endpoint; context and output limits of `gemini-3.8-flash`.
- Training and retention policy of each OpenRouter free endpoint, and whether the free-model training toggle must be on to reach them.
- Token-per-minute or token-per-day caps on OpenRouter free models (none are published).
- Mistral's actual free-mode API status; its own pages disagree.
- Relative answer quality of any candidate. No benchmark claim in this note comes from a primary source; quality is what the head-to-head test is for.

## Suggested test order

1. Qwen 3.8 27B on Groq: change `GROQ_MODEL` only. The service already sets `reasoning_effort: "none"` for it.
2. Gemini 3.8 Flash: one probe request with `tool_choice: "required"` and one with the named function, streaming on. Read the free limits in AI Studio. Proceed only if both probes return tool calls. `gemini-4-hydrogen` can be tried with the same key.
3. Nemotron 3 Ultra on OpenRouter: same two probes with `provider.require_parameters: true`. Decide on the 10-credit purchase before the full run. `google/gemma-4-31b-it:free` and `nvidia/nemotron-3.5-super-vl:free` are fallbacks under the same key.

The endpoint URL and key name are currently hardcoded for Groq in `service.py`; candidates 2 and 3 need the base URL and key variable made configurable, and `reasoning_effort` handled per model.
