import { useEffect, useMemo, useState } from "react";
import { ArrowDownToLine, BookOpen, MessageCircle, RefreshCw } from "lucide-react";
import Chart from "./Chart";
import MultiSelect from "./MultiSelect";
import YearRange from "./YearRange";
import { api, selectionQuery } from "./api";
import type { Catalog, Comparison, Indicator, Selection, Series } from "./types";
import { formatValue, transformLabels, unitFor } from "./types";
import "./explore-workspace.css";

interface Props {
  catalog: Catalog;
  initialSelection: Selection;
  active?: boolean;
  initialChartType?: "line" | "bar";
  onFocus: (selection: Selection | null) => void;
  inspect: (series: Series) => void;
}

function plotSelection(indicator: Indicator, countries: string[], years: [number, number], transform = "level", base?: string): Selection {
  const covered = countries.filter(code => indicator.countries.includes(code));
  const start_period = indicator.frequency === "M" ? `${years[0]}-01` : String(years[0]);
  // Default index base: the first period inside the range where every selected country has started reporting.
  const defaultBase = [start_period, ...covered.flatMap(code => indicator.availability?.[code]?.start ?? [])].sort().at(-1);
  return {
    indicator_id: indicator.id,
    countries: covered,
    start_period,
    end_period: indicator.frequency === "M" ? `${years[1]}-12` : String(years[1]),
    transform,
    base_period: transform === "index_100" ? base ?? defaultBase : undefined,
  };
}

