import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import DataFoundry from "./DataFoundry";
import { catalog } from "./test-fixtures";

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

  it("explains why Forge is off before any check", () => {
    render(<DataFoundry catalog={catalog} />);
    expect(screen.getByRole("button", { name: /Forge CSV/ })).toHaveAccessibleDescription("Run the check first");
  });
});
