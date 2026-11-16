import type { CSSProperties } from "react";

/**
 * How Overview colours a number: favourable, unfavourable or neutral, with a strength from 0 to 1 that drives
 * a colour gradient. Colour is only used where an indicator's direction has a conventional reading
 * (DESIGN.md: no economic good/bad colours without semantic justification); everything else stays neutral.
 * Colour is never the only cue: every tone carries a sentence explaining it.
 */
export type Tone = "favorable" | "unfavorable" | "neutral";

export interface Signal {
  tone: Tone;
  /** 0 = barely, 1 = strongly. */
  strength: number;
  /** Plain-language reason, shown as a tooltip and read by screen readers. */
  reason: string;
}

/** Inflation reference: the ECB's medium-term target and the common target of inflation-targeting central banks. */
export const inflationReference = 2;

type Rule =
  | { kind: "higher_is_better"; level?: "sign"; scale: number }
  | { kind: "lower_is_better"; scale: number }
  | { kind: "near_reference"; reference: number; tolerance: number; scale: number };

/** Indicators with a conventional direction. Population and trade openness have none, so they stay neutral. */
const rules: Record<string, Rule> = {
  gdp_growth: { kind: "higher_is_better", level: "sign", scale: 3 },
  gdp_per_capita: { kind: "higher_is_better", scale: 5 },
  unemployment: { kind: "lower_is_better", scale: 1 },
  inflation_cpi: { kind: "near_reference", reference: inflationReference, tolerance: 1, scale: 4 },
  hicp_annual_rate: { kind: "near_reference", reference: inflationReference, tolerance: 1, scale: 4 },
};

const neutral = (reason = ""): Signal => ({ tone: "neutral", strength: 0, reason });
const clamp = (value: number) => Math.max(0, Math.min(1, value));
/** A visible floor, so any coloured value is distinguishable from neutral ink. */
const strengthOf = (amount: number, scale: number) => 0.35 + 0.65 * clamp(Math.abs(amount) / scale);

/** Colour for the latest value itself, only where the level alone has a reading (growth sign, inflation vs target). */
export function levelSignal(indicatorId: string, value: number | null | undefined): Signal {
  const rule = rules[indicatorId];
  if (!rule || value == null || !Number.isFinite(value)) return neutral();
  if (rule.kind === "higher_is_better" && rule.level === "sign") {
    if (value === 0) return neutral("No growth");
    return value > 0
      ? { tone: "favorable", strength: strengthOf(value, rule.scale), reason: "Positive growth: the economy expanded" }
      : { tone: "unfavorable", strength: strengthOf(value, rule.scale), reason: "Negative growth: the economy contracted" };
  }
  if (rule.kind === "near_reference") {
    const distance = Math.abs(value - rule.reference);
    if (distance <= rule.tolerance) {
      return { tone: "favorable", strength: 0.35 + 0.65 * (1 - distance / rule.tolerance), reason: `Within ${rule.tolerance} point of the ${rule.reference}% inflation reference` };
    }
    const side = value > rule.reference ? "above" : "below";
    return { tone: "unfavorable", strength: strengthOf(distance - rule.tolerance, rule.scale), reason: `More than ${rule.tolerance} point ${side} the ${rule.reference}% inflation reference` };
  }
  return neutral();
}

/** Colour for the change since the previous observation, and for the trend line that shows it. */
export function changeSignal(indicatorId: string, current: number | null | undefined, previous: number | null | undefined): Signal {
  const rule = rules[indicatorId];
  if (!rule || current == null || previous == null || !Number.isFinite(current) || !Number.isFinite(previous) || current === previous) return neutral();
  if (rule.kind === "near_reference") {
    const before = Math.abs(previous - rule.reference);
    const after = Math.abs(current - rule.reference);
    if (before === after) return neutral();
    return after < before
      ? { tone: "favorable", strength: strengthOf(before - after, 1), reason: `Moved closer to the ${rule.reference}% inflation reference` }
      : { tone: "unfavorable", strength: strengthOf(after - before, 1), reason: `Moved further from the ${rule.reference}% inflation reference` };
  }
  const rising = current > previous;
  // Rates change in points; levels such as GDP per person change in percent.
  const amount = rule.kind === "higher_is_better" && !rule.level ? (current - previous) / Math.abs(previous || 1) * 100 : current - previous;
  const good = rule.kind === "higher_is_better" ? rising : !rising;
  const noun = { gdp_growth: "Growth", gdp_per_capita: "GDP per person", unemployment: "Unemployment" }[indicatorId] ?? "Value";
  return {
    tone: good ? "favorable" : "unfavorable",
    strength: strengthOf(amount, rule.scale),
    reason: `${noun} ${rising ? "rose" : "fell"}: usually read as ${good ? "favourable" : "unfavourable"}`,
  };
}

/** Class and CSS variable for a coloured element; neutral returns a class that keeps the default ink. */
export function toneStyle(signal: Signal) {
  return {
    className: `tone-${signal.tone}`,
    style: { "--tone-strength": `${Math.round(signal.strength * 100)}%` } as CSSProperties,
    title: signal.reason || undefined,
  };
}
