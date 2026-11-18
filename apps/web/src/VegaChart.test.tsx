import { render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import VegaChart from "./VegaChart";
import type { ModelChart } from "./types";

const rows = [-7.44, -2.82, 1.24, 1.52, 2.38, 6.88].map((value, index) => ({ country: "FRA", year: 2015 + index, value }));
const chart = (spec: Record<string, unknown>): ModelChart => ({
  chart_id: "C1", title: "France GDP growth distribution", description: "How often each growth range occurred.",
  evidence_ids: ["E1"], spec: { ...spec, datasets: { E1: rows } },
});

it("draws the model's spec from the attached rows and labels it for screen readers", async () => {
  const { container } = render(<VegaChart chart={chart({
    data: { name: "E1" }, mark: "bar",
    encoding: { x: { field: "value", bin: { step: 1 } }, y: { aggregate: "count" } },
  })} />);
  expect(screen.getByRole("img", { name: "How often each growth range occurred." })).toBeInTheDocument();
  await waitFor(() => expect(container.querySelectorAll(".model-chart-plot svg path.mark-rect, .model-chart-plot svg .mark-rect path").length).toBeGreaterThan(0));
  expect(screen.getByText("Spec").closest("details")?.textContent).not.toContain("datasets");
});

it("never fetches outside data even if a spec slips through", async () => {
  const fetch = vi.spyOn(globalThis, "fetch");
  const { container } = render(<VegaChart chart={chart({ data: { url: "https://example.com/x.json" }, mark: "bar" })} />);
  await waitFor(() => expect(container.querySelector(".model-chart-plot svg")).not.toBeNull());
  expect(fetch).not.toHaveBeenCalled();
  fetch.mockRestore();
});
