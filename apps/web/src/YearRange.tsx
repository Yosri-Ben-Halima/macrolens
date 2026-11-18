import { useId, useState, type CSSProperties, type KeyboardEvent } from "react";
import "./exploration-controls.css";

type YearRangeProps = {
  min: number;
  max: number;
  value: [number, number];
  onChange: (range: [number, number]) => void;
};

export default function YearRange({ min, max, value, onChange }: YearRangeProps) {
  const id = useId();
  // Overlapping thumbs: the one moved last stays on top so it can be dragged back;
  // at either end, the thumb that can still move goes on top.
  const [lastMoved, setLastMoved] = useState<0 | 1>(1);
  const minOnTop = value[0] === value[1] && (value[0] === max || (value[0] !== min && lastMoved === 0));
  const percent = (year: number) => max === min ? 0 : ((year - min) / (max - min)) * 100;
  function update(index: 0 | 1, year: number) {
    const next: [number, number] = [...value];
    setLastMoved(index);
    next[index] = index === 0 ? Math.max(min, Math.min(year, value[1])) : Math.min(max, Math.max(year, value[0]));
    onChange(next);
  }
  function keyboard(event: KeyboardEvent<HTMLInputElement>, index: 0 | 1) {
    const changes: Record<string, number> = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -10, PageUp: 10 };
    if (event.key in changes || event.key === "Home" || event.key === "End") {
      event.preventDefault();
      update(index, event.key === "Home" ? min : event.key === "End" ? max : value[index] + changes[event.key]);
    }
  }
  return <div className="explore-year-range">
    <div className="explore-year-heading"><span className="explore-control-label" id={id}>Years</span>
      <output aria-live="polite">{value[0]} – {value[1]}</output>
    </div>
    <div className="explore-range-sliders" style={{ "--range-start": `${percent(value[0])}%`, "--range-end": `${percent(value[1])}%` } as CSSProperties}>
      <div className="explore-range-track" aria-hidden="true"><span /></div>
      <input type="range" className={`explore-range-min${minOnTop ? " on-top" : ""}`} min={min} max={max} step={1} value={value[0]} aria-label="Minimum year" aria-valuemax={value[1]} onChange={(event) => update(0, Number(event.target.value))} onKeyDown={(event) => keyboard(event, 0)} />
      <input type="range" min={min} max={max} step={1} value={value[1]} aria-label="Maximum year" aria-valuemin={value[0]} onChange={(event) => update(1, Number(event.target.value))} onKeyDown={(event) => keyboard(event, 1)} />
    </div>
    <div className="explore-range-bounds" aria-hidden="true"><span>{min}</span><span>{max}</span></div>
  </div>;
}
