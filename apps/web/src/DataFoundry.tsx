import { useMemo, useRef, useState, type CSSProperties } from "react";
import { AlertTriangle, CheckCircle2, Database, Download, FlaskConical, LoaderCircle, Sparkles, XCircle } from "lucide-react";
import MultiSelect from "./MultiSelect";
import YearRange from "./YearRange";
import { api } from "./api";
import { viewBounds } from "./explore-view";
import type { Catalog, FoundryRecipe, FoundryReport } from "./types";
import { countryOptions, formatValue, sourceName, transformLabels, validBase } from "./types";
import "./data-foundry.css";

type Variable = { id: string; transform: string; base?: string };
const PRESETS: Record<string, string[]> = {
  G7: ["USA", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN"],
  BRICS: ["BRA", "RUS", "IND", "CHN", "ZAF"],
  EU: ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"],
};
const HEATMAP_COUNTRIES = 48;
const MAX_VARIABLES = 12;
const PER_YEAR: Record<string, number> = { A: 1, Q: 4, M: 12 };
const FREQUENCY: Record<string, string> = { A: "Annual", Q: "Quarterly", M: "Monthly" };
// An index base must use the variable's own frequency: the first period of the chosen start year.
const firstPeriod = (frequency: string, year: number) => frequency === "Q" ? `${year}-Q1` : frequency === "M" ? `${year}-01` : String(year);
const messageOf = (failure: unknown) => failure instanceof Error ? failure.message : "Something went wrong. Please retry.";
const bytes = (size: number) => size < 1024 ? `${size} B` : size < 1048576 ? `${(size / 1024).toFixed(1)} KB` : `${(size / 1048576).toFixed(1)} MB`;

function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (value: T) => void }) {
  return <div className="foundry-segment" role="group" aria-label={label}>
    {options.map(([key, text]) => <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}
  </div>;
}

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

  return <div className="foundry">
    <section className="foundry-hero" aria-label="Data Foundry introduction">
      <div className="foundry-hero-glow" aria-hidden="true" />
      <span className="foundry-hero-mark"><FlaskConical size={22} /></span>
      <div>
        <h2>Forge a dataset from official series</h2>
        <p>Pick variables, countries and years, shape the table, then run a feasibility check that shows every rule it applies. Nothing is interpolated; every row keeps its source.</p>
      </div>
      <ol className="foundry-steps" aria-label="Steps">
        <li className="done">Recipe</li>
        <li className={report ? "done" : ""}>Check</li>
        <li className={built ? "done" : ""}>Forge</li>
      </ol>
    </section>

    <div className="foundry-grid">
      <section className="foundry-recipe" aria-label="Dataset recipe">
        <div className="foundry-step"><span className="foundry-step-number">1</span><div><h3>Variables</h3><p>{variables.length} of {MAX_VARIABLES} max</p></div></div>
        <div className="foundry-variables">
          {catalog.indicators.map(indicator => {
            const chosen = variables.find(item => item.id === indicator.id);
            const mismatch = chosen && PER_YEAR[indicator.frequency] < PER_YEAR[interval];
            return <div key={indicator.id} className={`foundry-variable${chosen ? " chosen" : ""}${mismatch ? " mismatch" : ""}`}>
              <button type="button" aria-pressed={!!chosen} disabled={!chosen && variables.length >= MAX_VARIABLES} title={!chosen && variables.length >= MAX_VARIABLES ? `Up to ${MAX_VARIABLES} variables per dataset` : undefined} onClick={() => toggle(indicator.id)}>
                <span className="foundry-variable-category">{indicator.category}</span>
                <strong>{indicator.label}</strong>
                <span className="foundry-variable-meta">{FREQUENCY[indicator.frequency] ?? indicator.frequency} · {sourceName(indicator.source)} · {indicator.countries.length} countries</span>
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

      <div className="foundry-main">
      <section className="foundry-settings" aria-label="Countries, years and shape">
        <div className="foundry-setting">
        <div className="foundry-step"><span className="foundry-step-number">2</span><div><h3>Countries</h3><p>{countries.length} selected</p></div></div>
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
        </div>
        <MultiSelect label="Countries" options={countryOptions(catalog)} value={countries} onChange={setCountries} />
        </div>
        <div className="foundry-setting">

        <div className="foundry-step"><span className="foundry-step-number">3</span><div><h3>Duration & interval</h3><p>{years[1] - years[0] + 1} years</p></div></div>
        <YearRange min={bounds[0]} max={bounds[1]} value={years} onChange={setRequested} />
        <Segmented label="Interval" value={interval} options={[["A", "Annual"], ["Q", "Quarterly"], ["M", "Monthly"]]} onChange={setCadence} />
        </div>
        <div className="foundry-setting">

        <div className="foundry-step"><span className="foundry-step-number">4</span><div><h3>Shape</h3><p>How rows are laid out</p></div></div>
        <div className="foundry-shape">
          <div><span className="explore-control-label">Layout</span><Segmented label="Layout" value={layout} options={[["long", "Long · tidy"], ["wide", "Wide · one column per variable"]]} onChange={setLayout} /></div>
          <div><span className="explore-control-label">Missing values</span><Segmented label="Missing values" value={missing} options={[["keep", "Keep gaps"], ["drop", "Drop incomplete rows"]]} onChange={setMissing} /></div>
        </div>

        </div>
        <button type="button" className="foundry-run" onClick={() => void runCheck()} disabled={checking}>
          {checking ? <LoaderCircle size={17} className="spin" /> : <Sparkles size={17} />} {checking ? "Checking feasibility…" : report && !stale ? "Run the check again" : "Run feasibility check"}
        </button>
      </section>

      <section className={`foundry-bay${stale ? " is-stale" : ""}`} aria-label="Feasibility report" aria-busy={checking}>
        {error && <p className="foundry-error" role="alert">{error}</p>}
        {!report ? <div className="foundry-empty">
          <div className="foundry-orbit" aria-hidden="true"><span /><span /><span /><Database size={26} /></div>
          <h3>Inspection bay</h3>
          <p>Run the feasibility check to see coverage, completeness and every rule applied before anything is built.</p>
        </div> : <>
          {stale && <p className="foundry-stale" role="status">The recipe changed since this check. Run it again before forging.</p>}
          <div className={`foundry-verdict verdict-${report.verdict}`}>
            {report.verdict === "ready" ? <CheckCircle2 size={22} /> : report.verdict === "warnings" ? <AlertTriangle size={22} /> : <XCircle size={22} />}
            <div><strong>{report.verdict === "ready" ? "Feasible. Ready to forge." : report.verdict === "warnings" ? "Feasible, with notes to read." : "Blocked. This dataset cannot be built as specified."}</strong>
              <span>{report.checks.filter(item => item.status === "pass").length} passed · {report.checks.filter(item => item.status === "warn").length} warnings · {report.checks.filter(item => item.status === "fail").length} blocking</span></div>
          </div>

          <ol className="foundry-checks" key={checkedKey}>
            {report.checks.map((item, index) => <li key={item.id} className={`check-${item.status}`} style={{ animationDelay: `${index * 70}ms` }}>
              {item.status === "pass" ? <CheckCircle2 size={16} /> : item.status === "warn" ? <AlertTriangle size={16} /> : <XCircle size={16} />}
              <div><strong>{item.label}</strong><p>{item.detail}</p></div>
            </li>)}
          </ol>

          {report.stats && <div className="foundry-stats">
            <div className="foundry-ring" style={{ "--fill": `${completeness * 360}deg` } as CSSProperties} role="img" aria-label={`${Math.floor(completeness * 100)}% of cells observed`}><span>{Math.floor(completeness * 100)}%</span><small>observed</small></div>
            <div className="foundry-stat"><strong>{report.stats.rows.toLocaleString()}</strong><span>rows</span></div>
            <div className="foundry-stat"><strong>{report.stats.columns}</strong><span>columns</span></div>
            <div className="foundry-stat"><strong>{report.stats.periods}</strong><span>{interval === "M" ? "months" : interval === "Q" ? "quarters" : "years"}</span></div>
            <div className="foundry-stat"><strong>{report.stats.observed_cells.toLocaleString()}</strong><span>of {report.stats.grid_cells.toLocaleString()} cells</span></div>
          </div>}

          {report.coverage.length > 0 && <details className="foundry-panel" open>
            <summary>Coverage map <span>observed share per variable and country</span></summary>
            <div className="foundry-heatmap-scroll">
              <table className="foundry-heatmap">
                <thead><tr><th />{heatCountries.map(code => <th key={code} scope="col" title={countryName(code)}>{code}</th>)}</tr></thead>
                <tbody>{report.lineage.map(source => <tr key={source.variable}><th scope="row">{source.label}</th>{heatCountries.map(code => {
                  const item = cell(source.variable, code);
                  const share = item && item.expected ? item.observed / item.expected : 0;
                  return <td key={code} className={!item?.supported ? "unsupported" : share < .6 ? "sparse" : ""} style={{ "--share": `${Math.round(share * 100)}%` } as CSSProperties}
                    title={item?.supported ? `${source.label} · ${countryName(code)}: ${item.observed}/${item.expected} observed${item.first ? ` (${item.first}–${item.last})` : ""}` : `${source.label} is not published for ${countryName(code)}`}>{item?.supported ? `${Math.round(share * 100)}%` : "—"}</td>;
                })}</tr>)}</tbody>
              </table>
            </div>
            {countries.length > HEATMAP_COUNTRIES && <p className="foundry-note">Showing the first {HEATMAP_COUNTRIES} of {countries.length} countries. The check covers all of them.</p>}
            <div className="foundry-legend" aria-hidden="true"><span>0%</span><i /><span>100%</span><b /> <span>not published</span></div>
          </details>}

          {report.columns.length > 0 && <details className="foundry-panel">
            <summary>Schema <span>{report.columns.length} columns</span></summary>
            <ul className="foundry-schema">{report.columns.map(column => <li key={column.name}><code>{column.name}</code><em>{column.type}</em><span>{column.description}</span></li>)}</ul>
          </details>}

          {report.preview.length > 0 && <details className="foundry-panel" open>
            <summary>Preview <span>first {report.preview.length} rows</span></summary>
            <div className="table-scroll"><table className="foundry-preview">
              <thead><tr>{Object.keys(report.preview[0]).slice(0, 9).map(name => <th key={name}>{name}</th>)}</tr></thead>
              <tbody>{report.preview.map((row, index) => <tr key={index}>{Object.entries(row).slice(0, 9).map(([name, value]) => <td key={name}>{typeof value === "number" ? formatValue(value) : value === null ? <span className="foundry-gap">gap</span> : String(value)}</td>)}</tr>)}</tbody>
            </table></div>
          </details>}

          {report.lineage.length > 0 && <details className="foundry-panel">
            <summary>Provenance <span>{report.lineage.length} sources</span></summary>
            <ul className="foundry-lineage">{report.lineage.map(source => <li key={source.variable}><strong>{source.label}</strong><span>{sourceName(source.source)} · {source.source_code} · {source.unit}</span><span>Retrieved {source.retrieved_at.slice(0, 10)} · {source.is_fallback ? "snapshot fallback" : source.data_mode}</span></li>)}</ul>
          </details>}

          <div className="foundry-forge">
            <div><span className="explore-control-label">Format</span><Segmented label="File format" value={format} options={[["csv", "CSV"], ["parquet", "Parquet"]]} onChange={setFormat} /></div>
            <button type="button" className="foundry-forge-button" disabled={stale || building || report.verdict === "blocked"} onClick={() => void forge()}>
              {building ? <LoaderCircle size={17} className="spin" /> : <Download size={17} />} {building ? "Forging…" : `Forge ${format === "csv" ? "CSV" : "Parquet"}`}
            </button>
          </div>
          {built && <p className="foundry-built" role="status"><CheckCircle2 size={15} /> {built.filename} · {built.rows.toLocaleString()} rows · {bytes(built.size)}</p>}
        </>}
      </section>
      </div>
    </div>
  </div>;
}
