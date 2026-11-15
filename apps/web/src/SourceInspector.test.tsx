import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SourceInspector from "./SourceInspector";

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
