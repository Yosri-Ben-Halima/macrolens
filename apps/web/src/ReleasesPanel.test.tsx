import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import ReleasesPanel, { ago } from "./ReleasesPanel";
import { binOf, binsFor } from "./map-bins";
import { clampZoom, rotateBy } from "./WorldMap";

afterEach(() => vi.unstubAllGlobals());

it("lists releases as links that open on the source's site and names a source that is down", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({
    items: [{ source: "World Bank", kind: "Report", title: "Yemen Economic Monitor", url: "https://documents.worldbank.org/curated/en/1", published_at: "2026-12-16T00:00:00+00:00" }],
    sources: { ECB: "unavailable", "World Bank": "ok" }, retrieved_at: "2026-12-17T00:00:00+00:00",
  }))));
  render(<ReleasesPanel />);
  const link = await screen.findByRole("link", { name: /Yemen Economic Monitor/ });
  expect(link).toHaveAttribute("href", "https://documents.worldbank.org/curated/en/1");
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getByText(/ECB unavailable right now/)).toBeInTheDocument();
});

it("says how long ago a release came out", () => {
  const now = Date.parse("2026-12-17T12:00:00Z");
  expect(ago("2026-12-17T11:30:00Z", now)).toBe("30 min ago");
  expect(ago("2026-12-17T07:00:00Z", now)).toBe("5 h ago");
  expect(ago("2026-12-16T12:00:00Z", now)).toBe("yesterday");
});

it("puts each country in a fixed, named class that does not move with the other countries", () => {
  const growth = binsFor("gdp_growth", [50, 60]);
  expect(binOf(-3, growth)?.label).toBe("Deep contraction");
  expect(binOf(0, growth)?.label).toBe("Weak growth");
  expect(binOf(5, growth)?.color).toBe("--map-best");
  expect(binOf(undefined, growth)).toBeUndefined();
  const cpi = binsFor("inflation_cpi", []);
  const labels = ["Deflation (<0%)", "0–<1%", "1–<3%", "3–<6%", "6–<10%", "≥10%"];
  expect([...cpi].sort((a, b) => a.rank - b.rank).map(bin => bin.label)).toEqual(labels);
  expect([-0.01, 0, 1, 3, 6, 10].map(value => binOf(value, cpi)?.label)).toEqual(labels);
  expect(binsFor("cpi_monthly", [])).toEqual(cpi);
  expect(binsFor("unknown", [1, 2, 3, 4, 5]).map(bin => bin.upTo)).toEqual([2, 3, 4, 5, Infinity]);
});

it("turns the globe with a drag and stops short of the poles", () => {
  expect(rotateBy([0, 0], 40, 0)).toEqual([10, 0]);
  expect(rotateBy([0, 0], 0, -40)).toEqual([0, 10]);
  expect(rotateBy([0, 70], 0, -400)).toEqual([0, 80]);
  expect(rotateBy([0, -70], 0, 400)).toEqual([0, -80]);
});

it("keeps globe zoom between 1x and 6x", () => {
  expect(clampZoom(0.2)).toBe(1);
  expect(clampZoom(2.5)).toBe(2.5);
  expect(clampZoom(40)).toBe(6);
});
