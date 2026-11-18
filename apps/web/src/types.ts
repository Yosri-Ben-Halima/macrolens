export interface Country {
  code: string;
  label: string;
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
}
export interface Catalog {
  indicators: Indicator[];
  countries: Country[];
}
export interface Selection {
  indicator_id: string;
  countries: string[];
  start_period?: string;
  end_period?: string;
  transform: string;
  base_period?: string;
}
export interface Observation {
  country: string;
  period: string;
  value: number | null;
  status?: string;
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
  tool_trace: { name: string; ok: boolean }[];
  next_steps?: NextStep[];
  fallback: boolean;
  retry_after_seconds?: number | null;
  warnings: string[];
}
export interface Capabilities {
  ai_enabled: boolean;
  agent_mode: "live" | "fixture" | "disabled";
  model?: string;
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

/** Data Foundry recipe and feasibility report (packages/data/foundry.py). */
export interface FoundryRecipe {
  variables: { id: string; transform: string; base_period?: string }[];
  countries: string[];
  start_year: number;
  end_year: number;
  interval: "A" | "M";
  layout: "long" | "wide";
  missing: "keep" | "drop";
}
export interface FoundryCheck { id: string; label: string; status: "pass" | "warn" | "fail"; detail: string }
export interface FoundryReport {
  verdict: "ready" | "warnings" | "blocked";
  checks: FoundryCheck[];
  stats: { rows: number; columns: number; grid_cells: number; observed_cells: number; completeness: number; periods: number } | null;
  coverage: { variable: string; country: string; supported: boolean; observed: number; expected: number; first: string | null; last: string | null }[];
  columns: { name: string; type: string; unit?: string; description: string }[];
  preview: Record<string, string | number | boolean | null>[];
  lineage: { variable: string; label: string; source: string; source_code: string; source_url: string; retrieved_at: string; data_mode: string; is_fallback: boolean; unit: string; frequency: string }[];
}
