import { expect, it } from "vitest";
import { countryGroups } from "./country-groups";

it("builds named groups, then regions and income groups from the catalog", () => {
  const groups = countryGroups([
    { code: "FRA", label: "France", region: "Europe & Central Asia", income: "High income" },
    { code: "IND", label: "India", region: "South Asia", income: "Lower middle income" },
    { code: "PAK", label: "Pakistan", region: "South Asia" },
  ]);
  expect(groups.slice(0, 3).map(group => group.label)).toEqual(["G7", "BRICS", "EU"]);
  expect(groups.find(group => group.id === "region:South Asia")?.codes).toEqual(new Set(["IND", "PAK"]));
  expect(groups.filter(group => group.kind === "Income").map(group => group.label)).toEqual(["High income", "Lower middle income"]);
});
