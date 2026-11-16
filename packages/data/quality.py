"""Published values that were checked and found not to be measurements.

Each value stays as the provider published it. The row gets a ``quality_flag`` and a ``quality_note``,
and calculations skip it (see ``is_usable``). Evidence: ``research/gap-audit-2026-11-15`` and the
2026-11-16 inspection recorded in ``macrolens-engineering/docs/03``. Only confirmed cases are listed;
unverified zeros (AGO 1982, ASM 2011 and FJI 1966 GDP growth) are left unflagged.
"""

from enum import StrEnum
from math import isfinite


class QualityFlag(StrEnum):
    PROVIDER_PLACEHOLDER = "provider_placeholder"
    CARRIED_FORWARD = "carried_forward"
    MODEL_BACKFILL = "model_backfill"


_VEN_EXPORTS = (
    "Venezuela reports exports and imports of 0 in every unit for 1991-2011 while GDP is $53-316 bn; "
    "the zero stands for missing data."
)
_GDP_COPY = (
    "Constant-price GDP is identical to the previous year's, so the 0% growth was not measured."
)
_CPI_COPY = "The CPI index is identical to the previous year's, so the 0% inflation was not measured."
_QAT_BACKFILL = (
    "The ILO model repeats the 2006 national estimate (0.87%) back to 1991; the only earlier "
    "national estimate, 2004, was 1.48%."
)

_GDP_CARRIED = {
    "GMB": ["1967"],
    "GRC": ["1990"],
    "KHM": ["1976", "1978", "1982"],
    "NRU": ["2005", "2010", "2022"],
    "SUR": ["1995"],
    "SYC": ["1969"],
    "TGO": ["1971"],
    "TUV": ["2021"],
    "VCT": ["1966"],
}

# (indicator_id, country, period) -> (flag, note, expected published value)
QUALITY_FLAGS: dict[tuple[str, str, str], tuple[QualityFlag, str, float]] = {
    **{
        ("exports_pct_gdp", "VEN", str(year)): (QualityFlag.PROVIDER_PLACEHOLDER, _VEN_EXPORTS, 0.0)
        for year in range(1991, 2012)
    },
    **{
        ("gdp_growth", country, period): (QualityFlag.CARRIED_FORWARD, _GDP_COPY, 0.0)
        for country, periods in _GDP_CARRIED.items()
        for period in periods
    },
    ("inflation_cpi", "JOR", "1986"): (QualityFlag.CARRIED_FORWARD, _CPI_COPY, 0.0),
    ("inflation_cpi", "THA", "1963"): (QualityFlag.CARRIED_FORWARD, _CPI_COPY, 0.0),
    **{
        ("unemployment", "QAT", str(year)): (QualityFlag.MODEL_BACKFILL, _QAT_BACKFILL, 0.87)
        for year in range(1991, 2006)
    },
}


def annotate(rows, indicator_id):
    """Flag known suspect values. A row is flagged only while it still holds the inspected value,
    so a provider revision clears the flag instead of mislabelling a real figure."""
    result = []
    for row in rows:
        entry = QUALITY_FLAGS.get((indicator_id, row["country"], row["period"]))
        value = row.get("value")
        if entry and isinstance(value, (int, float)) and abs(value - entry[2]) < 1e-9:
            row = {**row, "quality_flag": str(entry[0]), "quality_note": entry[1]}
        result.append(row)
    return result


def is_usable(row):
    """A finite value that is not flagged as a placeholder, copy or backfill."""
    value = row.get("value")
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
        and not row.get("quality_flag")
    )
