import type { Country } from "./types";

export const PRESETS: Record<string, string[]> = {
  G7: ["USA", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN"],
  BRICS: ["BRA", "RUS", "IND", "CHN", "ZAF"],
  EU: ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"],
};

export interface CountryGroup { id: string; label: string; kind: string; codes: Set<string> }

/** Ranking filters: the named groups, then World Bank regions and income groups found in the catalog. */
export function countryGroups(countries: Country[]): CountryGroup[] {
  const by = (kind: string, key: "region" | "income") => [...new Set(countries.map(item => item[key]).filter(Boolean) as string[])].sort()
    .map(value => ({ id: `${key}:${value}`, label: value, kind, codes: new Set(countries.filter(item => item[key] === value).map(item => item.code)) }));
  return [
    ...Object.entries(PRESETS).map(([name, codes]) => ({ id: `group:${name}`, label: name, kind: "Groups", codes: new Set(codes) })),
    ...by("Regions", "region"),
    ...by("Income", "income"),
  ];
}
