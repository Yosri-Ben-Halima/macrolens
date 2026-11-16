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
