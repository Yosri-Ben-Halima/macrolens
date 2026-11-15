import json
from pathlib import Path

import pytest

from macrolens_data.gap_filling import (
    FillMethod,
    FillNotAllowedError,
    allowed_fill_methods,
    fill_interior_gaps,
    observed_values,
)
from macrolens_data.missingness import Frequency, MissingReason, RawObservation, assess_missingness

CATALOG = json.loads(
    (Path(__file__).parents[2] / "macrolens-engineering" / "specs" / "indicator-catalog.json").read_text()
)
ANY = frozenset(FillMethod)


def series(values, start=2010):
    rows = [RawObservation(str(start + i), v) for i, v in enumerate(values)]
    return assess_missingness(rows, Frequency.A, str(start), str(start + len(values) - 1))


def test_linear_fills_single_interior_gap_and_flags_it():
    filled = fill_interior_gaps(series([10.0, None, 20.0]), FillMethod.LINEAR, allowed_methods=ANY)
    row = filled[1]
    assert row.value == pytest.approx(15.0)
    assert row.fill_method is FillMethod.LINEAR
    assert row.status == "imputed"
    assert row.quality_flags == ("imputed:linear",)
    assert row.missing_reason is MissingReason.INTERIOR_GAP  # original reason kept
    assert filled[0].fill_method is None and filled[0].quality_flags == ()


def test_log_linear_uses_geometric_midpoint():
    filled = fill_interior_gaps(series([100.0, None, 400.0]), FillMethod.LOG_LINEAR, allowed_methods=ANY)
    assert filled[1].value == pytest.approx(200.0)


def test_log_linear_rejects_non_positive_neighbours():
    with pytest.raises(ValueError, match="positive"):
        fill_interior_gaps(series([0.0, None, 4.0]), FillMethod.LOG_LINEAR, allowed_methods=ANY)


def test_gap_longer_than_max_is_left_missing():
    filled = fill_interior_gaps(series([1.0, None, None, 4.0]), FillMethod.LINEAR, allowed_methods=ANY)
    assert [row.value for row in filled] == [1.0, None, None, 4.0]


def test_max_gap_can_be_raised_explicitly():
    filled = fill_interior_gaps(series([1.0, None, None, 4.0]), FillMethod.LINEAR, allowed_methods=ANY, max_gap=2)
    assert [row.value for row in filled] == pytest.approx([1.0, 2.0, 3.0, 4.0])


def test_max_gap_must_be_positive():
    with pytest.raises(ValueError):
        fill_interior_gaps(series([1.0, None, 3.0]), FillMethod.LINEAR, allowed_methods=ANY, max_gap=0)


def test_edges_are_never_filled():
    filled = fill_interior_gaps(series([None, 2.0, 3.0, None]), FillMethod.LINEAR, allowed_methods=ANY)
    assert filled[0].value is None and filled[0].missing_reason is MissingReason.BEFORE_FIRST_OBSERVATION
    assert filled[-1].value is None and filled[-1].missing_reason is MissingReason.AFTER_LATEST_OBSERVATION


def test_method_not_allowed_for_indicator_is_rejected():
    with pytest.raises(FillNotAllowedError):
        fill_interior_gaps(series([1.0, None, 3.0]), FillMethod.LINEAR, allowed_methods=frozenset())


def test_observed_values_excludes_imputed_and_missing():
    filled = fill_interior_gaps(series([10.0, None, 20.0, None]), FillMethod.LINEAR, allowed_methods=ANY)
    assert observed_values(filled) == [10.0, 20.0]


def test_daily_weekend_is_not_filled():
    rows = [RawObservation("2025-01-03", 1.0), RawObservation("2025-01-06", 2.0)]
    assessed = assess_missingness(rows, Frequency.D, "2025-01-03", "2025-01-06")
    filled = fill_interior_gaps(assessed, FillMethod.LINEAR, allowed_methods=ANY)
    assert [row.value for row in filled] == [1.0, None, None, 2.0]


# --- catalog policy -------------------------------------------------------


@pytest.mark.parametrize("indicator_id", ["gdp_growth", "inflation_cpi", "unemployment", "exports_pct_gdp"])
def test_rate_indicators_allow_no_filling(indicator_id):
    assert allowed_fill_methods(CATALOG, indicator_id) == frozenset()


def test_population_allows_linear_and_log_linear():
    assert allowed_fill_methods(CATALOG, "population") == {FillMethod.LINEAR, FillMethod.LOG_LINEAR}


def test_gdp_per_capita_allows_log_linear_only():
    assert allowed_fill_methods(CATALOG, "gdp_per_capita") == {FillMethod.LOG_LINEAR}


def test_unknown_indicator_is_rejected():
    with pytest.raises(KeyError):
        allowed_fill_methods(CATALOG, "not_an_indicator")
