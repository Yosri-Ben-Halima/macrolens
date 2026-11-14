import { useEffect, useRef, useState } from "react";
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
import { prepareChartData } from "./chart-data";

const colors = ["#06a6c1", "#152b46", "#8471bb", "#b27b32", "#4c7b78"];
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
}: {
  series: Series;
  catalog: Catalog;
  type?: "line" | "bar";
  compact?: boolean;
  height?: number;
}) {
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
        layout: {
          background: { type: ColorType.Solid, color: "#ffffff" },
          textColor: "#607288",
          fontFamily: "Inter, sans-serif",
          fontSize: compact ? 10 : 11,
          attributionLogo: true,
        },
        grid: {
          vertLines: { visible: false },
          horzLines: { color: "#e8edf2" },
        },
        rightPriceScale: {
          borderVisible: false,
          scaleMargins: { top: 0.15, bottom: 0.12 },
        },
        timeScale: {
          borderColor: "#e8edf2",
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
          vertLine: { color: "#9bb3c4", labelBackgroundColor: "#152b46" },
          horzLine: { color: "#b8c8d3", labelBackgroundColor: "#152b46" },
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
  }, [series, catalog, type, compact, chartHeight, unit]);

  function download() {
    const chart = chartRef.current;
    if (!chart) return;
    try {
      const image = chart.takeScreenshot();
      const output = document.createElement("canvas");
      const ratio = window.devicePixelRatio || 1;
      const width = image.width / ratio;
      const sourceLines = series.lineage.map(
        (line) =>
          `${line.country} · ${sourceName(line.source)} · ${line.source_code} · ${line.data_mode}${line.is_fallback ? " fallback" : ""} · retrieved ${line.retrieved_at.slice(0, 10)}`,
      );
      const headerHeight = 76 + sourceLines.length * 17;
      output.width = image.width;
      output.height = image.height + (headerHeight + 24) * ratio;
      const context = output.getContext("2d");
      if (!context) throw new Error("Canvas unavailable");
      context.scale(ratio, ratio);
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, width, output.height / ratio);
      context.fillStyle = "#152b46";
      context.font = "600 16px Inter, sans-serif";
      context.fillText(
        `MacroLens · ${series.indicator.label}`,
        18,
        27,
        width - 36,
      );
      context.font = "11px Inter, sans-serif";
      context.fillStyle = "#607288";
      const periods = series.observations.map((row) => row.period).sort();
      context.fillText(
        `${unit} · ${periods[0] ?? "No observations"} — ${periods.at(-1) ?? ""} · ${series.transform}`,
        18,
        49,
        width - 36,
      );
      sourceLines.forEach((line, index) =>
        context.fillText(line, 18, 69 + index * 17, width - 36),
      );
      context.drawImage(image, 0, headerHeight, width, image.height / ratio);
      context.font = "9px Inter, sans-serif";
      context.fillStyle = "#607288";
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
              border: "1px solid #d5e0e9",
              borderRadius: 6,
              background: "#fff",
              color: "#152b46",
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
                  style={{ display: "block", color: "#607288", fontSize: 9 }}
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
                color: "#52677d",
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
            <button
              className="text-button"
              onClick={download}
              disabled={!ready}
            >
              <Download size={14} /> Download PNG
            </button>
          </div>
        </div>
      )}
    </>
  );
}
