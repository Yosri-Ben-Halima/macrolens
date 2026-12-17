import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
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
const projection = geoOrthographic().scale(RADIUS).translate([WIDTH / 2, HEIGHT / 2]).clipAngle(90);
type Rotation = [number, number];
const IDLE_DELAY = 2500, SPIN_DEG_PER_MS = 0.005; // a full turn every 72 s
const MIN_ZOOM = 1, MAX_ZOOM = 6;
export const clampZoom = (value: number) => Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, value));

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

// Discrete classes: three below zero and three above, or five for one-sided data.
const DIVERGING = ["--map-d0", "--map-d1", "--map-d2", "--map-d3", "--map-d4", "--map-d5"];
const SEQUENTIAL = ["--map-s0", "--map-s1", "--map-s2", "--map-s3", "--map-s4"];

/** Class colour for a value by rank: thirds on each side of zero when the data has both signs, otherwise quintiles. */
export function fillFor(value: number | undefined, scale: ReturnType<typeof mapScale>) {
  if (value == null) return "var(--map-empty)";
  if (scale.diverging) {
    const side = value < 0 ? scale.neg : scale.pos;
    const third = side.length ? Math.ceil(((side.findIndex(item => item >= Math.abs(value)) + 1) / side.length) * 3) - 1 : 0;
    return `var(${DIVERGING[value < 0 ? 2 - third : 3 + Math.max(third, 0)]})`;
  }
  const rank = scale.sorted.findIndex(item => item >= value);
  return `var(${SEQUENTIAL[Math.min(Math.floor((rank * 5) / scale.sorted.length), 4)]})`;
}

// Ranking (not distance from zero) spreads the colours, so one outlier cannot wash every other country out.
export function mapScale(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const pos = sorted.filter(item => item > 0);
  const neg = sorted.filter(item => item < 0).map(Math.abs).reverse();
  return { diverging: neg.length > 0 && pos.length > 0, sorted, pos, neg };
}

