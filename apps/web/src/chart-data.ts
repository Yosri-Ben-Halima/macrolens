import type {
  LineData,
  UTCTimestamp,
  WhitespaceData,
} from "lightweight-charts";
import type { Indicator, Observation, Series } from "./types";
import { frequencyLabel, sourceName } from "./types";

/** Annual (YYYY), quarterly (YYYY-Qn) and monthly (YYYY-MM) periods, placed at their first day. */
export function periodToTime(period: string): UTCTimestamp {
  const match = /^(\d{4})(?:-(0[1-9]|1[0-2])|-Q([1-4]))?$/.exec(period);
  if (!match || Number(match[1]) < 1000) {
    throw new Error(`Invalid observation period: ${period}`);
  }
  const month = match[3] ? (Number(match[3]) - 1) * 3 : Number(match[2] ?? 1) - 1;
  return (Date.UTC(Number(match[1]), month, 1) / 1000) as UTCTimestamp;
}

export function prepareChartData(series: Series) {
  const frequency = series.indicator.frequency;
  const months = frequency === "M" ? 1 : frequency === "Q" ? 3 : 12;
  const observations = series.observations.filter((row) =>
    series.countries.includes(row.country),
  );
  const times = observations.map((row) => periodToTime(row.period));
  const timeline: { time: UTCTimestamp; period: string }[] = [];
  if (times.length) {
    const date = new Date(Math.min(...times) * 1000);
    const end = Math.max(...times) * 1000;
    while (date.getTime() <= end) {
      const year = String(date.getUTCFullYear());
      const period = frequency === "M"
        ? `${year}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`
        : frequency === "Q"
          ? `${year}-Q${Math.floor(date.getUTCMonth() / 3) + 1}`
          : year;
      timeline.push({ time: periodToTime(period), period });
      date.setUTCMonth(date.getUTCMonth() + months);
    }
  }
  const countries = series.countries.map((country) => {
    const values = new Map(
      observations
        .filter((row) => row.country === country)
        .map((row) => [row.period, row.value]),
    );
    const data: (LineData<UTCTimestamp> | WhitespaceData<UTCTimestamp>)[] = [];
    const segments: LineData<UTCTimestamp>[][] = [];
    let segment: LineData<UTCTimestamp>[] = [];
    for (const { time, period } of timeline) {
      const value = values.get(period);
      if (value == null || !Number.isFinite(value)) {
        data.push({ time });
        if (segment.length) segments.push(segment);
        segment = [];
      } else {
        const point = { time, value };
        data.push(point);
        segment.push(point);
      }
    }
    if (segment.length) segments.push(segment);
    return { country, data, segments };
  });
  return { timeline, countries };
}

/**
 * One line per country for an exported PNG: the colour its series is drawn in (the same order as the
 * on-screen legend), its name, and its provenance. Without the colour a multi-country image cannot be read.
 */
export function exportSourceLines(series: Series, countryLabel: (code: string) => string, colors: readonly string[]) {
  return series.lineage.map((line) => {
    const index = series.countries.indexOf(line.country);
    return {
      color: colors[(index < 0 ? 0 : index) % colors.length],
      text: `${countryLabel(line.country)} · ${sourceName(line.source)} · ${line.source_code} · ${line.data_mode}${line.is_fallback ? " fallback" : ""} · retrieved ${line.retrieved_at.slice(0, 10)}`,
    };
  });
}

/** API warnings that `dataNotes` and `uncoveredNotes` restate with country names and exact periods. */
const restated = /^(Missing observations remain gaps|Some published values are flagged|Some provider observations are estimates)|: requested (start|end) .* source (coverage|period) |: no observed values in the selected window|left as a gap\.$/;

const interval = (start: string, end: string) => (start === end ? start : `${start}–${end}`);
const list = new Intl.ListFormat("en-GB");

/** Runs of consecutive rows that match, as "2003–2005, 2009". Rows are one country's, in period order, gaps included. */
function runs(rows: Observation[], matches: (row: Observation) => boolean): string {
  const found: [string, string][] = [];
  rows.forEach((row, index) => {
    if (!matches(row)) return;
    if (index && matches(rows[index - 1])) found[found.length - 1][1] = row.period;
    else found.push([row.period, row.period]);
  });
  return found.map(([start, end]) => interval(start, end)).join(", ");
}

