import json
from datetime import date
from pathlib import Path

import pytest

from macrolens_data.alignment import (
    SeriesInput,
    align_panel,
    last_closed_year,
    panel_window,
    series_kind,
)
from macrolens_data.estimates import OfficialEstimate
from macrolens_data.gap_filling import FillMethod, SeriesKind
from macrolens_data.missingness import RawObservation

CATALOG = json.loads(
    (Path(__file__).parents[2] / "macrolens-engineering" / "specs" / "indicator-catalog.json").read_text()
)
TODAY = date(2026, 11, 15)


def yearly(first, last, value=lambda y: 2.0 + (y % 3) * 0.1):
    return [RawObservation(str(y), value(y)) for y in range(first, last + 1)]


def test_last_closed_year():
    assert last_closed_year(date(2026, 11, 15)) == 2025
    assert last_closed_year(date(2027, 1, 1)) == 2026


def test_panel_window_from_catalog():
    assert panel_window(CATALOG, TODAY) == (1991, 2025)


@pytest.mark.parametrize(
    ("indicator_id", "kind"),
    [
        ("gdp_growth", SeriesKind.RATE),
        ("inflation_cpi", SeriesKind.RATE),
        ("unemployment", SeriesKind.RATE),
        ("exports_pct_gdp", SeriesKind.RATE),
        ("population", SeriesKind.LEVEL),
        ("gdp_per_capita", SeriesKind.LEVEL),
    ],
)
def test_every_catalog_indicator_declares_its_kind(indicator_id, kind):
    assert series_kind(CATALOG, indicator_id) is kind


def test_catalog_start_needs_no_backcasting():
    # Latest first observation among the 24 verified series is unemployment, 1991.
    start, _ = panel_window(CATALOG, TODAY)
    assert start >= 1991


def test_align_panel_trims_completes_and_reports():
    cpi_estimate = OfficialEstimate(
        "2025", 2.7, "imf_weo", "PCPIPCH", "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/USA"
    )
    inputs = [
        SeriesInput("inflation_cpi", "USA", SeriesKind.RATE, yearly(1960, 2024), {"2025": cpi_estimate}),
        SeriesInput("unemployment", "FRA", SeriesKind.RATE, yearly(1991, 2025)),
        SeriesInput("population", "GBR", SeriesKind.LEVEL, yearly(1960, 2026, lambda y: 1e6 * 1.01 ** (y - 1960))),
    ]
    panel = align_panel(inputs, 1991, 2025)

    for series in panel:
        assert [row.period for row in series.rows] == [str(y) for y in range(1991, 2026)]
        assert all(row.value is not None for row in series.rows)

    cpi, unemployment, population = panel
    assert cpi.dropped_before_start == 31 and cpi.dropped_after_end == 0
    assert cpi.rows[-1].value == 2.7 and cpi.rows[-1].fill_method is FillMethod.OFFICIAL_ESTIMATE
    assert unemployment.dropped_before_start == 0 and unemployment.filled == 0
    assert population.dropped_after_end == 1  # provisional 2026 value is outside the window
    assert population.filled == 0


def test_align_panel_backcasts_a_late_starting_series():
    panel = align_panel([SeriesInput("unemployment", "DEU", SeriesKind.RATE, yearly(1993, 2025))], 1991, 2025)
    rows = panel[0].rows
    assert [row.fill_method for row in rows[:2]] == [FillMethod.AR1, FillMethod.AR1]
    assert panel[0].filled == 2


def test_dropped_counts_only_observed_values():
    rows = [RawObservation(str(y), None) for y in range(1960, 1984)] + yearly(1984, 2025)
    [series] = align_panel([SeriesInput("inflation_cpi", "GBR", SeriesKind.RATE, rows)], 1991, 2025)
    assert series.dropped_before_start == 7  # 1984-1990, not the 24 null rows


def test_align_panel_rejects_inverted_window():
    with pytest.raises(ValueError):
        align_panel([], 2025, 1991)
