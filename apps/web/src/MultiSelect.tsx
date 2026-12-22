import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import "./exploration-controls.css";
// Half a megabyte of flags: load it beside the page instead of holding the first paint.
void import("flag-icons/css/flag-icons.min.css");

type MultiSelectProps = {
  label: string;
  options: { value: string; label: string; disabled?: boolean; /** ISO alpha-2 code: shows the country flag. */ flag?: string }[];
  value: string[];
  onChange: (next: string[]) => void;
  minSelected?: number;
  /** Adds a "Select all" row that toggles every option the search currently shows. */
  selectAll?: boolean;
  /** One choice: radio rows, picking closes the panel. */
  single?: boolean;
};

export default function MultiSelect({ label, options, value, onChange, minSelected = 1, selectAll = false, single = false }: MultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const id = useId();
  const selected = options.filter((option) => value.includes(option.value));
  const summary = selected.map((option) => option.label).join(", ");
  const matching = options.filter((option) => `${option.label} ${option.value}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selectable = matching.filter((option) => !option.disabled).map((option) => option.value);
  const allChecked = selectable.length > 0 && selectable.every((item) => value.includes(item));
  const someChecked = !allChecked && selectable.some((item) => value.includes(item));
  const allBox = useRef<HTMLInputElement>(null);
  useEffect(() => { if (allBox.current) allBox.current.indeterminate = someChecked; });

  function toggleAll() {
    if (!allChecked) return onChange([...value, ...selectable.filter((item) => !value.includes(item))]);
    const rest = value.filter((item) => !selectable.includes(item));
    // Clearing still keeps the minimum, so the workspace never empties: the earliest picks stay.
    onChange(rest.length >= minSelected ? rest : [...rest, ...value.filter((item) => selectable.includes(item)).slice(0, minSelected - rest.length)]);
  }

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
        {single && <Flag code={selected[0]?.flag} />}
        <span id={`${id}-summary`} className="explore-selection-summary" title={summary}>{summary || "Choose options"}</span>
        {!single && <span className="explore-selection-count" aria-label={`${value.length} selected`}>{value.length}</span>}
        <ChevronDown size={15} aria-hidden="true" />
      </button>
      {open && <div className="explore-select-panel" id={`${id}-panel`}>
        <div className="explore-select-search"><Search size={15} aria-hidden="true" />
          <input ref={search} aria-label={`Find ${label.toLowerCase()}`} placeholder={`Find ${label.toLowerCase()}`} value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <div className="explore-select-options" role="group" aria-label={label}>
          {selectAll && selectable.length > 1 && <label className="explore-select-option explore-select-all">
            <input ref={allBox} type="checkbox" checked={allChecked} onChange={toggleAll} />
            <span>{query.trim() ? "Select all matches" : "Select all"}</span>
          </label>}
          {matching.map((option) => {
            const checked = value.includes(option.value);
            return <label className="explore-select-option" key={option.value}>
              {single
                ? <input type="radio" name={`${id}-choice`} checked={checked} disabled={option.disabled}
                  onChange={() => { onChange([option.value]); setOpen(false); trigger.current?.focus(); }} />
                : <input type="checkbox" checked={checked} disabled={option.disabled || (checked && value.length <= minSelected)}
                  onChange={() => onChange(checked ? value.filter((item) => item !== option.value) : [...value, option.value])} />}
              <Flag code={option.flag} />
              <span>{option.label}</span>
            </label>;
          })}
          {matching.length === 0 && <p className="explore-select-empty">No matches. Try another name or code.</p>}
        </div>
        {!single && <p className="explore-select-hint">{value.length} selected{minSelected > 0 ? ` · Keep at least ${minSelected}` : ""}</p>}
      </div>}
    </div>
  );
}

/** Country flag from the flag-icons sprites; nothing when the code is unknown. */
function Flag({ code }: { code?: string }) {
  return code ? <span className={`fi fi-${code.toLowerCase()} explore-flag`} aria-hidden="true" /> : null;
}
