# 12 — Sherlock investigation and MacroLens refinements

Investigated 2026-11-05. Scope: public website, anonymous browser session, shipped JavaScript, and the user-provided dashboard screenshot. These findings enrich the specification; they do not implement the application.

## Evidence and coverage

| ID | Evidence | What it establishes |
|---|---|---|
| S1 | [Provided screenshot](../research/sherlock-2026-11-05/reference-dashboard.png), SHA-256 `328571ec757fe64fab0c7bc7eb3d1d523b81c5deeeb059a60d72981465a9ba8c` | Visible layout, labels, values, and controls in one image; capture date and product version unknown |
| W1 | [Public homepage](https://www.meetsherlock.ai/) | Marketed structured research and topic-first interaction, not verified execution or performance |
| W2 | [Macro View](https://www.meetsherlock.ai/macroview) | Marketed economic categories, primary-source orientation, and topic analysis |
| W3 | [Company Profiles](https://www.meetsherlock.ai/companyprofiles), [FAQ](https://www.meetsherlock.ai/frequently-asked-questions) | Equity-research scope and curated questions; features outside MacroLens MVP |
| R1 | [Runtime summary](../research/sherlock-2026-11-05/runtime-summary.json), REA `ev_b3e71c6834ced1533c52827fcd1d95297aad6b647c634dcca8cbaa8422353cf7` | Anonymous app root navigated to `/auth/login`; DOM, accessibility and network observations |
| J1 | [Client locators](../research/sherlock-2026-11-05/client-evidence.json) for [shipped bundle](https://app.meetsherlock.ai/static/js/main.6fb657d8.js) | Bounded static inspection of client declarations and rendering logic; no authenticated execution |
| L1 | [REA static limitations](../research/sherlock-2026-11-05/rea-static-limitations.json) | Whole-bundle analysis hit its 45-second provider deadline; no parsed modules or semantic graph recovered |

R1 was a REA-controlled headless Chrome launch with a five-second settling action, followed by owned-process termination. The browser loaded the real application; the downloaded bundle was inspected separately as inert text. Large network bodies were unavailable under capture limits. The summary preserves selected facts rather than the complete REA record. J1 uses independently verified text offsets, not a completed REA semantic analysis. The screenshot and current bundle are separate evidence sources; they may represent different versions.

Authenticated macro data requests, assistant replies, retries, mobile dashboard behavior, and persisted history remain **unverified**. No account was created or authentication bypassed. The public `/sherlock` feature link returned 404 through the web fetcher; that does not establish product-wide unavailability.

## Frontend: screenshot inspection

The 1155 × 787 reference has a pale canvas, rounded panels, dark green analytical emphasis, emerald accents, and compact typography. Its dashboard occupies approximately 70% of the content width; a persistent assistant occupies the remaining 30% with a narrow gutter. These are image estimates, not recovered CSS breakpoints. [S1]

| Region | Visible behavior cues | MacroLens application |
|---|---|---|
| Header | Macro/company navigation, stock search, notification/settings controls | Keep Overview/Explore/Compare and indicator search; company and administration controls are outside scope |
| Category strip | Labor metrics, one emphasized tile, period range, source link, period/menu controls | Make selection explicit; show unit, observation period, and valid change definition on each tile |
| Main charts | Treasury maturity curve and GDP columns, hover annotations, date/fullscreen/menu controls | Use our registered time series and cross-country comparison; the screenshot does not supply their data or formulas |
| Compact cards | Consumer, inflation, housing, production groups; several metrics and sparklines per card | Group only supported catalog indicators; omit empty categories rather than inventing coverage |
| Assistant | Category chips, prepared question cards, Ask/History/Notes, collapse/fullscreen controls | Use contextual question discovery and an answer panel; persistence and Notes are not P0 requirements |

The screenshot contains multiple pointer/tooltip illustrations. They show intended affordances, not a recorded interaction sequence. Small chart text and the saturated assistant background need independent contrast and readability checks. A dense desktop reference does not establish usable mobile behavior.

Do not transfer its numbers into fixtures. Do not equate annual World Bank inflation with monthly US CPI/PCE, modeled annual unemployment with US monthly labor releases, or a Treasury maturity curve with a historical line chart. A maturity curve needs tenor, valuation date and instrument definitions absent from our MVP schema. Green/red alone cannot convey economic desirability. [S1, J1]

## Frontend: shipped-client findings

R1's DOM contains React starter metadata, MUI classes and Emotion styles; it requests Roboto and Lexend fonts. J1 contains Apollo-related cache behavior, GraphQL documents and Recharts-specific identifiers. These establish client technologies or declarations, not a recommendation to replace MacroLens's Vite/Tailwind/Plotly plan. A bundled library also does not prove every feature executes. [R1, J1]

Static UI configuration groups FRED-style series under labor, consumer, housing, inflation, and goods/services categories. Separate components declare Treasury tenors and a GDP series. Metric actions construct FRED links. The client also contains an inspector for calculation inputs and formulas, typed data attached to messages, and availability-driven suggestions. This supports three useful product patterns: discover by topic, inspect the evidence, and continue analysis from a typed result. [J1]

## Backend: exposed boundary and unknown internals

R1 observed an HTTPS request to `api.meetsherlock.ai/graphql`; its captured response was `data.loggedInUser = null`. This verifies that anonymous identity check only. J1 declares Bearer authorization construction and operations for economic indices, messages, threads, and calculations. The macro query requests historical date/value pairs, frequency, month/year changes and display sentiment metadata. [R1, J1]

These are **client expectations**, not proof of successful authenticated queries or database structure. FRED identifiers/source links establish client mappings, not how the server obtains, licenses, caches or refreshes upstream data. The Cognito endpoint and Stripe scripts observed on login indicate browser integrations; they do not identify the complete identity, billing or deployment architecture. [R1, J1]

Backend language/framework, database, queues, ingestion jobs, cache topology, hosting and internal service boundaries remain unknown. Keep MacroLens's same-origin REST API, canonical Python calculations, bounded memory cache and versioned snapshots. Browser-specific display adaptation is not an authoritative statistical definition.

## Agent: what can be established

The public site describes prepared topic analysis. The screenshot shows categories and question cards. J1 declares context-question identifiers, message mutations and messages containing both narrative and structured `relevantData`: record references, labels, values, period/year, units and metadata. It also contains typed chart rendering and drill-down actions. These observations support structured answer artifacts; they do not reveal an autonomous reasoning loop. [W1, W2, S1, J1]

J1's company-oriented questions and threads are not evidence that macro questions use identical inputs. Its Ask/History code does not prove persistence policy, conversation quality or cross-context safety. No inspected evidence establishes the LLM vendor/model, system prompt, retrieval strategy, embeddings, tool execution policy, multi-agent system, hallucination rate, or inference latency. MacroLens's Groq tool architecture is our own design.

## Relevant refinements

These are MacroLens design recommendations, not claims about Sherlock internals. Detailed requirements live in the existing specifications.

| Priority | Refinement | Completion evidence |
|---|---|---|
| P0 | Shared validated analysis context across selectors, chart requests and Ask | A two-country transformed selection reaches Ask without losing countries, periods or transform; stale replies cannot overwrite a new selection |
| P0 | Topic suggestions derived from registered data and coverage | Unsupported topics/transforms are hidden or explained; clicking a suggestion retains the displayed context |
| P0 | Inspectable numerical evidence | Each displayed computed result links to executed method, input periods/values, units and source lineage |
| P0 | Typed answer charts | Validated chart spec references actual evidence and exact context; user explicitly opens it in Explore |
| P0 | Explicit loading, partial, fallback and error states | Dashboard remains usable during AI/provider failure; retries follow existing budgets |
| P1 | Richer macro groups and optional export | Add only after verified provider mappings, permissions and meaningful data coverage |
| Deferred | Persistent Notes/History, equity research, subscriptions, Treasury terminal | Separate scope decision; no new accounts, database or provider added merely to resemble the reference |

## Data-source feasibility

Live probes support the current **World Bank-first, ECB extension** plan. World Bank returned all 30 planned country/indicator combinations; ECB returned daily FX and monthly French/German HICP. World Bank annual indicators will not reproduce the screenshot's monthly US labor market or daily Treasury dashboard. ECB HICP and World Bank CPI inflation also require distinct series identities and frequency labels.

See the [live API feasibility report](13-DATA-API-FEASIBILITY.md), probe scripts and timestamped JSON for exact tested windows, gaps and limitations. Successful samples establish technical access, not a sustained service-level guarantee.

## Investigation checklist

- Frontend visual organization: **answered for S1**, current anonymous login observed; authenticated responsiveness/interactions **unresolved**.
- Public client technology and declared contracts: **partially answered** through R1/J1; full static graph **unavailable** after timeout.
- Backend external boundary: **partially answered**; internal implementation **unresolved**.
- Agent interaction/artifact design: **partially answered**; execution, prompts, model and quality **unresolved**.
- Relevance to MacroLens: **answered as explicit recommendations**, preserving existing MVP boundaries.
- World Bank/ECB access and sample data: **answered for tested requests**; exhaustive catalog coverage and production reliability **unresolved**.

An authenticated follow-up, if later available, should test one metric selection, one topic analysis, one evidence drill-down and a narrow-screen layout. No credentials are needed to use the independently tested World Bank/ECB sources.
