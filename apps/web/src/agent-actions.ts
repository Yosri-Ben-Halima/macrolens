import type { ExploreView } from "./explore-view";

/** One validated view change from Ask (see packages/agent/actions.py). */
export interface AppAction {
  undo?: boolean;
  page?: "overview" | "explore" | "about";
  explore?: {
    variables?: string[];
    replace_variables?: boolean;
    countries?: string[];
    years?: [number | null, number | null] | null;
    chart_types?: Record<string, "line" | "bar">;
    transforms?: Record<string, string>;
    focus?: string;
  };
  overview_country?: string;
  theme?: "light" | "dark";
  sources?: { open: boolean; variable?: string };
}

export interface ViewChange {
  action: AppAction;
  omitted: string[];
  changes: { label: string; after: string }[];
}

/** "applied": the view changed. "stale": the user changed the view after asking, so nothing moved. "nothing": no change to undo. */
export type ActionOutcome = "applied" | "stale" | "nothing";

/** Apply an Explore change to a view. Unmentioned settings are kept. */
export function applyExplore(view: ExploreView, change: NonNullable<AppAction["explore"]>, bounds?: [number, number]): ExploreView {
  let variables = view.variables;
  if (change.variables?.length) {
    variables = change.replace_variables ? [...change.variables] : [...view.variables, ...change.variables.filter(id => !view.variables.includes(id))];
  }
  let range = view.range;
  // "All years" is a window over the whole history, so every chart zooms out rather than keeping its own view.
  if (change.years === null) range = bounds ?? [1900, 9999];
  else if (change.years) {
    const [start, end] = change.years;
    const current = view.range ?? bounds ?? [start ?? 0, end ?? 9999];
    range = [start ?? current[0], end ?? current[1]];
  }
  const focus = change.focus && variables.includes(change.focus) ? change.focus : variables.includes(view.focus) ? view.focus : variables[0] ?? "";
  return {
    variables,
    countries: change.countries?.length ? [...change.countries] : view.countries,
    range,
    transforms: { ...view.transforms, ...Object.fromEntries(Object.entries(change.transforms ?? {}).map(([id, value]) => [id, { value }])) },
    chartTypes: { ...view.chartTypes, ...(change.chart_types ?? {}) },
    focus,
  };
}