/** The legend's colour classes and the values at their edges (one more edge than classes). */
export function mapClasses(scale: ReturnType<typeof mapScale>) {
  const upper = (list: number[], share: number) => list[Math.max(Math.ceil(share * list.length) - 1, 0)];
  if (scale.diverging) {
    const { neg, pos } = scale;
    return { colors: DIVERGING, edges: [-neg.at(-1)!, -upper(neg, 2 / 3), -upper(neg, 1 / 3), 0, upper(pos, 1 / 3), upper(pos, 2 / 3), pos.at(-1)!] };
  }
  const { sorted } = scale;
  return { colors: SEQUENTIAL, edges: [sorted[0], ...[1, 2, 3, 4].map(j => upper(sorted, j / 5)), sorted.at(-1)!] };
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
  // The globe is redrawn straight into the DOM once per animation frame: no React render while it turns.
  const rotation = useRef<Rotation>(facing(country) ?? [0, -20]);
  const svg = useRef<SVGSVGElement>(null);
  const frame = useRef(0);
  const motion = useRef<{ kind: "drift"; v: Rotation } | { kind: "tween"; from: Rotation; to: Rotation; start: number; ms: number } | null>(null);
  const drag = useRef<{ x: number; y: number; start: Rotation; moved: boolean; last: { x: number; y: number; t: number }; v: Rotation } | null>(null);
  const dragged = useRef(false);
  // Zoom eases toward its target each frame; drag and spin slow down as you zoom in.
  const zoom = useRef(1);
  const zoomTarget = useRef(1);
  const [zoomLevel, setZoomLevel] = useState(1);
  const reduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
  const draw = useCallback(() => {
    const root = svg.current;
    if (!root) return;
    const path = geoPath(projection.scale(RADIUS * zoom.current).rotate(rotation.current));
    root.querySelector(".map-sphere")?.setAttribute("d", path({ type: "Sphere" }) ?? "");
    root.querySelector(".map-graticule")?.setAttribute("d", path(graticule) ?? "");
    root.querySelectorAll<SVGPathElement>(".map-country").forEach((node, index) => node.setAttribute("d", path(features[index].shape as never) ?? ""));
  }, []);
  // Idle spin: the globe turns slowly on its own unless the pointer is on it, it is off screen,
  // or the user touched it in the last few seconds; it eases back in instead of starting abruptly.
  const over = useRef(false);
  const visible = useRef(true);
  const touched = useRef(performance.now());
  const prev = useRef(0);
  const step = useCallback((now: number) => {
    const dt = prev.current ? Math.min(now - prev.current, 50) : 16;
    prev.current = now;
    const zooming = Math.abs(zoomTarget.current - zoom.current) > 0.001;
    if (zooming) zoom.current = reduced ? zoomTarget.current : zoom.current + (zoomTarget.current - zoom.current) * Math.min(1, dt / 90);
    else zoom.current = zoomTarget.current;
    const m = motion.current;
    if (m?.kind === "tween") {
      const t = Math.min((now - m.start) / m.ms, 1), e = 1 - Math.pow(1 - t, 3);
      rotation.current = [m.from[0] + (m.to[0] - m.from[0]) * e, m.from[1] + (m.to[1] - m.from[1]) * e];
      if (t === 1) motion.current = null;
    } else if (m?.kind === "drift") {
      rotation.current = rotateBy(rotation.current, m.v[0], m.v[1]);
      m.v = [m.v[0] * 0.94, m.v[1] * 0.94];
      if (Math.hypot(...m.v) < 0.05) { motion.current = null; touched.current = now; }
    } else {
      const idle = now - touched.current - IDLE_DELAY;
      const spinning = !reduced && !over.current && !drag.current && visible.current && idle > 0;
      if (!spinning && !zooming) return !reduced;
      if (spinning) rotation.current = [rotation.current[0] + Math.min(idle / 1500, 1) * dt * SPIN_DEG_PER_MS / zoom.current, rotation.current[1]];
    }
    draw();
    return !reduced || !!motion.current;
  }, [draw, reduced]);
  const schedule = useCallback(() => {
    if (frame.current) return;
    prev.current = 0;
    frame.current = requestAnimationFrame(function run(now) { frame.current = step(now) ? requestAnimationFrame(run) : 0; });
  }, [step]);
  const turnTo = useCallback((to: Rotation) => {
    const from = rotation.current;
    // Take the short way round.
    const target: Rotation = [from[0] + ((((to[0] - from[0]) % 360) + 540) % 360) - 180, to[1]];
    motion.current = reduced ? null : { kind: "tween", from, to: target, start: performance.now(), ms: 650 };
    if (reduced) rotation.current = target;
    touched.current = performance.now() + (reduced ? 0 : 650);
    schedule();
  }, [reduced, schedule]);
  useLayoutEffect(draw, [draw]);
  useEffect(() => {
    const seen = new IntersectionObserver(([entry]) => { visible.current = entry.isIntersecting; });
    if (svg.current) seen.observe(svg.current);
    schedule();
    return () => { seen.disconnect(); cancelAnimationFrame(frame.current); frame.current = 0; };
  }, [schedule]);
  // Turn to the chosen country whenever it changes (ranking, picker or a click on the globe).
  useEffect(() => { const next = facing(country); if (next) turnTo(next); }, [country, turnTo]);
  function down(event: PointerEvent<SVGSVGElement>) {
    motion.current = null;
    touched.current = performance.now();
    const now = performance.now();
    drag.current = { x: event.clientX, y: event.clientY, start: rotation.current, moved: false, last: { x: event.clientX, y: event.clientY, t: now }, v: [0, 0] };
    dragged.current = false;
  }
  function move(event: PointerEvent<SVGSVGElement>) {
    const state = drag.current;
    if (!state) return;
    const dx = event.clientX - state.x, dy = event.clientY - state.y;
    if (!state.moved && Math.hypot(dx, dy) < 4) return;
    if (!state.moved) { state.moved = true; event.currentTarget.setPointerCapture(event.pointerId); }
    // Pointer speed in pixels per 16 ms frame, smoothed, carries on as momentum after release.
    const now = performance.now(), dt = Math.max(now - state.last.t, 1);
    const vx = (event.clientX - state.last.x) / dt * 16, vy = (event.clientY - state.last.y) / dt * 16;
    state.v = [state.v[0] * 0.5 + vx * 0.5, state.v[1] * 0.5 + vy * 0.5];
    state.last = { x: event.clientX, y: event.clientY, t: now };
    rotation.current = rotateBy(state.start, dx / zoom.current, dy / zoom.current);
    schedule();
  }
  function up() {
    const state = drag.current;
    dragged.current = !!state?.moved;
    drag.current = null;
    touched.current = performance.now();
    if (state?.moved && !reduced && performance.now() - state.last.t < 80) {
      motion.current = { kind: "drift", v: [state.v[0] * 0.25 / zoom.current, -state.v[1] * 0.25 / zoom.current] };
      schedule();
    }
  }
  const zoomTo = useCallback((value: number) => {
    zoomTarget.current = clampZoom(value);
    setZoomLevel(zoomTarget.current);
    touched.current = performance.now();
    if (reduced) { zoom.current = zoomTarget.current; draw(); }
    schedule();
  }, [draw, reduced, schedule]);
  // A plain wheel scrolls the page; Ctrl or Cmd + wheel (and a trackpad pinch, which sends ctrlKey) zooms.
  // React's wheel listener is passive, so a native one is needed to keep that zoom off the page.
  useEffect(() => {
    const node = svg.current;
    if (!node) return;
    const wheel = (event: WheelEvent) => { if (!event.ctrlKey && !event.metaKey) return; event.preventDefault(); zoomTo(zoomTarget.current * Math.exp(-event.deltaY * 0.0015)); };
    node.addEventListener("wheel", wheel, { passive: false });
    return () => node.removeEventListener("wheel", wheel);
  }, [zoomTo]);
  function keys(event: KeyboardEvent<SVGSVGElement>) {
    if (event.key === "+" || event.key === "=" || event.key === "-") { event.preventDefault(); zoomTo(zoomTarget.current * (event.key === "-" ? 1 / 1.5 : 1.5)); return; }
    const step: Record<string, [number, number]> = { ArrowLeft: [-40, 0], ArrowRight: [40, 0], ArrowUp: [0, -40], ArrowDown: [0, 40] };
    if (!(event.key in step)) return;
    event.preventDefault();
    turnTo(rotateBy(rotation.current, ...step[event.key]));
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
  const classes = mapClasses(scale);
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
        <svg ref={svg} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="map-globe" role="img" tabIndex={0}
          aria-label={`${label} by country on a globe. Drag or use the arrow keys to turn it, Ctrl + scroll or press plus and minus to zoom; choose a country with the country picker, the ranking or a click.`}
          onPointerEnter={() => { over.current = true; }} onPointerLeave={() => { over.current = false; touched.current = performance.now(); setHover(null); }} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onKeyDown={keys}>
          <path className="map-sphere" />
          <path className="map-graticule" />
          {features.map((shape, index) => {
            const row = shape.code ? byCountry.get(shape.code) : undefined;
            const pickable = !!shape.code && catalog.countries.some(item => item.code === shape.code);
            return <path key={shape.code ?? index} className={`map-country${shape.code === country ? " is-selected" : ""}${pickable ? " is-pickable" : ""}`}
              style={{ fill: fillFor(row?.value, scale) }}
              onMouseEnter={() => { if (!drag.current?.moved) setHover(shape.code); }} onClick={() => { if (pickable && !dragged.current) onCountry(shape.code!); }}>
              <title>{`${shape.code ? name(shape.code) : shape.name}: ${row ? `${formatValue(row.value, unit)} (${row.period})` : "no observation"}`}</title>
            </path>;
          })}
        </svg>
        <div className="map-zoom" role="group" aria-label="Globe zoom" title="Ctrl + scroll also zooms">
          <button type="button" aria-label="Zoom in" disabled={zoomLevel >= MAX_ZOOM} onClick={() => zoomTo(zoomTarget.current * 1.5)}>+</button>
          <button type="button" aria-label="Zoom out" disabled={zoomLevel <= MIN_ZOOM} onClick={() => zoomTo(zoomTarget.current / 1.5)}>−</button>
          {zoomLevel > MIN_ZOOM && <button type="button" aria-label="Reset zoom" onClick={() => zoomTo(MIN_ZOOM)}>1×</button>}
        </div>
        {focus && <div className="map-readout" aria-live="polite"><b>{name(focus.country)}</b>{focus.country === country && <span className="monitor-badge">selected</span>}<strong>{formatValue(focus.value, unit)}</strong><small>{focus.period}</small></div>}
        <div className="map-legend"><span className="map-classes">{classes.colors.map(color => <i key={color} style={{ background: `var(${color})` }} />)}{classes.edges.map((edge, index) => <b key={index} style={{ left: `${(index / classes.colors.length) * 100}%` }}>{formatValue(edge, unit)}</b>)}</span><em>No observation shown grey · gaps never interpolated</em></div>
      </div>
    </section>
    <section className="monitor-panel monitor-ranking" aria-label={`${label} ranking`}>
      <header className="monitor-head"><h2>Ranking · {label}</h2><span>{ranked.length} countries</span></header>
      <ol>{rows.map(row => <li key={row.country} className={row.country === country ? "is-selected" : ""}>
        <button onClick={() => onCountry(row.country)}><span className="rank-n">{ranked.indexOf(row) + 1}</span><span className="rank-name" title={name(row.country)}>{name(row.country)}</span>
          <span className="rank-bar" aria-hidden="true"><i className={row.value < 0 ? "is-negative" : ""} style={{ width: `${Math.max(Math.abs(row.value) / best * 100, 2)}%` }} /></span>
          <b className={row.value < 0 ? "tone-negative" : ""}>{formatValue(row.value, unit)}</b></button>
      </li>)}</ol>
    </section>
  </>;
}
