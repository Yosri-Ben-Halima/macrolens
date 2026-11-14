// PROTOTYPE, throwaway. Three variants of how an agent-driven view change looks, switchable via ?variant=A|B|C
// on the existing app. Answers are scripted (no model call); the view changes are real.
import { useEffect, useRef, useState } from "react";
import { ArrowRight, BookOpen, Check, LoaderCircle, MessageCircle, RotateCcw, Sparkles, TriangleAlert } from "lucide-react";
import type { Selection } from "./types";
import "./PROTOTYPE-ViewChange.css";

type Variant = "A" | "B" | "C";
type Step = { label: string; kind: "question" | "view" | "sources" };
type Change = { label: string; before?: string; after: string };
type Scenario = {
  id: string; tab: string; question: string;
  drive?: { selection: Selection; type: "line" | "bar"; changes: Change[] };
  omitted?: { text: string; alternative: string };
  offer?: { selection: Selection; type: "line" | "bar"; label: string };
  answer: string[];
  steps: Step[];
  stale?: boolean;
};

const SCENARIOS: Scenario[] = [
  {
    id: "drive", tab: "Drive + analyse",
    question: "Show unemployment for France and Germany since 2010 as bars and tell me who did better.",
    drive: {
      selection: { indicator_id: "unemployment", countries: ["FRA", "DEU"], start_period: "2010", end_period: "2024", transform: "level" }, type: "bar",
      changes: [{ label: "Variable", before: "GDP growth", after: "+ Unemployment (focused)" }, { label: "Countries", before: "France", after: "France, Germany" }, { label: "Years", before: "1960–2025", after: "2010–2024" }, { label: "Chart", before: "Line", after: "Bars" }],
    },
    answer: [
      "Germany did better. Its unemployment fell from **7.04%** in 2010 to **3.4%** in 2024, while France's went from **9.28%** to **7.4%**.",
      "France's rate peaked at **10.35%** in 2015 before falling, so most of its improvement came after 2015; Germany's fell almost every year.",
    ],
    steps: [{ label: "Why did Germany's unemployment fall?", kind: "question" }, { label: "Add Spain", kind: "view" }, { label: "Open sources for this chart", kind: "sources" }],
  },
  {
    id: "partial", tab: "Partly refused",
    question: "Show HICP inflation for France and Tunisia for 2024.",
    drive: {
      selection: { indicator_id: "hicp_annual_rate", countries: ["FRA"], start_period: "2024-01", end_period: "2024-12", transform: "level" }, type: "line",
      changes: [{ label: "Variable", before: "GDP growth", after: "+ HICP inflation (focused)" }, { label: "Countries", before: "France", after: "France" }, { label: "Years", before: "1960–2025", after: "2024" }],
    },
    omitted: { text: "Tunisia was left out: HICP covers only 27 European countries.", alternative: "Show consumer price inflation for both" },
    answer: ["France's HICP inflation eased from **3.4%** in January 2024 to **1.8%** in December, with a low of **1.4%** in September."],
    steps: [{ label: "Show consumer price inflation for France and Tunisia", kind: "view" }, { label: "Why did French inflation ease in 2024?", kind: "question" }],
  },
  {
    id: "offer", tab: "Not asked to drive",
    question: "What was France's worst year for GDP growth?",
    offer: { selection: { indicator_id: "gdp_growth", countries: ["FRA"], start_period: "2015", end_period: "2025", transform: "level" }, type: "bar", label: "Show 2015–2025 as bars" },
    answer: ["France's worst year was 2020, when GDP growth fell to **-7.44%**. That is the lowest value since the series starts in 1961."],
    steps: [{ label: "Compare with Germany", kind: "view" }, { label: "What happened in 2021?", kind: "question" }, { label: "Open sources for this chart", kind: "sources" }],
  },
  {
    id: "stale", tab: "You changed the view",
    question: "Show unemployment for France and Germany since 2010 as bars and tell me who did better.",
    stale: true,
    answer: ["Germany did better. Its unemployment fell from **7.04%** in 2010 to **3.4%** in 2024, while France's went from **9.28%** to **7.4%**."],
    steps: [],
  },
];

