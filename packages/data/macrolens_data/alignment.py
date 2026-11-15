"""Align every country/indicator series on one gap-free annual window.

The window runs from the catalog's ``panel.start_year`` to the last closed
calendar year. Observations outside it are dropped and counted so the
interface can disclose what was trimmed; every period inside it is filled by
``gap_filling.complete_series`` and flagged when the value is not observed.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from macrolens_data.estimates import OfficialEstimate
from macrolens_data.gap_filling import FilledObservation, SeriesKind, complete_series
from macrolens_data.missingness import Frequency, RawObservation, assess_missingness


@dataclass(frozen=True, slots=True)
class SeriesInput:
    indicator_id: str
    country: str
    kind: SeriesKind
    observations: Sequence[RawObservation]
    estimates: Mapping[str, OfficialEstimate] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class AlignedSeries:
    indicator_id: str
    country: str
    rows: list[FilledObservation]
    dropped_before_start: int
    """Observed (non-null) values trimmed before the window."""
    dropped_after_end: int
    """Observed (non-null) values trimmed after the window."""

    @property
    def filled(self) -> int:
        return sum(row.fill_method is not None for row in self.rows)


def last_closed_year(today: date) -> int:
    return today.year - 1


def panel_window(catalog: Mapping[str, Any], today: date) -> tuple[int, int]:
    panel = catalog["panel"]
    if panel["end"] != "last_closed_year":
        raise ValueError(f"unsupported panel end rule {panel['end']!r}")
    return int(panel["start_year"]), last_closed_year(today)


def series_kind(catalog: Mapping[str, Any], indicator_id: str) -> SeriesKind:
    return SeriesKind(catalog["world_bank"][indicator_id]["kind"])


def align_panel(inputs: Iterable[SeriesInput], start_year: int, end_year: int) -> list[AlignedSeries]:
    if start_year > end_year:
        raise ValueError(f"start {start_year} is after end {end_year}")
    aligned = []
    for series in inputs:
        inside, before, after = [], 0, 0
        for row in series.observations:
            year = int(row.period)
            observed = row.value is not None and math.isfinite(row.value)
            if year < start_year:
                before += observed
            elif year > end_year:
                after += observed
            else:
                inside.append(row)
        assessed = assess_missingness(inside, Frequency.A, str(start_year), str(end_year))
        rows = complete_series(assessed, Frequency.A, series.kind, estimates=series.estimates)
        aligned.append(AlignedSeries(series.indicator_id, series.country, rows, before, after))
    return aligned
