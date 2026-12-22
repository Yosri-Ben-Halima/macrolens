import {
  cleanup,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { answer, catalog, overview, series } from "./test-fixtures";
import type { Selection, Series } from "./types";
vi.mock("./api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./api")>()),
  api: {
    catalog: vi.fn(),
    capabilities: vi.fn(),
    overview: vi.fn(),
    series: vi.fn(),
    streamAsk: vi.fn(),
  },
}));
vi.mock("./Chart", () => ({
  default: ({ series: data, type, onVisibleChange }: { series: Series; type?: string; onVisibleChange?: (start: string, end: string) => void }) => (
    <div data-testid="chart" data-type={type ?? "line"}>
      {data.indicator.label} · {data.countries.join(",")}
      {/* Stands in for panning the real chart to 2020–2023. */}
      <button type="button" onClick={() => onVisibleChange?.("2020", "2023")}>Pan {data.indicator.label} to 2020–2023</button>
    </div>
  ),
}));
// The map and releases have their own tests; here they would only need network and browser mocks.
vi.mock("./WorldMap", () => ({ default: () => null }));
vi.mock("./ReleasesPanel", () => ({ default: () => null }));
import App from "./App";
// Pages load on demand; compile them up front so the first test does not wait for that.
beforeAll(async () => { await Promise.all([import("./ExploreWorkspace"), import("./Assistant"), import("./DataFoundry"), import("./AboutPage")]); });
let nextAnswer = answer;
beforeEach(() => {
  nextAnswer = answer;
  history.replaceState({}, "", "/explore");
  vi.clearAllMocks();
  vi.mocked(api.catalog).mockResolvedValue(catalog);
  vi.mocked(api.capabilities).mockResolvedValue({
    ai_enabled: true,
    agent_mode: "live",
  });
  vi.mocked(api.overview).mockResolvedValue(overview);
  vi.mocked(api.series).mockImplementation(async (selection: Selection) =>
    series(selection.indicator_id, selection.countries),
  );
  vi.mocked(api.streamAsk).mockImplementation(async (_message, _context, revision, onEvent) => {
    const result = { ...nextAnswer, context_revision: revision };
    onEvent({ event: "result", data: result });
    return result;
  });
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(cleanup);
describe("merged exploration workspace", () => {
  it("loads each plot's full observed history instead of offering a year slider", async () => {
    render(<App />);
    await screen.findByRole("region", { name: "GDP growth plot" });
    expect(screen.queryByRole("slider", { name: "Minimum year" })).not.toBeInTheDocument();
    await waitFor(() => expect(vi.mocked(api.series).mock.calls.some(([context]) => context.indicator_id === "gdp_growth" && context.start_period === "1960" && context.end_period === "2025")).toBe(true));
  });
  it("uses the selected monthly indicator's observed history rather than a global cutoff", async () => {
    const user = userEvent.setup(); render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "Monthly CPI" }));
    await user.click(screen.getByRole("checkbox", { name: "GDP growth" }));
    await user.click(screen.getByRole("checkbox", { name: "Population" }));
    await user.keyboard("{Escape}");
    await waitFor(() => expect(vi.mocked(api.series).mock.calls.some(([context]) => context.indicator_id === "cpi_monthly" && context.start_period === "1997-01" && context.end_period === "2026-12")).toBe(true));
  });
  it("retains variables and shared countries when navigating away and back", async () => {
    const user = userEvent.setup(); render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "Monthly CPI" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "United States" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("link", { name: /^About$/ }));
    await user.click(screen.getByRole("link", { name: /^Explore$/ }));
    expect(screen.getByRole("button", { name: /^Countries/ })).toHaveTextContent("United States");
    expect(screen.getAllByRole("region", { name: / plot$/ })).toHaveLength(3);
  });
  it("hides Ask on About and Data Foundry without losing the draft", async () => {
    const user = userEvent.setup(); render(<App />);
    await user.type(await screen.findByLabelText("Ask about your selection"), "Keep this draft");
    for (const name of [/^About$/, /^Data Foundry$/]) {
      await user.click(screen.getByRole("link", { name }));
      expect(screen.queryByRole("textbox", { name: /Ask about your selection/ })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /^(Show )?Ask$/ })).not.toBeInTheDocument();
    }
    await user.click(screen.getByRole("link", { name: /^Explore$/ }));
    expect(screen.getByRole("textbox", { name: /Ask about your selection/ })).toHaveValue("Keep this draft");
  });
  it("asks for a refresh only while the data is not live yet", async () => {
    history.replaceState({}, "", "/");
    const { unmount } = render(<App />);
    await waitFor(() => expect(vi.mocked(api.overview).mock.calls.map(call => call[1])).toEqual([false, true]));
    unmount(); vi.mocked(api.overview).mockClear();
    vi.mocked(api.overview).mockResolvedValue({ ...overview, cards: overview.cards.map(card => ({ ...card, lineage: { ...card.lineage!, data_mode: "live" } })) });
    render(<App />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Refresh dashboard" })).toBeEnabled());
    expect(vi.mocked(api.overview).mock.calls.map(call => call[1])).toEqual([false]);
  });
  it("preserves provider warnings in each plot", async () => {
    const user = userEvent.setup();
    vi.mocked(api.series).mockImplementation(async context => ({ ...series(context.indicator_id, context.countries), warnings: ["Some observations are estimates."] }));
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "Germany" }));
    await user.keyboard("{Escape}");
    const plot = screen.getByRole("region", { name: "GDP growth plot" });
    await waitFor(() => expect(within(plot).getByText(/Data notes/)).toBeInTheDocument());
    await user.click(within(plot).getByText(/Data notes/));
    expect(within(plot).getByText("Some observations are estimates.")).toBeInTheDocument();
  });
  it("shows two separate variable plots and no separate Compare tab", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(2));
    expect(screen.getByRole("heading", { name: "Explore & compare" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Compare$/ })).not.toBeInTheDocument();
  });
  it("adds variables through the dropdown without overlaying different units", async () => {
    const user = userEvent.setup(); render(<App />);
    await screen.findByRole("button", { name: /^Variables/ });
    await user.click(screen.getByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "Monthly CPI" }));
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(3));
    expect(screen.getByRole("region", { name: "Population plot" })).toBeInTheDocument();
  });
  it("shares countries across plots and sends the focused chart's visible window to Ask", async () => {
    const user = userEvent.setup(); render(<App />);
    await screen.findByRole("region", { name: "Population plot" });
    await user.click(screen.getByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "Germany" }));
    await user.keyboard("{Escape}");
    await waitFor(() => expect(vi.mocked(api.series).mock.calls.some(([context]) => context.indicator_id === "population" && context.start_period === "1960" && context.countries.includes("DEU"))).toBe(true));
    const population = screen.getByRole("region", { name: "Population plot" });
    await user.click(await within(population).findByRole("button", { name: "Pan Population to 2020–2023" }));
    // A variable published in one form only offers no transformation choice.
    expect(within(screen.getByRole("region", { name: "GDP growth plot" })).queryByLabelText("GDP growth transformation")).not.toBeInTheDocument();
    await user.selectOptions(within(population).getByLabelText("Population transformation"), "index_100");
    await user.type(screen.getByLabelText("Ask about your selection"), "Explain population");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    expect(vi.mocked(api.streamAsk).mock.calls[0][1]).toMatchObject({ indicator_id: "population", countries: ["FRA", "DEU"], start_period: "2020", end_period: "2023", transform: "index_100" });
  });
  it("keeps an answer when the chart's visible window moves while Ask is answering", async () => {
    const user = userEvent.setup(); render(<App />);
    const population = await screen.findByRole("region", { name: "Population plot" });
    await user.click(within(population).getByRole("button", { name: /Use in Ask/ }));
    let reply = () => {};
    vi.mocked(api.streamAsk).mockImplementationOnce((_message, _context, revision, onEvent) => new Promise(resolve => {
      reply = () => { const result = { ...answer, context_revision: revision }; onEvent({ event: "result", data: result }); resolve(result); };
    }));
    await user.type(screen.getByLabelText("Ask about your selection"), "Explain population");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    await user.click(await within(population).findByRole("button", { name: "Pan Population to 2020–2023" }));
    reply();
    expect(await screen.findByText(/The latest value is 110/)).toBeInTheDocument();
  });
  it("opens source inspection from the variable plot's header", async () => {
    const user = userEvent.setup(); render(<App />);
    const plot = await screen.findByRole("region", { name: "Population plot" });
    await waitFor(() => expect(within(plot).getByRole("button", { name: "Sources & calculations" })).toBeEnabled());
    expect(within(plot).queryByText(/View underlying data|Compare countries/)).not.toBeInTheDocument();
    expect(within(plot).queryByRole("link", { name: /as CSV/ })).not.toBeInTheDocument();
    expect(within(plot).queryByRole("button", { name: /Data & comparison/ })).not.toBeInTheDocument();
    await user.click(within(plot).getByRole("button", { name: "Sources & calculations" }));
    expect(screen.getByRole("dialog", { name: "Sources & calculations" })).toBeInTheDocument();
    const sources = screen.getByRole("dialog", { name: "Sources & calculations" });
    expect(within(sources).getByRole("heading", { name: /WB\.TEST/ })).toBeInTheDocument();
    expect(within(sources).getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(within(sources).queryByText(/Inspect complete evidence/)).not.toBeInTheDocument();
    expect(within(sources).queryByRole("table")).not.toBeInTheDocument();
  });
  it("previews only chart-referenced evidence and adds generated variables to Explore", async () => {
    const user = userEvent.setup();
    nextAnswer = ({ ...answer, evidence: [{ evidence_id: "E1", data: series("gdp_growth", ["FRA"]) }, { evidence_id: "E2", data: series("population", ["DEU"]) }], chart_spec: { ...answer.chart_spec!, indicator_id: "population", countries: ["DEU"], evidence_ids: ["E2"] } });
    render(<App />);
    await screen.findByRole("button", { name: "Summarize this trend" });
    await user.click(screen.getByRole("button", { name: "Summarize this trend" }));
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(3));
    expect(screen.getAllByTestId("chart")[2]).toHaveTextContent("Population · DEU");
    await user.click(screen.getByRole("button", { name: "Open in Explore" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /^Countries/ })).toHaveTextContent("Germany"));
    expect(location.pathname).toBe("/explore");
  });
  it("lets the user switch a plot between line and bars by hand", async () => {
    const user = userEvent.setup();
    render(<App />);
    const plot = await screen.findByRole("region", { name: "GDP growth plot" });
    const chart = await within(plot).findByTestId("chart");
    expect(chart).toHaveAttribute("data-type", "line");
    await user.click(within(plot).getByRole("button", { name: "Bars" }));
    expect(within(plot).getByTestId("chart")).toHaveAttribute("data-type", "bar");
    expect(within(plot).getByRole("button", { name: "Bars" })).toHaveAttribute("aria-pressed", "true");
  });
  it("applies Ask's view change, shows a receipt and tag, and undoes it", async () => {
    const user = userEvent.setup();
    vi.mocked(api.streamAsk).mockImplementation(async (message, context, revision, onEvent) => {
      onEvent({ event: "app_action", data: {
        action: { page: "explore", explore: { variables: ["cpi_monthly"], replace_variables: false, countries: ["FRA", "DEU"], chart_types: { cpi_monthly: "bar" }, focus: "cpi_monthly" } },
        omitted: [], changes: [{ label: "Variables", after: "Add Monthly CPI" }, { label: "Countries", after: "France, Germany" }],
      } });
      const result = { ...answer, chart_spec: null, context_revision: revision };
      onEvent({ event: "result", data: result });
      return result;
    });
    render(<App />);
    await screen.findByRole("region", { name: "GDP growth plot" });
    await user.type(screen.getByRole("textbox", { name: /Ask about your selection/ }), "Show monthly CPI for France and Germany as bars{Enter}");
    const plot = await screen.findByRole("region", { name: "Monthly CPI plot" });
    expect(within(plot).getByText("Set by Ask")).toBeInTheDocument();
    expect(screen.getByText("Changed the view")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Countries/ })).toHaveTextContent("Germany");
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Monthly CPI plot" })).not.toBeInTheDocument());
    expect(screen.getByText("View restored to how it was")).toBeInTheDocument();
  });
  it("cancels Ask's view change when the user changed the view after asking", async () => {
    const user = userEvent.setup();
    let release: () => void = () => {};
    vi.mocked(api.streamAsk).mockImplementation(async (message, context, revision, onEvent) => {
      await new Promise<void>(resolve => { release = resolve; });
      onEvent({ event: "app_action", data: { action: { page: "explore", explore: { variables: ["cpi_monthly"], focus: "cpi_monthly" } }, omitted: [], changes: [] } });
      const result = { ...answer, chart_spec: null, context_revision: revision };
      onEvent({ event: "result", data: result });
      return result;
    });
    render(<App />);
    const plot = await screen.findByRole("region", { name: "GDP growth plot" });
    await user.type(screen.getByRole("textbox", { name: /Ask about your selection/ }), "Show monthly CPI{Enter}");
    await user.click(within(plot).getByRole("button", { name: "Bars" }));
    release();
    expect(await screen.findByText(/so Ask did not change it/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Monthly CPI plot" })).not.toBeInTheDocument();
  });
  it("offers next-step chips: a view chip changes Explore, a question chip asks it", async () => {
    const user = userEvent.setup();
    const steps = [
      { kind: "view" as const, label: "Compare with Germany", action: { page: "explore" as const, explore: { countries: ["FRA", "DEU"] } }, changes: [{ label: "Countries", after: "France, Germany" }] },
      { kind: "question" as const, label: "What explains these changes?" },
    ];
    vi.mocked(api.streamAsk).mockImplementation(async (message, context, revision, onEvent) => {
      const result = { ...answer, chart_spec: null, context_revision: revision, next_steps: message.startsWith("What explains") ? [] : steps };
      onEvent({ event: "result", data: result });
      return result;
    });
    render(<App />);
    await screen.findByRole("region", { name: "GDP growth plot" });
    await user.type(screen.getByRole("textbox", { name: /Ask about your selection/ }), "Summarize France{Enter}");
    await user.click(await screen.findByRole("button", { name: "Compare with Germany" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /Countries/ })).toHaveTextContent("Germany"));
    expect(screen.getByText("Changed the view")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "What explains these changes?" }));
    await waitFor(() => expect(vi.mocked(api.streamAsk).mock.calls.at(-1)![0]).toBe("What explains these changes?"));
  });
  it("redirects the former compare route into Explore", async () => {
    history.replaceState({}, "", "/compare"); render(<App />);
    await screen.findByRole("heading", { name: "Explore & compare" });
    expect(location.pathname).toBe("/explore");
  });
});
