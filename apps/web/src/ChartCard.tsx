import type { CardHandleProps } from "./card-layout";
import { FileDown, GripVertical, ImageDown, Maximize2, Minimize2 } from "lucide-react";
import "./chart-card.css";

export function DragHandle({ label, ...props }: { label: string } & CardHandleProps) {
  return <button type="button" className="card-handle" aria-label={`Move ${label}. Drag, or use arrow keys`} data-tip="Drag to reorder" {...props}><GripVertical size={15} /></button>;
}

/** Header actions shared by chart cards. Each icon button names itself in a tooltip (data-tip) and to screen readers. */
export function CardActions({ label, expanded, onToggleExpand, onExport, exportDisabled = false, csvHref }: {
  label: string; expanded: boolean; onToggleExpand: () => void; onExport: () => void; exportDisabled?: boolean;
  /** When given, a CSV download sits next to PNG export. */
  csvHref?: string;
}) {
  return <div className="card-actions">
    <button type="button" className="icon-button" aria-label={`${expanded ? "Shrink" : "Expand"} ${label}`} aria-pressed={expanded} data-tip={expanded ? "Shrink" : "Expand"} onClick={onToggleExpand}>{expanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
    <button type="button" className="icon-button" aria-label={`Export ${label} as PNG`} data-tip="Export PNG" disabled={exportDisabled} onClick={onExport}><ImageDown size={14} /></button>
    {csvHref && <a className="icon-button" href={csvHref} download aria-label={`Export ${label} data as CSV`} data-tip="Export CSV"><FileDown size={14} /></a>}
  </div>;
}
