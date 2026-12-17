/**
 * Fixed globe classes per indicator: the same thresholds whatever the countries' current values, so a colour
 * always means the same thing. Each bin holds values below `upTo`; `rank` orders the legend (0 = best, or
 * lowest for indicators with no good/bad reading).
 */
export interface Bin { upTo: number; label: string; color: string; rank: number }

const bins = (rows: [number, string, string, number][]): Bin[] => rows.map(([upTo, label, color, rank]) => ({ upTo, label, color, rank }));
const size = (edges: number[], labels = ["Very low", "Low", "Moderate", "High", "Very high"]) =>
  bins([...edges, Infinity].map((upTo, index) => [upTo, labels[index], `--map-s${index}`, index]));

const BINS: Record<string, Bin[]> = {
  gdp_growth: bins([[-2, "Deep contraction", "--map-worst", 4], [0, "Contraction", "--map-poor", 3], [2, "Weak growth", "--map-fair", 2], [4, "Solid growth", "--map-good", 1], [Infinity, "Strong growth", "--map-best", 0]]),
  inflation_cpi: bins([[0, "Deflation", "--map-cold", 3], [1, "Low", "--map-good", 1], [3, "Near 2% target", "--map-best", 0], [6, "Elevated", "--map-fair", 2], [10, "High", "--map-poor", 4], [Infinity, "Very high", "--map-worst", 5]]),
  unemployment: bins([[4, "Very low", "--map-best", 0], [6, "Low", "--map-good", 1], [9, "Moderate", "--map-fair", 2], [13, "High", "--map-poor", 3], [Infinity, "Very high", "--map-worst", 4]]),
  gdp_per_capita: bins([[1500, "Very low income", "--map-worst", 4], [5000, "Low income", "--map-poor", 3], [15000, "Middle income", "--map-fair", 2], [40000, "High income", "--map-good", 1], [Infinity, "Very high income", "--map-best", 0]]),
  population: size([1e6, 1e7, 5e7, 2e8], ["Very small", "Small", "Medium", "Large", "Very large"]),
  exports_pct_gdp: size([15, 30, 50, 80]),
};
BINS.cpi_monthly = BINS.inflation_cpi;

/** The indicator's classes; an indicator without fixed classes gets five neutral ones at its own quintiles. */
export function binsFor(indicatorId: string, values: number[]): Bin[] {
  if (BINS[indicatorId]) return BINS[indicatorId];
  const sorted = [...values].sort((a, b) => a - b);
  // shortcut: quintiles move with the data, only for indicators added to the catalog without fixed classes.
  return size([1, 2, 3, 4].map(step => sorted[Math.floor((sorted.length * step) / 5)] ?? 0));
}

export const binOf = (value: number | undefined, list: Bin[]) => value == null ? undefined : list.find(bin => value < bin.upTo);
