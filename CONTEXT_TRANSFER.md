---
status: paused
branch: feat/working-mvp
head: 881edcc
handoff_date: 2026-11-14
---

# Context transfer for Claude

MacroLens is a working macroeconomic dashboard. The user wants a public demo without login, a local setup, and an Ask assistant that interprets charts, compares countries and explains economic developments using inspectable sources. The active agent-improvement goal is paused. Use this handoff for orientation and follow the user's next instruction before resuming that work.

## Repository state

- Use this same checkout if available. The local branch `feat/working-mvp` matches its remote at `881edcc`, but the checkout contains substantial unstaged and untracked work. A fresh clone will lack the redesign, expanded data and current Ask implementation. Review `git status --short`, `git diff --stat` and `git ls-files --others --exclude-standard` before staging. Preserve the existing changes and review snapshots and evaluation artifacts before committing.
- PR 19 targets `main` and is open. Issue 20 tracks Ask improvements. Issue 21 tracks merged Explore, country coverage and history. Their state was checked on the handoff date. [PR 19](https://github.com/Yosri-Ben-Halima/macrolens/pull/19) · [Issue 20](https://github.com/Yosri-Ben-Halima/macrolens/issues/20) · [Issue 21](https://github.com/Yosri-Ben-Halima/macrolens/issues/21)
- Public deployment of the local revisions is unverified. Read [AGENTS.md](AGENTS.md), [README.md](README.md) and [tracker operations](docs/agents/issue-tracker.md) first.

## What is built

| Area | Current local implementation |
| --- | --- |
| Dashboard | React and TypeScript with TradingView Lightweight Charts. Desktop-first Sherlock-inspired layout in midnight blue and cyan. Explore absorbs Compare and `/compare` redirects. Searchable country and variable multi-selects, two handles on one year scale, one plot per variable, chart focus for Ask, source inspection, CSV and PNG exports. Entry points are `apps/web/src/App.tsx`, `ExploreWorkspace.tsx` and `Chart.tsx`. |
| Data | FastAPI serves the UI and API from one origin. World Bank annual indicators cover 217 economies and ECB monthly HICP covers 27 countries, subject to series availability. Observed coverage drives date bounds, including years before 2015. Missing values remain gaps. `packages/data/` owns providers, catalogs, caches and bundled snapshots with raw inputs and provenance. `packages/analytics/` owns transforms and aligned comparisons. |
| Ask interface | `apps/web/src/Assistant.tsx` retains drafts and conversation across selection changes, cancels stale streams and shows real tool activity. Validated answer sections stream as the provider produces them. The source inspector exposes observations, calculations and report citations. Provider cooldowns appear with retry guidance. |
| Ask backend | `packages/agent/service.py` plans and runs read-only indicator discovery, country resolution, series analysis and World Bank report search. `facts.py` computes scoped observations, turning points and shared-period gaps. `narrative.py` assembles model interpretation and verified facts, including bound inline figures and attributed excerpts. Clear year follow-ups and explicit GDP explanation requests resolve scope before synthesis. Limits are four model rounds, six data calls, 30 seconds, two concurrent model requests and 10,000 input bytes. |

## Verification and current gap

- The latest full backend run on November 5 passed 175 tests before the final explicit-GDP explanation change. After that change, 90 focused agent tests and Ruff passed. The previous UI verification passed 53 Vitest tests, 10 desktop Playwright scenarios, lint, type checking and the build. Treat these as historical results and rerun relevant checks after picking up the checkout.
- The Qwen 3.8 candidate passed five of six live golden cases in round 4. The Tunisia explanation exhausted its planning rounds, then passed a separate live replay after explicit scope resolution and report retrieval were added. Those are two revisions. The latest Tunisia answer also repeats nearly identical excerpts and offers limited explanation of the causes. Read the answer before treating the automated pass as acceptance. [Golden run](docs/evidence/agent-qwen-golden-round4.json) · [Tunisia replay](docs/evidence/agent-qwen-explanation-direct.json)
- The default remains `openai/gpt-oss-120b`. Earlier runs hit its daily token allowance and formatting failures. `qwen/qwen3.8-27b` is available through the existing Groq integration and has stronger evidence on the tested journeys, with the full evaluation still pending. OpenRouter options were researched on November 5. OpenRouter inference and provider integration remain unverified. Use an ignored `.env` for credentials and check key presence locally.

## Resume when requested

1. Start from this checkout. Confirm current status with Git and use the links above before changing code or choosing a model.
2. Use `uv sync --locked`, `npm --prefix apps/web ci`, `npm --prefix apps/web run build` and `uv run python main.py`. The built app is served at `http://127.0.0.1:8000`. Check live capabilities before evaluating. `AGENT_MODE=fixture` is for deterministic UI tests.
3. Replay the six golden cases on one revision with `uv run python scripts/evaluate_agent.py --live --suite tests/fixtures/agent_conversations.json --golden`. For the Qwen candidate, set `GROQ_MODEL=qwen/qwen3.8-27b` in that evaluation process. Once the core journeys hold, run the same command without `--golden` for all 25 turns. Save outputs to distinct paths with `--output`.
4. Review actual answers for scope, figure attribution, chronology, usefulness and repetition. Prioritize finding and citing a report passage that explains what happened in the requested period. When the available sources cannot explain it, state the gap and distinguish hypotheses from observed changes. ECB report retrieval remains open. Keep issue 20 open until quality is verified through the live user journeys.

See the [Ask revision plan](docs/plans/ask-agent-revision.md), [Explore plan](docs/plans/explore-workspace.md) and [evidence index](docs/evidence/README.md) for decisions and earlier audits.
