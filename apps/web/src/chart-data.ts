import type {
  LineData,
  UTCTimestamp,
  WhitespaceData,
} from "lightweight-charts";
import type { Series } from "./types";
import { sourceName } from "./types";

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

/**
 * Provider warnings worth showing in the interface. The standard note that missing observations stay gaps is
 * dropped: the chart already shows gaps as breaks, and Ask still receives the full warning list from the API.
 */
export function displayWarnings(warnings: string[]): string[] {
  return warnings.filter((warning) => !warning.startsWith("Missing observations remain gaps"));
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
