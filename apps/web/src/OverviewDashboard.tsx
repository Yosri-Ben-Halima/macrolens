import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowUpRight, BookOpen, RefreshCw } from "lucide-react";
import Chart from "./Chart";
import { CardActions, DragHandle } from "./ChartCard";
import { moveItem, overviewLayoutKey, readOverviewLayout, useCardDrag, type OverviewChart } from "./card-layout";
import { api } from "./api";
import type { Card, Catalog, Overview, Selection, Series } from "./types";
import MultiSelect from "./MultiSelect";
import ReleasesPanel from "./ReleasesPanel";
import WorldMap from "./WorldMap";
import { countryOptions, formatValue, frequencyLabel, sourceName } from "./types";
import { changeSignal, levelSignal, toneStyle } from "./signals";
import "./signals.css";

interface Props {
  catalog: Catalog;
  overview: Overview | null;
  selection: Selection;
  onIndicator: (id: string) => void;
  onCountry: (code: string) => void;
  onExplore: (id: string) => void;
  onInspect: (series: Series) => void;
  onRefresh: () => void;
  refreshing: boolean;
  error: string;
}

function cardSeries(card: Card, country: string): Series {
  const history = card.sparkline?.length ? card.sparkline : card.period ? [{ period: card.period, value: card.value }] : [];
  return {
    indicator: card.indicator, countries: [country], transform: "level",
    observations: history.map(row => ({ ...row, country })),
    lineage: card.lineage ? [card.lineage] : [],
    coverage: { [country]: { start: history[0]?.period ?? null, end: history.at(-1)?.period ?? null, last_observed_period: card.period } },
    warnings: card.warnings,
  };
}

/** The change since the previous observation, with an arrow so direction never depends on colour alone. */
function ChangeChip({ card }: { card: Card }) {
  if (card.change == null) return <em className="change-chip tone-neutral">—</em>;
  const tone = toneStyle(changeSignal(card.indicator.id, card.value, card.previous_value));
  const arrow = card.change > 0 ? "▲" : card.change < 0 ? "▼" : "■";
  return <em className={`change-chip ${tone.className}`} style={tone.style} title={tone.title}><span aria-hidden="true">{arrow} </span>{`${card.change > 0 ? "+" : ""}${formatValue(card.change, card.change_unit)} vs ${card.previous_period}`}</em>;
}

/** A headline value, coloured only where its level has a conventional reading. */
function Value({ id, value, children }: { id: string; value: number | null | undefined; children: ReactNode }) {
  const tone = toneStyle(levelSignal(id, value));
  return <strong className={tone.className} style={tone.style} title={tone.title}>{children}</strong>;
}

