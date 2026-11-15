# MacroLens

The language of official-data macroeconomic exploration and evidence-backed analysis.

## Language

**Working MVP**:
A MacroLens release that completes the agreed exploration, comparison, transformation, evidence inspection and assistant journey, with explicit behavior when external services fail.
_Avoid_: mockup, fallback-only agent demonstration

**Panel window**:
The common annual range every series is shown on: 1991 (the latest first observation among the catalog series) through the last closed calendar year.
_Avoid_: date range, coverage

**Observed value**:
A value published by the series' original provider for that period.

**Official estimate**:
A value for a missing period taken from a second official provider whose series matches the original within a stated tolerance over the panel window.
_Avoid_: forecast, substitute

**Imputed value**:
A value computed by MacroLens for a missing period (shape-preserving interpolation inside a series, AR(1) extension at its ends). Always flagged and never used in descriptive statistics.
_Avoid_: estimate, interpolation (as a general term)
