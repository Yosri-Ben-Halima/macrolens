import {
  act,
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
  },
}));
vi.mock("./Chart", () => ({
  default: ({ series: data }: { series: Series }) => (
    <div data-testid="chart">
      {data.indicator.label} · {data.countries.join(",")}
    </div>
  ),
}));
import App from "./App";
beforeEach(() => {
  history.replaceState({}, "", "/");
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
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(cleanup);
describe("analysis workspace", () => {
  it("previews only the series referenced by the generated chart evidence", async () => {
    const user = userEvent.setup();
    vi.mocked(api.ask).mockResolvedValue({
      ...answer,
      evidence: [
        { evidence_id: "E1", data: series("gdp_growth", ["FRA"]) },
        { evidence_id: "E2", data: series("population", ["DEU"]) },
      ],
      chart_spec: {
        ...answer.chart_spec!,
        countries: ["DEU"],
        evidence_ids: ["E2"],
      },
    });
    render(<App />);
    await screen.findByTestId("chart");
    await user.click(
      screen.getByRole("button", { name: "Summarize this trend" }),
    );
    await waitFor(() => expect(screen.getAllByTestId("chart")).toHaveLength(2));
    expect(screen.getAllByTestId("chart")[1]).toHaveTextContent(
      "Population · DEU",
    );
    expect(screen.getByLabelText("Indicator")).toHaveValue("gdp_growth");
    await user.click(screen.getByRole("button", { name: "Open in Explore" }));
    expect(screen.getByLabelText("Indicator")).toHaveValue("population");
    expect(screen.getByLabelText("Germany")).toBeChecked();
  });
  it("labels the mobile message field independently from the desktop assistant", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("chart");
    const desktopMessage = screen.getByLabelText("Ask about your selection");
    await user.click(screen.getByRole("button", { name: /^Ask$/ }));
    const drawer = screen.getByRole("dialog");
    const mobileMessage = within(drawer).getByLabelText(
      "Ask about your selection",
    );
    expect(mobileMessage.id).not.toBe(desktopMessage.id);
    await user.type(mobileMessage, "Summarize this selection");
    expect(desktopMessage).toHaveValue("");
    await user.click(
      within(drawer).getByRole("button", { name: "Send question" }),
    );
    expect(vi.mocked(api.ask).mock.calls[0][0]).toBe(
      "Summarize this selection",
    );
  });
  it("loads snapshots before refreshing and preserves gaps in the accessible data table", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("chart");
    expect(
      vi
        .mocked(api.series)
        .mock.calls.slice(0, 2)
        .map((call) => call[1]),
    ).toEqual([false, true]);
    await user.click(screen.getByText("View underlying data"));
    const table = screen.getByRole("table");
    expect(within(table).getByText("Missing observation")).toBeInTheDocument();
    expect(within(table).getByText("2021")).toBeInTheDocument();
  });
  it("keeps one analysis context across navigation and submits every selected field to Ask", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("chart");
    await user.selectOptions(screen.getByLabelText("Indicator"), "population");
    await user.click(screen.getByLabelText("Germany"));
    await user.selectOptions(
      screen.getByLabelText("Transformation"),
      "index_100",
    );
    await user.type(screen.getByLabelText("Start period"), "2020");
    await user.type(screen.getByLabelText("End period"), "2022");
    await user.click(screen.getByRole("button", { name: "Apply range" }));
    await user.click(screen.getByRole("link", { name: "Compare" }));
    expect(screen.getByLabelText("Indicator")).toHaveValue("population");
    await user.type(
      screen.getByLabelText("Ask about your selection"),
      "Explain this trend",
    );
    await user.click(screen.getByRole("button", { name: "Send question" }));
    const selection = vi.mocked(api.ask).mock.calls[0][1];
    expect(selection).toMatchObject({
      indicator_id: "population",
      countries: ["FRA", "DEU"],
      transform: "index_100",
      start_period: "2020",
      end_period: "2022",
    });
    expect(selection.base_period).toBe("2020");
  });
  it("does not let a delayed response overwrite a newer indicator selection", async () => {
    const user = userEvent.setup();
    let resolveOld!: (value: Series) => void;
    vi.mocked(api.series).mockImplementation((selection) =>
      selection.indicator_id === "gdp_growth"
        ? new Promise((resolve) => {
            resolveOld = resolve;
          })
        : Promise.resolve(series(selection.indicator_id, selection.countries)),
    );
    render(<App />);
    await screen.findByLabelText("Indicator");
    await user.selectOptions(screen.getByLabelText("Indicator"), "population");
    await waitFor(() =>
      expect(screen.getByTestId("chart")).toHaveTextContent("Population"),
    );
    await act(async () => resolveOld(series("gdp_growth")));
    expect(screen.getByTestId("chart")).toHaveTextContent("Population");
    expect(vi.mocked(api.series).mock.calls[0][2]?.aborted).toBe(true);
  });
  it("cancels an outdated Ask reply and only opens generated charts after explicit action", async () => {
    const user = userEvent.setup();
    let resolveAsk!: (value: typeof answer) => void;
    vi.mocked(api.ask).mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveAsk = resolve;
        }),
    );
    render(<App />);
    await screen.findByTestId("chart");
    await user.click(screen.getByText("Summarize this trend"));
    await user.selectOptions(screen.getByLabelText("Indicator"), "population");
    await act(async () => resolveAsk(answer));
    expect(screen.queryByText(/The latest value/)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Open in Explore/ }),
    ).not.toBeInTheDocument();
  });
  it("restricts ECB geography and labels rates as published", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("chart");
    await user.selectOptions(
      screen.getByLabelText("Indicator"),
      "hicp_annual_rate",
    );
    expect(screen.getByLabelText("United States")).toBeDisabled();
    expect(screen.getByLabelText("Transformation").children).toHaveLength(1);
    expect(
      screen.getByText(/Published rates are already calculated/),
    ).toBeInTheDocument();
  });
  it("validates a reversed range without sending an invalid selection", async () => {
    render(<App />);
    await screen.findByTestId("chart");
    fireEvent.change(screen.getByLabelText("Start period"), {
      target: { value: "2024" },
    });
    fireEvent.change(screen.getByLabelText("End period"), {
      target: { value: "2010" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply range" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Choose an end after the start",
    );
    expect(
      vi.mocked(api.series).mock.calls.every((call) => !call[0].start_period),
    ).toBe(true);
  });
});
