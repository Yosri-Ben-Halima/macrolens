import { describe, expect, it } from "vitest";
import { edgeScrollSpeed, moveItem } from "./card-layout";
import { moveVariable, viewFromSelection } from "./explore-view";
import { catalog } from "./test-fixtures";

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

});
