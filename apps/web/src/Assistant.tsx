import {
  lazy,
  Suspense,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  Globe2,
  Info,
  LoaderCircle,
  MessageCircle,
  PanelRightClose,
  Pencil,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  TriangleAlert,
  X,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import { api } from "./api";
import type { AskStreamEvent } from "./api";
import type {
  AskResult,
  Capabilities,
  Catalog,
  ChatMessage,
  Evidence,
  Selection,
  Series,
} from "./types";
import { safeUrl, transformLabels } from "./types";
import type { AppState } from "./app-state";
import type { ActionOutcome, ViewChange } from "./agent-actions";
import "./ask-panel.css";
const Chart = lazy(() => import("./Chart"));
const VegaChart = lazy(() => import("./VegaChart"));
export interface AssistantProps {
  available?: boolean;
  appState?: AppState;
  catalog: Catalog;
  selection: Selection;
  revision: number;
  capabilities: Capabilities | null;
  openChart: (selection: Selection, type: "line" | "bar") => void;
  inspect: (evidence: Evidence) => void;
  close: () => void;
  /** Counts the user's own view changes; Ask's change is cancelled if it moved after the question was sent. */
  viewVersion?: number;
  onAppAction?: (change: ViewChange, sentVersion: number) => ActionOutcome;
  canUndo?: boolean;
  onUndo?: () => void;
  /** Collapses the desktop panel; the drawer on small screens keeps its own close button. */
  onHide?: () => void;
  /** Opens Explore on its Variables picker, to change what Ask is looking at. */
  onChangeContext?: () => void;
}
interface Activity {
  id: string;
  kind: "status" | "tool";
  name?: string;
  message: string;
  state: "running" | "complete" | "failed" | "stopped";
  /** Browser-measured: when the step started, and how long it took. */
  startedAt?: number;
  ms?: number;
}
interface Turn {
  id: number;
  question: string;
  markdown: string;
  result: AskResult | null;
  activities: Activity[];
  busy: boolean;
  stopped: boolean;
  error: string;
  retryAt?: number;
  viewChange?: { change: ViewChange; outcome: ActionOutcome | "undone" };
}
// Steps say what Ask is doing, never which tool it called.
const toolLabels: Record<string, string> = {
  find_indicators: "Searching the catalog",
  get_indicator_catalog: "Searching the catalog",
  resolve_countries: "Finding countries",
  get_series: "Fetching data",
  analyze_series: "Analysing the data",
  compute_summary: "Summarizing",
  compare_countries: "Comparing countries",
  find_publications: "Checking official reports",
  create_chart: "Building a chart",
  make_chart: "Building a chart",
  change_view: "Updating your view",
  compose_answer: "Writing the answer",
};
// The server's status phases, in the same plain words; an unknown phase keeps the server's message.
const phaseLabels: Record<string, string> = {
  checking_context: "Reading your question",
  waiting_model: "Thinking",
  retrying_model: "Waiting for the AI provider",
  checking_answer: "Checking the answer",
};

const stepLabel = (activity: Activity) =>
  activity.kind === "status" ? phaseLabels[activity.name ?? ""] ?? activity.message : toolLabels[activity.name ?? ""] ?? "Working";
const rank = { complete: 0, failed: 1, stopped: 2, running: 3 } as const;
interface Step { label: string; state: Activity["state"]; ms?: number }
/** One line per distinct step, in first-seen order: the agent repeats "Thinking" between tools, and
 *  calls the server rejected (the agent recovers from them) are hidden unless the request failed. */
function reasoningSteps(turn: Turn): Step[] {
  const steps: Step[] = [];
  let current: Step | undefined;
  for (const activity of turn.activities) {
    if (activity.name === "unregistered_tool" || (activity.state === "failed" && !turn.error)) continue;
    const label = stepLabel(activity);
    let step = steps.find((item) => item.label === label);
    if (!step) steps.push(step = { label, state: activity.state });
    else if (rank[activity.state] > rank[step.state]) step.state = activity.state;
    if (activity.ms !== undefined) step.ms = (step.ms ?? 0) + activity.ms;
    current = step;
  }
  // Status events arrive already "complete"; while answering, the latest step is the one in progress.
  if (turn.busy && current) current.state = "running";
  return steps;
}
const reasoningLabel = (turn: Turn, count: number) =>
  turn.busy ? `Reasoning · step ${count}` : `Reasoning · ${count} ${count === 1 ? "step" : "steps"}`;

export default function Assistant({
  available = true,
  appState,
  catalog,
  selection,
  revision,
  capabilities,
  openChart,
  inspect,
  close,
  viewVersion = 0,
  onAppAction,
  canUndo = false,
  onUndo,
  onHide,
  onChangeContext,
}: AssistantProps) {
  // With no AI provider every question gets the same "not configured" reply, so do not invite one.
  const aiOff = capabilities?.agent_mode === "disabled";
  const messageId = useId();
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [activityOpen, setActivityOpen] = useState<Record<number, boolean>>({});
  const [showJump, setShowJump] = useState(false);
  const [now, setNow] = useState(Date.now);
  const waitingToRetry = turns.some((turn) => (turn.retryAt ?? 0) > now);
  useEffect(() => {
    if (!waitingToRetry) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [waitingToRetry]);
  const bodyRef = useRef<HTMLDivElement>(null);
  const nearBottom = useRef(true);
  const counter = useRef(0);
  const request = useRef<{
    controller: AbortController;
    turnId: number;
    stop: () => void;
    context: string;
  } | null>(null);
  // Set while Ask's own view change settles, so the focus change it causes does not stop its answer.
  const agentMoving = useRef(0);
  // Events arrive in a closure created when the question was sent; always call App's latest handler.
  const appAction = useRef(onAppAction);
  appAction.current = onAppAction;
  // Revisions can change when Explore refocuses the same selection. Panning a chart only moves the visible period, so it never stops an answer.
  const contextKey = JSON.stringify([
    selection.indicator_id, selection.countries, selection.transform, selection.base_period,
  ]);
  const activeContext = useRef(contextKey);
  useLayoutEffect(() => {
    activeContext.current = contextKey;
    if (request.current && Date.now() < agentMoving.current) {
      request.current.context = contextKey;
      return;
    }
    // Stop the old request while retaining its displayed partial and the draft.
    request.current?.stop();
  }, [contextKey, available]);
  useLayoutEffect(() => {
    if (nearBottom.current && bodyRef.current)
      bodyRef.current.scrollTop = bodyRef.current.scrollHeight;
  }, [turns]);
  useEffect(
    () => () => {
      request.current?.controller.abort();
    },
    [],
  );
  const loading = turns.some((turn) => turn.busy);
  const lastActionTurn = [...turns].reverse().find((turn) => turn.viewChange?.outcome === "applied")?.id;
  const indicator = catalog.indicators.find(
    (item) => item.id === selection.indicator_id,
  )!;
  const countryNames = selection.countries
    .map(
      (code) =>
        catalog.countries.find((country) => country.code === code)?.label ??
        code,
    )
    .join(", ");
  function patch(id: number, update: (turn: Turn) => Turn) {
    setTurns((previous) =>
      previous.map((turn) => (turn.id === id ? update(turn) : turn)),
    );
  }
  async function ask(text: string) {
    if (!available || !text.trim() || request.current) return;
    const question = text.trim();
    const turnId = ++counter.current;
    const controller = new AbortController();
    const sentVersion = viewVersion;
    let agentActed = false;
    let finalAnswer: AskResult | undefined;
    const valid = () =>
      !controller.signal.aborted &&
      request.current?.turnId === turnId &&
      activeContext.current === request.current.context;
    function finalize() {
      if (!valid() || !finalAnswer) return;
      const completed = finalAnswer;
      patch(turnId, (turn) => ({
        ...turn,
        busy: false,
        markdown: completed.answer_markdown,
        result: completed,
        retryAt: completed.retry_after_seconds ? Date.now() + completed.retry_after_seconds * 1000 : undefined,
        activities: turn.activities.some((activity) => activity.kind === "tool")
          ? turn.activities
          : [
              ...turn.activities,
              ...completed.tool_trace.map((tool, index) => ({
                id: `final-${index}`,
                kind: "tool" as const,
                name: tool.name,
                message: tool.ok ? "Completed" : "Not completed",
                state: tool.ok ? ("complete" as const) : ("failed" as const),
              })),
            ],
      }));
      request.current = null;
    }
    function receiveResult(answer: AskResult) {
      if (!valid()) return;
      if (answer.context_revision !== revision && !agentActed) {
        patch(turnId, (turn) => ({
          ...turn,
          busy: false,
          error:
            "The response context changed. Retry with the current selection.",
        }));
        request.current = null;
        return;
      }
      finalAnswer = answer;
      setNow(Date.now());
      finalize();
    }
    function stop() {
      if (controller.signal.aborted || request.current?.turnId !== turnId) return;
      controller.abort();
      patch(turnId, (turn) => ({
        ...turn,
        busy: false,
        stopped: true,
        activities: turn.activities.map((activity) =>
          activity.state === "running"
            ? { ...activity, state: "stopped", message: "Stopped" }
            : activity,
        ),
      }));
      request.current = null;
    }
    request.current = { controller, turnId, stop, context: contextKey };
    nearBottom.current = true;
    setMessage("");
    setTurns((previous) => [
      ...previous,
      {
        id: turnId,
        question,
        markdown: "",
        result: null,
        activities: [],
        busy: true,
        stopped: false,
        error: "",
      },
    ]);
    const conversation: ChatMessage[] = turns
      .filter((turn) => turn.result)
      .flatMap((turn) => [
        {
          role: "user" as const,
          content: turn.question,
          ...(turn.result!.request_context
            ? { context: turn.result!.request_context }
            : {}),
        },
        {
          role: "assistant" as const,
          content: turn.result!.answer_markdown.slice(0, 4000),
          ...(turn.result!.resolved_context
            ? { context: turn.result!.resolved_context }
            : {}),
        },
      ])
      .slice(-6);
    function onEvent(event: AskStreamEvent) {
      if (!valid()) return;
      if (event.event === "answer_delta") {
        patch(turnId, (turn) => ({
          ...turn, markdown: turn.markdown + event.data.delta,
        }));
        return;
      }
      if (event.event === "result") {
        receiveResult(event.data);
        return;
      }
      if (event.event === "app_action") {
        const change = event.data;
        agentMoving.current = Date.now() + 2500;
        const outcome = appAction.current ? appAction.current(change, sentVersion) : "stale";
        if (outcome === "applied") agentActed = true;
        patch(turnId, (turn) => ({ ...turn, viewChange: { change, outcome } }));
        return;
      }
      if (event.event === "status")
        patch(turnId, (turn) => ({
          ...turn,
          activities: [
            ...turn.activities,
            {
              id: `status-${turn.activities.length}`,
              kind: "status",
              ...(event.data.phase ? { name: event.data.phase } : {}),
              message: event.data.message,
              state: "complete",
            },
          ],
        }));
      if (event.event === "tool_start")
        patch(turnId, (turn) => ({
          ...turn,
          activities: [
            ...turn.activities,
            {
              id: event.data.call_id,
              kind: "tool",
              name: event.data.name,
              message: "Running",
              state: "running",
              startedAt: Date.now(),
            },
          ],
        }));
      if (event.event === "tool_result")
        patch(turnId, (turn) => {
          const started = turn.activities.find((step) => step.id === event.data.call_id)?.startedAt;
          const activity: Activity = {
            id: event.data.call_id,
            ...(started === undefined ? {} : { startedAt: started, ms: Date.now() - started }),
            kind: "tool",
            name: event.data.name,
            message: event.data.ok ? "Completed" : "Not completed",
            state: event.data.ok ? "complete" : "failed",
          };
          return {
            ...turn,
            activities: turn.activities.some((step) => step.id === activity.id)
              ? turn.activities.map((step) =>
                  step.id === activity.id ? activity : step,
                )
              : [...turn.activities, activity],
          };
        });
    }
    try {
      const answer = await api.streamAsk(
        question,
        selection,
        revision,
        onEvent,
        controller.signal,
        conversation,
        appState,
      );
      if (!finalAnswer) receiveResult(answer);
    } catch (error) {
      if (!valid()) return;
      patch(turnId, (turn) => ({
        ...turn,
        busy: false,
        error:
          error instanceof Error
            ? error.message
            : "The answer could not finish. Retry the question.",
        activities: turn.activities.map((activity) =>
          activity.state === "running"
            ? { ...activity, state: "failed", message: "Interrupted" }
            : activity,
        ),
      }));
      request.current = null;
    }
  }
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
        {onHide && <button className="icon-button assistant-hide" onClick={onHide} aria-label="Hide Ask" data-tip="Hide Ask"><PanelRightClose size={18} /></button>}
        <button
          className="icon-button mobile-close"
          onClick={close}
          aria-label="Close assistant"
        >
          <X size={20} />
        </button>
      </div>
      <div className="ask-context" aria-label="Analysis context">
        <span className="ask-chip" title={countryNames}><Globe2 size={12} /><span>{countryNames}</span></span>
        <span className="ask-chip" title={indicator.label}>{indicator.label} · {transformLabels[selection.transform] ?? selection.transform}</span>
        <span className="ask-chip">
          {selection.start_period || selection.end_period ? `${selection.start_period ?? "Earliest"} – ${selection.end_period ?? "Latest"}` : "All years"}
          {selection.base_period ? ` · base ${selection.base_period}` : ""}
        </span>
        {onChangeContext && <button type="button" className="ask-change" onClick={onChangeContext}><Pencil size={12} /> Change</button>}
      </div>
      <div
        className="assistant-body"
        ref={bodyRef}
        onScroll={() => {
          const body = bodyRef.current;
          if (body) {
            nearBottom.current =
              body.scrollHeight - body.scrollTop - body.clientHeight < 80;
            setShowJump(!nearBottom.current);
          }
        }}
      >
        {!available && (
          <p className="assistant-mode assistant-unavailable" role="status">
            Choose countries covered by a selected variable to continue asking.
          </p>
        )}
        {!turns.length && (
          <div className="assistant-welcome">
            <div className="assistant-intro">
              <h3>Hi, I’m MacroLens.</h3>
              <p>{aiOff ? "AI answers are turned off on this server." : "Ask about the data above, or start with one of these."}</p>
            </div>
            {!aiOff && <div className="suggestions">
              <button
                onClick={() =>
                  void ask(
                    `Summarize ${indicator.label} for ${countryNames} using the selected period.`,
                  )
                }
                disabled={loading || !available}
              >
                Summarize this trend <ArrowRight size={14} />
              </button>
              <button
                onClick={() =>
                  void ask(
                    `Explain the latest available ${indicator.label} observation and its source for ${countryNames}.`,
                  )
                }
                disabled={loading || !available}
              >
                Explain the latest observation <ArrowRight size={14} />
              </button>
              <button
                onClick={() =>
                  void ask(
                    `Create a line chart of ${indicator.label} for ${countryNames} using the current selection.`,
                  )
                }
                disabled={loading || !available}
              >
                Build a chart from this selection <Plus size={14} />
              </button>
            </div>}
            {capabilities && capabilities.agent_mode !== "live" && (
              <p className="assistant-mode">
                <Info size={13} />
                {capabilities.agent_mode === "fixture"
                  ? "Test fixture mode · deterministic responses"
                  : "Explore still shows every series, country and source."}
              </p>
            )}
          </div>
        )}
        <div
          className="chat-timeline"
          role="log"
          aria-label="Assistant conversation"
          aria-live="polite"
          aria-relevant="additions"
        >
          {turns.map((turn, index) => {
            const result = turn.result;
            const evidenceSeries = result?.evidence
              .filter((evidence) =>
                result.chart_spec?.evidence_ids.includes(evidence.evidence_id),
              )
              .map((evidence) => evidence.data.series ?? evidence.data)
              .find((data) => data.indicator && data.observations) as
              | Series
              | undefined;
            let markdown = turn.markdown;
            for (const evidence of result?.evidence ?? [])
              markdown = markdown
                .split(`[${evidence.evidence_id}]`)
                .join(
                  `[${evidence.evidence_id}](#evidence-${evidence.evidence_id})`,
                );
            const interrupted = [...turn.activities].reverse().find((activity) => activity.state === "stopped" || activity.state === "failed");
            const stoppedWhile = interrupted ? `Stopped while ${stepLabel(interrupted).toLowerCase()}` : "Stopped";
            const steps = reasoningSteps(turn);
            const hasCard = steps.length > 0 || !!markdown || !!result || !!turn.viewChange || turn.stopped || !!turn.error;
            const older = index < turns.length - 1;
            const content = (
              <>
                {hasCard && (
                  <div className="answer-card">
                    {steps.length > 0 && (
                      <details
                        className="tool-trace live-activity"
                        open={activityOpen[turn.id] ?? turn.busy}
                      >
                        <summary onClick={(event) => {
                          event.preventDefault();
                          setActivityOpen((previous) => ({
                            ...previous,
                            [turn.id]: !(previous[turn.id] ?? turn.busy),
                          }));
                        }}>
                          {reasoningLabel(turn, steps.length)}
                        </summary>
                        <ol>
                          {steps.map((step) => (
                            <li
                              key={step.label}
                              className={`activity-${step.state}`}
                            >
                              {step.state === "running" ? (
                                <LoaderCircle size={12} className="spin" />
                              ) : step.state === "failed" || step.state === "stopped" ? (
                                <Info size={12} />
                              ) : (
                                <Check size={12} />
                              )}
                              <span>{step.label}</span>
                              {/* Sub-second steps are local lookups; their time is noise. */}
                              {step.ms !== undefined && step.ms >= 500 && <time>{(step.ms / 1000).toFixed(1)}s</time>}
                            </li>
                          ))}
                        </ol>
                      </details>
                    )}
                    {(markdown || result) && (
                      <article
                        className={`answer${turn.busy ? " answer-streaming" : ""}`}
                        aria-busy={turn.busy}
                      >
                        <span className="answer-label">
                          <Sparkles size={12} />
                          {result?.fallback
                            ? capabilities?.agent_mode === "fixture" ? "Fixture response" : "AI unavailable"
                            : capabilities?.agent_mode === "fixture"
                              ? "Fixture response"
                              : turn.busy
                                ? "Live answer"
                                : turn.stopped
                                  ? "Partial answer"
                                  : "Data-backed answer"}
                        </span>
                        <div className="markdown" aria-live="off">
                          <ReactMarkdown
                            components={{
                              a: ({ href, children }) =>
                                href?.startsWith("#evidence-") ? (
                                  <button
                                    className="citation"
                                    onClick={() => {
                                      const evidence = result?.evidence.find(
                                        (item) =>
                                          `#evidence-${item.evidence_id}` === href,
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
                        {!!result?.warnings.length && (result.fallback ? result.warnings.filter(warning => !result.answer_markdown.includes(warning)).map((warning, index) => (
                          <p className="small notice" key={index}>{warning}</p>
                        )) : <details className="answer-data-notes"><summary>Data notes · {result.warnings.length}</summary>{result.warnings.map((warning, index) => <p className="small notice" key={index}>{warning}</p>)}</details>)}
                        {!!result?.evidence.length && (
                          <div className="evidence-links">
                            {result.evidence.map((evidence) => (
                              <button
                                key={evidence.evidence_id}
                                className="citation"
                                onClick={() => inspect(evidence)}
                              >
                                <BookOpen size={12} />
                                {evidence.evidence_id} · Inspect source
                              </button>
                            ))}
                          </div>
                        )}
                        {result?.chart_spec && (
                          <div className="generated-chart">
                            {evidenceSeries && (
                              <Suspense fallback={<p>Preparing chart…</p>}>
                                <Chart
                                  series={evidenceSeries}
                                  catalog={catalog}
                                  type={result.chart_spec.type}
                                  compact
                                />
                              </Suspense>
                            )}
                            <button
                              className="primary-button"
                              onClick={() =>
                                openChart(
                                  result.chart_spec!,
                                  result.chart_spec!.type,
                                )
                              }
                            >
                              Open in Explore <ArrowUpRight size={14} />
                            </button>
                          </div>
                        )}
                        {result?.charts?.map((chart) => (
                          <Suspense key={chart.chart_id} fallback={<p>Preparing chart…</p>}>
                            <VegaChart chart={chart} />
                          </Suspense>
                        ))}
                        {result && (
                          <p className="stream-request-id">
                            Request {result.request_id}
                          </p>
                        )}
                        {result?.fallback && capabilities?.agent_mode === "live" && (
                          <button
                            className="retry-pill"
                            disabled={loading || !available || (turn.retryAt ?? 0) > now}
                            onClick={() => void ask(turn.question)}
                          >
                            {(turn.retryAt ?? 0) > now
                              ? `Retry in ${Math.ceil((turn.retryAt! - now) / 1000)}s`
                              : "Retry question"}
                          </button>
                        )}
                      </article>
                    )}
                    {turn.viewChange && (
                      <div className={`view-receipt view-receipt-${turn.viewChange.outcome}`} role="status">
                        {turn.viewChange.outcome === "stale" ? (
                          <p className="view-receipt-note"><TriangleAlert size={14} /> You changed the view while this answer was being written, so Ask did not change it.</p>
                        ) : turn.viewChange.outcome === "nothing" ? (
                          <p className="view-receipt-note"><Info size={14} /> There was no change by Ask to undo.</p>
                        ) : (
                          <div className="view-receipt-row">
                            <div>
                              <span className="view-receipt-eyebrow">View changed</span>
                              <p className="view-receipt-head">
                                {turn.viewChange.outcome === "undone" ? "View restored to how it was" : turn.viewChange.change.action.undo ? "Restored the previous view" : "Changed the view"}
                              </p>
                              {turn.viewChange.outcome === "applied" && !turn.viewChange.change.action.undo && (
                                <ul>{turn.viewChange.change.changes.map((item) => <li key={item.label}><span>{item.label}</span> {item.after}</li>)}</ul>
                              )}
                            </div>
                            {turn.viewChange.outcome === "applied" && !turn.viewChange.change.action.undo && canUndo && turn.id === lastActionTurn && (
                              <button className="view-undo" onClick={() => { onUndo?.(); patch(turn.id, (current) => current.viewChange ? { ...current, viewChange: { ...current.viewChange, outcome: "undone" } } : current); }}>
                                <RotateCcw size={13} /> Undo
                              </button>
                            )}
                          </div>
                        )}
                        {!!turn.viewChange.change.omitted.length && turn.viewChange.outcome !== "stale" && (
                          <p className="view-receipt-note"><TriangleAlert size={14} /> {turn.viewChange.change.omitted.join(" ")}</p>
                        )}
                      </div>
                    )}
                    {turn.stopped && (
                      <p className="stream-stopped" role="status">
                        {stoppedWhile}
                      </p>
                    )}
                    {turn.error && (
                      <div className="assistant-error" role="alert">
                        {interrupted && <strong>{stoppedWhile}</strong>}
                        <p>{turn.error}</p>
                        <button
                          className="retry-pill"
                          disabled={loading || !available}
                          onClick={() => void ask(turn.question)}
                        >
                          Retry question
                        </button>
                      </div>
                    )}
                  </div>
                )}
                {!turn.busy && !!result?.next_steps?.length && (
                  <div className="next-steps" aria-label="Suggested next steps">
                    {result.next_steps.map((step) => (
                      <button
                        key={`${step.kind}-${step.label}`}
                        className="next-step"
                        disabled={loading || !available}
                        onClick={() => {
                          if (step.kind === "question") void ask(step.label);
                          else if (step.kind === "sources") {
                            const evidence = result.evidence.find((item) => item.evidence_id === step.evidence_id);
                            if (evidence) inspect(evidence);
                          } else {
                            // A clicked view step is the user's own request: apply it now, with Undo.
                            const change = { action: step.action, omitted: [], changes: step.changes };
                            const outcome = appAction.current ? appAction.current(change, viewVersion) : "stale";
                            patch(turn.id, (current) => ({ ...current, viewChange: { change, outcome } }));
                          }
                        }}
                      >
                        {step.kind === "question" ? <MessageCircle size={12} /> : step.kind === "sources" ? <BookOpen size={12} /> : <ArrowRight size={12} />}
                        {step.label}
                      </button>
                    ))}
                  </div>
                )}
              </>
            );
            return (
              <section
                className={`chat-turn${older ? " chat-turn-older" : ""}`}
                key={turn.id}
                aria-label={`Question: ${turn.question}`}
              >
                {older ? (
                  <details className="turn-collapsed">
                    <summary>{turn.question}</summary>
                    {content}
                  </details>
                ) : (
                  <>
                    <div className="question-bubble">{turn.question}</div>
                    {content}
                  </>
                )}
              </section>
            );
          })}
        </div>
      </div>
      <form
        className="ask-form"
        onSubmit={(event) => {
          event.preventDefault();
          void ask(message);
        }}
      >
        {showJump && (
          <button
            type="button"
            className="jump-latest"
            onClick={() => {
              nearBottom.current = true;
              setShowJump(false);
              if (bodyRef.current)
                bodyRef.current.scrollTop = bodyRef.current.scrollHeight;
            }}
          >
            <ArrowDown size={12} /> Jump to latest
          </button>
        )}
        {loading && (
          <div className="ask-generating" role="status" aria-label="MacroLens is answering">
            <span /><span /><span />
          </div>
        )}
        <label htmlFor={messageId} className="ask-label">Ask about your selection</label>
        <div className="ask-input">
          <textarea
            id={messageId}
            disabled={!available || aiOff}
            placeholder={aiOff ? "AI answers are off on this server" : "What changed, and what does the data show?"}
            value={message}
            maxLength={2000}
            onChange={(event) => setMessage(event.target.value)}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing &&
                event.keyCode !== 229
              ) {
                event.preventDefault();
                void ask(message);
              }
            }}
            rows={3}
          />
          {/* Separate keys: reusing one element would turn Stop into a submit while its click is still being handled. */}
          {loading ? (
            <button
              key="stop"
              className="stop-generation"
              type="button"
              aria-label="Stop generating"
              onClick={() => request.current?.stop()}
            >
              <Square size={12} fill="currentColor" />
            </button>
          ) : (
            <button
              key="send"
              type="submit"
              className="ask-send"
              disabled={!available || aiOff || !message.trim()}
              aria-label="Send question"
            >
              <Send size={16} />
            </button>
          )}
        </div>
        {!aiOff && <p className="ask-hint">
          Enter to send · Shift+Enter for a new line · Check sources before drawing conclusions.
        </p>}
        {capabilities?.agent_mode === "live" && capabilities.model && <p className="ask-model" title="The model answering on this server">
          <span>Model</span>{capabilities.model}{capabilities.provider === "openrouter" && " · OpenRouter"}
        </p>}
      </form>
    </aside>
  );
}
