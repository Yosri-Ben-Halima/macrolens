import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import ReleasesPanel, { ago } from "./ReleasesPanel";
import { clampZoom, fillFor, mapClasses, mapScale, rotateBy } from "./WorldMap";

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

it("colours the map around zero when values have both signs, and greys missing countries", () => {
  const scale = mapScale([-4, -1, 0.5, 2, 6]);
  expect(scale.diverging).toBe(true);
  expect(fillFor(-4, scale)).toBe("var(--map-d0)");
  expect(fillFor(2, scale)).toBe("var(--map-d4)");
  expect(fillFor(0.5, scale)).toBe("var(--map-d3)");
  expect(fillFor(undefined, scale)).toBe("var(--map-empty)");
  expect(mapClasses(scale).edges).toEqual([-4, -4, -1, 0, 0.5, 2, 6]);
  expect(mapClasses(mapScale([1, 2, 3, 4, 5])).edges).toEqual([1, 1, 2, 3, 4, 5]);
  expect(mapScale([1, 2, 3]).diverging).toBe(false);
  expect(fillFor(5, mapScale([1, 2, 3, 4, 5]))).toBe("var(--map-s4)");
  expect(fillFor(1, mapScale([1, 2, 3, 4, 5]))).toBe("var(--map-s0)");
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
