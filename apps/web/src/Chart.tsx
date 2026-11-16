import { useEffect, useRef, useState, type RefObject } from "react";
import { Download, RotateCcw } from "lucide-react";
import {
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineType,
  createChart,
} from "lightweight-charts";
import type { IChartApi, Time } from "lightweight-charts";
import type { Catalog, Series } from "./types";
import { formatValue, unitFor } from "./types";
import { exportSourceLines, prepareChartData } from "./chart-data";
import { chartPalettes, useTheme } from "./theme";

const sourceName = (source: string) =>
  source === "world_bank" ? "World Bank" : source === "ecb" ? "ECB" : source;
function timestamp(time: Time): number {
  if (typeof time === "number") return time;
  if (typeof time === "string") return Date.parse(time) / 1000;
  return Date.UTC(time.year, time.month - 1, time.day) / 1000;
}
export default function Chart({
  series,
  catalog,
  type = "line",
  compact = false,
  height,
  exportRef,
}: {
  series: Series;
  catalog: Catalog;
  type?: "line" | "bar";
  compact?: boolean;
  height?: number;
  /** When given, the card header owns PNG export and the chart's own Download button is hidden. */
  exportRef?: RefObject<(() => void) | null>;
}) {
  const theme = useTheme();
  const palette = chartPalettes[theme];
  const colors = palette.series;
  const container = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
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
    try {
      const data = prepareChartData(series);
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
          fontFamily: "Inter, sans-serif",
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
          scaleMargins: { top: 0.15, bottom: 0.12 },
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
          vertLine: { color: palette.crosshair, labelBackgroundColor: palette.label },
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
              lineWidth: compact ? 2 : 3,
              pointMarkersVisible: true,
              pointMarkersRadius: compact ? 2 : 3,
              crosshairMarkerVisible: true,
            });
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
      chart.timeScale().fitContent();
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
      setError("Chart unavailable. Use the underlying data table.");
    }
    return () => {
      observer?.disconnect();
      if (chartRef.current === chart) chartRef.current = null;
      chart?.remove();
    };
  }, [series, catalog, type, compact, chartHeight, unit, palette, colors]);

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
      setError("PNG export failed. Retry or download the underlying CSV.");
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
          aria-label={`${series.indicator.label} over time, in ${unit}. Missing observations remain gaps; exact values are available in the data table.`}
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
          {series.countries.map((country, index) => (
            <span
              key={country}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                color: palette.text,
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
            </span>
          ))}
        </div>
      )}
      {!compact && (
        <div className="chart-foot">
          <span>
            Scroll to zoom · drag to pan · missing observations remain gaps
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <button
              className="text-button"
              onClick={() => chartRef.current?.timeScale().fitContent()}
              disabled={!ready}
              aria-label="Reset chart zoom"
            >
              <RotateCcw size={12} /> Reset
            </button>
            {!exportRef && <button className="text-button" onClick={download} disabled={!ready}><Download size={14} /> Download PNG</button>}
          </div>
        </div>
      )}
    </>
  );
}
