import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import OverviewDashboard from "./OverviewDashboard";
import { catalog, overview, series } from "./test-fixtures";
vi.mock("./Chart", () => ({ default: () => <div data-testid="compact-chart" /> }));
// The map and releases have their own tests; here they would only need network mocks.
vi.mock("./WorldMap", () => ({ default: () => null }));
vi.mock("./ReleasesPanel", () => ({ default: () => null }));
vi.mock("./api", () => ({ api: { series: vi.fn(async () => series("cpi_monthly")) } }));
afterEach(cleanup);

it("shows a compact two-chart macro grid with real observations and explorable metrics", async () => {
  const onIndicator = vi.fn();
  render(<OverviewDashboard catalog={catalog} overview={overview} selection={{ indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" }} onIndicator={onIndicator} onCountry={vi.fn()} onExplore={vi.fn()} onInspect={vi.fn()} onRefresh={vi.fn()} refreshing={false} error="" />);
  expect(screen.getByRole("region", { name: "Economic snapshot" })).toBeInTheDocument();
  expect(screen.getAllByTestId("compact-chart")).toHaveLength(2);
  expect(screen.getByRole("button", { name: "Select Monthly CPI inflation" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Select Population/ }));
  expect(onIndicator).toHaveBeenCalledWith("population");
  expect(screen.queryByText(/Treasury|Nonfarm|Housing/)).not.toBeInTheDocument();
});
