import { describe, expect, it, vi, afterEach } from "vitest";
import { ApiError, request, selectionQuery } from "./api";
import { formatValue, normalizeSelection, unitFor } from "./types";
import { catalog, series } from "./test-fixtures";
afterEach(() => vi.unstubAllGlobals());
describe("selection and data contract", () => {
  it("distinguishes percentage-point differences from percentage levels", () => {
    expect(formatValue(2, "percentage points")).toBe("2 pp");
    expect(formatValue(2, "percent")).toBe("2%");
    expect(formatValue(2, "percent of GDP")).toBe("2%");
  });
  it("resets an indexed selection to published values when the indicator changes", () => {
    const incomeIndicator = { ...catalog.indicators[1], id: "gdp_per_capita" };
    expect(
      normalizeSelection(
        {
          indicator_id: "population",
          countries: ["FRA"],
          transform: "index_100",
          base_period: "2015",
        },
        incomeIndicator,
      ),
    ).toMatchObject({
      indicator_id: "gdp_per_capita",
      transform: "level",
      base_period: undefined,
    });
  });
  it("preserves the complete range and base period in export and series queries", () => {
    const query = new URLSearchParams(
      selectionQuery({
        indicator_id: "population",
        countries: ["FRA", "DEU"],
        start_period: "2010",
        end_period: "2023",
        transform: "index_100",
        base_period: "2010",
      }),
    );
    expect(Object.fromEntries(query)).toEqual({
      countries: "FRA,DEU",
      start: "2010",
      end: "2023",
      transform: "index_100",
      base_period: "2010",
      refresh: "false",
    });
  });
  it("resets incompatible countries, ranges and rate transformations when selecting ECB", () => {
    expect(
      normalizeSelection(
        {
          indicator_id: "population",
          countries: ["USA"],
          transform: "index_100",
          base_period: "2020",
          start_period: "2010",
        },
        catalog.indicators[2],
      ),
    ).toEqual({
      indicator_id: "hicp_annual_rate",
      countries: ["FRA"],
      transform: "level",
      base_period: undefined,
      start_period: undefined,
      end_period: undefined,
    });
  });
  it("labels index units independently from the original population unit", () => {
    expect(
      unitFor({
        ...series("population"),
        transform: "index_100",
        base_period: "2020",
      }),
    ).toBe("Index (2020 = 100)");
  });
  it("surfaces the API error envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        json: async () => ({
          error: {
            code: "INVALID_SELECTION",
            message: "Choose a valid base period.",
            retryable: false,
          },
        }),
      }),
    );
    await expect(request("/api/v1/series/population")).rejects.toMatchObject({
      message: "Choose a valid base period.",
      code: "INVALID_SELECTION",
      retryable: false,
    });
  });
  it("preserves abort signals instead of disguising cancellation as connection failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new DOMException("Aborted", "AbortError")),
    );
    await expect(request("/api/v1/catalog")).rejects.toMatchObject({
      name: "AbortError",
    });
  });
  it("gives a recoverable connection error when the API cannot be reached", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    );
    await expect(request("/api/v1/catalog")).rejects.toBeInstanceOf(ApiError);
  });
});