type Phase = "idle" | "acting" | "writing" | "done";
type Props = { variant: Variant; apply: (selection: Selection, type: "line" | "bar") => void; current: Selection };

function rich(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/).map((part, i) => part.startsWith("**") ? <strong key={i} className="proto-fig">{part.slice(2, -2)}</strong> : <span key={i}>{part}</span>);
}

export function ViewChangePrototype({ variant, apply, current }: Props) {
  const [scenarioId, setScenarioId] = useState(() => new URLSearchParams(location.search).get("scenario") ?? "drive");
  const scenario = SCENARIOS.find(item => item.id === scenarioId) ?? SCENARIOS[0];
  const [phase, setPhase] = useState<Phase>("idle");
  const [shown, setShown] = useState(0);
  const [undo, setUndo] = useState<{ selection: Selection } | null>(null);
  const [undone, setUndone] = useState(false);
  const [clicked, setClicked] = useState("");
  const timers = useRef<number[]>([]);
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  useEffect(() => clear, []);

  function reset() { clear(); setPhase("idle"); setShown(0); setUndo(null); setUndone(false); setClicked(""); }
  function run() {
    reset();
    const before = current;
    setPhase("acting");
    timers.current.push(window.setTimeout(() => {
      if (scenario.drive) { apply(scenario.drive.selection, scenario.drive.type); setUndo({ selection: before }); }
      setPhase("writing");
      scenario.answer.forEach((_, i) => timers.current.push(window.setTimeout(() => setShown(i + 1), 500 * (i + 1))));
      timers.current.push(window.setTimeout(() => setPhase("done"), 500 * (scenario.answer.length + 1)));
    }, 900));
  }
  function doUndo() { if (undo) { apply(undo.selection, "line"); setUndone(true); setUndo(null); } }
  function choose(id: string) { reset(); setScenarioId(id); const url = new URL(location.href); url.searchParams.set("scenario", id); history.replaceState(null, "", url); }
  function pick(step: Step) { setClicked(step.label); }

  const drove = !!scenario.drive && phase !== "idle" && phase !== "acting";
  const notice = undo && !undone ? "Ask changed the view" : undone ? "View restored" : "";

  const changeList = scenario.drive?.changes ?? [];
  const actionCard = drove && <div className={`proto-receipt proto-receipt-${variant}`} role="status">
    <div className="proto-receipt-head"><Sparkles size={14} /> {undone ? "View restored to how it was" : "Changed the view"}{!undone && undo && <button className="proto-undo" onClick={doUndo}><RotateCcw size={13} /> Undo</button>}</div>
    {variant === "A" && !undone && <ul>{changeList.map(change => <li key={change.label}><span>{change.label}</span> {change.after}</li>)}</ul>}
  </div>;

  const omitted = scenario.omitted && phase !== "idle" && phase !== "acting" && <div className="proto-omitted"><TriangleAlert size={14} /> <span>{scenario.omitted.text}</span><button className="proto-step" onClick={() => pick({ label: scenario.omitted!.alternative, kind: "view" })}>{scenario.omitted.alternative} <ArrowRight size={12} /></button></div>;

  const stepIcon = (kind: Step["kind"]) => kind === "question" ? <MessageCircle size={12} /> : kind === "sources" ? <BookOpen size={12} /> : <ArrowRight size={12} />;
  const steps = phase === "done" && scenario.steps.length > 0 && (
    variant === "A" ? <div className="proto-steps-chips">{scenario.steps.map(step => <button key={step.label} className="proto-step" onClick={() => pick(step)}>{stepIcon(step.kind)} {step.label}</button>)}</div>
    : variant === "B" ? <div className="proto-steps-list"><span>Next</span>{scenario.steps.map(step => <button key={step.label} onClick={() => pick(step)}>{stepIcon(step.kind)} {step.label}</button>)}</div>
    : <p className="proto-steps-inline">You could also {scenario.steps.map((step, i) => <span key={step.label}><button className="proto-link" onClick={() => pick(step)}>{step.label.charAt(0).toLowerCase() + step.label.slice(1)}</button>{i < scenario.steps.length - 2 ? ", " : i === scenario.steps.length - 2 ? " or " : "."}</span>)}</p>);

  return <>
    {(variant === "B" || variant === "C") && drove && <div className={`proto-workspace-notice proto-notice-${variant}`} role="status">
      {variant === "B" && <><Sparkles size={15} /> <strong>{notice}</strong>{!undone && <span className="proto-notice-sub">{changeList.map(change => change.after.replace(" (focused)", "")).join(" · ")}</span>}{undo && !undone && <button className="proto-undo" onClick={doUndo}><RotateCcw size={13} /> Undo</button>}</>}
      {variant === "C" && <><span className="proto-diff-title"><Sparkles size={14} /> {undone ? "Restored" : "Set by Ask"}</span>{!undone && changeList.map(change => <span key={change.label} className="proto-diff"><em>{change.label}</em>{change.before && <s>{change.before}</s>}<b>{change.after}</b></span>)}{undo && !undone && <button className="proto-undo" onClick={doUndo}><RotateCcw size={13} /> Undo all</button>}</>}
    </div>}

    <aside className="proto-panel" aria-label="Ask (prototype)">
      <header><strong>Ask MacroLens</strong><span className="proto-badge">Prototype · variant {variant}</span></header>
      <div className="proto-thread">
        <div className="proto-user">{scenario.question}</div>
        {phase === "acting" && <div className="proto-progress"><LoaderCircle size={14} className="spin" /> {scenario.drive ? "Changing the view…" : "Analysing…"}</div>}
        {scenario.stale && phase !== "idle" && phase !== "acting" && <div className="proto-omitted"><TriangleAlert size={14} /> <span>You changed the view while this answer was being written, so Ask did not change it. The answer below is about <strong>unemployment · France, Germany · 2010–2024</strong>.</span></div>}
        {phase !== "idle" && phase !== "acting" && <article className="proto-answer">
          {variant === "A" && actionCard}
          {omitted}
          {scenario.answer.slice(0, shown).map((text, i) => <p key={i}>{rich(text)} <span className="proto-cite">E1</span></p>)}
          {phase === "writing" && <p className="proto-typing"><LoaderCircle size={13} className="spin" /> Writing…</p>}
          {variant !== "A" && drove && variant === "B" && <p className="proto-mini"><Check size={12} /> View changed · see the top of the page</p>}
          {variant === "C" && drove && <p className="proto-mini"><Check size={12} /> {undone ? "View restored" : "View changed"}</p>}
          {scenario.offer && phase === "done" && <button className="proto-offer" onClick={() => { apply(scenario.offer!.selection, scenario.offer!.type); setUndo({ selection: current }); setUndone(false); }}><Sparkles size={13} /> {scenario.offer.label}</button>}
          {steps}
          {clicked && <p className="proto-clicked">Clicked: “{clicked}”. In the real app this would {scenario.steps.find(step => step.label === clicked)?.kind === "question" ? "send that question" : "run that view change (with Undo)"}.</p>}
        </article>}
      </div>
    </aside>

    <div className="proto-bar" role="toolbar" aria-label="Prototype controls">
      <span className="proto-bar-title">Prototype</span>
      {(["A", "B", "C"] as Variant[]).map(item => <a key={item} className={item === variant ? "on" : ""} href={`?variant=${item}&scenario=${scenario.id}`}>{item === "A" ? "A · In the chat" : item === "B" ? "B · Page banner" : "C · Change strip"}</a>)}
      <span className="proto-sep" />
      {SCENARIOS.map(item => <button key={item.id} className={item.id === scenario.id ? "on" : ""} onClick={() => choose(item.id)}>{item.tab}</button>)}
      <span className="proto-sep" />
      <button className="proto-run" onClick={run}>Send question</button>
    </div>
  </>;
}
