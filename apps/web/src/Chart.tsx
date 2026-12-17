import { useEffect, useRef, useState, type RefObject } from "react";
import { Download } from "lucide-react";
import {
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  LineType,
  createChart,
  createSeriesMarkers,
} from "lightweight-charts";
import type { IChartApi, Time, UTCTimestamp } from "lightweight-charts";
import type { Catalog, Series } from "./types";
import { formatValue, sourceName, unitFor } from "./types";
import { exportSourceLines, latestWindow, prepareChartData, presetWindow, rangePresets, timeWindow } from "./chart-data";
import { chartPalettes, useTheme } from "./theme";

function timestamp(time: Time): number {
  if (typeof time === "number") return time;
  if (typeof time === "string") return Date.parse(time) / 1000;
  return Date.UTC(time.year, time.month - 1, time.day) / 1000;
}
/** Shows the observations at timeline indexes first..last, by date, so the chart keeps its own margins. */
function show(chart: IChartApi, times: number[], [first, last]: [number, number]) {
  if (times.length) chart.timeScale().setVisibleRange({ from: times[first] as UTCTimestamp, to: times[last] as UTCTimestamp });
}

/** Puts the chart on a newly requested span of years, else where the user left it, else the latest observations. */
function place(chart: IChartApi, times: number[], visible: { from: number; to: number } | null,
  wanted: [number, number] | null | undefined, applied: { current: string }) {
  const key = wanted ? wanted.join("-") : "";
  let span = latestWindow(times.length);
  if (wanted && key !== applied.current) {
    span = timeWindow(times, Date.UTC(wanted[0], 0, 1) / 1000, Date.UTC(wanted[1], 11, 31) / 1000);
    applied.current = key;
  } else if (visible) span = timeWindow(times, visible.from, visible.to);
  show(chart, times, span);
}

