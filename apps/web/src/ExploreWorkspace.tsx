import { useEffect, useMemo, useRef, useState, type HTMLAttributes } from "react";
import { BookOpen, Info, MessageCircle, RefreshCw, RotateCcw, Table2 } from "lucide-react";
import Chart from "./Chart";
import Modal from "./Modal";
import { displayWarnings } from "./chart-data";
import { CardActions, DragHandle } from "./ChartCard";
import { useCardDrag } from "./card-layout";
import MultiSelect from "./MultiSelect";
import YearRange from "./YearRange";
import { api, selectionQuery } from "./api";
import type { Catalog, Comparison, Indicator, Selection, Series } from "./types";
import { formatValue, frequencyLabel, sourceName, statusLabel, transformLabels, unitFor } from "./types";
import { chartTypeOf, familyHeads, isExpanded, moveVariable, pickerValue, plotSelection, switchVariant, variablesFromPicker, variantsOf, viewBounds, viewRange, withVariables, type ChartType, type ExploreView } from "./explore-view";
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

/** A value with its unit, without repeating a unit the number already shows ("0.6 pp", not "0.6 pp percentage points"). */
function withUnit(value: number, unit: string) {
  const shown = formatValue(value, unit);
  return shown === formatValue(value) ? `${shown} ${unit}` : shown;
}

