import { moveItem } from "./card-layout";
import type { Catalog, Indicator, Selection } from "./types";

export type ChartType = "line" | "bar";

/** Everything that defines what Explore shows, in one object the app can read, set and snapshot (for Undo). */
export interface ExploreView {
  variables: string[];
  countries: string[];
  /** Requested year range; null means all available years. */
  range: [number, number] | null;
  transforms: Record<string, { value: string; base?: string }>;
  chartTypes: Record<string, ChartType>;
  compareOpen: Record<string, boolean>;
  /** Plots the user widened to the full row with a taller chart. */
  expanded?: Record<string, boolean>;
  focus: string;
}

/** The view Explore opens with for a selection: its variable first, plus one other variable for context. */
export function viewFromSelection(catalog: Catalog, selection: Selection, chartType: ChartType = "line"): ExploreView {
  const second = catalog.indicators.find(item => item.id !== selection.indicator_id)?.id;
  const variables = [...new Set([selection.indicator_id, second].filter((id): id is string => !!id))];
  const start = selection.start_period ? Number(selection.start_period.slice(0, 4)) : null;
  const end = selection.end_period ? Number(selection.end_period.slice(0, 4)) : null;
  return {
    variables,
    countries: [...selection.countries],
    range: start !== null || end !== null ? [start ?? 0, end ?? 9999] : null,
    transforms: { [selection.indicator_id]: { value: selection.transform, base: selection.base_period } },
    chartTypes: { [selection.indicator_id]: chartType },
    compareOpen: {},
    focus: selection.indicator_id,
  };
}

/** Observed year bounds across the selected variables and countries. */
export function viewBounds(catalog: Catalog, view: Pick<ExploreView, "variables" | "countries">): [number, number] {
  const coverage = view.variables.flatMap(id => view.countries.flatMap(code => {
    const history = catalog.indicators.find(item => item.id === id)?.availability?.[code];
    return history ? [history] : [];
  }));
  const year = new Date().getFullYear();
  return coverage.length
    ? [Math.min(...coverage.map(item => Number(item.start.slice(0, 4)))), Math.max(...coverage.map(item => Number(item.end.slice(0, 4))))]
    : [year, year];
}

/** The requested range clamped to the observed bounds. */
export function viewRange(view: ExploreView, bounds: [number, number]): [number, number] {
  return view.range ? view.range.map(year => Math.max(bounds[0], Math.min(year, bounds[1]))) as [number, number] : bounds;
}

/** Changing the variable list keeps the focus on a variable that is still shown. */
export function withVariables(view: ExploreView, variables: string[]): ExploreView {
  return { ...view, variables, focus: variables.includes(view.focus) ? view.focus : variables[0] ?? "" };
}

export function chartTypeOf(view: ExploreView, id: string): ChartType {
  return view.chartTypes[id] ?? "line";
}

/** One plot's data request: its variable, the covered countries, the years and its transform. */
export function plotSelection(indicator: Indicator, countries: string[], years: [number, number], transform = "level", base?: string): Selection {
  const covered = countries.filter(code => indicator.countries.includes(code));
  const start_period = indicator.frequency === "M" ? `${years[0]}-01` : String(years[0]);
  // Default index base: the first period inside the range where every selected country has started reporting.
  const defaultBase = [start_period, ...covered.flatMap(code => indicator.availability?.[code]?.start ?? [])].sort().at(-1);
  return {
    indicator_id: indicator.id,
    countries: covered,
    start_period,
    end_period: indicator.frequency === "M" ? `${years[1]}-12` : String(years[1]),
    transform,
    base_period: transform === "index_100" ? base ?? defaultBase : undefined,
  };
}

/** Moves one plot to another plot's position (drag and drop) or by a step (keyboard), keeping every other plot in order. */
export function moveVariable(view: ExploreView, id: string, target: string | number): ExploreView {
  const variables = moveItem(view.variables, id, target);
  return variables.every((item, index) => item === view.variables[index]) ? view : { ...view, variables };
}

export function isExpanded(view: ExploreView, id: string): boolean {
  return !!view.expanded?.[id];
}
