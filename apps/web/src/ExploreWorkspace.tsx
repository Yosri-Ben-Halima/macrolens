import { useEffect, useMemo, useRef, useState, type HTMLAttributes } from "react";
import { BookOpen, Info, MessageCircle, RefreshCw } from "lucide-react";
import Chart from "./Chart";
import SeriesStats from "./SeriesStats";
import { dataNotes, uncoveredNotes } from "./chart-data";
import { CardActions, DragHandle } from "./ChartCard";
import { useCardDrag } from "./card-layout";
import MultiSelect from "./MultiSelect";
import { api } from "./api";
import type { Catalog, Indicator, Selection, Series } from "./types";
import { countryOptions, frequencyLabel, isLive, sourceName, transformLabels, unitFor } from "./types";
import { chartTypeOf, familyHeads, isExpanded, moveVariable, pickerValue, plotSelection, switchVariant, variablesFromPicker, variantsOf, viewBounds, withVariables, type ChartType, type ExploreView } from "./explore-view";
import "./explore-workspace.css";
import "./explore-toolbar.css";

interface Props {
  catalog: Catalog;
  view: ExploreView;
  onViewChange: (view: ExploreView) => void;
  active?: boolean;
  onFocus: (selection: Selection | null) => void;
  inspect: (series: Series) => void;
  onPlotError?: (variable: string, error: string | null) => void;
  /** The plot Ask just changed: outlined and tagged until the user touches the view. */
  setByAsk?: string | null;
  /** Ask asked to open this plot's sources once its data has loaded. */
  openSourcesFor?: string | null;
  onSourcesOpened?: () => void;
}

