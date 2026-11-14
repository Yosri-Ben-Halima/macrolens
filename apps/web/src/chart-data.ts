import type {
  LineData,
  UTCTimestamp,
  WhitespaceData,
} from "lightweight-charts";
import type { Series } from "./types";

export function periodToTime(period: string): UTCTimestamp {
  const match = /^(\d{4})(?:-(0[1-9]|1[0-2]))?$/.exec(period);
  if (!match || Number(match[1]) < 1000) {
    throw new Error(`Invalid observation period: ${period}`);
  }
  return (Date.UTC(Number(match[1]), Number(match[2] ?? 1) - 1, 1) /
    1000) as UTCTimestamp;
}

export function prepareChartData(series: Series) {
  const monthly = series.indicator.frequency === "M";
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
      const period = monthly
        ? `${year}-${String(date.getUTCMonth() + 1).padStart(2, "0")}`
        : year;
      timeline.push({ time: periodToTime(period), period });
      if (monthly) date.setUTCMonth(date.getUTCMonth() + 1);
      else date.setUTCFullYear(date.getUTCFullYear() + 1);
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
