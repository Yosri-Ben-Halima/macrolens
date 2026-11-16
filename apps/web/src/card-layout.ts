import { useEffect, useState, type DragEvent, type KeyboardEvent } from "react";

/** Moves one item onto another item's slot, or by a step (-1 earlier, +1 later); other items keep their order. */
export function moveItem<T>(items: readonly T[], item: T, target: T | number): T[] {
  const from = items.indexOf(item);
  const to = typeof target === "number" ? from + target : items.indexOf(target);
  if (from < 0 || to < 0 || to >= items.length || to === from) return [...items];
  const next = [...items];
  next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

/** Moves a card onto another card's slot, or by a step (-1 earlier, +1 later). */
export type MoveCard = (id: string, target: string | number) => void;

/**
 * Drag-and-drop ordering for a grid of chart cards. Dragging starts only from a card's handle,
 * so dragging inside a chart still pans it. The handle also moves its card with the arrow keys.
 */
export function useCardDrag(onMove: MoveCard) {
  const [armed, setArmed] = useState<string | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const reset = () => { setArmed(null); setDragging(null); setOver(null); };
  useEffect(() => dragging ? autoScrollNearEdges() : undefined, [dragging]);
  return {
    cardClass(id: string) {
      return `${dragging === id ? " card-dragging" : ""}${over === id && dragging !== id ? " card-drop-target" : ""}`;
    },
    cardProps(id: string) {
      return {
        draggable: armed === id,
        onDragStart(event: DragEvent<HTMLElement>) {
          if (armed !== id) { event.preventDefault(); return; }
          event.dataTransfer.effectAllowed = "move";
          event.dataTransfer.setData("text/plain", id);
          setDragging(id);
        },
        onDragOver(event: DragEvent<HTMLElement>) {
          if (!dragging || dragging === id) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
          if (over !== id) setOver(id);
        },
        onDragLeave(event: DragEvent<HTMLElement>) {
          if (over === id && !event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(null);
        },
        onDrop(event: DragEvent<HTMLElement>) {
          event.preventDefault();
          if (dragging && dragging !== id) onMove(dragging, id);
          reset();
        },
        onDragEnd: reset,
      };
    },
    handleProps(id: string): CardHandleProps {
      return {
        onPointerDown: () => setArmed(id),
        onPointerUp: () => { if (!dragging) setArmed(null); },
        onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
          const step = event.key === "ArrowUp" || event.key === "ArrowLeft" ? -1 : event.key === "ArrowDown" || event.key === "ArrowRight" ? 1 : 0;
          if (!step) return;
          event.preventDefault();
          onMove(id, step);
        },
      };
    },
  };
}

export interface CardHandleProps {
  onPointerDown: () => void;
  onPointerUp: () => void;
  onKeyDown: (event: KeyboardEvent<HTMLButtonElement>) => void;
}

export type OverviewChart = "focus" | "growth";
export const overviewLayoutKey = "macrolens-overview-cards";

/** Overview card order and size survive leaving the page; storage may be unavailable, so it is only a convenience. */
export function readOverviewLayout(): { order: OverviewChart[]; expanded: OverviewChart[] } {
  const fallback = { order: ["focus", "growth"] as OverviewChart[], expanded: [] as OverviewChart[] };
  try {
    const saved = JSON.parse(localStorage.getItem(overviewLayoutKey) ?? "null") as typeof fallback | null;
    const valid = (items: unknown): items is OverviewChart[] => Array.isArray(items) && items.every(item => item === "focus" || item === "growth");
    if (!saved || !valid(saved.order) || !valid(saved.expanded) || saved.order.length !== 2 || new Set(saved.order).size !== 2) return fallback;
    return saved;
  } catch { return fallback; }
}


/** Pixels from the window's top or bottom edge where a drag starts scrolling the page. */
export const scrollEdge = 90;

/** Speed in pixels per frame for a pointer this far from the edge: faster closer to the edge, zero outside it. */
export function edgeScrollSpeed(clientY: number, viewportHeight: number, edge = scrollEdge, max = 22): number {
  if (clientY < edge) return -Math.ceil(max * (1 - Math.max(clientY, 0) / edge));
  if (clientY > viewportHeight - edge) return Math.ceil(max * (1 - Math.max(viewportHeight - clientY, 0) / edge));
  return 0;
}

/**
 * Cards are tall, so the card to drop on is often off screen. While a card is dragged, holding the pointer
 * near the top or bottom of the window scrolls the page. Returns the cleanup.
 */
function autoScrollNearEdges(): () => void {
  let speed = 0;
  let frame = 0;
  const step = () => {
    if (speed) window.scrollBy(0, speed);
    frame = requestAnimationFrame(step);
  };
  const track = (event: globalThis.DragEvent) => { speed = edgeScrollSpeed(event.clientY, window.innerHeight); };
  // dragleave bubbles up from every element the pointer crosses; only leaving the window (no related target) stops scrolling.
  const stop = (event: globalThis.DragEvent) => { if (!event.relatedTarget) speed = 0; };
  document.addEventListener("dragover", track);
  document.addEventListener("dragleave", stop);
  frame = requestAnimationFrame(step);
  return () => {
    cancelAnimationFrame(frame);
    document.removeEventListener("dragover", track);
    document.removeEventListener("dragleave", stop);
  };
}
