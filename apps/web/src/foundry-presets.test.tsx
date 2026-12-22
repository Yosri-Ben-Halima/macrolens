import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import DataFoundry from "./DataFoundry";
import { catalog } from "./test-fixtures";
import { api } from "./api";
import type { FoundryReport } from "./types";

vi.mock("./api", () => ({ api: { foundryCheck: vi.fn(), foundryBuild: vi.fn() } }));
afterEach(cleanup);

describe("Well covered preset", () => {
  it("selects the published countries and names its rule", async () => {
    const user = userEvent.setup();
    render(<DataFoundry catalog={{ ...catalog, well_covered: { start: 1991, end: 2024, threshold: 0.9, countries: ["FRA", "DEU"] } }} />);
    const preset = screen.getByRole("button", { name: "Well covered" });
    expect(preset).toHaveAttribute("title", "2 countries with at least 90% of their annual World Bank values observed, 1991–2024");
    await user.click(preset);
    expect(preset).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("2 selected")).toBeInTheDocument();
  });

  it("is absent when the catalog has no preset", () => {
    render(<DataFoundry catalog={catalog} />);
    expect(screen.queryByRole("button", { name: "Well covered" })).not.toBeInTheDocument();
  });
});

describe("Variable search", () => {
  it("narrows the rail and says when nothing matches", async () => {
    const user = userEvent.setup();
    render(<DataFoundry catalog={catalog} />);
    const first = catalog.indicators[0];
    const search = screen.getByRole("searchbox", { name: "Search variables" });
    await user.type(search, first.label);
    expect(screen.getByRole("button", { name: new RegExp(first.label) })).toBeInTheDocument();
    await user.clear(search);
    await user.type(search, "zzzz");
    expect(screen.getByText("No variable matches “zzzz”.")).toBeInTheDocument();
  });

  it("uses one button in block 4: check first, then download", async () => {
    const user = userEvent.setup();
    vi.mocked(api.foundryCheck).mockResolvedValue({ verdict: "ready", checks: [], coverage: [], lineage: [], preview: [], columns: [], file: { bytes: 476584, estimated: false }, stats: { rows: 420, columns: 6, periods: 20, completeness: 1, observed_cells: 420, grid_cells: 420 } } as unknown as FoundryReport);
    render(<DataFoundry catalog={catalog} />);
    const receipt = screen.getByRole("complementary", { name: "4. Check and download" });
    expect(within(receipt).queryByRole("button", { name: /Download/ })).not.toBeInTheDocument();
    const run = within(receipt).getByRole("button", { name: /Run feasibility check/ });
    expect(run).toBeEnabled();
    expect(run).toHaveAccessibleDescription(/writes nothing/);
    await user.click(run);
    expect(await within(receipt).findByRole("button", { name: "Download CSV (465.4 KB)" })).toHaveAccessibleDescription("420 rows · CSV");
  });
});

describe("Block sizes", () => {
  it("resizes a block, remembers it, and double-click resets it", () => {
    const { unmount } = render(<DataFoundry catalog={catalog} />);
    const width = () => (document.querySelector(".fa-c") as HTMLElement).style.getPropertyValue("--fa-rail");
    const handle = screen.getByRole("separator", { name: "Resize Variables" });
    fireEvent.keyDown(handle, { key: "ArrowRight" }); // jsdom measures 0px, so this lands on the minimum
    expect(width()).toBe("240px");
    fireEvent.keyDown(handle, { key: "ArrowRight" });
    expect(width()).toBe("264px");
    unmount();
    render(<DataFoundry catalog={catalog} />);
    expect(width()).toBe("264px");
    fireEvent.doubleClick(screen.getByRole("separator", { name: "Resize Variables" }));
    expect(width()).toBe("");
  });
});