function VariablePlot({ indicator, context, catalog, active, focus, transform, inspect, totalCountries, chartType }: {
  indicator: Indicator; context: Selection; catalog: Catalog; active: boolean;
  focus: () => void; transform: (value: string, base?: string) => void;
  inspect: (series: Series) => void; totalCountries: number;
  chartType: "line" | "bar";
}) {
  const [data, setData] = useState<Series | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [retry, setRetry] = useState(0);
  const [compareOpen, setCompareOpen] = useState(false);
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
  const unit = data ? unitFor(data) : indicator.unit;
  return <section className={`variable-plot${active ? " active-plot" : ""}`} aria-label={`${indicator.label} plot`}>
    <div className="variable-plot-heading"><div><h2>{indicator.label}</h2><p>{indicator.frequency === "M" ? "Monthly" : "Annual"} · {unit}</p></div><button className="icon-button" aria-label={`Refresh ${indicator.label}`} disabled={refreshing || !context.countries.length} onClick={() => setRetry(n => n + 1)}><RefreshCw size={15} className={refreshing ? "spin" : ""} /></button></div>
    <p className="variable-definition">{indicator.definition}</p>
    <div className="variable-settings"><label>Transformation<select aria-label={`${indicator.label} transformation`} value={context.transform} onChange={event => transform(event.target.value)}>{indicator.allowed_transforms.map(value => <option key={value} value={value}>{transformLabels[value] ?? value}</option>)}</select></label>{context.transform === "index_100" && <label>Base period<input aria-label={`${indicator.label} base period`} value={context.base_period ?? ""} onChange={event => transform("index_100", event.target.value)} /></label>}<button className={`plot-focus${active ? " selected" : ""}`} disabled={!context.countries.length} aria-pressed={active} onClick={focus}><MessageCircle size={13} />{active ? "Ask context" : "Use in Ask"}</button></div>
    {context.countries.length < totalCountries && <p className="notice">{totalCountries - context.countries.length} selected {totalCountries - context.countries.length === 1 ? "country has" : "countries have"} no coverage for this indicator.</p>}
    {error && <p className="notice" role={data ? "status" : "alert"}>{error} {!data && <button className="text-button" onClick={() => setRetry(n => n + 1)}>Retry data</button>}</p>}
    {!context.countries.length ? <div className="plot-empty">Choose a country covered by this indicator. Your other plots keep their selected countries.</div> : data ? <>
      {!!data.warnings.length && <details className="plot-data-notes"><summary>Data notes · {data.warnings.length}</summary>{data.warnings.map((warning, index) => <p className="notice" key={index}>{warning}</p>)}</details>}
      {data.observations.some(row => row.value !== null) ? <Chart series={data} catalog={catalog} height={245} type={chartType} /> : <div className="plot-empty">No observations for these countries and years. Expand the year range.</div>}
      <div className="plot-provenance"><span>{indicator.source === "ecb" ? "ECB" : "World Bank"} · {data.lineage.some(item => item.is_fallback) ? "Snapshot fallback" : data.lineage.some(item => item.data_mode === "snapshot") ? "Verified snapshot" : "Provider data"}{refreshing ? " · refreshing" : ""}</span><button className="text-button" onClick={() => inspect(data)}><BookOpen size={13} /> Sources & calculations</button><a className="text-button" href={`/api/v1/series/${indicator.id}/export.csv?${selectionQuery(context)}`} download><ArrowDownToLine size={13} /> CSV</a></div>
      <details className="plot-comparison" onToggle={event => setCompareOpen(event.currentTarget.open)}><summary>Compare countries <span>{context.countries.length} selected</span></summary>{comparisonError ? <p role="alert">{comparisonError}</p> : comparison ? <><p className="small muted">Observed values within the selected years. Shared observation: {comparison.comparison.period ?? "none"}.</p><div className="aligned-comparison"><strong>Shared-period comparison</strong>{comparison.comparison.period ? <><p>{Object.entries(comparison.comparison.values ?? {}).map(([country, value]) => `${catalog.countries.find(item => item.code === country)?.label ?? country}: ${formatValue(value, unit)}`).join(" · ")}</p>{comparison.comparison.difference != null && <p>{catalog.countries.find(item => item.code === context.countries[0])?.label ?? context.countries[0]} minus {catalog.countries.find(item => item.code === context.countries[1])?.label ?? context.countries[1]}: {formatValue(comparison.comparison.difference, comparison.comparison.unit ?? unit)} {comparison.comparison.unit ?? unit}</p>}</> : <p>No common observed period; latest values below may refer to different years.</p>}</div>{comparison.warnings.map((warning, index) => <p className="notice" key={index}>{warning}</p>)}<div className="table-scroll"><table><caption>{indicator.label} · country comparison</caption><thead><tr><th>Country</th><th>Latest</th><th>Period</th><th>Mean</th><th>Min</th><th>Max</th></tr></thead><tbody>{comparison.summary.map(row => <tr key={row.country}><th>{catalog.countries.find(country => country.code === row.country)?.label ?? row.country}</th><td>{formatValue(row.latest, unit)}</td><td>{row.latest_period ?? "—"}</td><td>{formatValue(row.mean, unit)}</td><td>{formatValue(row.min, unit)}</td><td>{formatValue(row.max, unit)}</td></tr>)}</tbody></table></div></> : <p role="status">Loading comparison…</p>}</details>
      <details className="plot-observations"><summary>View underlying data <span>{data.observations.length} observations</span></summary><div className="table-scroll"><table><caption>{indicator.label} · source observations</caption><thead><tr><th>Country</th><th>Period</th><th>Value</th><th>Status</th></tr></thead><tbody>{data.observations.map(row => <tr key={`${row.country}-${row.period}`}><th>{catalog.countries.find(country => country.code === row.country)?.label ?? row.country}</th><td>{row.period}</td><td>{formatValue(row.value, unit)}</td><td>{row.value === null ? "Missing observation" : row.status || "Observed"}</td></tr>)}</tbody></table></div></details>
    </> : <div className="plot-empty" role="status">Loading observed data…</div>}
  </section>;
}

