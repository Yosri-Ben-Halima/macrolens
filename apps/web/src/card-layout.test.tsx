import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { edgeScrollSpeed, moveItem, overviewLayoutKey, readOverviewLayout } from "./card-layout";
import { moveVariable, viewFromSelection } from "./explore-view";
import OverviewDashboard from "./OverviewDashboard";
import { catalog, overview, series } from "./test-fixtures";

vi.mock("./Chart", () => ({ default: ({ height }: { height?: number }) => <div data-testid="chart" data-height={height} /> }));
// The map and releases have their own tests; here they would only need network mocks.
vi.mock("./WorldMap", () => ({ default: () => null }));
vi.mock("./ReleasesPanel", () => ({ default: () => null }));
vi.mock("./api", () => ({ api: { series: vi.fn(async () => series("cpi_monthly")) } }));
beforeEach(() => localStorage.clear());
afterEach(cleanup);

describe("card ordering", () => {
  it("moves an item onto another slot or by a step, and ignores moves past the ends", () => {
    expect(moveItem(["a", "b", "c"], "c", "a")).toEqual(["c", "a", "b"]);
    expect(moveItem(["a", "b", "c"], "a", 1)).toEqual(["b", "a", "c"]);
    expect(moveItem(["a", "b", "c"], "a", -1)).toEqual(["a", "b", "c"]);
    expect(moveItem(["a", "b"], "z", "a")).toEqual(["a", "b"]);
  });

  it("reorders Explore plots in the view and keeps the view unchanged for no-op moves", () => {
    const view = viewFromSelection(catalog, { indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" });
    const [first, second] = view.variables;
    expect(moveVariable(view, first, second).variables).toEqual([second, first]);
    expect(moveVariable(view, first, -1)).toBe(view);
  });

  it("scrolls while a dragged card is held near the top or bottom of the window, faster closer to the edge", () => {
    expect(edgeScrollSpeed(450, 900)).toBe(0);
    expect(edgeScrollSpeed(5, 900)).toBeLessThan(edgeScrollSpeed(60, 900));
    expect(edgeScrollSpeed(60, 900)).toBeLessThan(0);
    expect(edgeScrollSpeed(895, 900)).toBeGreaterThan(edgeScrollSpeed(840, 900));
    expect(edgeScrollSpeed(840, 900)).toBeGreaterThan(0);
  });

  it("falls back to the default Overview layout when storage holds something invalid", () => {
    localStorage.setItem(overviewLayoutKey, JSON.stringify({ order: ["focus", "focus"], expanded: [] }));
    expect(readOverviewLayout()).toEqual({ order: ["focus", "growth"], expanded: [] });
  });
});

describe("Overview chart cards", () => {
  const renderOverview = () => render(<OverviewDashboard catalog={catalog} overview={overview} selection={{ indicator_id: "unemployment", countries: ["FRA"], transform: "level" }} onIndicator={vi.fn()} onCountry={vi.fn()} onExplore={vi.fn()} onInspect={vi.fn()} onRefresh={vi.fn()} refreshing={false} error="" />);

  it("reorders cards from the handle with the keyboard and remembers the order", () => {
    renderOverview();
    const [first, second] = screen.getAllByRole("region", { name: /chart card/ });
    fireEvent.keyDown(within(second).getByRole("button", { name: /^Move/ }), { key: "ArrowLeft" });
    expect(screen.getAllByRole("region", { name: /chart card/ })).toEqual([second, first]);
    expect(JSON.parse(localStorage.getItem(overviewLayoutKey)!).order).toEqual(["growth", "focus"]);
  });

  it("reorders cards by dragging the handle onto another card", () => {
    renderOverview();
    const [first, second] = screen.getAllByRole("region", { name: /chart card/ });
    fireEvent.pointerDown(within(second).getByRole("button", { name: /^Move/ }));
    const data = { setData: vi.fn(), effectAllowed: "", dropEffect: "" };
    fireEvent.dragStart(second, { dataTransfer: data });
    fireEvent.dragOver(first, { dataTransfer: data });
    expect(first).toHaveClass("card-drop-target");
    fireEvent.drop(first, { dataTransfer: data });
    expect(screen.getAllByRole("region", { name: /chart card/ })[0]).toBe(second);
  });

  it("does not start a drag from inside the chart", () => {
    renderOverview();
    const [first, second] = screen.getAllByRole("region", { name: /chart card/ });
    expect(second).toHaveAttribute("draggable", "false");
    fireEvent.dragStart(second, { dataTransfer: { setData: vi.fn() } });
    fireEvent.drop(first, { dataTransfer: {} });
    expect(screen.getAllByRole("region", { name: /chart card/ })[1]).toBe(second);
  });

  it("expands a card to the full row with a taller chart", () => {
    renderOverview();
    const card = screen.getAllByRole("region", { name: /chart card/ })[1];
    fireEvent.click(within(card).getByRole("button", { name: /^Expand/ }));
    expect(card).toHaveClass("card-expanded");
    expect(within(card).getByTestId("chart")).toHaveAttribute("data-height", "340");
    expect(within(card).getByRole("button", { name: /^Shrink/ })).toHaveAttribute("aria-pressed", "true");
    expect(JSON.parse(localStorage.getItem(overviewLayoutKey)!).expanded).toEqual(["growth"]);
  });
});