export default function Chart({
  series,
  catalog,
  type = "line",
  compact = false,
  height,
  exportRef,
  window: requested = null,
  onVisibleChange,
  hidden = [],
  onToggleCountry,
}: {
  series: Series;
  catalog: Catalog;
  type?: "line" | "bar";
  compact?: boolean;
  height?: number;
  /** Country codes whose lines are left out, so the axis rescales to the rest. */
  hidden?: string[];
  /** When given, legend entries become buttons that hide or show a country. */
  onToggleCountry?: (country: string) => void;
  /** When given, the card header owns PNG export and the chart's own Download button is hidden. */
  exportRef?: RefObject<(() => void) | null>;
  /** A span of years to show (set by Ask); the chart jumps to it when it changes. */
  window?: [number, number] | null;
  /** Reports the first and last visible period after the user pans, zooms or picks a range. */
  onVisibleChange?: (start: string, end: string) => void;
}) {
  const theme = useTheme();
  const palette = chartPalettes[theme];
  const colors = palette.series;
  const hiddenKey = hidden.join(",");
  const container = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [preset, setPreset] = useState<string | null>(null);
  const times = useRef<number[]>([]);
  // The visible span survives rebuilds (expand, theme, chart type), so the user keeps their place.
  const visible = useRef<{ from: number; to: number } | null>(null);
  const appliedWindow = useRef("");
  const windowKey = requested ? requested.join("-") : "";
  const wanted = useRef(requested);
  const reportVisible = useRef(onVisibleChange);
  useEffect(() => { wanted.current = requested; reportVisible.current = onVisibleChange; });
  const [hover, setHover] = useState<{
    period: string;
    rows: {
      country: string;
      value: number | null;
      source: string;
      color: string;
    }[];
  } | null>(null);
  const chartHeight = height ?? (compact ? 200 : 300);
  const unit = unitFor(series);
  useEffect(() => {
    const element = container.current;
    if (!element) return;
    setReady(false);
    setError("");
    setHover(null);
    let chart: IChartApi | null = null;
    let observer: ResizeObserver | null = null;
    let reportTimer: ReturnType<typeof setTimeout> | undefined;
    try {
      const data = prepareChartData(series);
      const hiddenSet = new Set(hiddenKey ? hiddenKey.split(",") : []);
      const periods = new Map(
        data.timeline.map((point) => [Number(point.time), point.period]),
      );
      const formatTime = (time: Time) => periods.get(timestamp(time)) ?? "";
      chart = createChart(element, {
        autoSize: true,
        height: chartHeight,
        rightPriceScale: { visible: false },
        layout: {
          background: { type: ColorType.Solid, color: palette.background },
          textColor: palette.text,
          fontFamily: "'IBM Plex Mono', ui-monospace, monospace",
          fontSize: compact ? 10 : 11,
          attributionLogo: true,
        },
        grid: {
          vertLines: { visible: false },
          horzLines: { color: palette.grid },
        },
        // Values read from the left, next to where the eye starts each line.
        leftPriceScale: {
          visible: true,
          borderVisible: false,
          scaleMargins: { top: 0.12, bottom: 0.1 },
          // Keeps the top tick label inside the canvas instead of half cut off.
          entireTextOnly: true,
        },
        timeScale: {
          borderColor: palette.grid,
          timeVisible: false,
          secondsVisible: false,
          tickMarkFormatter: (time: Time) => formatTime(time),
          minBarSpacing: 0.5,
          rightOffset: 1,
          fixLeftEdge: true,
          fixRightEdge: true,
        },
        crosshair: {
          mode: CrosshairMode.Normal,
          vertLine: { color: palette.crosshair, style: LineStyle.Dashed, width: 1, labelBackgroundColor: palette.label },
          horzLine: { color: palette.crosshairSoft, labelBackgroundColor: palette.label },
        },
        localization: { locale: "en-US", timeFormatter: formatTime },
        handleScroll: {
          mouseWheel: false,
          pressedMouseMove: true,
          horzTouchDrag: true,
          vertTouchDrag: false,
        },
        handleScale: {
          axisPressedMouseMove: true,
          mouseWheel: true,
          pinch: true,
        },
      });
      chartRef.current = chart;
      for (const [index, country] of data.countries.entries()) {
        if (hiddenSet.has(country.country)) continue;
        const color = colors[index % colors.length];
        const common = {
          color,
          priceScaleId: "left",
          priceLineVisible: false,
          lastValueVisible: false,
          priceFormat: {
            type: "custom" as const,
            formatter: (value: number) => formatValue(value, unit, true),
            minMove:
              series.indicator.unit === "persons" &&
              series.transform === "level"
                ? 1
                : 0.01,
          },
        };
        if (type === "bar") {
          chart
            .addSeries(HistogramSeries, { ...common, base: 0 })
            .setData(country.data);
        } else {
          // One line per contiguous run: whitespace alone would still connect across nulls.
          const segments = country.segments.length ? country.segments : [[]];
          for (const [segmentIndex, segment] of segments.entries()) {
            const line = chart.addSeries(LineSeries, {
              ...common,
              lineType: LineType.Simple,
              lineWidth: 2,
              pointMarkersVisible: false,
              crosshairMarkerVisible: true,
              crosshairMarkerRadius: 4,
              crosshairMarkerBorderColor: palette.background,
              crosshairMarkerBackgroundColor: color,
            });
            // A dot marks where each line ends, as in the monitor mockup.
            const end = segmentIndex === segments.length - 1 ? segment.at(-1) : undefined;
            if (end && "value" in end) createSeriesMarkers(line, [{ time: end.time, position: "atPriceMiddle", price: end.value, shape: "circle", color, size: 0.6 }]);
            if (segmentIndex === 0) {
              const points = new Map(
                segment.map((point) => [point.time, point]),
              );
              line.setData(
                data.timeline.map(({ time }) => points.get(time) ?? { time }),
              );
            } else line.setData(segment);
          }
        }
      }
      times.current = data.timeline.map(point => Number(point.time));
      place(chart, times.current, visible.current, wanted.current, appliedWindow);
      chart.timeScale().subscribeVisibleTimeRangeChange(range => {
        const all = times.current;
        if (!range || !all.length) return;
        const [first, last] = timeWindow(all, timestamp(range.from), timestamp(range.to));
        visible.current = { from: all[first], to: all[last] };
        clearTimeout(reportTimer);
        reportTimer = setTimeout(() => reportVisible.current?.(data.timeline[first].period, data.timeline[last].period), 300);
      });
      chart.subscribeCrosshairMove((param) => {
        const pointTime =
          param.time === undefined ? undefined : timestamp(param.time);
        const period =
          pointTime === undefined ? undefined : periods.get(pointTime);
        if (
          !period ||
          !param.point ||
          param.point.x < 0 ||
          param.point.y < 0 ||
          param.point.x > element.clientWidth ||
          param.point.y > chartHeight
        ) {
          setHover(null);
          return;
        }
        setHover({
          period,
          rows: data.countries.map((country, index) => {
            const point = country.data.find((row) => row.time === pointTime);
            const lineage = series.lineage.find(
              (row) => row.country === country.country,
            );
            return {
              country:
                catalog.countries.find((row) => row.code === country.country)
                  ?.label ?? country.country,
              value: point && "value" in point ? point.value : null,
              source: lineage
                ? `${sourceName(lineage.source)} · ${lineage.data_mode}${lineage.is_fallback ? " fallback" : ""}`
                : sourceName(series.indicator.source),
              color: colors[index % colors.length],
            };
          }),
        });
      });
      observer = new ResizeObserver(() => {
        chart?.applyOptions({ height: chartHeight });
      });
      observer.observe(element);
      setReady(true);
    } catch {
      setError("Chart unavailable. Please retry.");
    }
    return () => {
      clearTimeout(reportTimer);
      observer?.disconnect();
      if (chartRef.current === chart) chartRef.current = null;
      chart?.remove();
    };
  }, [series, catalog, type, compact, chartHeight, unit, palette, colors, hiddenKey]);

  // Ask can request a span of years; the chart moves there once, then the user is free to pan away.
  useEffect(() => {
    if (!ready || !chartRef.current || !windowKey || windowKey === appliedWindow.current) return;
    place(chartRef.current, times.current, visible.current, wanted.current, appliedWindow);
    setPreset(null);
  }, [ready, windowKey]);

  function choose(label: string, span: [number, number]) {
    if (!chartRef.current) return;
    show(chartRef.current, times.current, span);
    setPreset(label);
  }

  function download() {
    const chart = chartRef.current;
    if (!chart) return;
    try {
      const image = chart.takeScreenshot();
      const output = document.createElement("canvas");
      const ratio = window.devicePixelRatio || 1;
      const width = image.width / ratio;
      const sourceLines = exportSourceLines(
        series,
        (code) => catalog.countries.find((row) => row.code === code)?.label ?? code,
        colors,
      );
      const headerHeight = 76 + sourceLines.length * 17;
      output.width = image.width;
      output.height = image.height + (headerHeight + 24) * ratio;
      const context = output.getContext("2d");
      if (!context) throw new Error("Canvas unavailable");
      context.scale(ratio, ratio);
      context.fillStyle = palette.background;
      context.fillRect(0, 0, width, output.height / ratio);
      context.fillStyle = palette.title;
      context.font = "600 16px Inter, sans-serif";
      context.fillText(
        `MacroLens · ${series.indicator.label}`,
        18,
        27,
        width - 36,
      );
      context.font = "11px Inter, sans-serif";
      context.fillStyle = palette.text;
      const periods = series.observations.map((row) => row.period).sort();
      context.fillText(
        `${unit} · ${periods[0] ?? "No observations"} — ${periods.at(-1) ?? ""} · ${series.transform}`,
        18,
        49,
        width - 36,
      );
      sourceLines.forEach((line, index) => {
        const y = 69 + index * 17;
        context.fillStyle = line.color;
        context.fillRect(18, y - 6, 12, 3);
        context.fillStyle = palette.text;
        context.fillText(line.text, 36, y, width - 54);
      });
      context.drawImage(image, 0, headerHeight, width, image.height / ratio);
      context.font = "9px Inter, sans-serif";
      context.fillStyle = palette.text;
      context.fillText(
        "Charting by TradingView Lightweight Charts™",
        18,
        output.height / ratio - 7,
        Math.max(width - 100, 1),
      );
      const link = document.createElement("a");
      link.download = `macrolens-${series.indicator.id}-${series.transform}.png`;
      link.href = output.toDataURL("image/png");
      link.click();
    } catch {
      setError("PNG export failed. Please retry.");
    }
  }
  useEffect(() => {
    if (!exportRef) return;
    exportRef.current = ready ? download : null;
    return () => { exportRef.current = null; };
  });
  return (
    <>
      <div
        className={`chart-wrap${compact ? " chart-compact" : ""}`}
        style={{
          position: "relative",
          height: chartHeight,
          minHeight: chartHeight,
        }}
      >
        <div
          ref={container}
          className="plot lightweight-chart"
          style={{ width: "100%", height: chartHeight, minHeight: chartHeight }}
          role="img"
          aria-label={`${series.indicator.label} over time, in ${unit}. Missing observations remain gaps.`}
          // Panning or zooming by hand leaves any range button.
          onPointerDown={() => setPreset(null)}
          onWheel={() => setPreset(null)}
        />
        {!ready && !error && (
          <div className="chart-loading" role="status">
            Drawing observations…
          </div>
        )}
        {hover && (
          <div
            className="chart-tooltip"
            style={{
              position: "absolute",
              top: 8,
              left: 8,
              maxWidth: "82%",
              zIndex: 3,
              pointerEvents: "none",
              border: `1px solid ${palette.grid}`,
              borderRadius: 6,
              background: palette.background,
              color: palette.title,
              padding: "9px 11px",
              fontSize: 10,
              boxShadow: "0 3px 10px #152b4610",
            }}
          >
            <strong>{hover.period}</strong>
            {hover.rows.map((row) => (
              <div key={row.country} style={{ marginTop: 5 }}>
                <span style={{ color: row.color }}>{row.country}: </span>
                <strong>{formatValue(row.value, unit)}</strong>{" "}
                <span>{unit}</span>
                <span
                  style={{ display: "block", color: palette.text, fontSize: 9 }}
                >
                  {row.value === null ? "Missing observation" : row.source}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
      {error && (
        <p className="notice" role="status">
          {error}
        </p>
      )}
      {series.countries.length > 1 && (
        <div
          aria-label="Chart legend"
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: 12,
            padding: "5px 0 10px",
            fontSize: 10,
          }}
        >
          {series.countries.map((country, index) => {
            const Tag = onToggleCountry ? "button" : "span";
            const off = hidden.includes(country);
            return <Tag
              key={country}
              {...(onToggleCountry ? { type: "button" as const, "aria-pressed": !off, title: off ? "Show this country" : "Hide this country", onClick: () => onToggleCountry(country) } : {})}
              className="chart-legend-item"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                color: palette.text,
                opacity: off ? 0.4 : 1,
                textDecoration: off ? "line-through" : undefined,
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  width: 12,
                  height: 3,
                  background: colors[index % colors.length],
                }}
              />
              {catalog.countries.find((row) => row.code === country)?.label ??
                country}
            </Tag>;
          })}
        </div>
      )}
      {!compact && (
        <div className="chart-foot">
          <span>
            Scroll to zoom · drag to pan
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div className="chart-ranges" role="group" aria-label={`${series.indicator.label} visible period`}>
              {rangePresets(series.indicator.frequency).map(({ label, years }) => (
                <button key={label} type="button" aria-pressed={preset === label} disabled={!ready}
                  onClick={() => choose(label, presetWindow(times.current, years))}>{label}</button>
              ))}
              <button type="button" aria-pressed={preset === "Max"} disabled={!ready}
                onClick={() => choose("Max", [0, Math.max(0, times.current.length - 1)])}>Max</button>
            </div>
            {!exportRef && <button className="text-button" onClick={download} disabled={!ready}><Download size={14} /> Download PNG</button>}
          </div>
        </div>
      )}
    </>
  );
}
