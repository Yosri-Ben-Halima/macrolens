import type { KeyboardEvent, PointerEvent } from "react";

type Props = {
  label: string;
  className: string;
  size: number | undefined;
  min: number;
  max: number;
  /** "y" resizes a height; the default resizes a width. */
  axis?: "x" | "y";
  /** The handle sits before the element it sizes, so dragging left makes it bigger. */
  before?: boolean;
  /** The element being sized, found from the handle. */
  target: (handle: HTMLElement) => Element;
  onSize: (size: number | null) => void;
};

/** A drag handle for one element's width or height. Arrow keys work too; double-click returns to the default (null). */
export default function Resizer({ label, className, size, min, max, axis = "x", before = false, target, onSize }: Props) {
  const sign = before ? -1 : 1;
  const measure = (handle: HTMLElement) => target(handle).getBoundingClientRect()[axis === "x" ? "width" : "height"];
  const apply = (value: number) => onSize(Math.round(Math.min(Math.max(value, min), max)));
  function drag(event: PointerEvent<HTMLDivElement>) {
    event.preventDefault();
    const handle = event.currentTarget;
    const at = (point: { clientX: number; clientY: number }) => axis === "x" ? point.clientX : point.clientY;
    const start = at(event);
    const startSize = measure(handle);
    const move = (next: globalThis.PointerEvent) => apply(startSize + sign * (at(next) - start));
    handle.setPointerCapture(event.pointerId);
    handle.addEventListener("pointermove", move);
    handle.addEventListener("lostpointercapture", () => handle.removeEventListener("pointermove", move), { once: true });
  }
  function key(event: KeyboardEvent<HTMLDivElement>) {
    const step = { x: { ArrowLeft: -24, ArrowRight: 24 }, y: { ArrowUp: -24, ArrowDown: 24 } }[axis][event.key as never] as number | undefined;
    if (!step) return;
    event.preventDefault();
    apply((size ?? measure(event.currentTarget)) + sign * step);
  }
  return (
    <div className={className} role="separator" aria-orientation={axis === "x" ? "vertical" : "horizontal"} aria-label={label} tabIndex={0}
      aria-valuemin={min} aria-valuemax={max} aria-valuenow={size}
      title={`Drag to ${label[0].toLowerCase()}${label.slice(1)} · double-click to reset`}
      onPointerDown={drag} onKeyDown={key} onDoubleClick={() => onSize(null)} />
  );
}
