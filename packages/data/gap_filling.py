"""Complete an annual, quarterly or monthly series so it has no gaps.

Fill order, most to least authoritative:

1. ``OFFICIAL_ESTIMATE``: a value published by a second official provider
   (see ``estimates``), checked for consistency before it is passed in.
2. ``PCHIP`` for interior gaps: piecewise cubic Hermite interpolation with
   Fritsch-Carlson slopes. It is C1 (no kinks at observed points), never
   overshoots the neighbouring data, and keeps monotone stretches monotone, so
   it cannot create an artificial peak or trough.
3. ``AR1`` for leading/trailing gaps with no official estimate: the
   conditional mean of an AR(1) fitted to the series itself. Persistence is
   clipped to ``[0, 0.99]`` so the path relaxes smoothly toward the series
   mean instead of oscillating or exploding.

Level series (``SeriesKind.LEVEL``: population, GDP per capita) are filled in
logs, and AR(1) is fitted to their log growth rates, so filled values follow
the series' own growth path and stay positive.

Every filled row is flagged; ``observed_values`` returns only provider values
so descriptive statistics are not biased by fills. Point fills understate
variance, which is why they are kept out of statistics rather than mixed in.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from packages.data.estimates import OfficialEstimate
from packages.data.missingness import AssessedObservation, Frequency, MissingReason

MIN_AR1_HISTORY = 8
MAX_AR1_PERSISTENCE = 0.99


class SeriesKind(StrEnum):
    RATE = "rate"
    LEVEL = "level"


class FillMethod(StrEnum):
    OFFICIAL_ESTIMATE = "official_estimate"
    PCHIP = "pchip"
    AR1 = "ar1"


class IncompleteSeriesError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FilledObservation:
    period: str
    value: float | None
    status: str | None
    missing_reason: MissingReason | None
    fill_method: FillMethod | None = None
    fill_source: str | None = None

    @property
    def quality_flags(self) -> tuple[str, ...]:
        if self.fill_method is FillMethod.OFFICIAL_ESTIMATE:
            return (f"estimate:{self.fill_source}",)
        if self.fill_method is not None:
            return (f"imputed:{self.fill_method}",)
        return ()


def complete_series(
    assessed: Sequence[AssessedObservation],
    frequency: Frequency,
    kind: SeriesKind,
    *,
    estimates: Mapping[str, OfficialEstimate] | None = None,
) -> list[FilledObservation]:
    if frequency is Frequency.D:
        raise ValueError("daily series are not completed; non-observation days are not gaps")
    estimates = estimates or {}
    n = len(assessed)
    values: list[float | None] = [row.value for row in assessed]
    methods: list[FillMethod | None] = [None] * n
    sources: list[str | None] = [None] * n

    for i, row in enumerate(assessed):
        if values[i] is None and row.period in estimates:
            values[i] = estimates[row.period].value
            methods[i] = FillMethod.OFFICIAL_ESTIMATE
            sources[i] = estimates[row.period].provider

    known = [i for i, value in enumerate(values) if value is not None]
    if not known:
        raise IncompleteSeriesError("no observed values to complete the series from")
    if kind is SeriesKind.LEVEL and any(values[i] <= 0 for i in known):
        raise ValueError("level series must be strictly positive to be filled in logs")

    model: list[float | None] = [
        None if value is None else (math.log(value) if kind is SeriesKind.LEVEL else value)
        for value in values
    ]
    first, last = known[0], known[-1]

    interior = [i for i in range(first, last) if model[i] is None]
    if interior:
        for i, value in zip(interior, pchip_interpolate(known, [model[i] for i in known], interior)):
            model[i] = value
            methods[i] = FillMethod.PCHIP

    segment = [value for value in model[first : last + 1] if value is not None]
    if last < n - 1:
        for offset, value in enumerate(_extend(segment, n - 1 - last, kind), start=last + 1):
            model[offset] = value
            methods[offset] = FillMethod.AR1
    if first > 0:
        backward = _extend(segment[::-1], first, kind)
        for offset, value in zip(range(first - 1, -1, -1), backward):
            model[offset] = value
            methods[offset] = FillMethod.AR1

    result = []
    for i, row in enumerate(assessed):
        value = model[i]
        if kind is SeriesKind.LEVEL and value is not None:
            value = values[i] if methods[i] in (None, FillMethod.OFFICIAL_ESTIMATE) else math.exp(value)
        status = row.status
        if methods[i] is FillMethod.OFFICIAL_ESTIMATE:
            status = "estimate"
        elif methods[i] is not None:
            status = "imputed"
        result.append(
            FilledObservation(row.period, value, status, row.missing_reason, methods[i], sources[i])
        )
    return result


def pchip_interpolate(xs: Sequence[float], ys: Sequence[float], targets: Iterable[float]) -> list[float]:
    """Shape-preserving cubic interpolation (Fritsch-Carlson); no extrapolation."""
    n = len(xs)
    if n < 2 or n != len(ys):
        raise ValueError("need at least two knots with matching x and y")
    if any(b <= a for a, b in zip(xs, xs[1:])):
        raise ValueError("knots must be strictly increasing")

    h = [b - a for a, b in zip(xs, xs[1:])]
    m = [(ys[k + 1] - ys[k]) / h[k] for k in range(n - 1)]
    d = [0.0] * n
    if n == 2:
        d = [m[0], m[0]]
    else:
        for k in range(1, n - 1):
            if m[k - 1] * m[k] > 0:
                w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
                d[k] = (w1 + w2) / (w1 / m[k - 1] + w2 / m[k])
        d[0] = _edge_slope(h[0], h[1], m[0], m[1])
        d[-1] = _edge_slope(h[-1], h[-2], m[-1], m[-2])

    out = []
    for t in targets:
        if not xs[0] <= t <= xs[-1]:
            raise ValueError(f"target {t} is outside the knot range; PCHIP does not extrapolate")
        k = min(bisect.bisect_right(xs, t) - 1, n - 2)
        s = (t - xs[k]) / h[k]
        h00, h10 = 2 * s**3 - 3 * s**2 + 1, s**3 - 2 * s**2 + s
        h01, h11 = -2 * s**3 + 3 * s**2, s**3 - s**2
        out.append(h00 * ys[k] + h10 * h[k] * d[k] + h01 * ys[k + 1] + h11 * h[k] * d[k + 1])
    return out


def ar1_extend(values: Sequence[float], steps: int) -> list[float]:
    """Extend ``values`` by ``steps`` with the conditional mean of a fitted AR(1)."""
    if len(values) < MIN_AR1_HISTORY:
        raise IncompleteSeriesError(
            f"AR(1) needs at least {MIN_AR1_HISTORY} values of history, got {len(values)}"
        )
    previous, current = values[:-1], values[1:]
    mean_prev, mean_cur = sum(previous) / len(previous), sum(current) / len(current)
    var = sum((a - mean_prev) ** 2 for a in previous)
    if var == 0:
        return [values[-1]] * steps
    phi = sum((a - mean_prev) * (b - mean_cur) for a, b in zip(previous, current)) / var
    phi = min(max(phi, 0.0), MAX_AR1_PERSISTENCE)
    intercept = mean_cur - phi * mean_prev
    path, x = [], values[-1]
    for _ in range(steps):
        x = intercept + phi * x
        path.append(x)
    return path


def observed_values(rows: Iterable[FilledObservation]) -> list[float]:
    """Provider-observed values only: no official estimates, no imputations."""
    return [row.value for row in rows if row.value is not None and row.fill_method is None]


def _extend(segment: Sequence[float], steps: int, kind: SeriesKind) -> list[float]:
    if kind is SeriesKind.RATE:
        return ar1_extend(segment, steps)
    growth = [b - a for a, b in zip(segment, segment[1:])]
    path, level = [], segment[-1]
    for g in ar1_extend(growth, steps):
        level += g
        path.append(level)
    return path


def _edge_slope(h0: float, h1: float, m0: float, m1: float) -> float:
    d = ((2 * h0 + h1) * m0 - h0 * m1) / (h0 + h1)
    if math.copysign(1, d) != math.copysign(1, m0) or m0 == 0:
        return 0.0
    if math.copysign(1, m0) != math.copysign(1, m1) and abs(d) > abs(3 * m0):
        return 3 * m0
    return d
