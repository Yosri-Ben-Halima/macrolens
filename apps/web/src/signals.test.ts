import { describe, expect, it } from "vitest";
import { changeSignal, levelSignal } from "./signals";

describe("semantic colours", () => {
  it("colours growth by its sign, more strongly further from zero", () => {
    expect(levelSignal("gdp_growth", 0.8).tone).toBe("favorable");
    expect(levelSignal("gdp_growth", -7.5).tone).toBe("unfavorable");
    expect(levelSignal("gdp_growth", -7.5).strength).toBeGreaterThan(levelSignal("gdp_growth", -0.5).strength);
    expect(levelSignal("gdp_growth", 0).tone).toBe("neutral");
  });

  it("reads inflation against the 2% reference, not by direction", () => {
    expect(levelSignal("inflation_cpi", 2.4).tone).toBe("favorable");
    expect(levelSignal("inflation_cpi", 9).tone).toBe("unfavorable");
    expect(levelSignal("inflation_cpi", -1).tone).toBe("unfavorable");
    // Falling inflation is only favourable when it moves toward the reference.
    expect(changeSignal("inflation_cpi", 3, 8).tone).toBe("favorable");
    expect(changeSignal("inflation_cpi", 0.9, 2).tone).toBe("unfavorable");
    expect(changeSignal("hicp_annual_rate", 2.5, 1).tone).toBe("favorable");
  });

  it("treats rising unemployment as unfavourable and rising income as favourable", () => {
    expect(changeSignal("unemployment", 7.5, 7.4)).toMatchObject({ tone: "unfavorable", reason: expect.stringContaining("Unemployment rose") });
    expect(changeSignal("unemployment", 7, 8).tone).toBe("favorable");
    expect(changeSignal("gdp_per_capita", 48986, 46103).tone).toBe("favorable");
    expect(changeSignal("gdp_growth", 0.84, 1.19).tone).toBe("unfavorable");
  });

  it("leaves indicators without a conventional direction, missing values and the level of rates without a target neutral", () => {
    expect(changeSignal("population", 69, 68).tone).toBe("neutral");
    expect(changeSignal("exports_pct_gdp", 33, 34).tone).toBe("neutral");
    expect(levelSignal("unemployment", 7.5).tone).toBe("neutral");
    expect(levelSignal("gdp_per_capita", 48986).tone).toBe("neutral");
    expect(changeSignal("unemployment", null, 7).tone).toBe("neutral");
    expect(levelSignal("inflation_cpi", null).tone).toBe("neutral");
  });

  it("always explains a coloured reading in words", () => {
    for (const signal of [levelSignal("gdp_growth", -2), levelSignal("inflation_cpi", 6), changeSignal("unemployment", 8, 7)]) {
      expect(signal.reason.length).toBeGreaterThan(0);
      expect(signal.strength).toBeGreaterThanOrEqual(0.35);
      expect(signal.strength).toBeLessThanOrEqual(1);
    }
  });
});
