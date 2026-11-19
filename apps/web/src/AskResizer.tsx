import type { KeyboardEvent, PointerEvent } from "react";
import { ASK_MAX, ASK_MIN, clampAskWidth } from "./ask-width";

/** The drag handle on Ask's left edge. `width` is null until the user resizes; double-click returns to the default. */
export default function AskResizer({ width, onWidth }: { width: number | null; onWidth: (width: number | null) => void }) {
  const panelWidth = (handle: HTMLElement) => width ?? handle.parentElement!.getBoundingClientRect().width;
  function drag(event: PointerEvent<HTMLDivElement>) {
    event.preventDefault();
    const handle = event.currentTarget;
    const startX = event.clientX;
    const startWidth = panelWidth(handle);
    const move = (next: globalThis.PointerEvent) => onWidth(clampAskWidth(startWidth + startX - next.clientX));
    handle.setPointerCapture(event.pointerId);
    handle.addEventListener("pointermove", move);
    handle.addEventListener("lostpointercapture", () => handle.removeEventListener("pointermove", move), { once: true });
  }
  function key(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    onWidth(clampAskWidth(panelWidth(event.currentTarget) + (event.key === "ArrowLeft" ? 24 : -24)));
  }
  return (
    <div className="ask-resizer" role="separator" aria-orientation="vertical" aria-label="Resize Ask" tabIndex={0}
      aria-valuemin={ASK_MIN} aria-valuemax={ASK_MAX} aria-valuenow={width ?? undefined}
      title="Drag to resize Ask · double-click to reset"
      onPointerDown={drag} onKeyDown={key} onDoubleClick={() => onWidth(null)} />
  );
}