function VariablePlot({ indicator, context, catalog, active, focus, transform, inspect, selectedCountries, chartType, setChartType, onError, setByAsk = false, openSources = false, onSourcesOpened, expanded, onToggleExpand, card, variants = [], onFrequency, window = null, onVisible, shown = null }: {
  indicator: Indicator; context: Selection; catalog: Catalog; active: boolean;
  /** Other frequencies of the same concept; a switch appears when there is more than one. */
  variants?: Indicator[]; onFrequency?: (id: string) => void;
  focus: () => void; transform: (value: string, base?: string) => void;
  inspect: (series: Series) => void; selectedCountries: string[];
  chartType: ChartType; setChartType: (type: ChartType) => void;
  onError?: (error: string | null) => void;
  setByAsk?: boolean; openSources?: boolean; onSourcesOpened?: () => void;
  expanded: boolean; onToggleExpand: () => void;
  /** Years Ask asked every chart to show; null leaves each chart on its own window. */
  window?: [number, number] | null; onVisible?: (start: string, end: string) => void;
  /** First and last period on screen, so the stats table describes what the chart shows. */
  shown?: [string, string] | null;
  card: { className: string; props: HTMLAttributes<HTMLElement> & { draggable: boolean }; handle: Parameters<typeof DragHandle>[0] };
}) {
  const exportPng = useRef<(() => void) | null>(null);
  // Countries the user set aside (an outlier, say); the last visible one cannot be hidden.
  const [hidden, setHidden] = useState<string[]>([]);
  const toggleCountry = (code: string) => setHidden(current => current.includes(code) ? current.filter(item => item !== code) : current.length + 1 < context.countries.length ? [...current, code] : current);
  const [data, setData] = useState<Series | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [retry, setRetry] = useState(0);
  const key = JSON.stringify(context);
  useEffect(() => {
    const selection = JSON.parse(key) as Selection;
    const controller = new AbortController();
    setData(null); setError(""); setRefreshing(selection.countries.length > 0);
    if (!selection.countries.length) return;
    void (async () => {
      let snapshot: Series | null = null;
      try {
        snapshot = await api.series(selection, false, controller.signal);
        if (!controller.signal.aborted) setData(snapshot);
      } catch (failure) {
        if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "Data could not load.");
      }
      if (controller.signal.aborted) return;
      if (snapshot && isLive(snapshot.lineage)) { setRefreshing(false); return; }
      try {
        const result = await api.series(selection, true, controller.signal);
        if (!controller.signal.aborted) { setData(result); setError(""); }
      } catch (failure) {
        if (!controller.signal.aborted) setError(snapshot ? "Refresh unavailable. Showing verified loaded data." : failure instanceof Error ? failure.message : "Data could not load.");
      } finally { if (!controller.signal.aborted) setRefreshing(false); }
    })();
    return () => controller.abort();
  }, [key, retry]);
  // Tell the app when this plot fails to load, so Ask can see it in the app state.
  useEffect(() => { onError?.(error && !data ? error : null); }, [error, data, onError]);
  useEffect(() => { if (openSources && data) { inspect(data); onSourcesOpened?.(); } }, [openSources, data, inspect, onSourcesOpened]);
  const countryLabel = (code: string) => catalog.countries.find(item => item.code === code)?.label ?? code;
  const uncovered = uncoveredNotes(indicator, variants, selectedCountries, countryLabel);
  const notes = data ? dataNotes(data, countryLabel) : [];
  const unit = data ? unitFor(data) : indicator.unit;
  const hasChart = !!data?.observations.some(row => row.value !== null);
  return <section className={`variable-plot chart-card${expanded ? " card-expanded" : ""}${active ? " active-plot" : ""}${setByAsk ? " set-by-ask" : ""}${card.className}`} aria-label={`${indicator.label} plot`} {...card.props}>
    <div className="variable-plot-heading"><DragHandle {...card.handle} /><div className="variable-plot-title"><h2>{indicator.label}{setByAsk && <span className="set-by-ask-tag">Set by Ask</span>}</h2><p>{frequencyLabel(indicator.frequency)} · {unit}</p></div><div className="card-actions"><CardActions label={`${indicator.label} chart`} expanded={expanded} onToggleExpand={onToggleExpand} onExport={() => exportPng.current?.()} exportDisabled={!hasChart} /><button type="button" className="icon-button card-sources" aria-label="Sources & calculations" data-tip="Sources & calculations" aria-haspopup="dialog" disabled={!data} onClick={() => data && inspect(data)}><BookOpen size={14} /></button></div></div>
    <div className="variable-settings">{variants.length > 1 && onFrequency && <span className="chart-type-switch frequency-switch" role="group" aria-label={`${indicator.label} frequency`}>{variants.map(variant => <button key={variant.id} type="button" aria-pressed={variant.id === indicator.id} title={`${variant.label} · ${variant.countries.length} countries`} onClick={() => onFrequency(variant.id)}>{frequencyLabel(variant.frequency)}</button>)}</span>}{indicator.allowed_transforms.length > 1 && <label>Transformation<select aria-label={`${indicator.label} transformation`} value={context.transform} onChange={event => transform(event.target.value)}>{indicator.allowed_transforms.map(value => <option key={value} value={value}>{transformLabels[value] ?? value}</option>)}</select></label>}{context.transform === "index_100" && <label>Base period<input aria-label={`${indicator.label} base period`} value={context.base_period ?? ""} onChange={event => transform("index_100", event.target.value)} /></label>}<span className="chart-type-switch" role="group" aria-label={`${indicator.label} chart type`}>{(["line", "bar"] as const).map(type => <button key={type} type="button" aria-pressed={chartType === type} onClick={() => setChartType(type)}>{type === "line" ? "Line" : "Bars"}</button>)}</span><button className={`plot-focus${active ? " selected" : ""}`} disabled={!context.countries.length} aria-pressed={active} onClick={focus}><MessageCircle size={13} />{active ? "In Ask" : "Use in Ask"}</button></div>
    {uncovered && <div className="notice plot-uncovered">
      {uncovered.countries.length > 6
        ? <details><summary>{uncovered.summary}</summary><p>{uncovered.countries.join(", ")}.</p>{uncovered.alternatives.map(note => <p key={note}>{note}</p>)}</details>
        : <>{uncovered.summary}{uncovered.alternatives.map(note => ` ${note}`)}</>}
    </div>}
    {error && <p className="notice" role={data ? "status" : "alert"}>{error} {!data && <button className="text-button" onClick={() => setRetry(n => n + 1)}>Retry data</button>}</p>}
    {!context.countries.length ? <div className="plot-empty">Choose a country covered by this indicator. Your other plots keep their selected countries.</div> : data ? <>
      {!!notes.length && <details className="plot-data-notes"><summary>Data notes · {notes.length}</summary>{notes.map((note, index) => <p className="notice" key={index}>{note}</p>)}</details>}
      {hasChart ? <Chart series={data} catalog={catalog} height={expanded ? 460 : Math.max(260, globalThis.innerHeight - 450 - 29 * Math.min(context.countries.length, 6))} type={chartType} exportRef={exportPng} window={window} onVisibleChange={onVisible} hidden={hidden} onToggleCountry={toggleCountry} /> : <div className="plot-empty">No observations for these countries.</div>}
      {hasChart && <SeriesStats series={data} catalog={catalog} range={shown} hidden={hidden} onToggle={toggleCountry} />}
      <div className="plot-provenance"><span>{sourceName(indicator.source)} · {data.lineage.some(item => item.is_fallback) ? "Snapshot fallback" : data.lineage.some(item => item.data_mode === "snapshot") ? "Verified snapshot" : "Provider data"}</span><button type="button" className="text-button plot-refresh" aria-label={`Refresh ${indicator.label}`} disabled={refreshing || !context.countries.length} onClick={() => setRetry(n => n + 1)}><RefreshCw size={12} className={refreshing ? "spin" : ""} />{refreshing ? "Refreshing" : "Refresh"}</button></div>
    </> : <div className="plot-empty" role="status">Loading observed data…</div>}
  </section>;
}

