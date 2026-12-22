export interface Country {
  code: string;
  label: string;
  /** ISO 3166 alpha-2, for the flag. */
  iso2?: string;
  /** World Bank region, for filtering. */
  region?: string;
}
export interface Indicator {
  availability?: Record<string, { start: string; end: string }>;
  id: string;
  label: string;
  definition: string;
  category: string;
  unit: string;
  frequency: string;
  source: string;
  source_code: string;
  countries: string[];
  allowed_transforms: string[];
  /** Variants of one concept at different frequencies share a family; the annual variant names it. */
  family?: string;
}
const frequencyLabels: Record<string, string> = { A: "Annual", Q: "Quarterly", M: "Monthly" };
export const frequencyLabel = (frequency: string) => frequencyLabels[frequency] ?? frequency;
export interface Catalog {
  indicators: Indicator[];
  countries: Country[];
  /** Countries with at least `threshold` of their annual World Bank values observed over start-end. */
  well_covered?: { start: number; end: number; threshold: number; countries: string[] };
}
export interface Selection {
  indicator_id: string;
  countries: string[];
  start_period?: string;
  end_period?: string;
  transform: string;
  base_period?: string;
}
export type MissingReason =
  | "before_first_observation"
  | "after_latest_observation"
  | "interior_gap"
  | "no_observation_day"
  | "no_data_in_range"
  | "provider_unavailable";
export interface Observation {
  country: string;
  period: string;
  value: number | null;
  status?: string;
  missing_reason?: MissingReason;
  quality_flag?: QualityFlag;
  quality_note?: string;
}
export type QualityFlag = "provider_placeholder" | "carried_forward" | "model_backfill";
const qualityFlagLabels: Record<QualityFlag, string> = {
  provider_placeholder: "Flagged: provider placeholder, not a measurement",
  carried_forward: "Flagged: copied from the previous year",
  model_backfill: "Flagged: model backfill, not observed",
};
/** Status cell text: why a value is missing, why it is flagged, or its provider status. */
export function statusLabel(row: Observation): string {
  if (row.value === null) return missingLabel(row);
  if (row.quality_flag) return qualityFlagLabels[row.quality_flag] ?? "Flagged value";
  return row.status || "Observed";
}
const missingReasonLabels: Record<MissingReason, string> = {
  before_first_observation: "Missing: before the series starts",
  after_latest_observation: "Missing: after the latest published value",
  interior_gap: "Missing: gap in the source series",
  no_observation_day: "No observation on this day",
  no_data_in_range: "Missing: no data in this range",
  provider_unavailable: "Missing: source unavailable",
};
export function missingLabel(row: Observation): string {
  return row.missing_reason ? missingReasonLabels[row.missing_reason] : "Missing observation";
}
export interface Lineage {
  country: string;
  source: string;
  source_code: string;
  source_url: string;
  retrieved_at: string;
  data_mode: string;
  snapshot_version?: string;
  is_fallback: boolean;
}
/** Live answers are already the provider's newest, so asking again with refresh returns the same data. */
export const isLive = (lineage: (Lineage | null)[]) => lineage.length > 0 && lineage.every(item => item?.data_mode === "live");
export interface Series {
  indicator: Indicator;
  countries: string[];
  transform: string;
  base_period?: string | null;
  observations: Observation[];
  lineage: Lineage[];
  coverage: Record<
    string,
    {
      start: string | null;
      end: string | null;
      last_observed_period: string | null;
    }
  >;
  warnings: string[];
  calculation?: { method?: string; formula?: string; inputs?: unknown };
}
export interface Card {
  indicator: Indicator;
  value: number | null;
  period: string | null;
  previous_value: number | null;
  previous_period: string | null;
  change: number | null;
  change_unit: string;
  lineage: Lineage | null;
  warnings: string[];
  sparkline?: { period: string; value: number | null }[];
}
export interface Overview {
  country: string;
  cards: Card[];
  warnings: string[];
}
export interface Summary {
  country: string;
  n: number;
  start: string | null;
  end: string | null;
  mean: number | null;
  min: number | null;
  max: number | null;
  stddev: number | null;
  latest: number | null;
  latest_period: string | null;
}
export interface Comparison {
  series: Series;
  summary: Summary[];
  comparison: {
    period?: string | null;
    countries?: string[];
    values?: Record<string, number> | number[];
    difference?: number | null;
    unit?: string;
  };
  warnings: string[];
}
export interface Evidence {
  evidence_id: string;
  data: Partial<Series> & {
    summary?: Summary[];
    comparison?: Comparison["comparison"];
    series?: Series;
    publications?: { title: string; abstract: string; published_at: string; url: string; source: string; abstract_truncated?: boolean }[];
    retrieved_at?: string;
    limitation?: string;
  };
  [key: string]: unknown;
}
export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  context?: Selection;
}
export interface ModelChart {
  chart_id: string;
  title: string;
  description: string;
  evidence_ids: string[];
  spec: Record<string, unknown> & { datasets: Record<string, Record<string, unknown>[]> };
}
export interface AskResult {
  request_context?: Selection;
  resolved_context?: Selection;
  request_id: string;
  context_revision: number;
  answer_markdown: string;
  evidence: Evidence[];
  chart_spec:
    | (Selection & {
        type: "line" | "bar";
        evidence_ids: string[];
        missing_value_policy: "gap";
      })
    | null;
  /** Charts the agent described in Vega-Lite; the server attached the verified rows as spec.datasets. */
  charts?: ModelChart[];
  tool_trace: { name: string; ok: boolean }[];
  next_steps?: NextStep[];
  fallback: boolean;
  retry_after_seconds?: number | null;
  warnings: string[];
}
export interface Capabilities {
  ai_enabled: boolean;
  agent_mode: "live" | "fixture" | "disabled";
  provider?: string | null;
  model?: string | null;
  snapshot_version?: string;
}
export const initialSelection: Selection = {
  indicator_id: "gdp_growth",
  countries: ["FRA"],
  transform: "level",
};
export const transformLabels: Record<string, string> = {
  level: "As published",
  yoy: "Year-on-year change",
  pct_change: "Percent change",
  index_100: "Index · base 100",
};
export function isIndex(transform: string) {
  return transform === "index_100";
}
export function unitFor(
  series: Pick<Series, "indicator" | "transform" | "base_period">,
): string {
  if (isIndex(series.transform))
    return `Index (${series.base_period ?? "base"} = 100)`;
  if (["pct_change", "yoy"].includes(series.transform)) return "percent change";
  return series.indicator.unit;
}
export function formatValue(
  value: number | null | undefined,
  unit = "",
  compact = false,
) {
  if (value == null || !Number.isFinite(value)) return "—";
  const formatted = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: unit === "persons" && !compact ? 0 : 2,
    notation: compact && Math.abs(value) >= 1000 ? "compact" : "standard",
  }).format(value);
  return unit === "current USD"
    ? `$${formatted}`
    : unit === "percentage points"
      ? `${formatted} pp`
      : unit === "percent" || unit.startsWith("percent ")
        ? `${formatted}%`
        : formatted;
}
export function normalizeSelection(
  selection: Selection,
  indicator: Indicator,
): Selection {
  const countries = selection.countries.filter((c) =>
    indicator.countries.includes(c),
  );
  return {
    ...selection,
    indicator_id: indicator.id,
    countries: countries.length ? countries : [indicator.countries[0]],
    transform: "level",
    start_period: undefined,
    end_period: undefined,
    base_period: undefined,
  };
}
export function safeUrl(value: string) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : undefined;
  } catch {
    return undefined;
  }
}

