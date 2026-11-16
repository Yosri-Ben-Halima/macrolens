"""Period strings for the catalog's frequencies: annual ``YYYY``, quarterly ``YYYY-Qn`` and monthly ``YYYY-MM``."""

import re

PATTERNS = {
    "A": re.compile(r"\d{4}"),
    "Q": re.compile(r"\d{4}-Q[1-4]"),
    "M": re.compile(r"\d{4}-(?:0[1-9]|1[0-2])"),
}
ANY_PERIOD = re.compile(r"^\d{4}(?:-(?:0[1-9]|1[0-2]|Q[1-4]))?$")
FREQUENCY_NAMES = {"A": "annual", "Q": "quarterly", "M": "monthly"}


def matches(period, frequency):
    pattern = PATTERNS.get(frequency)
    return bool(pattern and isinstance(period, str) and pattern.fullmatch(period) and int(period[:4]) >= 1)


def frequency_of(period):
    return next((code for code, pattern in PATTERNS.items() if pattern.fullmatch(period or "")), None)


def year_bound(year, frequency, end=False):
    """First (or last) period of a calendar year at the given frequency."""
    year = str(year)[:4]
    if frequency == "M":
        return f"{year}-{'12' if end else '01'}"
    if frequency == "Q":
        return f"{year}-Q{4 if end else 1}"
    return year


def conform(period, frequency, end=False):
    """Express a period at another frequency, covering the same span: 2024-05 is 2024-Q2, 2024-Q2 starts at 2024-04."""
    source = frequency_of(period)
    if source is None or source == frequency:
        return period
    year = period[:4]
    if frequency == "A" or source == "A":
        return year_bound(year, frequency, end)
    if source == "M":  # monthly to quarterly
        return f"{year}-Q{(int(period[5:7]) - 1) // 3 + 1}"
    quarter = int(period[6])  # quarterly to monthly
    return f"{year}-{quarter * 3 if end else quarter * 3 - 2:02d}"


def previous(period, frequency, same_period_last_year=False):
    """The period before ``period``, or the same period one year earlier."""
    year = int(period[:4])
    if frequency == "A":
        return str(year - 1)
    if frequency == "Q":
        quarter = int(period[6])
        if same_period_last_year:
            return f"{year - 1:04d}-Q{quarter}"
        return f"{year - (quarter == 1):04d}-Q{4 if quarter == 1 else quarter - 1}"
    if frequency == "M":
        month = int(period[5:7])
        if same_period_last_year:
            return f"{year - 1:04d}-{month:02d}"
        return f"{year - (month == 1):04d}-{12 if month == 1 else month - 1:02d}"
    raise ValueError("Only annual, quarterly and monthly observations are supported.")
