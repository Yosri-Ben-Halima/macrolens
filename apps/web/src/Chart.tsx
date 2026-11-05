import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";

import type { Catalog, Series } from "./types";
import { unitFor } from "./types";
const colors = ["#00845f", "#4575b4", "#ae6b17", "#995480", "#506a62"];
export default function Chart({
  series,
  catalog,
  type = "line",
}: {
  series: Series;
  catalog: Catalog;
  type?: "line" | "bar";
}) {
  const container = useRef<HTMLDivElement>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    let disposed = false;
    const element = container.current;
    setReady(false);
    setError(false);
    import("plotly.js-basic-dist-min")
      .then(async ({ default: Plotly }) => {
        if (disposed || !element) return;
        const unit = unitFor(series);
        const traces = series.countries.map((country, index) => {
          const values = series.observations.filter(
            (row) => row.country === country,
          );
          return {
            name:
              catalog.countries.find((c) => c.code === country)?.label ??
              country,
            x: values.map((row) => row.period),
            y: values.map((row) => row.value),
            type: type === "bar" ? ("bar" as const) : ("scatter" as const),
            mode: "lines+markers" as const,
            connectgaps: false,
            line: { color: colors[index], width: 2.5 },
            marker: { color: colors[index], size: 4 },
            hovertemplate: `%{x}<br>%{y:,.2f} ${unit}<extra>%{fullData.name}</extra>`,
          };
        });
        await Plotly.react(
          element,
          traces,
          {
            autosize: true,
            height: 330,
            margin: { l: 62, r: 18, t: 18, b: 55 },
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            font: { family: "Inter, sans-serif", size: 11, color: "#52635a" },
            xaxis: {
              type: "category",
              nticks: 8,
              showgrid: false,
              zeroline: false,
              tickangle: 0,
            },
            yaxis: {
              gridcolor: "#e7ece8",
              zerolinecolor: "#c8d6ce",
              automargin: true,
              title: { text: unit, font: { size: 10 } },
            },
            legend: { orientation: "h", x: 0, y: -0.17 },
            hovermode: "x unified",
            dragmode: "zoom",
            showlegend: series.countries.length > 1,
          },
          { responsive: true, displayModeBar: false, scrollZoom: false },
        );
        if (!disposed) setReady(true);
      })
      .catch(() => {
        if (!disposed) setError(true);
      });
    const resize = new ResizeObserver(() => {
      if (element)
        import("plotly.js-basic-dist-min")
          .then(({ default: Plotly }) => Plotly.Plots.resize(element))
          .catch(() => {});
    });
    if (element) resize.observe(element);
    return () => {
      disposed = true;
      resize.disconnect();
      if (element)
        import("plotly.js-basic-dist-min")
          .then(({ default: Plotly }) => Plotly.purge(element))
          .catch(() => {});
    };
  }, [series, catalog, type]);
  async function download() {
    if (!container.current) return;
    try {
      const { default: Plotly } = await import("plotly.js-basic-dist-min");
      const label = series.lineage
        .map((l) => `${l.source} · ${l.country} · ${l.data_mode}`)
        .join(" | ");
      await Plotly.relayout(container.current, {
        annotations: [
          {
            text: `${series.indicator.label} · ${unitFor(series)}<br>${label}`,
            x: 0,
            y: 1.2,
            xref: "paper",
            yref: "paper",
            showarrow: false,
            xanchor: "left",
            font: { size: 11 },
          },
        ],
        margin: { l: 62, r: 18, t: 70, b: 55 },
      });
      await Plotly.downloadImage(container.current, {
        format: "png",
        width: 1400,
        height: 650,
        filename: `macrolens-${series.indicator.id}-${series.transform}`,
      });
      await Plotly.relayout(container.current, {
        annotations: [],
        margin: { l: 62, r: 18, t: 18, b: 55 },
      });
    } catch {
      setError(true);
    }
  }
  return (
    <>
      <div className="chart-wrap">
        <div
          ref={container}
          className="plot"
          role="img"
          aria-label={`${series.indicator.label} over time. Exact observations are available in the data table below.`}
        />
        {!ready && !error && (
          <div className="chart-loading" role="status">
            Drawing observations…
          </div>
        )}
        {error && (
          <p className="notice">
            Chart unavailable. Use the accessible data table below.
          </p>
        )}
      </div>
      <div className="chart-foot">
        <span>
          Drag to zoom · double-click to reset · missing observations remain
          gaps
        </span>
        <button className="text-button" onClick={download} disabled={!ready}>
          <Download size={14} /> Download PNG
        </button>
      </div>
    </>
  );
}
