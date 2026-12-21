import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import OverviewDashboard from "./OverviewDashboard";
import { catalog, overview, series } from "./test-fixtures";
vi.mock("./Chart", () => ({ default: () => <div data-testid="compact-chart" /> }));
// The map and releases have their own tests; here they would only need network mocks.
vi.mock("./WorldMap", () => ({ default: ({ indicatorId, onIndicator }: { indicatorId: string; onIndicator: (id: string) => void }) => <button onClick={() => onIndicator("population")}>globe {indicatorId}</button> }));
vi.mock("./ReleasesPanel", () => ({ default: () => null }));
vi.mock("./api", () => ({ api: { series: vi.fn(async () => series("cpi_monthly")) } }));
afterEach(cleanup);

it("lets a headline tile or the globe title pick the globe variable, GDP growth first", async () => {
  render(<OverviewDashboard catalog={catalog} overview={overview} selection={{ indicator_id: "gdp_growth", countries: ["FRA"], transform: "level" }} onCountry={vi.fn()} onRefresh={vi.fn()} refreshing={false} error="" />);
  expect(screen.getByRole("region", { name: "Economic snapshot" })).toBeInTheDocument();
  expect(screen.queryByTestId("compact-chart")).not.toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Monthly CPI inflation" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Show GDP growth on the globe" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: "globe gdp_growth" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show Population on the globe" }));
  expect(screen.getByRole("button", { name: "globe population" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Show Population on the globe" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("button", { name: "Show GDP growth on the globe" })).toHaveAttribute("aria-pressed", "false");
  expect(screen.queryByText(/Treasury|Nonfarm|Housing/)).not.toBeInTheDocument();
});
