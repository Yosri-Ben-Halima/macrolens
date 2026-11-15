"""Official estimates from a second provider, used before any statistical fill.

A second source is only trusted after ``check_consistency`` shows it matches
the primary series over their common years; otherwise a definitional
difference would leak into the panel as an artificial jump.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any


class EstimateInconsistentError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class OfficialEstimate:
    period: str
    value: float
    provider: str
    source_series_code: str
    source_url: str


def parse_imf_datamapper(payload: Mapping[str, Any], indicator_code: str, country: str) -> dict[str, float]:
    """Annual values from an IMF DataMapper ``/api/v1/{indicator}/{country}`` response.

    The API may return every country regardless of the path, so the country
    is selected here.
    """
    series = payload["values"][indicator_code][country]
    return {str(year): float(value) for year, value in series.items() if value is not None}


def parse_fred_csv(text: str, series_id: str) -> dict[str, float]:
    """Annual values from a FRED ``fredgraph.csv`` download (``YYYY-01-01`` dates, ``.`` = missing)."""
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or series_id not in reader.fieldnames:
        raise ValueError(f"column {series_id} not found in FRED CSV")
    values = {}
    for row in reader:
        raw = row[series_id].strip()
        if raw in {"", "."}:
            continue
        values[row["observation_date"][:4]] = float(raw)
    return values


def check_consistency(
    primary: Mapping[str, float | None],
    secondary: Mapping[str, float],
    *,
    tolerance: float,
    min_overlap: int = 5,
    periods: Iterable[str] | None = None,
) -> float:
    """Return the largest absolute difference over years both sources report.

    ``periods`` limits the comparison (normally the panel window). Raises if
    fewer than ``min_overlap`` years overlap or any difference exceeds
    ``tolerance`` (in the series' own unit).
    """
    allowed = None if periods is None else set(periods)
    overlap = [
        year
        for year, value in primary.items()
        if value is not None and year in secondary and (allowed is None or year in allowed)
    ]
    if len(overlap) < min_overlap:
        raise EstimateInconsistentError(f"only {len(overlap)} overlapping years; need {min_overlap}")
    worst = max(overlap, key=lambda year: abs(secondary[year] - primary[year]))
    diff = abs(secondary[worst] - primary[worst])
    if diff > tolerance:
        raise EstimateInconsistentError(
            f"secondary source differs by {diff:.3f} in {worst} (tolerance {tolerance})"
        )
    return diff


def estimates_for_periods(
    values: Mapping[str, float], periods: Iterable[str], *, provider: str, code: str, url: str
) -> dict[str, OfficialEstimate]:
    return {
        period: OfficialEstimate(period, values[period], provider, code, url)
        for period in periods
        if period in values
    }
