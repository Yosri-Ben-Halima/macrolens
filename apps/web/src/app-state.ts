import { chartTypeOf, type ExploreView } from "./explore-view";

/** What the user has on screen, sent with every question. Settings only, never figures. */
export interface AppState {
  page: "overview" | "explore" | "foundry" | "about";
  theme: "light" | "dark";
  explore?: {
    countries: string[];
    more_countries: number;
    years: [number, number] | null;
    focus: string | null;
    plots: { variable: string; transform: string; base_period?: string; chart: "line" | "bar"; compare_open: boolean; error?: string }[];
  };
  overview?: { country: string; cards: string[] };
  sources?: { open: boolean; target?: string };
}

export const MAX_NAMED_COUNTRIES = 12;

export function buildAppState(input: {
  page: "Overview" | "Explore" | "Foundry" | "About";
  dark: boolean;
  view: ExploreView | null;
  range: [number, number] | null;
  plotErrors: Record<string, string>;
  overviewCountry: string | null;
  overviewCards: string[];
  sourcesFor: string | null;
}): AppState {
  const state: AppState = { page: input.page.toLowerCase() as AppState["page"], theme: input.dark ? "dark" : "light" };
  if (input.page === "Explore" && input.view) {
    const { view } = input;
    state.explore = {
      countries: view.countries.slice(0, MAX_NAMED_COUNTRIES),
      more_countries: Math.max(0, view.countries.length - MAX_NAMED_COUNTRIES),
      years: input.range,
      focus: view.focus || null,
      plots: view.variables.slice(0, 12).map(id => ({
        variable: id,
        transform: view.transforms[id]?.value ?? "level",
        ...(view.transforms[id]?.value === "index_100" && view.transforms[id]?.base ? { base_period: view.transforms[id]!.base!.slice(0, 7) } : {}),
        chart: chartTypeOf(view, id),
        compare_open: !!view.compareOpen[id],
        ...(input.plotErrors[id] ? { error: input.plotErrors[id].slice(0, 160) } : {}),
      })),
    };
  }
  if (input.page === "Overview" && input.overviewCountry) state.overview = { country: input.overviewCountry, cards: input.overviewCards.slice(0, 12).map(card => card.slice(0, 80)) };
  if (input.sourcesFor !== null) state.sources = { open: true, target: input.sourcesFor.slice(0, 80) };
  return state;
}