export default function ExploreWorkspace({ catalog, initialSelection, onFocus, inspect, active = true, initialChartType = "line" }: Props) {
  const [initialVariable] = useState(initialSelection.indicator_id);
  const [variables, setVariables] = useState(() => [...new Set([initialSelection.indicator_id, catalog.indicators.find(item => item.id !== initialSelection.indicator_id)?.id].filter((id): id is string => !!id))]);
  const [countries, setCountries] = useState(initialSelection.countries);
  const [focusId, setFocusId] = useState(initialSelection.indicator_id);
  const bounds = useMemo<[number, number]>(() => {
    const coverage = variables.flatMap(id => countries.flatMap(code => {
      const history = catalog.indicators.find(item => item.id === id)?.availability?.[code];
      return history ? [history] : [];
    }));
    return coverage.length ? [Math.min(...coverage.map(item => Number(item.start.slice(0, 4)))), Math.max(...coverage.map(item => Number(item.end.slice(0, 4))))] : [new Date().getFullYear(), new Date().getFullYear()];
  }, [catalog, variables, countries]);
  const [requestedRange, setRange] = useState<[number, number] | null>(() => initialSelection.start_period || initialSelection.end_period ? [Number(initialSelection.start_period?.slice(0, 4) ?? bounds[0]), Number(initialSelection.end_period?.slice(0, 4) ?? bounds[1])] : null);
  const range: [number, number] = requestedRange ? requestedRange.map(year => Math.max(bounds[0], Math.min(year, bounds[1]))) as [number, number] : bounds;
  const [startYear, endYear] = range;
  const [years, setYears] = useState(range);
  const [transforms, setTransforms] = useState<Record<string, { value: string; base?: string }>>({ [initialSelection.indicator_id]: { value: initialSelection.transform, base: initialSelection.base_period } });
  useEffect(() => { const timer = setTimeout(() => setYears([startYear, endYear]), 200); return () => clearTimeout(timer); }, [startYear, endYear]);
  const contexts = useMemo(() => variables.map(id => {
    const indicator = catalog.indicators.find(item => item.id === id)!;
    return { indicator, context: plotSelection(indicator, countries, years, transforms[id]?.value, transforms[id]?.base) };
  }), [catalog, variables, countries, years, transforms]);
  const focused = contexts.find(item => item.indicator.id === focusId && item.context.countries.length) ?? contexts.find(item => item.context.countries.length);
  const focusKey = JSON.stringify(focused?.context ?? null);
  useEffect(() => { if (active) onFocus(JSON.parse(focusKey)); }, [focusKey, onFocus, active]);
  return <div className="explore-workspace">
    <section className="explore-filters" aria-label="Explore filters"><div className="explore-selects"><MultiSelect label="Variables" options={catalog.indicators.map(item => ({ value: item.id, label: item.label }))} value={variables} onChange={next => { setVariables(next); if (!next.includes(focusId)) setFocusId(next[0]); }} /><MultiSelect label="Countries" options={catalog.countries.map(item => ({ value: item.code, label: item.label }))} value={countries} onChange={setCountries} /></div><YearRange min={bounds[0]} max={bounds[1]} value={range} onChange={setRange} />{requestedRange && <button className="text-button" onClick={() => setRange(null)}>All available years</button>}<p className="explore-filter-note">{variables.length} variables · {countries.length} {countries.length === 1 ? "country" : "countries"} · one plot per variable. Year bounds follow observed source history; availability differs by country and variable.</p></section>
    <div className="variable-grid">{contexts.map(({ indicator, context }) => <VariablePlot key={indicator.id} indicator={indicator} context={context} catalog={catalog} totalCountries={countries.length} active={focused?.indicator.id === indicator.id} chartType={indicator.id === initialVariable ? initialChartType : "line"} focus={() => setFocusId(indicator.id)} transform={(value, base) => { setTransforms(previous => ({ ...previous, [indicator.id]: { value, base } })); setFocusId(indicator.id); }} inspect={inspect} />)}</div>
  </div>;
}
