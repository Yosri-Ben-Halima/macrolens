import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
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
    compare: vi.fn(),
    ask: vi.fn(),
    streamAsk: vi.fn(),
  },
}));
vi.mock("./Chart", () => ({
  default: ({ series: data, type }: { series: Series; type?: string }) => (
    <div data-testid="chart" data-type={type ?? "line"}>
      {data.indicator.label} · {data.countries.join(",")}
    </div>
  ),
}));
import App from "./App";
beforeEach(() => {
  history.replaceState({}, "", "/explore");
  vi.clearAllMocks();
  vi.mocked(api.catalog).mockResolvedValue(catalog);
  vi.mocked(api.capabilities).mockResolvedValue({
    ai_enabled: false,
    agent_mode: "disabled",
  });
  vi.mocked(api.overview).mockResolvedValue(overview);
  vi.mocked(api.series).mockImplementation(async (selection: Selection) =>
    series(selection.indicator_id, selection.countries),
  );
  vi.mocked(api.compare).mockImplementation(async (selection) => ({
    series: series(selection.indicator_id, selection.countries),
    summary: [],
    comparison: {},
    warnings: [],
  }));
  vi.mocked(api.ask).mockResolvedValue(answer);
  vi.mocked(api.streamAsk).mockImplementation(async (message, context, revision, onEvent, signal, conversation) => {
    const result = { ...await api.ask(message, context, revision, signal, conversation), context_revision: revision };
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
  it("defaults to observed history and restores all available years after narrowing", async () => {
    const user = userEvent.setup(); render(<App />);
    const minimum = await screen.findByRole("slider", { name: "Minimum year" });
    const maximum = screen.getByRole("slider", { name: "Maximum year" });
    expect(minimum).toHaveAttribute("min", "1960");
    expect(minimum).toHaveValue("1960");
    expect(maximum).toHaveValue("2025");
    fireEvent.change(minimum, { target: { value: "2020" } });
    await user.click(screen.getByRole("button", { name: "All available years" }));
    expect(minimum).toHaveValue("1960");
    expect(maximum).toHaveValue("2025");
  });
  it("uses the selected monthly indicator's observed history rather than a global cutoff", async () => {
    const user = userEvent.setup(); render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "HICP annual rate" }));
    await user.click(screen.getByRole("checkbox", { name: "GDP growth" }));
    await user.click(screen.getByRole("checkbox", { name: "Population" }));
    await user.keyboard("{Escape}");
    expect(screen.getByRole("slider", { name: "Minimum year" })).toHaveAttribute("min", "1997");
    expect(screen.getByRole("slider", { name: "Minimum year" })).toHaveValue("1997");
    expect(screen.getByRole("slider", { name: "Maximum year" })).toHaveValue("2026");
    await waitFor(() => expect(vi.mocked(api.series).mock.calls.some(([context]) => context.indicator_id === "hicp_annual_rate" && context.start_period === "1997-01" && context.end_period === "2026-12")).toBe(true));
  });
  it("retains variables and shared countries when navigating away and back", async () => {
    const user = userEvent.setup(); render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "HICP annual rate" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "United States" }));
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("link", { name: /^About$/ }));
    await user.click(screen.getByRole("link", { name: /^Explore$/ }));
    expect(screen.getByRole("button", { name: /^Countries/ })).toHaveTextContent("United States");
    expect(screen.getAllByRole("region", { name: / plot$/ })).toHaveLength(3);
  });
  it("preserves provider warnings and aligned comparison values in each plot", async () => {
    const user = userEvent.setup();
    vi.mocked(api.series).mockImplementation(async context => ({ ...series(context.indicator_id, context.countries), warnings: ["Some observations are estimates."] }));
    vi.mocked(api.compare).mockResolvedValue({ series: series(), summary: [], comparison: { period: "2020", values: { FRA: 100, DEU: 90 }, difference: 10, unit: "percentage points" }, warnings: [] });
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "Germany" }));
    await user.keyboard("{Escape}");
    const plot = screen.getByRole("region", { name: "GDP growth plot" });
    await waitFor(() => expect(within(plot).getByText(/Data notes/)).toBeInTheDocument());
    await user.click(within(plot).getByText(/Data notes/));
    expect(within(plot).getByText("Some observations are estimates.")).toBeInTheDocument();
    await user.click(within(plot).getByRole("button", { name: "Data & comparison" }));
    const dialog = screen.getByRole("dialog", { name: "GDP growth · data & comparison" });
    await waitFor(() => expect(within(dialog).getByText(/France minus Germany/)).toHaveTextContent("10 pp"));
    expect(within(dialog).getByText(/France: 100/)).toHaveTextContent("Germany: 90");
  });
  it("shows two separate variable plots and no separate Compare tab", async () => {
    render(<App />);
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(2));
    expect(screen.getByRole("heading", { name: "Explore & compare" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^Compare$/ })).not.toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Minimum year" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Maximum year" })).toBeInTheDocument();
  });
  it("adds variables through the dropdown without overlaying different units", async () => {
    const user = userEvent.setup(); render(<App />);
    await screen.findByRole("button", { name: /^Variables/ });
    await user.click(screen.getByRole("button", { name: /^Variables/ }));
    await user.click(screen.getByRole("checkbox", { name: "HICP annual rate" }));
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(3));
    expect(screen.getByRole("region", { name: "Population plot" })).toBeInTheDocument();
  });
  it("shares countries and slider years across plots and sends the focused variable to Ask", async () => {
    const user = userEvent.setup(); render(<App />);
    await screen.findByRole("region", { name: "Population plot" });
    await user.click(screen.getByRole("button", { name: /^Countries/ }));
    await user.click(screen.getByRole("checkbox", { name: "Germany" }));
    await user.keyboard("{Escape}");
    fireEvent.change(screen.getByRole("slider", { name: "Minimum year" }), { target: { value: "2020" } });
    fireEvent.change(screen.getByRole("slider", { name: "Maximum year" }), { target: { value: "2023" } });
    await waitFor(() => expect(vi.mocked(api.series).mock.calls.some(([context]) => context.indicator_id === "population" && context.start_period === "2020" && context.end_period === "2023" && context.countries.includes("DEU"))).toBe(true));
    const population = screen.getByRole("region", { name: "Population plot" });
    // A variable published in one form only offers no transformation choice.
    expect(within(screen.getByRole("region", { name: "GDP growth plot" })).queryByLabelText("GDP growth transformation")).not.toBeInTheDocument();
    await user.selectOptions(within(population).getByLabelText("Population transformation"), "index_100");
    await user.type(screen.getByLabelText("Ask about your selection"), "Explain population");
    await user.click(screen.getByRole("button", { name: "Send question" }));
    expect(vi.mocked(api.ask).mock.calls[0][1]).toMatchObject({ indicator_id: "population", countries: ["FRA", "DEU"], start_period: "2020", end_period: "2023", transform: "index_100" });
  });
  it("opens source inspection and country comparison from the variable plot's header", async () => {
    const user = userEvent.setup(); render(<App />);
    const plot = await screen.findByRole("region", { name: "Population plot" });
    await waitFor(() => expect(within(plot).getByRole("button", { name: "Sources & calculations" })).toBeEnabled());
    expect(within(plot).queryByText(/View underlying data|Compare countries/)).not.toBeInTheDocument();
    expect(within(plot).getByRole("link", { name: "Export Population chart data as CSV" })).toHaveAttribute("href", expect.stringContaining("/api/v1/series/population/export.csv?"));
    await user.click(within(plot).getByRole("button", { name: "Data & comparison" }));
    await waitFor(() => expect(api.compare).toHaveBeenCalled());
    await user.click(screen.getByRole("button", { name: "Close data and comparison" }));
    expect(screen.queryByRole("dialog", { name: /data & comparison/ })).not.toBeInTheDocument();
    await user.click(within(plot).getByRole("button", { name: "Sources & calculations" }));
    expect(screen.getByRole("dialog", { name: "Sources & calculations" })).toBeInTheDocument();
    const sources = screen.getByRole("dialog", { name: "Sources & calculations" });
    expect(within(sources).getByRole("heading", { name: /WB\.TEST/ })).toBeInTheDocument();
    expect(within(sources).getByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(within(sources).queryByText(/Inspect complete evidence/)).not.toBeInTheDocument();
    expect(within(sources).queryByRole("table")).not.toBeInTheDocument();
  });
  it("retains source gaps in each variable's underlying table", async () => {
    const user = userEvent.setup(); render(<App />);
    const plot = await screen.findByRole("region", { name: "GDP growth plot" });
    await waitFor(() => expect(within(plot).getByRole("button", { name: "Data & comparison" })).toBeEnabled());
    await user.click(within(plot).getByRole("button", { name: "Data & comparison" }));
    const dialog = screen.getByRole("dialog", { name: "GDP growth · data & comparison" });
    expect(within(dialog).getByRole("table", { name: "GDP growth · source observations" })).toBeInTheDocument();
    expect(within(dialog).getByText("Missing observation")).toBeInTheDocument();
  });
  it("previews only chart-referenced evidence and adds generated variables to Explore", async () => {
    const user = userEvent.setup();
    vi.mocked(api.ask).mockResolvedValue({ ...answer, evidence: [{ evidence_id: "E1", data: series("gdp_growth", ["FRA"]) }, { evidence_id: "E2", data: series("population", ["DEU"]) }], chart_spec: { ...answer.chart_spec!, indicator_id: "population", countries: ["DEU"], evidence_ids: ["E2"] } });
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
        action: { page: "explore", explore: { variables: ["hicp_annual_rate"], replace_variables: false, countries: ["FRA", "DEU"], chart_types: { hicp_annual_rate: "bar" }, focus: "hicp_annual_rate" } },
        omitted: [], changes: [{ label: "Variables", after: "Add HICP annual rate" }, { label: "Countries", after: "France, Germany" }],
      } });
      const result = { ...answer, chart_spec: null, context_revision: revision };
      onEvent({ event: "result", data: result });
      return result;
    });
    render(<App />);
    await screen.findByRole("region", { name: "GDP growth plot" });
    await user.type(screen.getByRole("textbox", { name: /Ask about your selection/ }), "Show HICP for France and Germany as bars{Enter}");
    const plot = await screen.findByRole("region", { name: "HICP annual rate plot" });
    expect(within(plot).getByText("Set by Ask")).toBeInTheDocument();
    expect(screen.getByText("Changed the view")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Countries/ })).toHaveTextContent("Germany");
    await user.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "HICP annual rate plot" })).not.toBeInTheDocument());
    expect(screen.getByText("View restored to how it was")).toBeInTheDocument();
  });
  it("cancels Ask's view change when the user changed the view after asking", async () => {
    const user = userEvent.setup();
    let release: () => void = () => {};
    vi.mocked(api.streamAsk).mockImplementation(async (message, context, revision, onEvent) => {
      await new Promise<void>(resolve => { release = resolve; });
      onEvent({ event: "app_action", data: { action: { page: "explore", explore: { variables: ["hicp_annual_rate"], focus: "hicp_annual_rate" } }, omitted: [], changes: [] } });
      const result = { ...answer, chart_spec: null, context_revision: revision };
      onEvent({ event: "result", data: result });
      return result;
    });
    render(<App />);
    const plot = await screen.findByRole("region", { name: "GDP growth plot" });
    await user.type(screen.getByRole("textbox", { name: /Ask about your selection/ }), "Show HICP{Enter}");
    await user.click(within(plot).getByRole("button", { name: "Bars" }));
    release();
    expect(await screen.findByText(/so Ask did not change it/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "HICP annual rate plot" })).not.toBeInTheDocument();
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
