import Resizer from "./Resizer";
import { ASK_MAX, ASK_MIN, clampAskWidth } from "./ask-width";

/** The drag handle on Ask's left edge. `width` is null until the user resizes; double-click returns to the default. */
export default function AskResizer({ width, onWidth }: { width: number | null; onWidth: (width: number | null) => void }) {
  return <Resizer label="Resize Ask" className="ask-resizer" size={width ?? undefined} min={ASK_MIN} max={ASK_MAX} before
    target={handle => handle.parentElement!} onSize={size => onWidth(size && clampAskWidth(size))} />;
}
