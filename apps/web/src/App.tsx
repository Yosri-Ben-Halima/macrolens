import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronDown,
  CircleHelp,
  Database,
  Globe2,
  Info,
  LoaderCircle,
  MessageCircle,
  Plus,
  RefreshCw,
  Search,
  Send,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import { api, selectionQuery } from "./api";
import type {
  AskResult,
  Capabilities,
  Catalog,
  Comparison,
  Evidence,
  Indicator,
  Overview,
  Selection,
  Series,
} from "./types";
import {
  formatValue,
  initialSelection,
  isIndex,
  normalizeSelection,
  safeUrl,
  transformLabels,
  unitFor,
} from "./types";
const Chart = lazy(() => import("./Chart"));
type Page = "Overview" | "Explore" | "Compare" | "About";
const pages: Page[] = ["Overview", "Explore", "Compare", "About"];
function currentPage(): Page {
  const page = location.pathname.split("/")[1];
  return pages.find((p) => p.toLowerCase() === page) ?? "Overview";
}
function errorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please retry.";
}
function Status({
  series,
  refreshing,
}: {
  series: Series | null;
  refreshing: boolean;
}) {
  const fallback = series?.lineage.some((l) => l.is_fallback);
  const snapshot = series?.lineage.some((l) => l.data_mode !== "live");
  return (
    <span className={`data-status ${fallback ? "warning" : ""}`}>
      {refreshing ? (
        <LoaderCircle className="spin" size={12} />
      ) : (
        <span className="status-dot" />
      )}
      {refreshing
        ? "Refreshing sources"
        : fallback
          ? "Snapshot fallback"
          : snapshot
            ? "Snapshot data"
            : series
              ? "Provider data"
              : "Connecting"}
    </span>
  );
}
function SourceInspector({
  series,
  evidence,
  close,
}: {
  series: Series | null;
  evidence: Evidence | null;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
    };
  }, []);
  const payload = evidence?.data;
  const data =
    payload?.series ??
    (payload?.indicator && payload?.observations
      ? (payload as Series)
      : evidence
        ? null
        : series);
  return (
    <dialog
      ref={ref}
      className="inspector"
      onCancel={close}
      onClick={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div className="dialog-heading">
        <h2>Sources & calculations</h2>
        <button
          className="icon-button"
          onClick={close}
          aria-label="Close sources"
        >
          <X size={20} />
        </button>
      </div>
      <p className="muted">
        {evidence ? `Evidence ${evidence.evidence_id}` : data?.indicator.label}{" "}
        · {data ? unitFor(data) : "Executed tool evidence"}
      </p>
      {data?.lineage.map((l) => (
        <section className="source-block" key={`${l.country}-${l.source_code}`}>
          <h3>
            {l.country} · {l.source}
          </h3>
          <dl>
            <dt>Source series</dt>
            <dd>{l.source_code}</dd>
            <dt>Delivery</dt>
            <dd>
              {l.data_mode}
              {l.is_fallback
                ? " · provider unavailable, bundled snapshot used"
                : ""}
            </dd>
            <dt>Retrieved</dt>
            <dd>
              {l.retrieved_at
                ? new Date(l.retrieved_at).toLocaleString()
                : "Not reported"}
            </dd>
            <dt>Last observation</dt>
            <dd>
              {data.coverage[l.country]?.last_observed_period ??
                "No observed value"}
            </dd>
            <dt>Snapshot</dt>
            <dd>{l.snapshot_version ?? "Not applicable"}</dd>
          </dl>
          {safeUrl(l.source_url) && (
            <a href={safeUrl(l.source_url)} target="_blank" rel="noreferrer">
              View original source <ArrowUpRight size={13} />
            </a>
          )}
        </section>
      ))}
      {data?.calculation && (
        <section className="source-block">
          <h3>Executed calculation</h3>
          <p>{data.calculation.method}</p>
          <code>{data.calculation.formula}</code>
          <details>
            <summary>Exact inputs and periods</summary>
            <pre>{JSON.stringify(data.calculation.inputs, null, 2)}</pre>
          </details>
        </section>
      )}
      {evidence && (
        <details>
          <summary>Inspect complete evidence</summary>
          <pre>{JSON.stringify(evidence.data, null, 2)}</pre>
        </details>
      )}
      {!data && !evidence && (
        <p>No result selected. Load an indicator to inspect its source.</p>
      )}
      <p className="small muted">
        Observation periods describe the economy. Retrieval time describes when
        the provider was accessed. Annual and monthly series are kept distinct.
      </p>
    </dialog>
  );
}
function Assistant({
  catalog,
  selection,
  revision,
  capabilities,
  openChart,
  inspect,
  close,
}: {
  catalog: Catalog;
  selection: Selection;
  revision: number;
  capabilities: Capabilities | null;
  openChart: (selection: Selection, type: "line" | "bar") => void;
  inspect: (e: Evidence) => void;
  close: () => void;
}) {
  const messageId = useId();
  const [message, setMessage] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState("");
  const request = useRef<AbortController | null>(null);
  const revisionRef = useRef(revision);
  revisionRef.current = revision;
  useEffect(() => {
    request.current?.abort();
    setLoading(false);
    setResult(null);
    setError("");
    setQuestion("");
    return () => request.current?.abort();
  }, [revision]);
  const indicator = catalog.indicators.find(
    (i) => i.id === selection.indicator_id,
  )!;
  const countryNames = selection.countries
    .map(
      (code) => catalog.countries.find((c) => c.code === code)?.label ?? code,
    )
    .join(", ");
  async function ask(text: string) {
    if (!text.trim() || loading) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const submittedRevision = revision;
    setLoading(true);
    setError("");
    setQuestion(text);
    const conversation = result
      ? [
          { role: "user", content: question },
          { role: "assistant", content: result.answer_markdown },
        ]
      : [];
    try {
      const answer = await api.ask(
        text,
        selection,
        submittedRevision,
        controller.signal,
        conversation,
      );
      if (
        !controller.signal.aborted &&
        revisionRef.current === submittedRevision &&
        answer.context_revision === submittedRevision
      ) {
        setResult(answer);
        setMessage("");
      }
    } catch (e) {
      if (!controller.signal.aborted) setError(errorMessage(e));
    } finally {
      if (
        !controller.signal.aborted &&
        revisionRef.current === submittedRevision
      )
        setLoading(false);
    }
  }
  const evidenceSeries = result?.evidence
    .filter((e) => result.chart_spec?.evidence_ids.includes(e.evidence_id))
    .map((e) => e.data.series ?? e.data)
    .find((data) => data.indicator && data.observations) as Series | undefined;
  let markdown = result?.answer_markdown ?? "";
  for (const evidence of result?.evidence ?? [])
    markdown = markdown
      .split(`[${evidence.evidence_id}]`)
      .join(`[${evidence.evidence_id}](#evidence-${evidence.evidence_id})`);
  return (
    <aside className="assistant" aria-label="MacroLens research assistant">
      <div className="assistant-title">
        <div className="assistant-mark">
          <Sparkles size={20} />
        </div>
        <div>
          <h2>Ask MacroLens</h2>
          <span>Reason from the data.</span>
        </div>
        <button
          className="icon-button mobile-close"
          onClick={close}
          aria-label="Close assistant"
        >
          <X size={20} />
        </button>
      </div>
      <div className="assistant-body">
        <div className="context-box">
          <span className="context-label">
            <Globe2 size={13} /> Your analysis context
          </span>
          <strong>{countryNames}</strong>
          <span>
            {indicator.label} ·{" "}
            {transformLabels[selection.transform] ?? selection.transform}
          </span>
          <span>
            {selection.start_period ?? "Earliest available"} —{" "}
            {selection.end_period ?? "Latest available"}
            {selection.base_period ? ` · base ${selection.base_period}` : ""}
          </span>
        </div>
        <div className="assistant-intro">
          <h3>A clearer view of the economy.</h3>
          <p>
            Explore a trend, compare countries, or ask how a number was
            calculated.
          </p>
        </div>
        <div className="suggestions">
          <button
            onClick={() =>
              ask(
                `Summarize ${indicator.label} for ${countryNames} using the selected period.`,
              )
            }
            disabled={loading}
          >
            Summarize this trend <ArrowRight size={14} />
          </button>
          <button
            onClick={() =>
              ask(
                `Explain the latest available ${indicator.label} observation and its source for ${countryNames}.`,
              )
            }
            disabled={loading}
          >
            Explain the latest observation <ArrowRight size={14} />
          </button>
          <button
            onClick={() =>
              ask(
                `Create a line chart of ${indicator.label} for ${countryNames} using the current selection.`,
              )
            }
            disabled={loading}
          >
            Build a chart from this selection <Plus size={14} />
          </button>
        </div>
        {capabilities && capabilities.agent_mode !== "live" && (
          <p className="assistant-mode">
            <Info size={14} />
            {capabilities.agent_mode === "fixture"
              ? "Test fixture mode · deterministic responses"
              : "Guided data mode · AI is not configured"}
          </p>
        )}
        {question && <div className="question-bubble">{question}</div>}
        {loading && (
          <p className="request-state" role="status">
            <LoaderCircle className="spin" size={16} /> Checking sources and
            calculations…
          </p>
        )}
        {error && (
          <div className="assistant-error" role="alert">
            <p>{error}</p>
            <button onClick={() => ask(question)}>Retry question</button>
          </div>
        )}
        {result && (
          <article className="answer">
            <span className="answer-label">
              <Sparkles size={13} />
              {result.fallback
                ? "Guided fallback"
                : capabilities?.agent_mode === "fixture"
                  ? "Fixture response"
                  : "Data-backed answer"}
            </span>
            <div className="markdown">
              <ReactMarkdown
                components={{
                  a: ({ href, children }) =>
                    href?.startsWith("#evidence-") ? (
                      <button
                        className="citation"
                        onClick={() => {
                          const evidence = result.evidence.find(
                            (e) => `#evidence-${e.evidence_id}` === href,
                          );
                          if (evidence) inspect(evidence);
                        }}
                      >
                        {children}
                      </button>
                    ) : (
                      <a
                        href={safeUrl(href ?? "")}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {children}
                      </a>
                    ),
                }}
              >
                {markdown}
              </ReactMarkdown>
            </div>
            {result.warnings.map((warning, i) => (
              <p className="small notice" key={i}>
                {warning}
              </p>
            ))}
            {result.evidence.length > 0 && (
              <div className="evidence-links">
                {result.evidence.map((e) => (
                  <button
                    key={e.evidence_id}
                    className="citation"
                    onClick={() => inspect(e)}
                  >
                    <BookOpen size={12} />
                    {e.evidence_id} · Inspect source
                  </button>
                ))}
              </div>
            )}
            {result.chart_spec && (
              <div className="generated-chart">
                {evidenceSeries && (
                  <Suspense fallback={<p>Preparing chart…</p>}>
                    <Chart
                      series={evidenceSeries}
                      catalog={catalog}
                      type={result.chart_spec.type}
                    />
                  </Suspense>
                )}
                <button
                  className="primary-button"
                  onClick={() =>
                    openChart(result.chart_spec!, result.chart_spec!.type)
                  }
                >
                  Open in Explore <ArrowUpRight size={14} />
                </button>
              </div>
            )}
            <details className="tool-trace">
              <summary>
                Tool activity · {result.tool_trace.length} calls
              </summary>
              <ul>
                {result.tool_trace.map((tool, index) => (
                  <li key={index}>
                    {tool.ok ? <Check size={12} /> : <Info size={12} />}{" "}
                    {tool.name} · {tool.ok ? "completed" : "not completed"}
                  </li>
                ))}
              </ul>
              <span className="small">Request {result.request_id}</span>
            </details>
          </article>
        )}
      </div>
      <form
        className="ask-form"
        onSubmit={(e) => {
          e.preventDefault();
          void ask(message);
        }}
      >
        <label htmlFor={messageId}>Ask about your selection</label>
        <div className="ask-input">
          <textarea
            id={messageId}
            placeholder="What changed, and what does the data show?"
            value={message}
            maxLength={4000}
            onChange={(e) => setMessage(e.target.value)}
            rows={3}
          />
          <button
            type="submit"
            disabled={!message.trim() || loading}
            aria-label="Send question"
          >
            <Send size={17} />
          </button>
        </div>
        <p>
          Answers reference public data. Check sources before drawing
          conclusions.
        </p>
      </form>
    </aside>
  );
}
export default function App() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [retry, setRetry] = useState(0);
  const [selection, setSelection] = useState<Selection>(initialSelection);
  const [revision, setRevision] = useState(0);
  const revisionRef = useRef(0);
  const [page, setPage] = useState<Page>(currentPage);
  const [chartType, setChartType] = useState<"line" | "bar">("line");
  const [series, setSeries] = useState<Series | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [refreshError, setRefreshError] = useState("");
  const [overviewError, setOverviewError] = useState("");
  const [inspector, setInspector] = useState<{
    evidence: Evidence | null;
  } | null>(null);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const drawer = useRef<HTMLDialogElement>(null);
  const [startDraft, setStartDraft] = useState("");
  const [endDraft, setEndDraft] = useState("");
  const [rangeError, setRangeError] = useState("");
  const navigate = useCallback((target: Page) => {
    setPage(target);
    history.pushState(
      null,
      "",
      target === "Overview" ? "/" : `/${target.toLowerCase()}`,
    );
  }, []);
  const updateSelection = useCallback((next: Selection) => {
    revisionRef.current += 1;
    setRevision(revisionRef.current);
    setSelection(next);
    setStartDraft(next.start_period ?? "");
    setEndDraft(next.end_period ?? "");
    setRangeError("");
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setCatalogError("");
    api
      .catalog(controller.signal)
      .then(setCatalog)
      .catch((e) => {
        if (!controller.signal.aborted) setCatalogError(errorMessage(e));
      });
    api
      .capabilities(controller.signal)
      .then(setCapabilities)
      .catch(() => {});
    return () => controller.abort();
  }, [retry]);
  useEffect(() => {
    const onPop = () => setPage(currentPage());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  useEffect(() => {
    if (!catalog) return;
    const controller = new AbortController();
    const selectedRevision = revisionRef.current;
    const valid = () =>
      !controller.signal.aborted && selectedRevision === revisionRef.current;
    setSeries(null);
    setComparison(null);
    setError("");
    setRefreshError("");
    setRefreshing(true);
    void (async () => {
      let cached: Series | null = null;
      try {
        cached = await api.series(selection, false, controller.signal);
        if (valid()) setSeries(cached);
      } catch (e) {
        if (valid()) setError(errorMessage(e));
      }
      if (!valid()) return;
      try {
        const live = await api.series(selection, true, controller.signal);
        if (valid()) {
          setSeries(live);
          setError("");
        }
      } catch (e) {
        if (valid()) {
          if (cached)
            setRefreshError(
              `Refresh unavailable. Showing the loaded data. ${errorMessage(e)}`,
            );
          else setError(errorMessage(e));
        }
      } finally {
        if (valid()) setRefreshing(false);
      }
      if (valid()) {
        try {
          const result = await api.compare(selection, controller.signal);
          if (valid()) setComparison(result);
        } catch (e) {
          if (valid() && page === "Compare") setRefreshError(errorMessage(e));
        }
      }
    })();
    return () => controller.abort();
  }, [selection, catalog, retry, page]);
  useEffect(() => {
    if (!catalog) return;
    const controller = new AbortController();
    setOverview(null);
    setOverviewError("");
    void (async () => {
      let cached = false;
      try {
        const result = await api.overview(
          selection.countries[0],
          false,
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setOverview(result);
          cached = true;
        }
      } catch {
        /* Still attempt provider refresh when a snapshot is unavailable. */
      }
      try {
        const result = await api.overview(
          selection.countries[0],
          true,
          controller.signal,
        );
        if (!controller.signal.aborted) setOverview(result);
      } catch (e) {
        if (!controller.signal.aborted && !cached)
          setOverviewError(errorMessage(e));
      }
    })();
    return () => controller.abort();
  }, [catalog, selection.countries, retry]);
  useEffect(() => {
    if (assistantOpen && !drawer.current?.open) drawer.current?.showModal();
    if (!assistantOpen && drawer.current?.open) drawer.current.close();
  }, [assistantOpen]);
  if (!catalog)
    return (
      <main className="boot">
        <div className="brand">
          <span className="brand-symbol">
            <Globe2 size={25} />
          </span>
          MacroLens
        </div>
        {catalogError ? (
          <div role="alert">
            <h1>We couldn’t load the indicator catalog.</h1>
            <p>{catalogError}</p>
            <button
              className="primary-button"
              onClick={() => setRetry((n) => n + 1)}
            >
              Retry connection
            </button>
          </div>
        ) : (
          <p role="status">
            <LoaderCircle className="spin" size={18} /> Opening your economic
            workspace…
          </p>
        )}
      </main>
    );
  const indicator = catalog.indicators.find(
    (i) => i.id === selection.indicator_id,
  )!;
  const countryLabel =
    catalog.countries.find((c) => c.code === selection.countries[0])?.label ??
    selection.countries[0];
  const unit = series ? unitFor(series) : indicator.unit;
  function chooseIndicator(next: Indicator) {
    updateSelection(normalizeSelection(selection, next));
    setChartType("line");
  }
  function toggleCountry(code: string) {
    const countries = selection.countries.includes(code)
      ? selection.countries.filter((c) => c !== code)
      : [...selection.countries, code];
    if (countries.length && countries.length <= 5)
      updateSelection({ ...selection, countries });
  }
  function applyRange(e: React.FormEvent) {
    e.preventDefault();
    const pattern =
      indicator.frequency === "M" ? /^\d{4}-(0[1-9]|1[0-2])$/ : /^\d{4}$/;
    if ([startDraft, endDraft].some((p) => p && !pattern.test(p))) {
      setRangeError(
        indicator.frequency === "M"
          ? "Use YYYY-MM for monthly periods."
          : "Use a four-digit year.",
      );
      return;
    }
    if (
      startDraft &&
      endDraft &&
      (startDraft > endDraft ||
        Number(endDraft.slice(0, 4)) - Number(startDraft.slice(0, 4)) > 60)
    ) {
      setRangeError("Choose an end after the start, within a 60-year range.");
      return;
    }
    updateSelection({
      ...selection,
      start_period: startDraft || undefined,
      end_period: endDraft || undefined,
    });
  }
  const assistantProps = {
    catalog,
    selection,
    revision,
    capabilities,
    openChart: (next: Selection, type: "line" | "bar") => {
      const known = catalog.indicators.find((i) => i.id === next.indicator_id);
      if (
        !known ||
        !next.countries.length ||
        next.countries.length > 5 ||
        !next.countries.every((c) => known.countries.includes(c)) ||
        !known.allowed_transforms.includes(next.transform)
      ) {
        setRefreshError(
          "The generated chart has an unsupported selection. Choose an indicator in Explore.",
        );
        return;
      }
      updateSelection({
        indicator_id: next.indicator_id,
        countries: next.countries,
        start_period: next.start_period,
        end_period: next.end_period,
        transform: next.transform,
        base_period: next.base_period,
      });
      setChartType(type);
      navigate("Explore");
      setAssistantOpen(false);
    },
    inspect: (evidence: Evidence) => setInspector({ evidence }),
    close: () => setAssistantOpen(false),
  };
  const periods = series
    ? [...new Set(series.observations.map((o) => o.period))].sort()
    : [];
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to analysis
      </a>
      <header className="topbar">
        <a
          className="brand"
          href="/"
          onClick={(e) => {
            e.preventDefault();
            navigate("Overview");
          }}
        >
          <span className="brand-symbol">
            <Globe2 size={24} />
          </span>
          MacroLens
          <span className="brand-divider" />
          <span className="brand-subtitle">Economic perspective</span>
        </a>
        <nav aria-label="Main navigation">
          {pages.map((p) => (
            <a
              href={p === "Overview" ? "/" : `/${p.toLowerCase()}`}
              aria-current={page === p ? "page" : undefined}
              className={page === p ? "active" : ""}
              onClick={(e) => {
                e.preventDefault();
                navigate(p);
              }}
              key={p}
            >
              {p}
            </a>
          ))}
        </nav>
        <button
          className="help-button"
          onClick={() => navigate("About")}
          aria-label="About data and methodology"
        >
          <CircleHelp size={19} />
        </button>
      </header>
      <div className="workspace">
        <main id="main" className="analysis">
          <div className="page-heading">
            <div>
              <h1>
                {page === "Overview"
                  ? "The economy, in perspective."
                  : page === "Explore"
                    ? "Follow the data."
                    : page === "Compare"
                      ? "Put economies side by side."
                      : "Know what’s behind the numbers."}
              </h1>
              <p>
                {page === "Overview"
                  ? "Public economic indicators. Observed periods. A clearer starting point."
                  : page === "Explore"
                    ? "Select a series, set a time horizon, and inspect every observation."
                    : page === "Compare"
                      ? "One indicator, shared periods, and transparent calculations."
                      : "MacroLens brings public sources into one traceable analytical workspace."}
              </p>
            </div>
            <button
              className="mobile-ask"
              onClick={() => setAssistantOpen(true)}
            >
              <MessageCircle size={17} /> Ask
            </button>
          </div>
          {page !== "About" ? (
            <>
              <section className="summary-band" aria-label="Country overview">
                <div className="summary-heading">
                  <div>
                    <Globe2 size={16} />
                    <label htmlFor="overview-country">Economic overview</label>
                    <select
                      id="overview-country"
                      value={selection.countries[0]}
                      onChange={(e) => {
                        const code = e.target.value;
                        if (!indicator.countries.includes(code)) {
                          const fallback = catalog.indicators.find(
                            (i) => i.id === "gdp_growth",
                          )!;
                          updateSelection({
                            ...initialSelection,
                            indicator_id: fallback.id,
                            countries: [code],
                          });
                        } else
                          updateSelection({ ...selection, countries: [code] });
                      }}
                    >
                      <option disabled>Choose country</option>
                      {catalog.countries.map((c) => (
                        <option value={c.code} key={c.code}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <span>
                    <Database size={12} /> World Bank · annual
                  </span>
                </div>
                {overviewError ? (
                  <p className="band-error" role="alert">
                    {overviewError}{" "}
                    <button onClick={() => setRetry((n) => n + 1)}>
                      Retry overview
                    </button>
                  </p>
                ) : (
                  <div className="kpi-grid">
                    {(
                      overview?.cards ??
                      catalog.indicators
                        .filter(
                          (i) =>
                            i.source !== "ECB" && i.id !== "hicp_annual_rate",
                        )
                        .map((indicator) => ({
                          indicator,
                          value: null,
                          period: null,
                          previous_value: null,
                          previous_period: null,
                          change: null,
                          change_unit: "",
                          lineage: null,
                          warnings: [],
                        }))
                    ).map((card) => (
                      <button
                        key={card.indicator.id}
                        className={`kpi ${selection.indicator_id === card.indicator.id ? "selected" : ""}`}
                        onClick={() => chooseIndicator(card.indicator)}
                        aria-pressed={
                          selection.indicator_id === card.indicator.id
                        }
                      >
                        <span className="kpi-label">
                          {card.indicator.label}
                          <ArrowUpRight size={12} />
                        </span>
                        <strong>
                          {formatValue(card.value, card.indicator.unit, true)}
                        </strong>
                        <span className="kpi-period">
                          {card.period
                            ? `${card.period} · ${card.indicator.unit}`
                            : overview
                              ? "No observation available"
                              : "Loading observation…"}
                        </span>
                        <span className="kpi-change">
                          {card.change == null
                            ? "No prior observation"
                            : `${card.change > 0 ? "+" : ""}${new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(card.change)} ${card.change_unit} vs ${card.previous_period}`}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
                <div className="summary-caption">
                  {countryLabel} · latest available observation for each
                  indicator
                  {overview?.cards.some((c) => c.lineage?.is_fallback)
                    ? " · Snapshot fallback"
                    : ""}
                </div>
              </section>
              <section className="chart-panel">
                <div className="panel-heading">
                  <div>
                    <h2>{indicator.label}</h2>
                    <p>{indicator.definition}</p>
                  </div>
                  <button
                    className="icon-button"
                    onClick={() => setRetry((n) => n + 1)}
                    disabled={refreshing}
                    aria-label="Refresh data"
                  >
                    <RefreshCw size={16} className={refreshing ? "spin" : ""} />
                  </button>
                </div>
                <div className="selection-controls">
                  <label className="indicator-control">
                    <span>
                      <Search size={13} /> Indicator
                    </span>
                    <select
                      aria-label="Indicator"
                      value={selection.indicator_id}
                      onChange={(e) =>
                        chooseIndicator(
                          catalog.indicators.find(
                            (i) => i.id === e.target.value,
                          )!,
                        )
                      }
                    >
                      {catalog.indicators.map((i) => (
                        <option key={i.id} value={i.id}>
                          {i.label}
                          {i.frequency === "M" ? " · monthly" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <span>
                      <SlidersHorizontal size={13} /> Transformation
                    </span>
                    <select
                      aria-label="Transformation"
                      value={selection.transform}
                      onChange={(e) =>
                        updateSelection({
                          ...selection,
                          transform: e.target.value,
                          base_period: isIndex(e.target.value)
                            ? periods[0]
                            : undefined,
                        })
                      }
                    >
                      {indicator.allowed_transforms.map((t) => (
                        <option key={t} value={t}>
                          {transformLabels[t] ?? t}
                        </option>
                      ))}
                    </select>
                  </label>
                  {isIndex(selection.transform) && (
                    <label className="base-control">
                      <span>Base period</span>
                      <input
                        aria-label="Base period"
                        value={selection.base_period ?? ""}
                        placeholder={
                          indicator.frequency === "M" ? "2020-01" : "2020"
                        }
                        onChange={(e) =>
                          updateSelection({
                            ...selection,
                            base_period: e.target.value || undefined,
                          })
                        }
                      />
                    </label>
                  )}
                </div>
                {indicator.allowed_transforms.length === 1 && (
                  <p className="small muted transform-note">
                    Published rates are already calculated. Additional growth
                    and index transforms are unavailable.
                  </p>
                )}
                <fieldset className="country-options">
                  <legend>
                    Countries <span>· select up to 5</span>
                  </legend>
                  {catalog.countries.map((c) => (
                    <label
                      className={`${selection.countries.includes(c.code) ? "checked" : ""} ${!indicator.countries.includes(c.code) ? "unavailable" : ""}`}
                      key={c.code}
                      title={
                        !indicator.countries.includes(c.code)
                          ? `This indicator supports ${indicator.countries.join(", ")}.`
                          : undefined
                      }
                    >
                      <input
                        type="checkbox"
                        checked={selection.countries.includes(c.code)}
                        disabled={
                          !indicator.countries.includes(c.code) ||
                          (selection.countries.length === 1 &&
                            selection.countries.includes(c.code))
                        }
                        onChange={() => toggleCountry(c.code)}
                      />
                      <span>{c.label}</span>
                    </label>
                  ))}
                </fieldset>
                {indicator.countries.length < catalog.countries.length && (
                  <p className="small muted">
                    This source is verified for{" "}
                    {indicator.countries
                      .map(
                        (code) =>
                          catalog.countries.find((c) => c.code === code)?.label,
                      )
                      .join(" and ")}{" "}
                    only.
                  </p>
                )}
                <form className="period-controls" onSubmit={applyRange}>
                  <label>
                    From
                    <input
                      aria-label="Start period"
                      placeholder={
                        indicator.frequency === "M" ? "YYYY-MM" : "YYYY"
                      }
                      value={startDraft}
                      onChange={(e) => setStartDraft(e.target.value)}
                      maxLength={7}
                    />
                  </label>
                  <span className="period-dash">—</span>
                  <label>
                    To
                    <input
                      aria-label="End period"
                      placeholder="Latest"
                      value={endDraft}
                      onChange={(e) => setEndDraft(e.target.value)}
                      maxLength={7}
                    />
                  </label>
                  <button className="small-button" type="submit">
                    Apply range
                  </button>
                  {(selection.start_period || selection.end_period) && (
                    <button
                      className="text-button"
                      type="button"
                      onClick={() =>
                        updateSelection({
                          ...selection,
                          start_period: undefined,
                          end_period: undefined,
                        })
                      }
                    >
                      Reset
                    </button>
                  )}
                  <Status series={series} refreshing={refreshing} />
                </form>
                {rangeError && (
                  <p className="error-message" role="alert">
                    {rangeError}
                  </p>
                )}
                {error && (
                  <div className="error-state" role="alert">
                    <Info size={22} />
                    <div>
                      <h3>We couldn’t load this selection.</h3>
                      <p>{error}</p>
                      <button
                        onClick={() => setRetry((n) => n + 1)}
                        className="small-button"
                      >
                        Retry data
                      </button>
                    </div>
                  </div>
                )}
                {refreshError && (
                  <p className="notice" role="status">
                    {refreshError}
                  </p>
                )}
                {series ? (
                  <>
                    {series.warnings.map((warning, i) => (
                      <p className="notice" key={i}>
                        {warning}
                      </p>
                    ))}
                    {series.observations.some((o) => o.value != null) ? (
                      <Suspense
                        fallback={
                          <div className="chart-placeholder" role="status">
                            Preparing chart…
                          </div>
                        }
                      >
                        <Chart
                          series={series}
                          catalog={catalog}
                          type={chartType}
                        />
                      </Suspense>
                    ) : (
                      <div className="empty-state">
                        <h3>No observations in this period.</h3>
                        <p>Expand the time range or select another country.</p>
                        <button
                          className="small-button"
                          onClick={() =>
                            updateSelection({
                              ...selection,
                              start_period: undefined,
                              end_period: undefined,
                            })
                          }
                        >
                          Show available periods
                        </button>
                      </div>
                    )}
                    <div className="source-toolbar">
                      <button
                        className="text-button"
                        onClick={() => setInspector({ evidence: null })}
                      >
                        <BookOpen size={14} /> Sources & calculations{" "}
                        <ChevronDown size={13} />
                      </button>
                      <span>
                        {series.lineage
                          .map((l) => l.source)
                          .filter((v, i, a) => a.indexOf(v) === i)
                          .join(" + ")}{" "}
                        · {indicator.frequency === "M" ? "Monthly" : "Annual"} ·{" "}
                        {unit}
                      </span>
                      <a
                        className="text-button"
                        href={`/api/v1/series/${encodeURIComponent(selection.indicator_id)}/export.csv?${selectionQuery(selection)}`}
                        download
                      >
                        <ArrowDownToLine size={14} /> CSV
                      </a>
                    </div>
                    <details className="data-table">
                      <summary>
                        View underlying data{" "}
                        <span>{series.observations.length} observations</span>
                      </summary>
                      <div className="table-scroll">
                        <table>
                          <caption>
                            {indicator.label} · {unit}. Missing values are shown
                            as a dash.
                          </caption>
                          <thead>
                            <tr>
                              <th scope="col">Country</th>
                              <th scope="col">Period</th>
                              <th scope="col">Value</th>
                              <th scope="col">Status</th>
                            </tr>
                          </thead>
                          <tbody>
                            {series.observations.map((o) => (
                              <tr key={`${o.country}-${o.period}`}>
                                <th scope="row">
                                  {catalog.countries.find(
                                    (c) => c.code === o.country,
                                  )?.label ?? o.country}
                                </th>
                                <td>{o.period}</td>
                                <td>{formatValue(o.value, unit)}</td>
                                <td>
                                  {o.value == null
                                    ? "Missing observation"
                                    : o.status || "Observed"}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  </>
                ) : (
                  !error && (
                    <div className="chart-placeholder" role="status">
                      <LoaderCircle className="spin" size={18} /> Loading
                      observed data…
                    </div>
                  )
                )}
              </section>
              {page === "Compare" && (
                <section className="comparison-panel">
                  <h2>Compare the selected countries</h2>
                  <p className="muted">
                    Summary statistics use observed values within your
                    selection. Select additional countries above.
                  </p>
                  {comparison ? (
                    <>
                      {comparison.warnings.map((warning, i) => (
                        <p className="notice" key={i}>
                          {warning}
                        </p>
                      ))}
                      {comparison.comparison.difference != null && (
                        <p className="comparison-callout">
                          Difference at the shared period{" "}
                          {comparison.comparison.period}:{" "}
                          <strong>
                            {formatValue(
                              comparison.comparison.difference,
                              comparison.comparison.unit ?? unit,
                            )}
                          </strong>{" "}
                          <span>· first country minus second country</span>
                        </p>
                      )}
                      <div className="table-scroll">
                        <table>
                          <caption>
                            {indicator.label} · {unit}
                          </caption>
                          <thead>
                            <tr>
                              <th>Country</th>
                              <th>Observations</th>
                              <th>Mean</th>
                              <th>Minimum</th>
                              <th>Maximum</th>
                              <th>Latest</th>
                            </tr>
                          </thead>
                          <tbody>
                            {comparison.summary.map((s) => (
                              <tr key={s.country}>
                                <th scope="row">
                                  {catalog.countries.find(
                                    (c) => c.code === s.country,
                                  )?.label ?? s.country}
                                </th>
                                <td>{s.n}</td>
                                <td>{formatValue(s.mean, unit)}</td>
                                <td>{formatValue(s.min, unit)}</td>
                                <td>{formatValue(s.max, unit)}</td>
                                <td>
                                  {formatValue(s.latest, unit)}
                                  <small>{s.latest_period}</small>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  ) : (
                    <p role="status">Preparing comparison…</p>
                  )}
                </section>
              )}
              <div className="methodology-note">
                <Info size={15} />
                <p>
                  Periods reflect observed data, not publication dates. Annual
                  World Bank and monthly ECB data have different coverage.{" "}
                  <button onClick={() => navigate("About")}>
                    Read our methodology <ArrowRight size={12} />
                  </button>
                </p>
              </div>
            </>
          ) : (
            <section className="about-panel">
              <h2>Public data, visible provenance.</h2>
              <p>
                MacroLens helps you explore a focused set of economic indicators
                for France, Germany, the United States, the United Kingdom, and
                Tunisia. Every result keeps its original source, observation
                period, units, and retrieval time.
              </p>
              <h3>Reading the numbers</h3>
              <p>
                “As published” preserves the provider’s measurement. GDP growth,
                CPI inflation, unemployment and export shares are rates, so a
                change between rate observations is measured in percentage
                points. A base-100 index sets the selected observation to 100
                and rescales other values; it does not change the original
                series.
              </p>
              <p>
                Missing observations remain gaps. Comparisons use shared
                observed periods and do not interpolate missing data. Summary
                statistics describe available observations and can cover
                different periods by country.
              </p>
              <h3>Snapshots and refresh</h3>
              <p>
                Bundled, verified snapshots load first. MacroLens then attempts
                to refresh from the original provider. If a provider cannot be
                reached, the source inspector identifies snapshot fallback and
                shows the retrieval time. A recent retrieval does not imply a
                recent observation.
              </p>
              <h3>Research assistant</h3>
              <p>
                Ask uses your selected indicator, countries, periods and
                transformation. Numerical answers link to executed tool
                evidence. Guided fallback is identified explicitly when AI is
                unavailable. Generated charts only change your workspace after
                you choose “Open in Explore”.
              </p>
              <h3>Indicator catalog</h3>
              <div className="catalog-list">
                {catalog.indicators.map((i) => (
                  <div key={i.id}>
                    <h4>{i.label}</h4>
                    <p>{i.definition}</p>
                    <span>
                      {i.source} · {i.source_code} ·{" "}
                      {i.frequency === "M" ? "Monthly" : "Annual"} · {i.unit}
                    </span>
                    <button
                      className="text-button"
                      onClick={() => {
                        chooseIndicator(i);
                        navigate("Explore");
                      }}
                    >
                      Explore indicator <ArrowRight size={13} />
                    </button>
                  </div>
                ))}
              </div>
              <p className="small muted">
                Public statistical data can be revised, estimated or incomplete.
                MacroLens supports exploration and source inspection; it does
                not establish causal explanations.
              </p>
            </section>
          )}
          <footer className="footer">
            <span>MacroLens</span>
            <span>Built on public data. Grounded in sources.</span>
            <button onClick={() => navigate("About")}>
              Sources & methodology <ArrowUpRight size={12} />
            </button>
          </footer>
        </main>
        <div className="desktop-assistant">
          <Assistant {...assistantProps} />
        </div>
      </div>
      <dialog
        ref={drawer}
        className="assistant-drawer"
        onCancel={() => setAssistantOpen(false)}
        onClick={(e) => {
          if (e.target === e.currentTarget) setAssistantOpen(false);
        }}
      >
        {assistantOpen && <Assistant {...assistantProps} />}
      </dialog>
      {inspector && (
        <SourceInspector
          series={series}
          evidence={inspector.evidence}
          close={() => setInspector(null)}
        />
      )}
    </>
  );
}
