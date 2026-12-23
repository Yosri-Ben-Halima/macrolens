# 10 — Security, Operations & SLOs

## Secrets & privacy
`GROQ_API_KEY` configured in Render environment only and GitHub CI secrets only if needed by CI; never `VITE_` prefixed, never shipped in built frontend, logs or source. Public app requires no account or private user datasets. Avoid persistent chat logs; retain minimal anonymized request status, duration and tool name if logs are necessary. Exception: the development service stores question and answer text in Langfuse (`LANGFUSE_CAPTURE_TEXT`); production never does.

## Input, tool and network security
Allowlist API upstream hosts (`api.worldbank.org`, `data-api.ecb.europa.eu`) and identifiers, validate inputs before HTTP calls. Forbid model-provided arbitrary URLs (SSRF). Strict body size, output token size, timeframe bounds, tool budgets and source response size. Use HTTPS, bounded redirects and timeouts. Treat remote metadata as untrusted content, not system instructions.

## Rate limiting
FastAPI middleware: IP-level coarse limits with note that single-process in-memory limits are not distributed or durable. Per-process concurrency semaphore for Groq (e.g. 2), user-message limit 2,000 characters, a cap on questions per minute. On restart limits reset; acceptable for non-sensitive classroom demo, not a production abuse-proof design.

## Reliability
Health live is always fast. Ready verifies bundled catalog and snapshot, not upstream Groq/ECB/World Bank. API remote failures use pinned data with stale warning. User sees refresh timestamp and last observation period separately. No background jobs required to serve landing page. No file uploads in P0.

## Observability
Structured JSON logs: request_id, route template, status_code, duration_ms, provider, source_cache_hit, fallback_used, agent_tool_count, agent_error_code. Redact request text unless explicit opt-in; no API keys, tokens or raw LLM content in logs.

## Budget guardrails
Render workspace free hours and monthly bandwidth/build consumption, Groq org quota and token use; check manually before demo. Do not assume permanently free use. Render free service may be unavailable after quota exhaustion; have local Docker fallback ready on laptop. Free postgres would expire and is intentionally excluded.

## Incident playbook
- `GET /health/ready` fails: inspect Render service logs, snapshot manifest existence, last deployment commit.
- Charts blank: inspect browser network requests and provider response; verify unit/frequency and selected countries.
- AI 429: disable Ask temporarily, show deterministic summary; never refresh aggressively.
- Source 5xx: serve snapshots marked fallback, show provenance.
- Rust import fails: disable optional extension and use Python baseline.

## Legal/data ethics
Respect provider terms, caching guidance and attribution. No financial recommendations, no undocumented forecasting certainty, no invented economic source facts. Source details visible in chart and API response.