export default function ExploreWorkspace({ catalog, view, onViewChange, onFocus, inspect, onPlotError, setByAsk, openSourcesFor, onSourcesOpened, active = true }: Props) {
  // Each chart reports the periods it shows; Ask analyses the focused chart's window.
  const [visible, setVisible] = useState<Record<string, [string, string]>>({});
  const update = (patch: Partial<ExploreView>) => onViewChange({ ...view, ...patch });
  // Plots load their full history; the chart decides which part is on screen.
  const contexts = useMemo(() => view.variables.flatMap(id => {
    const indicator = catalog.indicators.find(item => item.id === id);
    return indicator ? [{ indicator, context: plotSelection(indicator, view.countries, viewBounds(catalog, { variables: [id], countries: view.countries }), view.transforms[id]?.value, view.transforms[id]?.base) }] : [];
  }), [catalog, view.variables, view.countries, view.transforms]);
  const focused = contexts.find(item => item.indicator.id === view.focus && item.context.countries.length) ?? contexts.find(item => item.context.countries.length);
  const shown = focused && visible[focused.indicator.id];
  const focusKey = JSON.stringify(focused ? (shown ? { ...focused.context, start_period: shown[0], end_period: shown[1] } : focused.context) : null);
  useEffect(() => { if (active) onFocus(JSON.parse(focusKey)); }, [focusKey, onFocus, active]);
  const drag = useCardDrag((id, target) => onViewChange(moveVariable(view, id, target)));
  return <div className="explore-workspace">
    <section className="explore-filters explore-toolbar" aria-label="Explore filters"><div className="explore-selects"><MultiSelect label="Variables" options={familyHeads(catalog).map(item => ({ value: item.id, label: item.label }))} selectAll value={pickerValue(catalog, view.variables)} onChange={next => onViewChange(withVariables(view, variablesFromPicker(catalog, view.variables, next)))} /><MultiSelect label="Countries" options={countryOptions(catalog)} value={view.countries} onChange={countries => update({ countries })} /></div><div className="explore-toolbar-years"><details className="explore-filter-help"><summary aria-label="About these filters" title="About these filters"><Info size={15} /></summary><p className="explore-filter-note">{view.variables.length} {view.variables.length === 1 ? "variable" : "variables"} · {view.countries.length} {view.countries.length === 1 ? "country" : "countries"} · one plot per variable. Each chart opens on its latest 50 observations: drag it to see older data, or pick a range under it. Drag a card by its handle to reorder; expand or export it from its header. Availability differs by country and variable.</p></details></div></section>
    <div className="variable-grid">{contexts.map(({ indicator, context }) => <VariablePlot key={indicator.id} indicator={indicator} context={context} catalog={catalog} selectedCountries={view.countries} active={focused?.indicator.id === indicator.id} chartType={chartTypeOf(view, indicator.id)} setChartType={type => update({ chartTypes: { ...view.chartTypes, [indicator.id]: type } })} focus={() => update({ focus: indicator.id })} transform={(value, base) => update({ transforms: { ...view.transforms, [indicator.id]: { value, base } }, focus: indicator.id })} inspect={inspect} onError={onPlotError ? message => onPlotError(indicator.id, message) : undefined} setByAsk={setByAsk === indicator.id} openSources={openSourcesFor === indicator.id} onSourcesOpened={onSourcesOpened} expanded={isExpanded(view, indicator.id)} onToggleExpand={() => update({ expanded: { ...view.expanded, [indicator.id]: !isExpanded(view, indicator.id) } })} variants={variantsOf(catalog, indicator.id)} onFrequency={id => onViewChange(switchVariant(view, indicator.id, id))} window={view.range} shown={visible[indicator.id] ?? null} onVisible={(start, end) => setVisible(current => current[indicator.id]?.[0] === start && current[indicator.id]?.[1] === end ? current : { ...current, [indicator.id]: [start, end] })} card={{ className: drag.cardClass(indicator.id), props: drag.cardProps(indicator.id), handle: { label: `${indicator.label} chart`, ...drag.handleProps(indicator.id) } }} />)}</div>
  </div>;
}