function VariablePlot({ indicator, context, catalog, active, focus, transform, inspect, totalCountries, chartType, setChartType, compareOpen, setCompareOpen, onError, setByAsk = false, openSources = false, onSourcesOpened, expanded, onToggleExpand, card, variants = [], onFrequency }: {
  indicator: Indicator; context: Selection; catalog: Catalog; active: boolean;
  /** Other frequencies of the same concept; a switch appears when there is more than one. */
  variants?: Indicator[]; onFrequency?: (id: string) => void;
  focus: () => void; transform: (value: string, base?: string) => void;
  inspect: (series: Series) => void; totalCountries: number;
  chartType: ChartType; setChartType: (type: ChartType) => void;
  compareOpen: boolean; setCompareOpen: (open: boolean) => void;
  onError?: (error: string | null) => void;
  setByAsk?: boolean; openSources?: boolean; onSourcesOpened?: () => void;
  expanded: boolean; onToggleExpand: () => void;
  card: { className: string; props: HTMLAttributes<HTMLElement> & { draggable: boolean }; handle: Parameters<typeof DragHandle>[0] };
}) {
  const exportPng = useRef<(() => void) | null>(null);
  const [data, setData] = useState<Series | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [retry, setRetry] = useState(0);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [comparisonError, setComparisonError] = useState("");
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
      try {
        const result = await api.series(selection, true, controller.signal);
        if (!controller.signal.aborted) { setData(result); setError(""); }
      } catch (failure) {
        if (!controller.signal.aborted) setError(snapshot ? "Refresh unavailable. Showing verified loaded data." : failure instanceof Error ? failure.message : "Data could not load.");
      } finally { if (!controller.signal.aborted) setRefreshing(false); }
    })();
    return () => controller.abort();
  }, [key, retry]);
  useEffect(() => {
    setComparison(null); setComparisonError("");
    if (!compareOpen || !context.countries.length) return;
    const controller = new AbortController();
    api.compare(JSON.parse(key), controller.signal).then(result => {
      if (!controller.signal.aborted) setComparison(result);
    }).catch(failure => {
      if (!controller.signal.aborted) setComparisonError(failure instanceof Error ? failure.message : "Comparison unavailable.");
    });
    return () => controller.abort();
  }, [compareOpen, key, context.countries.length]);
  // Tell the app when this plot fails to load, so Ask can see it in the app state.
  useEffect(() => { onError?.(error && !data ? error : null); }, [error, data, onError]);
  useEffect(() => { if (openSources && data) { inspect(data); onSourcesOpened?.(); } }, [openSources, data, inspect, onSourcesOpened]);
  const unit = data ? unitFor(data) : indicator.unit;
  const hasChart = !!data?.observations.some(row => row.value !== null);
  const csvHref = `/api/v1/series/${indicator.id}/export.csv?${selectionQuery(context)}`;
  return <section className={`variable-plot chart-card${expanded ? " card-expanded" : ""}${active ? " active-plot" : ""}${setByAsk ? " set-by-ask" : ""}${card.className}`} aria-label={`${indicator.label} plot`} {...card.props}>
    <div className="variable-plot-heading"><DragHandle {...card.handle} /><div className="variable-plot-title"><h2>{indicator.label}{setByAsk && <span className="set-by-ask-tag">Set by Ask</span>}</h2><p>{frequencyLabel(indicator.frequency)} · {unit}</p></div><div className="card-actions"><CardActions label={`${indicator.label} chart`} expanded={expanded} onToggleExpand={onToggleExpand} onExport={() => exportPng.current?.()} exportDisabled={!hasChart} csvHref={context.countries.length ? csvHref : undefined} /><button type="button" className="icon-button" aria-label="Data & comparison" data-tip="Data & comparison" aria-haspopup="dialog" disabled={!data} onClick={() => setCompareOpen(true)}><Table2 size={14} /></button><button type="button" className="icon-button card-sources" aria-label="Sources & calculations" data-tip="Sources & calculations" aria-haspopup="dialog" disabled={!data} onClick={() => data && inspect(data)}><BookOpen size={14} /></button></div></div>
    <p className="variable-definition">{indicator.definition}</p>
    <div className="variable-settings">{variants.length > 1 && onFrequency && <span className="chart-type-switch frequency-switch" role="group" aria-label={`${indicator.label} frequency`}>{variants.map(variant => <button key={variant.id} type="button" aria-pressed={variant.id === indicator.id} title={`${variant.label} · ${variant.countries.length} countries`} onClick={() => onFrequency(variant.id)}>{frequencyLabel(variant.frequency)}</button>)}</span>}{indicator.allowed_transforms.length > 1 && <label>Transformation<select aria-label={`${indicator.label} transformation`} value={context.transform} onChange={event => transform(event.target.value)}>{indicator.allowed_transforms.map(value => <option key={value} value={value}>{transformLabels[value] ?? value}</option>)}</select></label>}{context.transform === "index_100" && <label>Base period<input aria-label={`${indicator.label} base period`} value={context.base_period ?? ""} onChange={event => transform("index_100", event.target.value)} /></label>}<span className="chart-type-switch" role="group" aria-label={`${indicator.label} chart type`}>{(["line", "bar"] as const).map(type => <button key={type} type="button" aria-pressed={chartType === type} onClick={() => setChartType(type)}>{type === "line" ? "Line" : "Bars"}</button>)}</span><button className={`plot-focus${active ? " selected" : ""}`} disabled={!context.countries.length} aria-pressed={active} onClick={focus}><MessageCircle size={13} />Use in Ask</button></div>
    {context.countries.length < totalCountries && <p className="notice">{totalCountries - context.countries.length} selected {totalCountries - context.countries.length === 1 ? "country has" : "countries have"} no coverage for this indicator.</p>}
    {error && <p className="notice" role={data ? "status" : "alert"}>{error} {!data && <button className="text-button" onClick={() => setRetry(n => n + 1)}>Retry data</button>}</p>}
    {!context.countries.length ? <div className="plot-empty">Choose a country covered by this indicator. Your other plots keep their selected countries.</div> : data ? <>
      {!!displayWarnings(data.warnings).length && <details className="plot-data-notes"><summary>Data notes · {displayWarnings(data.warnings).length}</summary>{displayWarnings(data.warnings).map((warning, index) => <p className="notice" key={index}>{warning}</p>)}</details>}
      {hasChart ? <Chart series={data} catalog={catalog} height={expanded ? 460 : 245} type={chartType} exportRef={exportPng} /> : <div className="plot-empty">No observations for these countries and years. Expand the year range.</div>}
      <div className="plot-provenance"><span>{sourceName(indicator.source)} · {data.lineage.some(item => item.is_fallback) ? "Snapshot fallback" : data.lineage.some(item => item.data_mode === "snapshot") ? "Verified snapshot" : "Provider data"}</span><button type="button" className="text-button plot-refresh" aria-label={`Refresh ${indicator.label}`} disabled={refreshing || !context.countries.length} onClick={() => setRetry(n => n + 1)}><RefreshCw size={12} className={refreshing ? "spin" : ""} />{refreshing ? "Refreshing" : "Refresh"}</button></div>
      {compareOpen && <Modal title={`${indicator.label} · data & comparison`} subtitle={`${context.countries.length} ${context.countries.length === 1 ? "country" : "countries"} · ${context.start_period ?? ""} – ${context.end_period ?? ""} · ${unit}`} close={() => setCompareOpen(false)} closeLabel="Close data and comparison">
        <section className="source-block plot-comparison"><h3>Compare countries</h3>{comparisonError ? <p role="alert">{comparisonError}</p> : comparison ? <><p className="small muted">Observed values within the selected years. Shared observation: {comparison.comparison.period ?? "none"}.</p><div className="aligned-comparison"><strong>Shared-period comparison</strong>{comparison.comparison.period ? <><p>{Object.entries(comparison.comparison.values ?? {}).map(([country, value]) => `${catalog.countries.find(item => item.code === country)?.label ?? country}: ${formatValue(value, unit)}`).join(" · ")}</p>{comparison.comparison.difference != null && <p>{catalog.countries.find(item => item.code === context.countries[0])?.label ?? context.countries[0]} minus {catalog.countries.find(item => item.code === context.countries[1])?.label ?? context.countries[1]}: {withUnit(comparison.comparison.difference, comparison.comparison.unit ?? unit)}</p>}</> : <p>No common observed period; latest values below may refer to different years.</p>}</div>{displayWarnings(comparison.warnings).map((warning, index) => <p className="notice" key={index}>{warning}</p>)}<div className="table-scroll"><table><caption>{indicator.label} · country comparison</caption><thead><tr><th>Country</th><th>Latest</th><th>Period</th><th>Mean</th><th>Min</th><th>Max</th></tr></thead><tbody>{comparison.summary.map(row => <tr key={row.country}><th>{catalog.countries.find(country => country.code === row.country)?.label ?? row.country}</th><td>{formatValue(row.latest, unit)}</td><td>{row.latest_period ?? "—"}</td><td>{formatValue(row.mean, unit)}</td><td>{formatValue(row.min, unit)}</td><td>{formatValue(row.max, unit)}</td></tr>)}</tbody></table></div></> : <p role="status">Loading comparison…</p>}</section>
        <section className="source-block plot-observations"><h3>Underlying data <span className="muted">{data.observations.length} observations</span></h3><div className="table-scroll"><table><caption>{indicator.label} · source observations</caption><thead><tr><th>Country</th><th>Period</th><th>Value</th><th>Status</th></tr></thead><tbody>{data.observations.map(row => <tr key={`${row.country}-${row.period}`}><th>{catalog.countries.find(country => country.code === row.country)?.label ?? row.country}</th><td>{row.period}</td><td>{formatValue(row.value, unit)}</td><td title={row.quality_note}>{statusLabel(row)}</td></tr>)}</tbody></table></div></section>
      </Modal>}
    </> : <div className="plot-empty" role="status">Loading observed data…</div>}
  </section>;
}

