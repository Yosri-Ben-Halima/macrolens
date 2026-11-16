import type { CardHandleProps } from "./card-layout";
import { GripVertical, ImageDown, Maximize2, Minimize2 } from "lucide-react";
import "./chart-card.css";

export function DragHandle({ label, ...props }: { label: string } & CardHandleProps) {
  return <button type="button" className="card-handle" aria-label={`Move ${label}. Drag, or use arrow keys`} title="Drag to reorder" {...props}><GripVertical size={15} /></button>;
}

export function CardActions({ label, expanded, onToggleExpand, onExport, exportDisabled = false }: {
  label: string; expanded: boolean; onToggleExpand: () => void; onExport: () => void; exportDisabled?: boolean;
}) {
  return <div className="card-actions">
    <button type="button" className="icon-button" aria-label={`${expanded ? "Shrink" : "Expand"} ${label}`} aria-pressed={expanded} title={expanded ? "Shrink card" : "Expand card"} onClick={onToggleExpand}>{expanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
    <button type="button" className="icon-button" aria-label={`Export ${label} as PNG`} title="Export PNG" disabled={exportDisabled} onClick={onExport}><ImageDown size={14} /></button>
  </div>;
}
