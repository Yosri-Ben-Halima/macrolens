import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import "./exploration-controls.css";

type MultiSelectProps = {
  label: string;
  options: { value: string; label: string; disabled?: boolean }[];
  value: string[];
  onChange: (next: string[]) => void;
  minSelected?: number;
};

export default function MultiSelect({ label, options, value, onChange, minSelected = 1 }: MultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const id = useId();
  const selected = options.filter((option) => value.includes(option.value));
  const summary = selected.map((option) => option.label).join(", ");
  const matching = options.filter((option) => `${option.label} ${option.value}`.toLowerCase().includes(query.trim().toLowerCase()));

  useEffect(() => {
    if (!open) return;
    search.current?.focus();
    function outside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div className="explore-multiselect" ref={root} onBlur={(event) => {
      if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
    }}>
      <span className="explore-control-label" id={`${id}-label`}>{label}</span>
      <button type="button" className="explore-select-trigger" ref={trigger}
        aria-labelledby={`${id}-label ${id}-summary`} aria-expanded={open} aria-controls={`${id}-panel`}
        onClick={() => { setQuery(""); setOpen(!open); }}>
        <span id={`${id}-summary`} className="explore-selection-summary" title={summary}>{summary || "Choose options"}</span>
        <span className="explore-selection-count" aria-label={`${value.length} selected`}>{value.length}</span>
        <ChevronDown size={15} aria-hidden="true" />
      </button>
      {open && <div className="explore-select-panel" id={`${id}-panel`}>
        <div className="explore-select-search"><Search size={15} aria-hidden="true" />
          <input ref={search} aria-label={`Find ${label.toLowerCase()}`} placeholder={`Find ${label.toLowerCase()}`} value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <div className="explore-select-options" role="group" aria-label={label}>
          {matching.map((option) => {
            const checked = value.includes(option.value);
            return <label className="explore-select-option" key={option.value}>
              <input type="checkbox" checked={checked} disabled={option.disabled || (checked && value.length <= minSelected)}
                onChange={() => onChange(checked ? value.filter((item) => item !== option.value) : [...value, option.value])} />
              <span>{option.label}</span>
            </label>;
          })}
          {matching.length === 0 && <p className="explore-select-empty">No matches. Try another name or code.</p>}
        </div>
        <p className="explore-select-hint">{value.length} selected{minSelected > 0 ? ` · Keep at least ${minSelected}` : ""}</p>
      </div>}
    </div>
  );
}