/** What a reader should know about a plot's data: which country, which periods. Other API warnings are kept as sent. */
export function dataNotes(series: Series, countryLabel: (code: string) => string): string[] {
  const covered = series.countries.flatMap(code => {
    const rows = series.observations.filter(row => row.country === code);
    const observed = rows.filter(row => row.value !== null);
    // Cut to the country's own first and last value, so only real holes count as missing.
    return observed.length ? [{ name: countryLabel(code), rows: rows.slice(rows.indexOf(observed[0]), rows.indexOf(observed[observed.length - 1]) + 1) }] : [];
  });
  const start = covered.map(item => item.rows[0].period).sort()[0];
  const end = covered.map(item => item.rows[item.rows.length - 1].period).sort().at(-1);
  const notes = covered.flatMap(({ name, rows }) => {
    const [from, to] = [rows[0].period, rows[rows.length - 1].period];
    const missing = runs(rows, row => row.value === null);
    const flagged = runs(rows, row => !!row.quality_flag);
    const estimated = runs(rows, row => row.status === "E");
    const parts = [
      from !== start || to !== end ? `data covers ${interval(from, to)} only` : "",
      missing && `no data for ${missing}`,
      flagged && `flagged as unreliable and left out of calculations: ${flagged}`,
      estimated && `provider estimates: ${estimated}`,
    ].filter(Boolean);
    return parts.length ? [`${name}: ${parts.join("; ")}.`] : [];
  });
  return [...notes, ...series.warnings.filter(warning => !restated.test(warning))];
}

/** Selected countries an indicator has no data for, and the years its other frequencies do cover. */
export function uncoveredNotes(indicator: Indicator, variants: Indicator[], selected: string[], countryLabel: (code: string) => string): { countries: string[]; summary: string; alternatives: string[] } | null {
  const availability = indicator.availability ?? {};
  const known = Object.keys(availability).length > 0;
  const codes = selected.filter(code => !indicator.countries.includes(code) || (known && !availability[code]));
  if (!codes.length) return null;
  const missing = `No ${frequencyLabel(indicator.frequency).toLowerCase()} data from ${sourceName(indicator.source)} for`;
  return {
    countries: codes.map(countryLabel),
    summary: codes.length > 6 ? `${missing} ${codes.length} of ${selected.length} selected countries.` : `${missing} ${list.format(codes.map(countryLabel))}.`,
    alternatives: variants.filter(variant => variant.id !== indicator.id).flatMap(variant => {
      const spans = codes.flatMap(code => {
        const span = variant.availability?.[code];
        return span ? [`${countryLabel(code)} (${interval(span.start, span.end)})`] : [];
      });
      return spans.length ? [`${frequencyLabel(variant.frequency)} data is available for ${list.format(spans)}.`] : [];
    }),
  };
}

/** Observations a chart opens on: the latest ones, so long histories start readable and older data is a drag away. */
export const defaultWindowSize = 50;

/** Range buttons per frequency, in years: the spans that hold enough points to read at that frequency. */
export function rangePresets(frequency: string): { label: string; years: number }[] {
  const years = frequency === "M" ? [1, 3, 5, 10] : frequency === "Q" ? [2, 5, 10, 20] : [10, 20, 50];
  return years.map(span => ({ label: `${span}Y`, years: span }));
}

/** First and last timeline index of the latest `size` observations. */
export function latestWindow(count: number, size = defaultWindowSize): [number, number] {
  return [Math.max(0, count - size), Math.max(0, count - 1)];
}

/** Timeline indexes inside [from, to] (UTC seconds); the latest window when none fall inside. */
export function timeWindow(times: number[], from: number, to: number): [number, number] {
  const first = times.findIndex(time => time >= from);
  const last = times.reduce((found, time, index) => (time <= to ? index : found), -1);
  return first === -1 || last < first ? latestWindow(times.length) : [first, last];
}

/** The last `years` years of the timeline, ending at its latest observation. */
export function presetWindow(times: number[], years: number): [number, number] {
  if (!times.length) return [0, 0];
  const end = new Date(times[times.length - 1] * 1000);
  const from = Date.UTC(end.getUTCFullYear() - years, end.getUTCMonth(), end.getUTCDate()) / 1000;
  // Exclusive start: "1Y" of monthly data ending 2025-06 is 2024-07 to 2025-06, twelve points.
  return timeWindow(times, from + 1, times[times.length - 1]);
}
