# 11 — Verified References (checked 2026-11-05)

## Hosting
- Render free tier: https://render.com/docs/free — sleeps after 15m idle, startup around a minute; ephemeral filesystem; free Postgres expiry after 30 days; workspace hours and usage limits.
- Render Blueprint spec: https://render.com/docs/blueprint-spec — service type, `runtime: docker`, `plan: free`, static frontend options; current spec lists free 0.1 CPU and 512MB.
- Render deploy: https://render.com/docs/your-first-deploy

## LLM provider
- Groq tool calling: https://console.groq.com/docs/tool-use/overview
- Groq local tool orchestration: https://console.groq.com/docs/tool-use/local-tool-calling
- Groq rate limits: https://console.groq.com/docs/rate-limits — account/model-dependent, verify dashboard for exact current quota.
- Groq structured outputs: https://console.groq.com/docs/structured-outputs — structured outputs and tool calling restrictions.

## Data
- World Bank v2 API overview: https://datahelpdesk.worldbank.org/knowledgebase/articles/889392 — no auth required.
- World Bank query syntax: https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures — pagination, JSON and indicator URLs.
- ECB SDMX overview: https://data.ecb.europa.eu/help/api/overview
- ECB data endpoint semantics: https://data.ecb.europa.eu/help/api/data — `data-api.ecb.europa.eu/service/data`, flowRef/series keys and format.

## Rust
- PyO3 / Maturin: https://www.maturin.rs/
- Rust/Python integration: https://pyo3.rs/

## Verification still required before implementation
- Validate individual World Bank indicator codes and response units with actual sample calls.
- Discover exact ECB SDMX series keys from portal metadata; none are guessed in this blueprint.
- Confirm Groq model accessible on user's free plan and exact current RPM/TPM/RPD quotas.
- Check Render account-specific bandwidth limits and whether billing method is attached.
- Measure deployed memory/latency; documentation does not guarantee app performance.
