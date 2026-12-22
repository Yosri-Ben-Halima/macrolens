import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, KeyboardEvent, PointerEvent } from "react";
import { geoArea, geoCentroid, geoGraticule10, geoOrthographic, geoPath } from "d3-geo";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import world from "world-atlas/countries-110m.json";
import { api } from "./api";
import { countryGroups } from "./country-groups";
import { isoNumeric } from "./iso-numeric";
import { binOf, binsFor } from "./map-bins";
import type { Catalog, WorldValues } from "./types";
import { formatValue } from "./types";

const WIDTH = 720, HEIGHT = 470, RADIUS = 222;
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

interface Props {
  catalog: Catalog;
  indicatorId: string;
  /** The headline variables the globe can colour by, chosen from its title. */
  options: { id: string; label: string }[];
  onIndicator: (id: string) => void;
  country: string;
  onCountry: (code: string) => void;
}

export default function WorldMap({ catalog, indicatorId, options, onIndicator, country, onCountry }: Props) {
  const [response, setData] = useState<WorldValues | null>(null);
  const data = response?.indicator.id === indicatorId ? response : null;
  const [error, setError] = useState("");
  const [hover, setHover] = useState<string | null>(null);
  // The globe is redrawn straight into the DOM once per animation frame: no React render while it turns.
  const rotation = useRef<Rotation>(facing(country) ?? [0, -20]);
  const svg = useRef<SVGSVGElement>(null);
  const frame = useRef(0);
  const motion = useRef<{ kind: "drift"; v: Rotation } | { kind: "tween"; from: Rotation; to: Rotation; start: number; ms: number } | null>(null);
  const drag = useRef<{ x: number; y: number; k: number; start: Rotation; moved: boolean; last: { x: number; y: number; t: number }; v: Rotation } | null>(null);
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
      // A drag redraws every frame, so the globe follows the pointer instead of jumping on release.
      if (!spinning && !zooming && !drag.current?.moved) return !reduced;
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
    // Screen pixels to rotateBy units, so the point grabbed near the centre stays under the pointer at any size and zoom.
    const k = (WIDTH / event.currentTarget.getBoundingClientRect().width) * (180 / Math.PI / RADIUS / 0.25) / zoom.current;
    drag.current = { x: event.clientX, y: event.clientY, k, start: rotation.current, moved: false, last: { x: event.clientX, y: event.clientY, t: now }, v: [0, 0] };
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
    rotation.current = rotateBy(state.start, dx * state.k, dy * state.k);
    schedule();
  }
  function up() {
    const state = drag.current;
    dragged.current = !!state?.moved;
    drag.current = null;
    touched.current = performance.now();
    if (state?.moved && !reduced && performance.now() - state.last.t < 80) {
      motion.current = { kind: "drift", v: [state.v[0] * 0.25 * state.k, -state.v[1] * 0.25 * state.k] };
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
    api.world(indicatorId, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : "The map could not load.");
    });
    return () => controller.abort();
  }, [indicatorId]);
  const byCountry = useMemo(() => new Map(data?.values.map(row => [row.country, row]) ?? []), [data]);
  const classes = useMemo(() => binsFor(indicatorId, data?.values.map(row => row.value) ?? []), [indicatorId, data]);
  const legend = useMemo(() => [...classes].sort((a, b) => a.rank - b.rank), [classes]);
  const name = (code: string) => catalog.countries.find(item => item.code === code)?.label ?? code;
  const unit = data?.indicator.unit ?? "";
  const groups = useMemo(() => countryGroups(catalog.countries), [catalog.countries]);
  const [groupId, setGroupId] = useState("");
  const group = groups.find(item => item.id === groupId);
  const ranked = useMemo(() => (data?.values ?? []).filter(row => !group || group.codes.has(row.country)).sort((a, b) => b.value - a.value), [data, group]);
  const top = ranked.slice(0, 6);
  const selectedRank = ranked.findIndex(row => row.country === country);
  const rows = selectedRank >= 6 ? [...top, ranked[selectedRank]] : top;
  const best = Math.max(...ranked.map(row => Math.abs(row.value)), 1);
  const focus = byCountry.get(hover ?? country);
  const focusBin = binOf(focus?.value, classes);
  const label = data?.indicator.label ?? options.find(option => option.id === indicatorId)?.label ?? indicatorId;

  return <>
    <section className="monitor-panel monitor-map" aria-label={`World map of ${label}`}>
      <header className="monitor-head"><h2>Global situation ·</h2><select className="map-variable" aria-label="Globe variable" value={indicatorId} onChange={event => onIndicator(event.target.value)}>{options.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}</select><span>{data ? `latest · ${data.indicator.source === "world_bank" ? "World Bank" : data.indicator.source}` : error ? "unavailable" : "loading"}</span></header>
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
              style={{ fill: `var(${binOf(row?.value, classes)?.color ?? "--map-empty"})` }}
              onMouseEnter={() => { if (!drag.current?.moved) setHover(shape.code); }} onClick={() => { if (pickable && !dragged.current) onCountry(shape.code!); }}>
              <title>{`${shape.code ? name(shape.code) : shape.name}: ${row ? `${formatValue(row.value, unit)} (${row.period}) · ${binOf(row.value, classes)?.label}` : "no observation"}`}</title>
            </path>;
          })}
        </svg>
        <div className="map-zoom" role="group" aria-label="Globe zoom" title="Ctrl + scroll also zooms">
          <button type="button" aria-label="Zoom in" disabled={zoomLevel >= MAX_ZOOM} onClick={() => zoomTo(zoomTarget.current * 1.5)}>+</button>
          <button type="button" aria-label="Zoom out" disabled={zoomLevel <= MIN_ZOOM} onClick={() => zoomTo(zoomTarget.current / 1.5)}>−</button>
          {zoomLevel > MIN_ZOOM && <button type="button" aria-label="Reset zoom" onClick={() => zoomTo(MIN_ZOOM)}>1×</button>}
        </div>
        {focus && focusBin && <div className="map-readout" aria-live="polite" style={{ "--category-color": `var(${focusBin.color})` } as CSSProperties}><b>{name(focus.country)}</b>{focus.country === country && <span className="monitor-badge">selected</span>}<strong>{formatValue(focus.value, unit, true)}</strong><small>{focus.period}</small></div>}
        <div className="map-legend"><ul className="map-classes">{legend.map(bin => <li key={bin.label}><i style={{ background: `var(${bin.color})` }} />{bin.label}</li>)}</ul><em>No observation shown grey · gaps never interpolated</em></div>
      </div>
    </section>
    <section className="monitor-panel monitor-ranking" aria-label={`${label} ranking`}>
      <header className="monitor-head"><h2>Ranking · {label}</h2><select className="map-variable rank-filter" aria-label="Filter ranking" value={groupId} onChange={event => setGroupId(event.target.value)}>
        <option value="">All countries</option>
        {["Groups", "Regions"].map(kind => <optgroup key={kind} label={kind}>{groups.filter(item => item.kind === kind).map(item => <option key={item.id} value={item.id}>{item.label}</option>)}</optgroup>)}
      </select><span>{ranked.length} countries</span></header>
      {data && !ranked.length && <p className="rank-empty">No observations for this group.</p>}
      <ol>{rows.map(row => <li key={row.country} className={row.country === country ? "is-selected" : ""}>
        <button onClick={() => onCountry(row.country)}><span className="rank-n">{ranked.indexOf(row) + 1}</span><span className="rank-name" title={name(row.country)}>{name(row.country)}</span>
          <span className="rank-bar" aria-hidden="true"><i className={row.value < 0 ? "is-negative" : ""} style={{ width: `${Math.max(Math.abs(row.value) / best * 100, 2)}%` }} /></span>
          <b className={row.value < 0 ? "tone-negative" : ""} title={formatValue(row.value, unit)}>{formatValue(row.value, unit, true)}</b></button>
      </li>)}</ol>
    </section>
  </>;
}