/** A validated suggestion under an answer (packages/agent/next_steps.py). */
export type NextStep =
  | { kind: "question"; label: string }
  | { kind: "view"; label: string; action: import("./agent-actions").AppAction; changes: { label: string; after: string }[] }
  | { kind: "sources"; label: string; evidence_id: string };
const sourceNames: Record<string, string> = { world_bank: "World Bank", oecd: "OECD" };
export const sourceName = (source: string) => sourceNames[source] ?? source;

/** Data Foundry recipe and feasibility report (packages/data/foundry.py). */
export interface FoundryRecipe {
  variables: { id: string; transform: string; base_period?: string }[];
  countries: string[];
  start_year: number;
  end_year: number;
  interval: "A" | "Q" | "M";
  layout: "long" | "wide";
  missing: "keep" | "drop";
}
export interface FoundryCheck { id: string; label: string; status: "pass" | "warn" | "fail"; detail: string }
export interface FoundryReport {
  verdict: "ready" | "warnings" | "blocked";
  checks: FoundryCheck[];
  stats: { rows: number; columns: number; grid_cells: number; observed_cells: number; completeness: number; periods: number } | null;
  file: { bytes: number; estimated: boolean } | null;
  coverage: { variable: string; country: string; supported: boolean; observed: number; expected: number; first: string | null; last: string | null }[];
  columns: { name: string; type: string; unit?: string; description: string }[];
  preview: Record<string, string | number | boolean | null>[];
  lineage: { variable: string; label: string; source: string; source_code: string; source_url: string; retrieved_at: string; data_mode: string; is_fallback: boolean; unit: string; frequency: string }[];
}
const BASE_FORMAT: Record<string, RegExp> = { A: /^\d{4}$/, Q: /^\d{4}-Q[1-4]$/, M: /^\d{4}-(0[1-9]|1[0-2])$/ };
/** An index base period written in the variable's own frequency (YYYY, YYYY-Qn or YYYY-MM). */
export const validBase = (frequency: string, base: string) => BASE_FORMAT[frequency]?.test(base) ?? false;

/** Country picker rows: code, name and flag. */
export const countryOptions = (catalog: Catalog) => catalog.countries.map(item => ({ value: item.code, label: item.label, flag: item.iso2 }));
export interface WorldValues {
  indicator: Indicator;
  values: { country: string; period: string; value: number }[];
  warnings: string[];
}
export interface Release {
  source: string;
  kind: string;
  title: string;
  url: string;
  published_at: string;
}
export interface ReleaseFeed {
  items: Release[];
  sources: Record<string, "ok" | "unavailable">;
  retrieved_at: string;
}
