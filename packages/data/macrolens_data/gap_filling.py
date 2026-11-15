"""Opt-in interpolation of short interior gaps.

The default everywhere is to leave gaps visible. Filling is only allowed when
the indicator's catalog entry lists the method under ``fill_methods`` (level
series only, never rates), only between two observed values, and only for gaps
of at most ``max_gap`` periods. Filled rows keep their original
``missing_reason`` and carry an ``imputed:<method>`` quality flag so charts,
statistics and agent evidence can treat them separately.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from macrolens_data.missingness import AssessedObservation, MissingReason


class FillMethod(StrEnum):
    LINEAR = "linear"
    LOG_LINEAR = "log_linear"


class FillNotAllowedError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FilledObservation:
    period: str
    value: float | None
    status: str | None
    missing_reason: MissingReason | None
    fill_method: FillMethod | None = None

    @property
    def quality_flags(self) -> tuple[str, ...]:
        return (f"imputed:{self.fill_method}",) if self.fill_method else ()


def allowed_fill_methods(catalog: Mapping[str, Any], indicator_id: str) -> frozenset[FillMethod]:
    """Methods the catalog permits for a World Bank indicator (empty = none)."""
    entry = catalog["world_bank"][indicator_id]
    return frozenset(FillMethod(method) for method in entry.get("fill_methods", []))


def fill_interior_gaps(
    assessed: Sequence[AssessedObservation],
    method: FillMethod,
    *,
    allowed_methods: frozenset[FillMethod],
    max_gap: int = 1,
) -> list[FilledObservation]:
    if method not in allowed_methods:
        raise FillNotAllowedError(f"{method} filling is not allowed for this indicator")
    if max_gap < 1:
        raise ValueError("max_gap must be at least 1")

    result = [FilledObservation(row.period, row.value, row.status, row.missing_reason) for row in assessed]
    for run in _interior_runs(assessed):
        if len(run) > max_gap:
            continue
        left, right = run[0] - 1, run[-1] + 1
        lo, hi = assessed[left].value, assessed[right].value
        assert lo is not None and hi is not None  # guaranteed by _interior_runs
        if method is FillMethod.LOG_LINEAR and (lo <= 0 or hi <= 0):
            raise ValueError(f"log-linear filling needs positive neighbours around {assessed[run[0]].period}")
        span = right - left
        for position in run:
            weight = (position - left) / span
            if method is FillMethod.LINEAR:
                value = lo + (hi - lo) * weight
            else:
                value = math.exp(math.log(lo) + (math.log(hi) - math.log(lo)) * weight)
            original = result[position]
            result[position] = FilledObservation(original.period, value, "imputed", original.missing_reason, method)
    return result


def observed_values(rows: Iterable[FilledObservation]) -> list[float]:
    """Values to use for descriptive statistics: observed, never imputed."""
    return [row.value for row in rows if row.value is not None and row.fill_method is None]


def _interior_runs(assessed: Sequence[AssessedObservation]) -> list[list[int]]:
    """Index runs of consecutive interior gaps, each bounded by observed values.

    A run next to a non-observation day (weekend, holiday) has no observed
    neighbour on that side, so it is skipped.
    """
    runs: list[list[int]] = []
    current: list[int] = []
    for index, row in enumerate(assessed):
        if row.missing_reason is MissingReason.INTERIOR_GAP:
            current.append(index)
            continue
        if current:
            bounded = current[0] > 0 and assessed[current[0] - 1].value is not None and row.value is not None
            if bounded:
                runs.append(current)
            current = []
    return runs
