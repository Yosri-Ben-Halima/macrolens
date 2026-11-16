import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SourceInspector from "./SourceInspector";
import { series } from "./test-fixtures";

afterEach(cleanup);
it("makes a dated report abstract and its original source inspectable", () => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = vi.fn();
  render(<SourceInspector series={null} close={vi.fn()} evidence={{ evidence_id: "E2", data: {
    publications: [{ title: "Tunisia Economic Monitor", abstract: "Food price pressures eased.",
      published_at: "2024-05-01", source: "World Bank", url: "https://documents.worldbank.org/curated/en/123" }],
    limitation: "Report context does not identify causality.",
  } }} />);
  expect(screen.getByText("World Bank · Published 2024-05-01")).toBeInTheDocument();
  expect(screen.getByText("Food price pressures eased.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Read original report" })).toHaveAttribute("href", "https://documents.worldbank.org/curated/en/123");
  expect(screen.getByText("Report context does not identify causality.")).toBeInTheDocument();
});

it("is named by its heading and returns focus to its opener when closed", () => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = vi.fn();
  const opener = document.createElement("button");
  document.body.append(opener);
  opener.focus();
  const { unmount } = render(<SourceInspector series={null} close={vi.fn()} evidence={{ evidence_id: "E1", data: {} }} />);
  expect(screen.getByRole("dialog", { name: "Sources & calculations" })).toBeInTheDocument();
  screen.getByRole("button", { name: "Close sources" }).focus();
  unmount();
  expect(document.activeElement).toBe(opener);
  opener.remove();
});

it("keeps plot sources to an overview and one block per provider series, but keeps Ask evidence auditable", () => {
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = vi.fn();
  const data = series("gdp_growth", ["FRA", "DEU"]);
  const names: Record<string, string> = { FRA: "France", DEU: "Germany" };
  const { unmount } = render(<SourceInspector series={null} close={vi.fn()} countryName={code => names[code] ?? code} evidence={{ evidence_id: "plot", data }} />);
  // The indicator's definition lives here, not on the chart card.
  expect(screen.getByText("An observed economic series.")).toBeInTheDocument();
  expect(screen.getAllByRole("heading", { name: /WB\.TEST/ })).toHaveLength(1);
  expect(screen.getAllByText("France, Germany").length).toBeGreaterThan(0);
  expect(screen.getByText("Bundled snapshot (provider unavailable)")).toBeInTheDocument();
  expect(screen.queryByText("Inspect complete evidence")).not.toBeInTheDocument();
  unmount();
  render(<SourceInspector series={null} close={vi.fn()} evidence={{ evidence_id: "E1", data }} />);
  expect(screen.getByText("Inspect complete evidence")).toBeInTheDocument();
});