export default function ExploreWorkspace({ catalog, view, onViewChange, onFocus, inspect, onPlotError, setByAsk, openSourcesFor, onSourcesOpened, active = true }: Props) {
  const bounds = useMemo(() => viewBounds(catalog, view), [catalog, view]);
  const range = viewRange(view, bounds);
  const [startYear, endYear] = range;
  // Data requests follow the year slider after a short pause, so dragging does not refetch every step.
  const [years, setYears] = useState(range);
  useEffect(() => { const timer = setTimeout(() => setYears([startYear, endYear]), 200); return () => clearTimeout(timer); }, [startYear, endYear]);
  const update = (patch: Partial<ExploreView>) => onViewChange({ ...view, ...patch });
  const contexts = useMemo(() => view.variables.flatMap(id => {
    const indicator = catalog.indicators.find(item => item.id === id);
    return indicator ? [{ indicator, context: plotSelection(indicator, view.countries, years, view.transforms[id]?.value, view.transforms[id]?.base) }] : [];
  }), [catalog, view.variables, view.countries, years, view.transforms]);
  const focused = contexts.find(item => item.indicator.id === view.focus && item.context.countries.length) ?? contexts.find(item => item.context.countries.length);
  const focusKey = JSON.stringify(focused?.context ?? null);
  useEffect(() => { if (active) onFocus(JSON.parse(focusKey)); }, [focusKey, onFocus, active]);
  const drag = useCardDrag((id, target) => onViewChange(moveVariable(view, id, target)));
  return <div className="explore-workspace">
    <section className="explore-filters explore-toolbar" aria-label="Explore filters"><div className="explore-selects"><MultiSelect label="Variables" options={familyHeads(catalog).map(item => ({ value: item.id, label: item.label }))} selectAll value={pickerValue(catalog, view.variables)} onChange={next => onViewChange(withVariables(view, variablesFromPicker(catalog, view.variables, next)))} /><MultiSelect label="Countries" options={catalog.countries.map(item => ({ value: item.code, label: item.label }))} value={view.countries} onChange={countries => update({ countries })} /></div><div className="explore-toolbar-years"><YearRange min={bounds[0]} max={bounds[1]} value={range} onChange={next => update({ range: next })} />{view.range && <button className="text-button explore-all-years" aria-label="All available years" title="Show all available years" onClick={() => update({ range: null })}><RotateCcw size={12} />All years</button>}<details className="explore-filter-help"><summary aria-label="About these filters" title="About these filters"><Info size={15} /></summary><p className="explore-filter-note">{view.variables.length} {view.variables.length === 1 ? "variable" : "variables"} · {view.countries.length} {view.countries.length === 1 ? "country" : "countries"} · one plot per variable. Drag a card by its handle to reorder; expand or export it from its header. Year bounds follow observed source history; availability differs by country and variable.</p></details></div></section>
    <div className="variable-grid">{contexts.map(({ indicator, context }) => <VariablePlot key={indicator.id} indicator={indicator} context={context} catalog={catalog} totalCountries={view.countries.length} active={focused?.indicator.id === indicator.id} chartType={chartTypeOf(view, indicator.id)} setChartType={type => update({ chartTypes: { ...view.chartTypes, [indicator.id]: type } })} compareOpen={!!view.compareOpen[indicator.id]} setCompareOpen={open => update({ compareOpen: { ...view.compareOpen, [indicator.id]: open } })} focus={() => update({ focus: indicator.id })} transform={(value, base) => update({ transforms: { ...view.transforms, [indicator.id]: { value, base } }, focus: indicator.id })} inspect={inspect} onError={onPlotError ? message => onPlotError(indicator.id, message) : undefined} setByAsk={setByAsk === indicator.id} openSources={openSourcesFor === indicator.id} onSourcesOpened={onSourcesOpened} expanded={isExpanded(view, indicator.id)} onToggleExpand={() => update({ expanded: { ...view.expanded, [indicator.id]: !isExpanded(view, indicator.id) } })} variants={variantsOf(catalog, indicator.id)} onFrequency={id => onViewChange(switchVariant(view, indicator.id, id))} card={{ className: drag.cardClass(indicator.id), props: drag.cardProps(indicator.id), handle: { label: `${indicator.label} chart`, ...drag.handleProps(indicator.id) } }} />)}</div>
  </div>;
}
