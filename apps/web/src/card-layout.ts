import { useState, type DragEvent, type KeyboardEvent } from "react";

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

