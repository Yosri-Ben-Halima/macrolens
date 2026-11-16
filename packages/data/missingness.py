"""Classify missing observations in a provider series.

Each expected period in the requested window gets either a value or a
``MissingReason``. No values are invented here; see ``gap_filling`` for the
opt-in interpolation policy.

Pass the provider's full history up to the requested end when you can. The
classifier only sees the window it is given, so a null at the end of a short
historical window can look like ``AFTER_LATEST_OBSERVATION`` even when later
values exist upstream.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum


class Frequency(StrEnum):
    A = "A"
    Q = "Q"
    M = "M"
    D = "D"


class MissingReason(StrEnum):
    BEFORE_FIRST_OBSERVATION = "before_first_observation"
    """Earlier than the first value in the window (series starts later)."""
    AFTER_LATEST_OBSERVATION = "after_latest_observation"
    """Later than the last value in the window; usually publication lag."""
    INTERIOR_GAP = "interior_gap"
    """Between two observed values."""
    NO_OBSERVATION_DAY = "no_observation_day"
    """Calendar day on which the source never publishes (weekend, holiday)."""
    NO_DATA_IN_RANGE = "no_data_in_range"
    """The provider returned no value anywhere in the window."""
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    """The request failed; nothing is known about this period."""


@dataclass(frozen=True, slots=True)
class RawObservation:
    period: str
    value: float | None
    status: str | None = None


@dataclass(frozen=True, slots=True)
class AssessedObservation:
    period: str
    value: float | None
    status: str | None
    missing_reason: MissingReason | None

    @property
    def is_missing(self) -> bool:
        return self.value is None

    @property
    def is_estimated(self) -> bool:
        return self.status == "E"


@dataclass(frozen=True, slots=True)
class MissingnessSummary:
    coverage_start: str | None
    coverage_end: str | None
    last_observed_period: str | None
    observed: int
    missing_by_reason: dict[MissingReason, int]


ObservationCalendar = Callable[[date], bool]

_PATTERNS = {
    Frequency.A: re.compile(r"(\d{4})"),
    Frequency.Q: re.compile(r"(\d{4})-Q([1-4])"),
    Frequency.M: re.compile(r"(\d{4})-(\d{2})"),
    Frequency.D: re.compile(r"(\d{4})-(\d{2})-(\d{2})"),
}


def parse_period(text: str, frequency: Frequency) -> int:
    """Return a gap-free integer index: consecutive periods differ by 1."""
    match = _PATTERNS[frequency].fullmatch(text)
    if match is None:
        raise ValueError(f"period {text!r} does not match frequency {frequency}")
    parts = [int(part) for part in match.groups()]
    match frequency:
        case Frequency.A:
            return parts[0]
        case Frequency.Q:
            return parts[0] * 4 + parts[1] - 1
        case Frequency.M:
            if not 1 <= parts[1] <= 12:
                raise ValueError(f"invalid month in period {text!r}")
            return parts[0] * 12 + parts[1] - 1
        case Frequency.D:
            return date(*parts).toordinal()


def format_period(index: int, frequency: Frequency) -> str:
    match frequency:
        case Frequency.A:
            return f"{index:04d}"
        case Frequency.Q:
            return f"{index // 4:04d}-Q{index % 4 + 1}"
        case Frequency.M:
            return f"{index // 12:04d}-{index % 12 + 1:02d}"
        case Frequency.D:
            return date.fromordinal(index).isoformat()


def weekday_calendar(day: date) -> bool:
    return day.weekday() < 5


def _easter_sunday(year: int) -> date:
    # Anonymous Gregorian algorithm.
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def target_calendar(day: date) -> bool:
    """ECB reference-rate publishing days (TARGET2 closing days excluded)."""
    if not weekday_calendar(day):
        return False
    if (day.month, day.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return False
    easter = _easter_sunday(day.year)
    return day not in {easter - timedelta(days=2), easter + timedelta(days=1)}


def assess_missingness(
    observations: Iterable[RawObservation],
    frequency: Frequency,
    start: str,
    end: str,
    *,
    calendar: ObservationCalendar | None = None,
    provider_available: bool = True,
) -> list[AssessedObservation]:
    """Return one row per expected period in ``[start, end]``, ascending.

    Raises ``ValueError`` for duplicate periods, periods outside the window,
    malformed periods, or a calendar on a non-daily series.
    """
    first, last = parse_period(start, frequency), parse_period(end, frequency)
    if first > last:
        raise ValueError(f"start {start} is after end {end}")
    if calendar is not None and frequency is not Frequency.D:
        raise ValueError("an observation calendar only applies to daily series")
    if frequency is Frequency.D and calendar is None:
        calendar = weekday_calendar

    by_index: dict[int, RawObservation] = {}
    for row in observations:
        index = parse_period(row.period, frequency)
        if not first <= index <= last:
            raise ValueError(f"period {row.period} is outside {start}..{end}")
        if index in by_index:
            raise ValueError(f"duplicate period {row.period}")
        by_index[index] = row

    if not provider_available:
        if by_index:
            raise ValueError("observations given for an unavailable provider")
        return [
            AssessedObservation(format_period(i, frequency), None, None, MissingReason.PROVIDER_UNAVAILABLE)
            for i in range(first, last + 1)
        ]

    values = {index: _finite(row.value) for index, row in by_index.items()}
    observed = [index for index, value in values.items() if value is not None]
    first_seen, last_seen = (min(observed), max(observed)) if observed else (None, None)

    result = []
    for index in range(first, last + 1):
        row = by_index.get(index)
        value = values.get(index)
        status = row.status if row else None
        if value is not None:
            reason = None
        elif row is None and calendar is not None and not calendar(date.fromordinal(index)):
            reason = MissingReason.NO_OBSERVATION_DAY
        elif first_seen is None:
            reason = MissingReason.NO_DATA_IN_RANGE
        elif index < first_seen:
            reason = MissingReason.BEFORE_FIRST_OBSERVATION
        elif index > last_seen:
            reason = MissingReason.AFTER_LATEST_OBSERVATION
        else:
            reason = MissingReason.INTERIOR_GAP
        result.append(AssessedObservation(format_period(index, frequency), value, status, reason))
    return result


def summarize(assessed: Iterable[AssessedObservation]) -> MissingnessSummary:
    rows = list(assessed)
    observed = [row.period for row in rows if row.value is not None]
    counts = Counter(row.missing_reason for row in rows if row.missing_reason is not None)
    return MissingnessSummary(
        coverage_start=observed[0] if observed else None,
        coverage_end=observed[-1] if observed else None,
        last_observed_period=observed[-1] if observed else None,
        observed=len(observed),
        missing_by_reason=dict(counts),
    )


def _finite(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return float(value)
