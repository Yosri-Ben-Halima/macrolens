import type { Country } from "./types";

export const PRESETS: Record<string, string[]> = {
  G7: ["USA", "JPN", "DEU", "GBR", "FRA", "ITA", "CAN"],
  BRICS: ["BRA", "RUS", "IND", "CHN", "ZAF"],
  EU: ["AUT", "BEL", "BGR", "HRV", "CYP", "CZE", "DNK", "EST", "FIN", "FRA", "DEU", "GRC", "HUN", "IRL", "ITA", "LVA", "LTU", "LUX", "MLT", "NLD", "POL", "PRT", "ROU", "SVK", "SVN", "ESP", "SWE"],
};

export interface CountryGroup { id: string; label: string; kind: string; codes: Set<string> }

/** Ranking filters: the named groups, then the World Bank regions found in the catalog. */
export function countryGroups(countries: Country[]): CountryGroup[] {
  const regions = [...new Set(countries.map(item => item.region).filter(Boolean) as string[])].sort();
  return [
    ...Object.entries(PRESETS).map(([name, codes]) => ({ id: `group:${name}`, label: name, kind: "Groups", codes: new Set(codes) })),
    ...regions.map(region => ({ id: `region:${region}`, label: region, kind: "Regions", codes: new Set(countries.filter(item => item.region === region).map(item => item.code)) })),
  ];
}
