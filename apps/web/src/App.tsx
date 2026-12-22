import { lazy, Suspense, useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { ArrowRight, Globe2, LoaderCircle, MessageCircle, Moon, Sun } from "lucide-react";
import AskResizer from "./AskResizer";
import { clampAskWidth } from "./ask-width";
import { viewBounds, viewFromSelection, type ChartType, type ExploreView } from "./explore-view";
import { buildAppState } from "./app-state";
import { applyExplore, type ActionOutcome, type ViewChange } from "./agent-actions";
// Styles of the pages loaded on demand: the theme files below override them, so they must come first.
import "./about.css";
import "./ask-panel.css";
import "./exploration-controls.css";
import "./data-foundry.css";
import "./foundry-console.css";
import "./chart-card.css";
import "./explore-workspace.css";
import "./explore-toolbar.css";
import OverviewDashboard from "./OverviewDashboard";
import SourceInspector from "./SourceInspector";
import UpdateNotice from "./UpdateNotice";
import { api } from "./api";
import type { Capabilities, Catalog, Evidence, Overview, Selection } from "./types";
import { initialSelection, isLive, normalizeSelection } from "./types";
import "./polish.css";
import "./foundry-look.css";
import "./monitor.css";

// The Overview paints first; the other pages and Ask (charts, markdown) load beside it.
const loadPages = [() => import("./ExploreWorkspace"), () => import("./DataFoundry"), () => import("./AboutPage")] as const;
const ExploreWorkspace = lazy(loadPages[0]), DataFoundry = lazy(loadPages[1]), AboutPage = lazy(loadPages[2]);
const Assistant = lazy(() => import("./Assistant"));

type Page = "Overview" | "Explore" | "Foundry" | "About";
const pages: Page[] = ["Overview", "Explore", "Foundry", "About"];
const pageLabel = (page: Page) => page === "Foundry" ? "Data Foundry" : page;
function currentPage(): Page {
  const path = location.pathname.split("/")[1];
  return path === "compare" ? "Explore" : pages.find(page => page.toLowerCase() === path) ?? "Overview";
}
const messageOf = (failure: unknown) => failure instanceof Error ? failure.message : "Something went wrong. Please retry.";

export default function App() {
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("macrolens-theme") !== "light");
  const [askHidden, setAskHidden] = useState(() => { try { return localStorage.getItem("macrolens-ask-hidden") === "1"; } catch { return false; } });
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [retry, setRetry] = useState(0);
  const [page, setPage] = useState<Page>(currentPage);
  const [workspaceOpened, setWorkspaceOpened] = useState(() => currentPage() === "Explore");
  const [selection, setSelection] = useState<Selection>(initialSelection);
  const [revision, setRevision] = useState(0);
  const [exploreView, setExploreView] = useState<ExploreView | null>(null);
  const [plotErrors, setPlotErrors] = useState<Record<string, string>>({});
  const reportPlotError = useCallback((variable: string, error: string | null) => setPlotErrors(previous => {
    if ((previous[variable] ?? null) === error) return previous;
    const next = { ...previous };
    if (error) next[variable] = error; else delete next[variable];
    return next;
  }), []);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [overviewError, setOverviewError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [inspector, setInspector] = useState<Evidence | null>(null);
  const [assistantOpen, setAssistantOpen] = useState(false);
  // Ask's view changes: the user's own changes bump viewVersion, which cancels a pending Ask change and its Undo.
  const [viewVersion, setViewVersion] = useState(0);
  const [undoSnapshot, setUndoSnapshot] = useState<{ page: Page; exploreView: ExploreView | null; darkMode: boolean; selection: Selection } | null>(null);
  const [setByAsk, setSetByAsk] = useState<string | null>(null);
  const [sourcesRequest, setSourcesRequest] = useState<string | null>(null);
  const userChanged = useCallback(() => { setViewVersion(value => value + 1); setUndoSnapshot(null); setSetByAsk(null); }, []);
  const drawer = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
    localStorage.setItem("macrolens-theme", darkMode ? "dark" : "light");
  }, [darkMode]);
  // null keeps the stylesheet's default width; a number is the width the user dragged Ask to.
  const [askWidth, setAskWidth] = useState<number | null>(() => { try { const saved = Number(localStorage.getItem("macrolens-ask-width")); return saved > 0 ? clampAskWidth(saved) : null; } catch { return null; } });
  useEffect(() => { try { if (askWidth) localStorage.setItem("macrolens-ask-width", String(askWidth)); else localStorage.removeItem("macrolens-ask-width"); } catch { /* remembered for this visit only */ } }, [askWidth]);
  useEffect(() => { try { localStorage.setItem("macrolens-ask-hidden", askHidden ? "1" : "0"); } catch { /* remembered for this visit only */ } }, [askHidden]);
  const navigate = useCallback((target: Page) => {
    setPage(target);
    if (target === "Explore") setWorkspaceOpened(true);
    history.pushState(null, "", target === "Overview" ? "/" : `/${target.toLowerCase()}`);
  }, []);
  const focus = useCallback((context: Selection | null) => {
    if (context) { setSelection(context); setRevision(value => value + 1); }
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setCatalogError("");
    api.catalog(controller.signal).then(result => {
      setCatalog(result);
      // Explore opened directly: create its view together with the catalog, so it mounts in the same render.
      if (currentPage() === "Explore") setExploreView(previous => previous ?? viewFromSelection(result, initialSelection));
    }).catch(failure => {
      if (!controller.signal.aborted) setCatalogError(messageOf(failure));
    });
    api.capabilities(controller.signal).then(setCapabilities).catch(() => {});
    return () => controller.abort();
  }, [retry]);
  useEffect(() => {
    const pop = () => { const next = currentPage(); setPage(next); if (next === "Explore") setWorkspaceOpened(true); };
    window.addEventListener("popstate", pop);
    if (location.pathname === "/compare") history.replaceState(null, "", "/explore");
    return () => window.removeEventListener("popstate", pop);
  }, []);
  const country = selection.countries[0];
  useEffect(() => {
    if (!catalog || page !== "Overview") return;
    const controller = new AbortController();
    setOverview(null); setOverviewError(""); setRefreshing(true);
    void (async () => {
      let cached = false;
      try {
        const result = await api.overview(country, false, controller.signal);
        if (!controller.signal.aborted) { setOverview(result); cached = true; }
        if (!controller.signal.aborted && isLive(result.cards.map(card => card.lineage))) { setRefreshing(false); return; }
      } catch { /* Attempt refresh if a snapshot could not load. */ }
      if (controller.signal.aborted) return;
      try {
        const result = await api.overview(country, true, controller.signal);
        if (!controller.signal.aborted) setOverview(result);
      } catch (failure) {
        if (!controller.signal.aborted && !cached) setOverviewError(messageOf(failure));
      } finally { if (!controller.signal.aborted) setRefreshing(false); }
    })();
    return () => controller.abort();
  }, [catalog, page, country, retry]);
  // Once the Overview has its data, fetch the other pages' code so opening one is instant.
  useEffect(() => { if (overview) loadPages.forEach(load => void load().catch(() => {})); }, [overview]);
  // Pin Explore's view once, when it first opens, so later focus changes do not rebuild it.
  useEffect(() => {
    if (catalog && workspaceOpened && !exploreView) setExploreView(viewFromSelection(catalog, selection));
  }, [catalog, workspaceOpened, exploreView, selection]);
  useEffect(() => {
    if (assistantOpen && !drawer.current?.open) drawer.current?.showModal();
    if (!assistantOpen && drawer.current?.open) drawer.current.close();
  }, [assistantOpen]);
  function openExplore(context: Selection, type: ChartType = "line") {
    if (catalog) setExploreView(viewFromSelection(catalog, context, type));
    focus(context); navigate("Explore");
  }
  if (!catalog) return <main className="boot"><div className="brand"><Globe2 /> MacroLens</div>{catalogError ? <div role="alert"><h1>We couldn’t load the indicator catalog.</h1><p>{catalogError}</p><button className="primary-button" onClick={() => setRetry(value => value + 1)}>Retry connection</button></div> : <p role="status"><LoaderCircle className="spin" size={18} /> Opening your economic workspace…</p>}</main>;
  function chooseIndicator(id: string) {
    const indicator = catalog!.indicators.find(item => item.id === id);
    if (indicator) openExplore(normalizeSelection(selection, indicator));
  }
  const assistantProps = {
    catalog, selection, revision, capabilities,
    inspect: (evidence: Evidence) => setInspector(evidence),
    close: () => setAssistantOpen(false),
    onChangeContext: () => {
      setAssistantOpen(false); navigate("Explore");
      // The first picker in Explore's toolbar is Variables; it exists once the page has rendered.
      requestAnimationFrame(() => document.querySelector<HTMLButtonElement>(".explore-filters .explore-select-trigger")?.focus());
    },
    openChart: (context: Selection, type: "line" | "bar") => {
      const indicator = catalog.indicators.find(item => item.id === context.indicator_id);
      if (indicator && context.countries.length && context.countries.every(code => indicator.countries.includes(code)) && indicator.allowed_transforms.includes(context.transform)) {
        openExplore(context, type); setAssistantOpen(false);
      }
    },
  };
  // Ask's app actions. Only validated changes arrive here (packages/agent/actions.py).
  function applyAgentAction(change: ViewChange, sentVersion: number): ActionOutcome {
    if (sentVersion !== viewVersion) return "stale";
    const { action } = change;
    if (action.undo) {
      if (!undoSnapshot) return "nothing";
      restore(undoSnapshot);
      return "applied";
    }
    setUndoSnapshot({ page, exploreView, darkMode, selection });
    if (action.theme) setDarkMode(action.theme === "dark");
    if (action.explore) {
      const base = exploreView ?? viewFromSelection(catalog!, selection);
      const next = applyExplore(base, action.explore, viewBounds(catalog!, base));
      setExploreView(next);
      setSetByAsk(action.explore.focus ?? next.focus);
    }
    if (action.overview_country) setSelection({ ...initialSelection, countries: [action.overview_country] });
    if (action.page) navigate(action.page === "overview" ? "Overview" : action.page === "explore" ? "Explore" : "About");
    if (action.sources) {
      if (!action.sources.open) setInspector(null);
      else if (action.sources.variable) setSourcesRequest(action.sources.variable);
    }
    return "applied";
  }
  function restore(snapshot: NonNullable<typeof undoSnapshot>) {
    setExploreView(snapshot.exploreView);
    setDarkMode(snapshot.darkMode);
    setSelection(snapshot.selection);
    navigate(snapshot.page);
    setUndoSnapshot(null);
    setSetByAsk(null);
  }
  // What Ask can see is described by the app state.
  const appState = buildAppState({
    page, dark: darkMode, view: exploreView, plotErrors,
    // What the focused chart shows, so Ask's "years" match the screen.
    range: exploreView && selection.start_period && selection.end_period ? [Number(selection.start_period.slice(0, 4)), Number(selection.end_period.slice(0, 4))] : null,
    overviewCountry: page === "Overview" ? country : null,
    overviewCards: overview?.cards.map(card => card.indicator.label) ?? [],
    sourcesFor: inspector ? (inspector.data as { indicator?: { label?: string } } | undefined)?.indicator?.label ?? inspector.evidence_id : null,
  });
  // Ask has nothing to act on in Foundry or About, so they get the full width. It stays mounted to keep the conversation.
  const noAsk = page === "Foundry" || page === "About";
  const assistant = <Suspense fallback={<aside className="assistant" aria-hidden="true" />}><Assistant {...assistantProps} appState={appState} viewVersion={viewVersion} onAppAction={applyAgentAction} canUndo={!!undoSnapshot} onUndo={() => { if (undoSnapshot) restore(undoSnapshot); }} onHide={() => setAskHidden(true)} /></Suspense>;
  return <>
    <a className="skip-link" href="#main">Skip to analysis</a>
    <UpdateNotice />
    <header className="topbar"><a className="brand" href="/" onClick={event => { event.preventDefault(); userChanged(); navigate("Overview"); }}><span className="brand-symbol"><Globe2 size={22} /></span><span className="brand-text">MacroLens<small className="brand-tag">Official macro data, explained</small></span></a><nav aria-label="Main navigation">{pages.map(target => <a key={target} href={target === "Overview" ? "/" : `/${target.toLowerCase()}`} className={page === target ? "active" : ""} aria-current={page === target ? "page" : undefined} onClick={event => { event.preventDefault(); userChanged(); navigate(target); }}>{pageLabel(target)}</a>)}</nav><span className="topbar-sources"><span className="live-dot" aria-hidden="true" />World Bank · OECD · ECB · Fed · BoE</span><button className="icon-button theme-toggle" aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"} onClick={() => { userChanged(); setDarkMode(value => !value); }}>{darkMode ? <Sun size={18} /> : <Moon size={18} />}</button></header>
    <div className={`workspace${page === "Overview" ? " overview-workspace" : " detail-workspace"}${askHidden || noAsk ? " ask-hidden" : ""}${askWidth ? " ask-sized" : ""}`} style={askWidth ? { "--ask-width": `${askWidth}px` } as CSSProperties : undefined}><main id="main" className="analysis"><div key={page} className={`page-heading${page === "Overview" ? " overview-heading" : page === "Explore" ? " page-hero" : page === "Foundry" || page === "About" ? " foundry-heading" : ""}`}><div><h1>{page === "Overview" ? "Macroeconomics" : page === "Explore" ? "Explore & compare" : page === "Foundry" ? "Data Foundry" : "About MacroLens"}</h1><p>{page === "Explore" ? "Choose your countries and variables. Compare the economy one variable at a time." : page === "Foundry" ? "Build a custom dataset, check it transparently, download CSV or Parquet." : page === "About" ? "Public data, visible provenance." : "Official observations in one place."}</p></div>{!noAsk && <button className="mobile-ask" onClick={() => setAssistantOpen(true)}><MessageCircle size={17} /> Ask</button>}</div>
      <Suspense fallback={<p role="status"><LoaderCircle className="spin" size={18} /> Opening…</p>}>
      {page === "Overview" ? <OverviewDashboard catalog={catalog} overview={overview} selection={selection} onCountry={code => { userChanged(); focus({ ...initialSelection, countries: [code] }); }} onRefresh={() => setRetry(value => value + 1)} refreshing={refreshing} error={overviewError} /> : page === "Explore" ? null : page === "Foundry" ? <DataFoundry catalog={catalog} /> : <AboutPage catalog={catalog} onExplore={chooseIndicator} />}
      {workspaceOpened && exploreView && <div hidden={page !== "Explore"}><ExploreWorkspace catalog={catalog} view={exploreView} onViewChange={view => { userChanged(); setExploreView(view); }} active={page === "Explore"} onFocus={focus} onPlotError={reportPlotError} inspect={data => setInspector({ evidence_id: "plot", data })} setByAsk={setByAsk} openSourcesFor={sourcesRequest} onSourcesOpened={() => setSourcesRequest(null)} /></div>}
      </Suspense>
      <footer className="footer"><span>MacroLens</span><span>Built on public data. Grounded in sources.</span><button onClick={() => { userChanged(); navigate("About"); }}>Sources & methodology <ArrowRight size={12} /></button></footer>
    </main><div className="desktop-assistant" hidden={noAsk}><AskResizer width={askWidth} onWidth={setAskWidth} />{assistant}</div>{askHidden && !noAsk && <button className="ask-restore" onClick={() => setAskHidden(false)} aria-label="Show Ask"><MessageCircle size={17} /> Ask</button>}</div>
    <dialog ref={drawer} className="assistant-drawer" aria-label="Ask MacroLens" onCancel={() => setAssistantOpen(false)} onClick={event => { if (event.target === event.currentTarget) setAssistantOpen(false); }}>{assistantOpen && assistant}</dialog>
    {inspector && <SourceInspector series={null} evidence={inspector} close={() => setInspector(null)} countryName={code => catalog.countries.find(item => item.code === code)?.label ?? code} />}
  </>;
}