export default function OverviewDashboard({ catalog, overview, selection, onIndicator, onCountry, onExplore, onInspect, onRefresh, refreshing, error }: Props) {
  const country = selection.countries[0];
  const countryName = catalog.countries.find(item => item.code === country)?.label ?? country;
  const cards: Card[] = overview?.cards ?? catalog.indicators.filter(item => item.source === "world_bank").map(indicator => ({ indicator, value: null, period: null, previous_value: null, previous_period: null, change: null, change_unit: "", lineage: null, warnings: [] }));
  const find = (id: string) => cards.find(card => card.indicator.id === id);
  const [monthly, setMonthly] = useState<Series | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const indicator = catalog.indicators.find(item => item.id === "cpi_monthly");
    setMonthly(null);
    if (!indicator?.countries.includes(country)) return () => controller.abort();
    void (async () => {
      for (const refresh of [false, true]) {
        try {
          const data = await api.series({ indicator_id: indicator.id, countries: [country], transform: "level" }, refresh, controller.signal);
          if (!controller.signal.aborted) setMonthly(data);
        } catch { /* Annual CPI remains usable when monthly CPI cannot load. */ }
        if (controller.signal.aborted) return;
      }
    })();
    return () => controller.abort();
  }, [country, catalog]);
  const focusCard = find(selection.indicator_id === "gdp_growth" ? "gdp_per_capita" : selection.indicator_id) ?? find("gdp_per_capita") ?? cards[0];
  // Built once per card and country: a new series object would redraw the chart on every render, even mid-drag.
  const showMonthly = selection.indicator_id === "cpi_monthly" && !!monthly;
  const focus = useMemo(() => showMonthly ? monthly : focusCard ? cardSeries(focusCard, country) : null, [showMonthly, monthly, focusCard, country]);
  const growthCard = find("gdp_growth") ?? cards[0];
  const growth = useMemo(() => growthCard ? cardSeries(growthCard, country) : null, [growthCard, country]);
  const monthlyRows = monthly?.observations.filter(row => row.value != null) ?? [];
  const latestMonthly = monthlyRows.at(-1);
  const [layout, setLayout] = useState(readOverviewLayout);
  useEffect(() => { try { localStorage.setItem(overviewLayoutKey, JSON.stringify(layout)); } catch { /* layout stays for this visit */ } }, [layout]);
  const drag = useCardDrag((id, target) => setLayout(current => ({ ...current, order: moveItem(current.order, id as OverviewChart, target as OverviewChart | number) })));
  const focusExport = useRef<(() => void) | null>(null);
  const growthExport = useRef<(() => void) | null>(null);

  /** The source listing every chart card keeps in its footer, matching Explore. */
  const provider = (data: Series) => sourceName(data.lineage[0]?.source ?? data.indicator.source);

  function chartHeader(id: OverviewChart, data: Series, title: string) {
    const expanded = layout.expanded.includes(id);
    return <header className="dashboard-card-heading"><DragHandle label={`${title} chart`} {...drag.handleProps(id)} /><h2>{title}</h2><span>{data.observations[0]?.period} — {data.observations.at(-1)?.period}</span>
      <CardActions label={`${title} chart`} expanded={expanded} onToggleExpand={() => setLayout(current => ({ ...current, expanded: expanded ? current.expanded.filter(item => item !== id) : [...current.expanded, id] }))} onExport={() => (id === "focus" ? focusExport : growthExport).current?.()} exportDisabled={!data.observations.some(row => row.value != null)} />
      <button className="icon-button" aria-label={`Open ${title} in Explore`} data-tip="Open in Explore" onClick={() => onExplore(data.indicator.id)}><ArrowUpRight size={13} /></button>
      <button className="icon-button card-sources" aria-label={`Inspect ${title} sources`} data-tip="Sources & calculations" aria-haspopup="dialog" onClick={() => onInspect(data)}><BookOpen size={13} /></button>
    </header>;
  }
  const chartHeight = (id: OverviewChart) => layout.expanded.includes(id) ? 340 : 153;
  const charts: Record<OverviewChart, ReactNode> = {
    focus: focus && <>{chartHeader("focus", focus, focus.indicator.label)}<div className="dashboard-chart-meta"><Value id={focus.indicator.id} value={focus.observations.filter(row => row.value != null).at(-1)?.value}>{formatValue(focus.observations.filter(row => row.value != null).at(-1)?.value, focus.indicator.unit, true)}</Value><span>{focus.indicator.unit}</span></div><Chart series={focus} catalog={catalog} compact height={chartHeight("focus")} exportRef={focusExport} /><div className="dashboard-chart-footer"><span>{provider(focus)} · {countryName} · {frequencyLabel(focus.indicator.frequency)}</span></div></>,
    growth: growth && <>{chartHeader("growth", growth, "GDP growth")}<div className="dashboard-chart-meta"><Value id="gdp_growth" value={growthCard.value}>{formatValue(growthCard.value, growth.indicator.unit)}</Value><span>{growthCard.period} · annual growth</span></div><Chart series={growth} catalog={catalog} type="bar" compact height={chartHeight("growth")} exportRef={growthExport} /><div className="dashboard-chart-footer"><span>{provider(growth)} · {countryName} · Constant local currency, annual %</span></div></>,
  };

  return <div className="macro-dashboard">
    <section className="snapshot-strip" aria-label="Economic snapshot">
      <div className="snapshot-heading"><h1>Macroeconomics</h1><div className="snapshot-country"><MultiSelect single label="Overview country" options={countryOptions(catalog)} value={[country]} onChange={next => onCountry(next[0])} /></div><span>World Bank · annual observations</span><button onClick={onRefresh} className="snapshot-refresh" disabled={refreshing} aria-label="Refresh dashboard"><RefreshCw size={13} className={refreshing ? "spin" : ""} /></button></div>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      <div className="snapshot-metrics">{cards.map(card => <button aria-label={`Select ${card.indicator.label}`} aria-pressed={selection.indicator_id === card.indicator.id} className={`snapshot-metric ${selection.indicator_id === card.indicator.id ? "is-selected" : ""}`} key={card.indicator.id} onClick={() => onIndicator(card.indicator.id)}>
        <span>{({inflation_cpi: "CPI inflation", exports_pct_gdp: "Exports · % GDP"} as Record<string,string>)[card.indicator.id] ?? card.indicator.label}</span><Value id={card.indicator.id} value={card.value}>{formatValue(card.value, card.indicator.unit, true)}</Value><small>{card.period ?? "Loading"}</small>
        <ChangeChip card={card} />
      </button>)}
      <button aria-label="Select Monthly CPI inflation" aria-pressed={selection.indicator_id === "cpi_monthly"} className={`snapshot-metric ${selection.indicator_id === "cpi_monthly" ? "is-selected" : ""}`} disabled={!monthly} onClick={() => onIndicator("cpi_monthly")}>
        <span>CPI · monthly</span><Value id="cpi_monthly" value={latestMonthly?.value}>{formatValue(latestMonthly?.value, "percent")}</Value><small>{latestMonthly ? `${latestMonthly.period} · OECD` : "No monthly data"}</small>
      </button></div>
    </section>

    <div className="monitor-grid">
      <WorldMap catalog={catalog} indicatorId={cards.some(card => card.indicator.id === selection.indicator_id) ? selection.indicator_id : "gdp_growth"} country={country} onCountry={onCountry} />
      <ReleasesPanel />
    </div>

    <div className="dashboard-charts">
      {layout.order.map(id => <section key={id} aria-label={`${id === "focus" ? focus?.indicator.label ?? "Selected indicator" : "GDP growth"} chart card`} className={`dashboard-chart-card chart-card${layout.expanded.includes(id) ? " card-expanded" : ""}${drag.cardClass(id)}`} {...drag.cardProps(id)}>{charts[id]}</section>)}
    </div>

  </div>;
}
