import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import embed from "vega-embed";
import type { Result } from "vega-embed";
import { loader } from "vega";
import type { ModelChart } from "./types";
import { chartPalettes, useTheme } from "./theme";

// The server already checked the spec; this loader is a second wall: nothing is ever fetched.
const blocked = loader();
const refuse = () => Promise.reject(new Error("External resources are not allowed."));
blocked.load = refuse;
blocked.sanitize = refuse;

/** A chart the agent described in Vega-Lite, drawn from the verified rows the server attached. */
export default function VegaChart({ chart }: { chart: ModelChart }) {
  const theme = useTheme();
  const palette = chartPalettes[theme];
  const container = useRef<HTMLDivElement>(null);
  const view = useRef<Result | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    let cancelled = false;
    setError("");
    const spec = { ...chart.spec, width: "container", height: 200, autosize: { type: "fit-x", contains: "padding" } };
    embed(element, spec as Parameters<typeof embed>[1], {
      actions: false,
      renderer: "svg",
      loader: blocked,
      config: {
        background: palette.background,
        font: "Inter, sans-serif",
        axis: { labelColor: palette.text, titleColor: palette.text, gridColor: palette.grid, domainColor: palette.grid, tickColor: palette.grid },
        legend: { labelColor: palette.text, titleColor: palette.text },
        title: { color: palette.title },
        header: { labelColor: palette.text, titleColor: palette.text },
        range: { category: [...palette.series] },
        mark: { color: palette.series[0] },
        view: { stroke: "transparent" },
      },
    }).then(
      (result) => {
        if (cancelled) result.finalize();
        else view.current = result;
      },
      () => { if (!cancelled) setError("Chart unavailable. The description could not be drawn."); },
    );
    return () => {
      cancelled = true;
      view.current?.finalize();
      view.current = null;
    };
  }, [chart, palette]);

  async function download() {
    if (!view.current) return;
    const link = document.createElement("a");
    link.download = `macrolens-${chart.chart_id}.png`;
    link.href = await view.current.view.toImageURL("png", 2);
    link.click();
  }

  // The spec as the model wrote it; the attached rows are already listed under the sources.
  const description = Object.fromEntries(Object.entries(chart.spec).filter(([key]) => key !== "datasets"));
  return (
    <figure className="model-chart">
      <figcaption>{chart.title}</figcaption>
      <div ref={container} className="model-chart-plot" role="img" aria-label={chart.description} />
      {error && <p className="notice" role="status">{error}</p>}
      <div className="model-chart-foot">
        <span>{chart.evidence_ids.join(", ")} · drawn from verified rows</span>
        <button className="text-button" onClick={() => void download()} disabled={!!error}><Download size={14} /> PNG</button>
      </div>
      <details className="model-chart-spec">
        <summary>Spec</summary>
        <pre>{JSON.stringify(description, null, 2)}</pre>
      </details>
    </figure>
  );
}
