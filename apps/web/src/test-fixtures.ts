import type { Catalog, Indicator, Series, Overview, AskResult } from "./types";
const base = {
  availability: Object.fromEntries(["FRA", "DEU", "USA", "GBR", "TUN"].map(code => [code, { start: "1960", end: "2025" }])),
  definition: "An observed economic series.",
  category: "Economy",
  frequency: "A",
  source: "World Bank",
  source_code: "WB.TEST",
  countries: ["FRA", "DEU", "USA", "GBR", "TUN"],
  allowed_transforms: ["level"],
  unit: "percent",
};
export const catalog: Catalog = {
  countries: [
    { code: "FRA", label: "France" },
    { code: "DEU", label: "Germany" },
    { code: "USA", label: "United States" },
    { code: "GBR", label: "United Kingdom" },
    { code: "TUN", label: "Tunisia" },
  ],
  indicators: [
    { ...base, id: "gdp_growth", label: "GDP growth" },
    {
      ...base,
      id: "population",
      label: "Population",
      unit: "persons",
      allowed_transforms: ["level", "pct_change", "yoy", "index_100"],
    },
    {
      ...base,
      id: "hicp_annual_rate",
      label: "HICP annual rate",
      frequency: "M",
      source: "ECB",
      availability: { FRA: { start: "1997-01", end: "2026-10" }, DEU: { start: "1996-01", end: "2026-10" } },
      countries: ["FRA", "DEU"],
    },
  ],
};
export function series(id = "gdp_growth", countries = ["FRA"]): Series {
  return {
    indicator: catalog.indicators.find((i) => i.id === id) as Indicator,
    countries,
    transform: "level",
    observations: countries.flatMap((country) => [
      { country, period: "2020", value: 100 },
      { country, period: "2021", value: null },
      { country, period: "2022", value: 110 },
    ]),
    lineage: countries.map((country) => ({
      country,
      source: "World Bank",
      source_code: "WB.TEST",
      source_url: "https://data.worldbank.org/",
      retrieved_at: "2026-11-05T10:00:00Z",
      data_mode: "snapshot",
      snapshot_version: "verified-v1",
      is_fallback: true,
    })),
    coverage: Object.fromEntries(
      countries.map((c) => [
        c,
        { start: "2020", end: "2022", last_observed_period: "2022" },
      ]),
    ),
    warnings: [],
  };
}
export const overview: Overview = {
  country: "FRA",
  cards: catalog.indicators
    .slice(0, 2)
    .map((indicator) => ({
      indicator,
      value: 100,
      period: "2022",
      previous_value: 90,
      previous_period: "2020",
      change: 10,
      change_unit: "percentage points",
      lineage: null,
      warnings: [],
    })),
  warnings: [],
};
export const answer: AskResult = {
  request_id: "request-1",
  context_revision: 0,
  answer_markdown: "The latest value is 110 [E1].",
  evidence: [{ evidence_id: "E1", data: series() }],
  chart_spec: {
    indicator_id: "population",
    countries: ["FRA"],
    transform: "level",
    type: "line",
    evidence_ids: ["E1"],
    missing_value_policy: "gap",
  },
  tool_trace: [{ name: "get_series", ok: true }],
  fallback: false,
  warnings: [],
};
