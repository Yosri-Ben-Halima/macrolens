import { useEffect, useState, type ReactNode } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "./api";
import type { Card, Catalog, Overview, Selection, Series } from "./types";
import MultiSelect from "./MultiSelect";
import ReleasesPanel from "./ReleasesPanel";
import WorldMap from "./WorldMap";
import { countryOptions, formatValue } from "./types";
import { changeSignal, levelSignal, toneStyle } from "./signals";
import "./signals.css";

interface Props {
  catalog: Catalog;
  overview: Overview | null;
  selection: Selection;
  onCountry: (code: string) => void;
  onRefresh: () => void;
  refreshing: boolean;
  error: string;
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

function MiniTrend({ card }: { card: Card }) {
  const points = card.sparkline ?? [];
  const values = points.flatMap(point => point.value == null ? [] : [point.value]);
  if (values.length < 2) return <span className="mini-trend-empty">{card.period ?? "Awaiting data"}</span>;
  const low = Math.min(...values), span = Math.max(...values) - low || 1;
  const segments: { line: string; area: string }[] = [];
  let path = "", startX = "", endX = "";
  const close = () => { if (path) segments.push({ line: path, area: `${path}L${endX},28 L${startX},28 Z` }); path = ""; };
  points.forEach((point, index) => {
    if (point.value == null) { close(); return; }
    const x = (index / Math.max(points.length - 1, 1) * 120).toFixed(1);
    if (!path) startX = x;
    endX = x;
    path += `${path ? "L" : "M"}${x},${(24 - (point.value - low) / span * 20).toFixed(1)} `;
  });
  close();
  const lastIndex = points.reduce((found, point, index) => point.value != null ? index : found, -1);
  const last = points[lastIndex];
  const signal = changeSignal(card.indicator.id, card.value, card.previous_value);
  const tone = toneStyle(signal);
  return <svg viewBox="0 0 120 28" className={`mini-trend ${tone.className}`} style={tone.style} role="img" aria-label={`${card.indicator.label}, ${points[0]?.period} to ${points.at(-1)?.period}${signal.reason ? `; ${signal.reason}` : ""}; exact values in Explore`}>
    {signal.reason && <title>{signal.reason}</title>}
    {signal.tone !== "neutral" && segments.map((segment, index) => <path key={`area-${index}`} d={segment.area} fill="currentColor" opacity="0.14" stroke="none" />)}
    {segments.map((segment, index) => <path key={index} d={segment.line} fill="none" stroke="currentColor" strokeWidth={signal.tone === "neutral" ? 1.5 : 2} strokeLinejoin="round" strokeLinecap="round" />)}
    {last?.value != null && <circle cx={(lastIndex / Math.max(points.length - 1, 1) * 120).toFixed(1)} cy={(24 - (last.value - low) / span * 20).toFixed(1)} r={signal.tone === "neutral" ? 2.2 : 3} fill="currentColor" />}
  </svg>;
}

const shortLabel = (indicator: { id: string; label: string }) => ({ inflation_cpi: "CPI inflation", exports_pct_gdp: "Exports · % GDP" } as Record<string, string>)[indicator.id] ?? indicator.label;

export default function OverviewDashboard({ catalog, overview, selection, onCountry, onRefresh, refreshing, error }: Props) {
  const country = selection.countries[0];
  const cards: Card[] = overview?.cards ?? catalog.indicators.filter(item => item.source === "world_bank").map(indicator => ({ indicator, value: null, period: null, previous_value: null, previous_period: null, change: null, change_unit: "", lineage: null, warnings: [] }));
  const [monthly, setMonthly] = useState<Series | null>(null);
  // The globe and ranking show one headline variable, picked by clicking its tile or from the globe's title menu.
  const [mapIndicator, setMapIndicator] = useState("gdp_growth");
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
  const monthlyRows = monthly?.observations.filter(row => row.value != null) ?? [];
  const latestMonthly = monthlyRows.at(-1);
  // The monthly tile's trend: the last three years, compared with the same month a year earlier.
  const monthlyCard: Card | null = monthly && latestMonthly ? { indicator: monthly.indicator, value: latestMonthly.value, period: latestMonthly.period, previous_value: monthlyRows.at(-13)?.value ?? null, previous_period: monthlyRows.at(-13)?.period ?? null, change: null, change_unit: "", lineage: null, warnings: [], sparkline: monthlyRows.slice(-36) } : null;

  return <div className="macro-dashboard">
    <section className="snapshot-strip" aria-label="Economic snapshot">
      <div className="snapshot-heading"><h1>Macroeconomics</h1><div className="snapshot-country"><MultiSelect single label="Overview country" options={countryOptions(catalog)} value={[country]} onChange={next => onCountry(next[0])} /></div><span>World Bank · annual observations</span><button onClick={onRefresh} className="snapshot-refresh" disabled={refreshing} aria-label="Refresh dashboard"><RefreshCw size={13} className={refreshing ? "spin" : ""} /></button></div>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      <div className="snapshot-metrics">{cards.map(card => <button type="button" aria-label={`Show ${card.indicator.label} on the globe`} aria-pressed={mapIndicator === card.indicator.id} className={`snapshot-metric ${mapIndicator === card.indicator.id ? "is-selected" : ""}`} key={card.indicator.id} onClick={() => setMapIndicator(card.indicator.id)}>
        <span>{shortLabel(card.indicator)}</span><Value id={card.indicator.id} value={card.value}>{formatValue(card.value, card.indicator.unit, true)}</Value><small>{card.period ?? "Loading"}</small>
        <ChangeChip card={card} />
        <MiniTrend card={card} />
      </button>)}
      <div aria-label="Monthly CPI inflation" role="group" className="snapshot-metric">
        <span>CPI · monthly</span><Value id="cpi_monthly" value={latestMonthly?.value}>{formatValue(latestMonthly?.value, "percent")}</Value><small>{latestMonthly ? `${latestMonthly.period} · OECD` : "No monthly data"}</small>
        {monthlyCard && <MiniTrend card={monthlyCard} />}
      </div></div>
    </section>

    <div className="monitor-grid">
      <WorldMap catalog={catalog} indicatorId={mapIndicator} options={cards.map(card => ({ id: card.indicator.id, label: shortLabel(card.indicator) }))} onIndicator={setMapIndicator} country={country} onCountry={onCountry} />
      <ReleasesPanel />
    </div>


  </div>;
}
