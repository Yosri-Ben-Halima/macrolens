import { useEffect, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { geoArea, geoCentroid, geoGraticule10, geoOrthographic, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import world from "world-atlas/countries-110m.json";
import { api } from "./api";
import { isoNumeric } from "./iso-numeric";
import type { Catalog, WorldValues } from "./types";
import { formatValue } from "./types";

const WIDTH = 960, HEIGHT = 470, RADIUS = 222;
const topology = world as unknown as Topology<{ countries: GeometryCollection }>;
const features = (feature(topology, topology.objects.countries) as unknown as { features: { id?: string | number; properties: { name: string } }[] }).features
  .map(shape => ({ shape, code: isoNumeric[String(shape.id).padStart(3, "0")] ?? null, name: shape.properties.name }));
const graticule = geoGraticule10();
type Rotation = [number, number];

/** Turn the globe by a drag of (dx, dy) pixels: about a quarter degree per pixel, never past either pole. */
export function rotateBy([lambda, phi]: Rotation, dx: number, dy: number): Rotation {
  return [lambda + dx * 0.25, Math.max(-80, Math.min(80, phi - dy * 0.25))];
}

/** The rotation that puts a country in the middle of the globe. */
function facing(code: string): Rotation | null {
  const found = features.find(item => item.code === code);
  if (!found) return null;
  // Centre on the largest landmass, so France faces us rather than the Atlantic between Paris and Guiana.
  const geometry = (found.shape as unknown as { geometry: { type: string; coordinates: unknown[] } }).geometry;
  const parts = geometry.type === "MultiPolygon" ? geometry.coordinates.map(coordinates => ({ type: "Polygon", coordinates })) : [geometry];
  const main = parts.reduce((a, b) => geoArea(b as never) > geoArea(a as never) ? b : a);
  const [lon, lat] = geoCentroid(main as never);
  return [-lon, Math.max(-80, Math.min(80, -lat))];
}

/** Colour for a value: diverging around zero when the data has both signs, otherwise by rank. */
export function fillFor(value: number | undefined, scale: { diverging: boolean; extent: number; sorted: number[] }) {
  if (value == null) return "var(--map-empty)";
  if (scale.diverging) {
    const share = Math.round(Math.min(Math.abs(value) / scale.extent, 1) * 100);
    return `color-mix(in srgb, var(${value < 0 ? "--map-neg" : "--map-pos"}) ${share}%, var(--map-zero))`;
  }
  const rank = scale.sorted.findIndex(item => item >= value);
  return `color-mix(in srgb, var(--map-pos) ${Math.round((rank / Math.max(scale.sorted.length - 1, 1)) * 100)}%, var(--map-zero))`;
}

export function mapScale(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const magnitudes = values.map(Math.abs).sort((a, b) => a - b);
  // The 95th percentile keeps one outlier from washing every other country out.
  const extent = magnitudes[Math.floor(magnitudes.length * 0.95)] || 1;
  return { diverging: sorted[0] < 0 && sorted.at(-1)! > 0, extent, sorted };
}

interface Props {
  catalog: Catalog;
  indicatorId: string;
  country: string;
  onCountry: (code: string) => void;
}

export default function WorldMap({ catalog, indicatorId, country, onCountry }: Props) {
  const [data, setData] = useState<WorldValues | null>(null);
  const [error, setError] = useState("");
  const [hover, setHover] = useState<string | null>(null);
  const [rotation, setRotation] = useState<Rotation>(() => facing(country) ?? [0, -20]);
  const drag = useRef<{ x: number; y: number; start: Rotation; moved: boolean } | null>(null);
  const dragged = useRef(false);
  // Turn to the chosen country whenever it changes (ranking, picker or a click on the globe).
  useEffect(() => { const next = facing(country); if (next) setRotation(next); }, [country]);
  const { shapes, sphere, grid } = useMemo(() => {
    const path = geoPath(geoOrthographic().scale(RADIUS).translate([WIDTH / 2, HEIGHT / 2]).clipAngle(90).rotate(rotation));
    return {
      shapes: features.map(item => ({ ...item, d: path(item.shape as never) ?? "" })).filter(item => item.d),
      sphere: path({ type: "Sphere" }) ?? "",
      grid: path(graticule) ?? "",
    };
  }, [rotation]);
  function down(event: PointerEvent<SVGSVGElement>) {
    drag.current = { x: event.clientX, y: event.clientY, start: rotation, moved: false };
    dragged.current = false;
  }
  function move(event: PointerEvent<SVGSVGElement>) {
    const state = drag.current;
    if (!state) return;
    const dx = event.clientX - state.x, dy = event.clientY - state.y;
    if (!state.moved && Math.hypot(dx, dy) < 4) return;
    if (!state.moved) { state.moved = true; event.currentTarget.setPointerCapture(event.pointerId); }
    setRotation(rotateBy(state.start, dx, dy));
  }
  function up() { dragged.current = !!drag.current?.moved; drag.current = null; }
  function keys(event: KeyboardEvent<SVGSVGElement>) {
    const step: Record<string, [number, number]> = { ArrowLeft: [-40, 0], ArrowRight: [40, 0], ArrowUp: [0, -40], ArrowDown: [0, 40] };
    if (!(event.key in step)) return;
    event.preventDefault();
    setRotation(current => rotateBy(current, ...step[event.key]));
  }
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api.world(indicatorId, controller.signal).then(setData).catch(failure => {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "The map could not load.");
    });
    return () => controller.abort();
  }, [indicatorId]);
  const byCountry = useMemo(() => new Map(data?.values.map(row => [row.country, row]) ?? []), [data]);
  const scale = useMemo(() => mapScale(data?.values.map(row => row.value) ?? [0]), [data]);
  const name = (code: string) => catalog.countries.find(item => item.code === code)?.label ?? code;
  const unit = data?.indicator.unit ?? "";
  const ranked = useMemo(() => [...(data?.values ?? [])].sort((a, b) => b.value - a.value), [data]);
  const top = ranked.slice(0, 6);
  const selectedRank = ranked.findIndex(row => row.country === country);
  const rows = selectedRank >= 6 ? [...top, ranked[selectedRank]] : top;
  const best = Math.max(...ranked.map(row => Math.abs(row.value)), 1);
  const focus = byCountry.get(hover ?? country);
  const label = data?.indicator.label ?? "";

  return <>
    <section className="monitor-panel monitor-map" aria-label={`World map of ${label}`}>
      <header className="monitor-head"><h2>Global situation · {label}</h2><span>{data ? `latest · ${data.indicator.source === "world_bank" ? "World Bank" : data.indicator.source}` : "loading"}</span></header>
      {error && <p className="dashboard-error" role="alert">{error}</p>}
      <div className="monitor-map-body">
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="map-globe" role="img" tabIndex={0}
          aria-label={`${label} by country on a globe. Drag or use the arrow keys to turn it; choose a country with the country picker, the ranking or a click.`}
          onMouseLeave={() => setHover(null)} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onKeyDown={keys}>
          <path d={sphere} className="map-sphere" />
          <path d={grid} className="map-graticule" />
          {shapes.map((shape, index) => {
            const row = shape.code ? byCountry.get(shape.code) : undefined;
            const pickable = !!shape.code && catalog.countries.some(item => item.code === shape.code);
            return <path key={shape.code ?? index} d={shape.d} className={`map-country${shape.code === country ? " is-selected" : ""}${pickable ? " is-pickable" : ""}`}
              style={{ fill: fillFor(row?.value, scale) }}
              onMouseEnter={() => setHover(shape.code)} onClick={() => { if (pickable && !dragged.current) onCountry(shape.code!); }}>
              <title>{`${shape.code ? name(shape.code) : shape.name}: ${row ? `${formatValue(row.value, unit)} (${row.period})` : "no observation"}`}</title>
            </path>;
          })}
        </svg>
        {focus && <div className="map-readout" aria-live="polite"><b>{name(focus.country)}</b>{focus.country === country && <span className="monitor-badge">selected</span>}<strong>{formatValue(focus.value, unit)}</strong><small>{focus.period}</small></div>}
        <div className="map-legend"><span>{scale.diverging ? formatValue(-scale.extent, unit) : formatValue(scale.sorted[0], unit)}</span><i className={scale.diverging ? "ramp-diverging" : "ramp-sequential"} /><span>{formatValue(scale.diverging ? scale.extent : scale.sorted.at(-1), unit)}</span><em>No observation shown grey · gaps never interpolated</em></div>
      </div>
    </section>
    <section className="monitor-panel monitor-ranking" aria-label={`${label} ranking`}>
      <header className="monitor-head"><h2>Ranking · {label}</h2><span>{ranked.length} countries</span></header>
      <ol>{rows.map(row => <li key={row.country} className={row.country === country ? "is-selected" : ""}>
        <button onClick={() => onCountry(row.country)}><span className="rank-n">{ranked.indexOf(row) + 1}</span><span className="rank-name">{name(row.country)}</span>
          <span className="rank-bar" aria-hidden="true"><i className={row.value < 0 ? "is-negative" : ""} style={{ width: `${Math.max(Math.abs(row.value) / best * 100, 2)}%` }} /></span>
          <b className={row.value < 0 ? "tone-negative" : ""}>{formatValue(row.value, unit)}</b></button>
      </li>)}</ol>
    </section>
  </>;
}
