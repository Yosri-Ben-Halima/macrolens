import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { AlertTriangle, CheckCircle2, Download, LoaderCircle, RefreshCw, Sparkles, XCircle } from "lucide-react";
import MultiSelect from "./MultiSelect";
import YearRange from "./YearRange";
import { api } from "./api";
import { viewBounds } from "./explore-view";
import type { Catalog, FoundryRecipe, FoundryReport } from "./types";
import { countryOptions, formatValue, sourceName, transformLabels, validBase } from "./types";
import "./data-foundry.css";
import "./foundry-console.css";

type Variable = { id: string; transform: string; base?: string };
const PRESETS: Record<string, string[]> = {
  G7: ["USA", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN"],
  BRICS: ["BRA", "RUS", "IND", "CHN", "ZAF"],
  EU: ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"],
};
const HEATMAP_COUNTRIES = 12;
const MAX_VARIABLES = 12;
const PER_YEAR: Record<string, number> = { A: 1, Q: 4, M: 12 };
const FREQUENCY: Record<string, string> = { A: "Annual", Q: "Quarterly", M: "Monthly" };
// An index base must use the variable's own frequency: the first period of the chosen start year.
const firstPeriod = (frequency: string, year: number) => frequency === "Q" ? `${year}-Q1` : frequency === "M" ? `${year}-01` : String(year);
const messageOf = (failure: unknown) => failure instanceof Error ? failure.message : "Something went wrong. Please retry.";
const bytes = (size: number) => size < 1024 ? `${size} B` : size < 1048576 ? `${(size / 1024).toFixed(1)} KB` : `${(size / 1048576).toFixed(1)} MB`;

function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string, string?][]; onChange: (value: T) => void }) {
  return <div className="foundry-segment" role="group" aria-label={label}>
    {options.map(([key, text, hint]) => <button key={key} type="button" title={hint} aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}
  </div>;
}
// What each shape choice does to the file, shown under the control.
const LAYOUT_HINT = { long: "One row per value", wide: "One column per variable" };
const MISSING_HINT = { keep: "Missing values stay as empty cells", drop: "Rows with any missing value are removed" };

export default function DataFoundry({ catalog }: { catalog: Catalog }) {
  const [variables, setVariables] = useState<Variable[]>([{ id: "gdp_growth", transform: "level" }, { id: "inflation_cpi", transform: "level" }, { id: "unemployment", transform: "level" }]);
  const [countries, setCountries] = useState<string[]>(PRESETS.G7);
  const well = catalog.well_covered;
  const bounds = useMemo(() => viewBounds(catalog, { variables: variables.map(item => item.id), countries }), [catalog, variables, countries]);
  const [requested, setRequested] = useState<[number, number] | null>(null);
  const years: [number, number] = requested
    ? [Math.max(bounds[0], Math.min(requested[0], bounds[1])), Math.max(bounds[0], Math.min(requested[1], bounds[1]))]
    : [Math.max(bounds[0], bounds[1] - 19), bounds[1]];
  const [interval, setCadence] = useState<"A" | "Q" | "M">("A");
  const [layout, setLayout] = useState<"long" | "wide">("long");
  const [missing, setMissing] = useState<"keep" | "drop">("keep");
  const [format, setFormat] = useState<"csv" | "parquet">("csv");
  const [report, setReport] = useState<FoundryReport | null>(null);
  const [checkedKey, setCheckedKey] = useState("");
  const [checking, setChecking] = useState(false);
  const [building, setBuilding] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [built, setBuilt] = useState<{ filename: string; rows: number; size: number } | null>(null);
  const pending = useRef<AbortController | null>(null);

  const frequencyOf = (id: string) => catalog.indicators.find(item => item.id === id)?.frequency ?? "A";
  const recipe: FoundryRecipe = {
    variables: variables.map(item => ({ id: item.id, transform: item.transform, ...(item.transform === "index_100" ? { base_period: item.base ?? firstPeriod(frequencyOf(item.id), years[0]) } : {}) })),
    countries, start_year: years[0], end_year: years[1], interval, layout, missing,
  };
  const key = JSON.stringify(recipe);
  const stale = !!report && key !== checkedKey;
  const countryName = (code: string) => catalog.countries.find(item => item.code === code)?.label ?? code;

  function toggle(id: string) {
    setVariables(current => current.some(item => item.id === id)
      ? current.length > 1 ? current.filter(item => item.id !== id) : current
      : current.length < MAX_VARIABLES ? [...current, { id, transform: "level" }] : current);
  }
  function setTransform(id: string, transform: string, base?: string) {
    setVariables(current => current.map(item => item.id === id ? { id, transform, base } : item));
  }
  async function runCheck() {
    // Say which format a base period needs instead of surfacing the API's pattern error.
    const badBase = recipe.variables.find(item => item.base_period !== undefined && !validBase(frequencyOf(item.id), item.base_period));
    if (badBase) {
      const frequency = frequencyOf(badBase.id);
      setError(`${catalog.indicators.find(item => item.id === badBase.id)?.label ?? badBase.id}: the index base must be a ${FREQUENCY[frequency]?.toLowerCase() ?? ""} period such as ${firstPeriod(frequency, years[0])}.`);
      return;
    }
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setChecking(true); setError(""); setBuilt(null);
    try {
      const result = await api.foundryCheck(recipe, controller.signal);
      setReport(result); setCheckedKey(key);
    } catch (failure) {
      if (!controller.signal.aborted) setError(messageOf(failure));
    } finally { if (!controller.signal.aborted) setChecking(false); }
  }
  async function forge() {
    setBuilding(true); setError("");
    try {
      const result = await api.foundryBuild(recipe, format);
      const url = URL.createObjectURL(result.blob);
      const anchor = Object.assign(document.createElement("a"), { href: url, download: result.filename });
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      setBuilt({ filename: result.filename, rows: result.rows, size: result.blob.size });
    } catch (failure) { setError(messageOf(failure)); } finally { setBuilding(false); }
  }

  const heatCountries = countries.slice(0, HEATMAP_COUNTRIES);
  const cell = (variable: string, country: string) => report?.coverage.find(item => item.variable === variable && item.country === country);
  const completeness = report?.stats?.completeness ?? 0;

  const full = variables.length >= MAX_VARIABLES;
  const periods = (years[1] - years[0] + 1) * PER_YEAR[interval];
  const maxRows = (layout === "long" ? variables.length : 1) * countries.length * periods;
  const published = variables.reduce((sum, item) => sum + countries.filter(code => catalog.indicators.find(indicator => indicator.id === item.id)?.countries.includes(code)).length, 0);
  const label = (id: string) => catalog.indicators.find(item => item.id === id)?.label ?? id;
  const failing = report?.checks.filter(item => item.status === "fail").length ?? 0;
  const forgeLabel = `Forge ${format === "csv" ? "CSV" : "Parquet"}`;
  const forgeBlocker = !report ? "Run the check first" : checking ? "Checking the recipe…" : stale ? "Recipe changed: re-checking" : report.verdict === "blocked" ? "Blocked: fix the red rule in Check" : "";
  const shown = catalog.indicators.filter(item => `${item.label} ${item.category} ${item.source}`.toLowerCase().includes(query.trim().toLowerCase()));

  // An edit after a check re-runs it once the user pauses, so the result never sits stale for long.
  useEffect(() => {
    if (!report || key === checkedKey || checking) return;
    const timer = setTimeout(() => void runCheck(), 600);
    return () => clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- runCheck reads the recipe that `key` encodes
  }, [key]);

  return <div className="foundry fa">
    <header className="fa-intro">
      <div><h2>Data Foundry</h2><p>Build a CSV or Parquet file from official series. Pick what you need, run the check, then download.</p></div>
      <ol aria-label="Steps">
        <li className="is-done">Pick variables and countries</li>
        <li className={report && !stale ? "is-done" : ""}>Check what the file will hold</li>
        <li className={built ? "is-done" : ""}>Download the file</li>
      </ol>
    </header>
    <section className="fa-rail" aria-label="Variables">
      <header className="fa-head"><h2>Variables</h2><span className={`fa-count${full ? " is-full" : ""}`}>{variables.length} / {MAX_VARIABLES}</span>{full && <span className="fa-head-note is-warn">limit reached</span>}</header>
      <input className="fa-search" type="search" aria-label="Search variables" placeholder="Search variables…" value={query} onChange={event => setQuery(event.target.value)} />
      <div className="foundry-variables">
        {shown.length === 0 && <p className="fa-none">No variable matches “{query}”.</p>}
        {shown.map(indicator => {
          const chosen = variables.find(item => item.id === indicator.id);
          const mismatch = chosen && PER_YEAR[indicator.frequency] < PER_YEAR[interval];
          return <div key={indicator.id} className={`foundry-variable${chosen ? " chosen" : ""}${mismatch ? " mismatch" : ""}`}>
            <button type="button" aria-pressed={!!chosen} disabled={!chosen && full} title={!chosen && full ? `Up to ${MAX_VARIABLES} variables per dataset` : undefined} onClick={() => toggle(indicator.id)}>
              <span className="foundry-variable-category">{indicator.category}</span>
              <strong>{indicator.label}</strong>
              <span className="foundry-variable-meta">{FREQUENCY[indicator.frequency] ?? indicator.frequency} · {sourceName(indicator.source)} · {indicator.countries.length} countries{mismatch ? ` · not published ${FREQUENCY[interval].toLowerCase()}` : ""}</span>
            </button>
            {chosen && indicator.allowed_transforms.length > 1 && <div className="foundry-variable-transform">
              <select aria-label={`${indicator.label} transform`} value={chosen.transform} onChange={event => setTransform(indicator.id, event.target.value, chosen.base)}>
                {indicator.allowed_transforms.map(value => <option key={value} value={value}>{transformLabels[value] ?? value}</option>)}
              </select>
              {chosen.transform === "index_100" && <input aria-label={`${indicator.label} base year`} aria-invalid={!validBase(indicator.frequency, chosen.base ?? firstPeriod(indicator.frequency, years[0]))} maxLength={7} placeholder="Base" value={chosen.base ?? firstPeriod(indicator.frequency, years[0])} onChange={event => setTransform(indicator.id, "index_100", event.target.value)} />}
            </div>}
          </div>;
        })}
      </div>
    </section>

    <div className="fa-main">
      <section className="fa-bar" aria-label="Countries, years and shape">
        <div className="fa-field fa-countries">
          <span className="fa-label">Countries <em>{countries.length} selected</em></span>
          <div className="foundry-presets">
            {[...Object.entries(PRESETS), ["All", catalog.countries.map(item => item.code)] as [string, string[]]].map(([name, codes]) =>
              <button key={name} type="button" aria-pressed={JSON.stringify(codes) === JSON.stringify(countries)} onClick={() => setCountries(codes)}>{name}</button>)}
            {well && <button type="button" aria-pressed={JSON.stringify(well.countries) === JSON.stringify(countries)}
              title={`${well.countries.length} countries with at least ${Math.round(well.threshold * 100)}% of their annual World Bank values observed, ${well.start}–${well.end}`}
              onClick={() => {
                setCountries(well.countries);
                // The list is judged over start-end, so annual World Bank recipes use the same years.
                if (variables.some(item => catalog.indicators.find(indicator => indicator.id === item.id)?.source === "world_bank")) setRequested([well.start, well.end]);
              }}>Well covered</button>}
            <MultiSelect label="Countries" options={countryOptions(catalog)} value={countries} onChange={setCountries} />
          </div>
        </div>
        <div className="fa-field fa-years"><YearRange min={bounds[0]} max={bounds[1]} value={years} onChange={setRequested} /></div>
        <div className="fa-field"><span className="fa-label">Interval</span><Segmented label="Interval" value={interval} options={[["A", "Annual"], ["Q", "Quarterly"], ["M", "Monthly"]]} onChange={setCadence} /></div>
        <div className="fa-field"><span className="fa-label">Layout</span><Segmented label="Layout" value={layout} options={[["long", "Long", LAYOUT_HINT.long], ["wide", "Wide", LAYOUT_HINT.wide]]} onChange={setLayout} /><small className="fa-hint">{LAYOUT_HINT[layout]}</small></div>
        <div className="fa-field"><span className="fa-label">Missing values</span><Segmented label="Missing values" value={missing} options={[["keep", "Keep gaps", MISSING_HINT.keep], ["drop", "Drop rows", MISSING_HINT.drop]]} onChange={setMissing} /><small className="fa-hint">{MISSING_HINT[missing]}</small></div>
        <div className="fa-field"><span className="fa-label">Format</span><Segmented label="File format" value={format} options={[["csv", "CSV"], ["parquet", "Parquet"]]} onChange={setFormat} /></div>
        <div className="fa-actions">
          <div className="fa-buttons">
            {report && <button type="button" className={`fa-recheck${stale ? " is-hot" : ""}`} onClick={() => void runCheck()} disabled={checking}>
              {checking ? <LoaderCircle size={15} className="spin" /> : <RefreshCw size={15} />} {checking ? "Checking…" : "Re-check"}
            </button>}
            <button type="button" className="foundry-forge-button" aria-describedby="fa-forge-reason" disabled={!!forgeBlocker || building} onClick={() => void forge()}>
              {building ? <LoaderCircle size={15} className="spin" /> : <Download size={15} />} {building ? "Forging…" : built ? "Forge again" : forgeLabel}
            </button>
          </div>
          <small id="fa-forge-reason" className="fa-hint">{forgeBlocker || "Ready: downloads the checked recipe"}</small>
        </div>
      </section>

      {checking && report && <div className="fa-progress" aria-hidden="true"><i /></div>}
      {error && <p className="foundry-error" role="alert"><XCircle size={15} /> {error} <button type="button" onClick={() => void runCheck()}>Retry</button></p>}
      {stale && !checking && !error && <p className="foundry-stale" role="status">The recipe changed since this check, so it runs again when you pause. <button type="button" onClick={() => void runCheck()}>Re-check now</button></p>}
      {built && !stale && <p className="foundry-built" role="status"><CheckCircle2 size={15} /> Downloaded {built.filename} · {built.rows.toLocaleString()} rows · {bytes(built.size)}</p>}

      {!report ? <div className={`fa-report fa-idle${checking ? " is-checking" : ""}`} aria-busy={checking} aria-label="Feasibility report">
        <div className="fa-row">
          <section className="fa-panel">
            <header className="fa-head"><h2>Recipe</h2><span className="fa-verdict v-idle">{checking ? "Checking…" : "Not checked yet"}</span><span className="fa-head-note">nothing has been fetched</span></header>
            <div className="fa-tiles">
              <div className="is-wide"><small>Variables</small><strong>{variables.length}</strong><span>{variables.map(item => label(item.id)).join(" · ")}</span></div>
              <div><small>Countries</small><strong>{countries.length}</strong><span>{published} of {variables.length * countries.length} series published</span></div>
              <div><small>{interval === "M" ? "Months" : interval === "Q" ? "Quarters" : "Years"}</small><strong>{periods}</strong><span>{years[0]}–{years[1]} · {FREQUENCY[interval].toLowerCase()}</span></div>
              <div><small>Up to</small><strong>{maxRows.toLocaleString()}</strong><span>rows, {layout} format</span></div>
            </div>
            <div className="fa-cta">
              <button type="button" className="fa-run" onClick={() => void runCheck()} disabled={checking}>{checking ? <LoaderCircle size={17} className="spin" /> : <Sparkles size={17} />} {checking ? "Checking feasibility…" : "Run feasibility check"}</button>
              <span>Reads the official series and writes nothing.</span>
            </div>
            <span className="fa-label">The check will confirm</span>
            <ul className="fa-todo">{["Every variable is published for these countries and years", "Units kept as published, one per column", "Observed values only, nothing interpolated", "Source and series code on every row"].map(text => <li key={text}>{text}</li>)}</ul>
          </section>
          <section className="fa-panel">
            <header className="fa-head"><h2>Coverage</h2><span className="fa-head-note">fills in after the check</span></header>
            <div className="foundry-heatmap-scroll"><table className="foundry-heatmap is-empty">
              <thead><tr><th />{heatCountries.map(code => <th key={code} scope="col" title={countryName(code)}>{code}</th>)}</tr></thead>
              <tbody>{variables.map(item => <tr key={item.id}><th scope="row">{label(item.id)}</th>{heatCountries.map(code => <td key={code}>?</td>)}</tr>)}</tbody>
            </table></div>
          </section>
        </div>
        <section className="fa-panel">
          <header className="fa-head"><h2>Preview</h2><span className="fa-head-note">the first rows of your file appear here after the check</span></header>
          <div className="fa-ghost" aria-hidden="true">{Array.from({ length: 5 }, (_, row) => <div key={row}>{Array.from({ length: 7 }, (_, column) => <i key={column} />)}</div>)}</div>
        </section>
      </div> : <div className={`fa-report${stale || checking ? " is-faded" : ""}`} aria-busy={checking} aria-label="Feasibility report">
        <div className="fa-row">
          <section className="fa-panel">
            <header className="fa-head"><h2>Check</h2>
              <span className={`fa-verdict v-${report.verdict}`}>{report.verdict === "ready" ? <CheckCircle2 size={14} /> : report.verdict === "warnings" ? <AlertTriangle size={14} /> : <XCircle size={14} />}
                {report.verdict === "ready" ? "Feasible · ready to forge" : report.verdict === "warnings" ? "Feasible · notes to read" : "Blocked · cannot be built as specified"}</span>
              <span className="fa-head-note">{report.checks.filter(item => item.status === "pass").length} passed · {report.checks.filter(item => item.status === "warn").length} warnings · {failing} blocking</span>
            </header>
            <ol className="foundry-checks" key={checkedKey}>
              {report.checks.map((item, index) => <li key={item.id} className={`check-${item.status}`} style={{ animationDelay: `${index * 70}ms` }}>
                {item.status === "pass" ? <CheckCircle2 size={15} /> : item.status === "warn" ? <AlertTriangle size={15} /> : <XCircle size={15} />}
                <div><strong>{item.label}</strong><p>{item.detail}</p></div>
              </li>)}
            </ol>
            {report.stats && <div className="fa-tiles is-stats">
              <div className={completeness < .6 ? "is-low" : ""}><small>Observed</small><strong>{Math.floor(completeness * 100)}%</strong></div>
              <div><small>Rows</small><strong>{report.stats.rows.toLocaleString()}</strong></div>
              <div><small>Columns</small><strong>{report.stats.columns}</strong></div>
              <div><small>{interval === "M" ? "Months" : interval === "Q" ? "Quarters" : "Years"}</small><strong>{report.stats.periods}</strong></div>
              <div><small>Cells</small><strong>{report.stats.observed_cells.toLocaleString()}</strong><span>of {report.stats.grid_cells.toLocaleString()}</span></div>
            </div>}
          </section>
          <section className="fa-panel">
            <header className="fa-head"><h2>Coverage</h2><span className="fa-head-note">observed share per variable and country</span></header>
            {report.coverage.length > 0 && <div className="foundry-heatmap-scroll">
              <table className="foundry-heatmap">
                <thead><tr><th />{heatCountries.map(code => <th key={code} scope="col" title={countryName(code)}>{code}</th>)}</tr></thead>
                <tbody>{report.lineage.map(source => <tr key={source.variable}><th scope="row">{source.label}</th>{heatCountries.map(code => {
                  const item = cell(source.variable, code);
                  const share = item && item.expected ? item.observed / item.expected : 0;
                  return <td key={code} className={!item?.supported ? "unsupported" : share < .6 ? "sparse" : ""} style={{ "--share": `${Math.round(share * 100)}%` } as CSSProperties}
                    title={item?.supported ? `${source.label} · ${countryName(code)}: ${item.observed}/${item.expected} observed${item.first ? ` (${item.first}–${item.last})` : ""}` : `${source.label} is not published for ${countryName(code)}`}>{item?.supported ? `${Math.round(share * 100)}%` : "—"}</td>;
                })}</tr>)}</tbody>
              </table>
            </div>}
            {report.coverage.length > 0 ? <>
              {countries.length > HEATMAP_COUNTRIES && <p className="foundry-note">Showing the first {HEATMAP_COUNTRIES} of {countries.length} countries. The check covers all of them.</p>}
              <div className="foundry-legend" aria-hidden="true"><span>0%</span><i /><span>100%</span><b /> <span>not published</span></div>
            </> : <p className="foundry-note">The check stopped before measuring coverage. Fix the blocking rule to see it.</p>}
          </section>
        </div>

        <section className="fa-panel">
          <header className="fa-head"><h2>Preview</h2>{report.preview.length > 0 && <span className="fa-count">first {report.preview.length} of {report.stats?.rows.toLocaleString() ?? "?"} rows</span>}</header>
          {report.verdict === "blocked" ? <p className="fa-blocked">No preview yet: fix the {failing} blocking {failing === 1 ? "check" : "checks"} above, then it runs again by itself.</p>
            : report.preview.length > 0 && <div className="table-scroll"><table className="foundry-preview">
              <thead><tr>{Object.keys(report.preview[0]).slice(0, 9).map(name => <th key={name}>{name}</th>)}</tr></thead>
              <tbody>{report.preview.map((row, index) => <tr key={index}>{Object.entries(row).slice(0, 9).map(([name, value]) => <td key={name}>{typeof value === "number" ? formatValue(value) : value === null ? <span className="foundry-gap">gap</span> : String(value)}</td>)}</tr>)}</tbody>
            </table></div>}
          <div className="fa-more">
            {report.columns.length > 0 && <details className="foundry-panel">
              <summary>Schema <span>{report.columns.length} columns</span></summary>
              <ul className="foundry-schema">{report.columns.map(column => <li key={column.name}><code>{column.name}</code><em>{column.type}</em><span>{column.description}</span></li>)}</ul>
            </details>}
            {report.lineage.length > 0 && <details className="foundry-panel">
              <summary>Provenance <span>{report.lineage.length} sources</span></summary>
              <ul className="foundry-lineage">{report.lineage.map(source => <li key={source.variable}><strong>{source.label}</strong><span>{sourceName(source.source)} · {source.source_code} · {source.unit}</span><span>Retrieved {source.retrieved_at.slice(0, 10)} · {source.is_fallback ? "snapshot fallback" : source.data_mode}</span></li>)}</ul>
            </details>}
          </div>
        </section>
      </div>}
    </div>
  </div>;
}
