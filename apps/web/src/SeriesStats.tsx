import { chartPalettes, useTheme } from "./theme";
import type { Catalog, Series } from "./types";
import { formatValue, unitFor } from "./types";

export interface CountryStats { country: string; latest: { value: number; period: string } | null; average: number | null; min: { value: number; period: string } | null; max: { value: number; period: string } | null; count: number }

/** Latest, average, min and max per country over observed values only, within [start, end] when given. */
export function seriesStats(series: Series, range?: [string, string] | null): CountryStats[] {
  return series.countries.map(country => {
    const rows = series.observations.filter(row => row.country === country && row.value != null && Number.isFinite(row.value)
      && (!range || (row.period >= range[0] && row.period <= range[1])))
      .sort((a, b) => a.period.localeCompare(b.period)) as { period: string; value: number }[];
    if (!rows.length) return { country, latest: null, average: null, min: null, max: null, count: 0 };
    const pick = (better: (a: number, b: number) => boolean) => rows.reduce((best, row) => better(row.value, best.value) ? row : best);
    return {
      country,
      latest: rows.at(-1)!,
      average: rows.reduce((sum, row) => sum + row.value, 0) / rows.length,
      min: pick((a, b) => a < b),
      max: pick((a, b) => a > b),
      count: rows.length,
    };
  });
}

export default function SeriesStats({ series, catalog, range, hidden = [], onToggle }: { series: Series; catalog: Catalog; range?: [string, string] | null; hidden?: string[]; onToggle?: (country: string) => void }) {
  const colors = chartPalettes[useTheme()].series;
  const unit = unitFor(series);
  const stats = seriesStats(series, range);
  const cell = (point: { value: number; period: string } | null) => point ? <>{formatValue(point.value, unit)} <small>{point.period}</small></> : "—";
  return <div className="series-stats-scroll"><table className="series-stats">
    <caption>{range ? `Observed values, ${range[0]} to ${range[1]}` : "Observed values"}</caption>
    <thead><tr><th scope="col">Country</th><th scope="col">Latest</th><th scope="col">Avg</th><th scope="col">Min</th><th scope="col">Max</th></tr></thead>
    <tbody>{stats.map((row, index) => {
      const label = catalog.countries.find(item => item.code === row.country)?.label ?? row.country;
      const swatch = <i aria-hidden="true" style={{ background: colors[index % colors.length] }} />;
      return <tr key={row.country} className={hidden.includes(row.country) ? "is-hidden" : undefined}>
      <th scope="row">{onToggle ? <button type="button" aria-pressed={!hidden.includes(row.country)} title={hidden.includes(row.country) ? `Show ${label} on the chart` : `Hide ${label} from the chart`} onClick={() => onToggle(row.country)}>{swatch}{label}</button> : <>{swatch}{label}</>}</th>
      <td>{cell(row.latest)}</td><td>{formatValue(row.average, unit)}</td><td>{cell(row.min)}</td><td>{cell(row.max)}</td>
    </tr>;
    })}</tbody>
  </table></div>;
}
