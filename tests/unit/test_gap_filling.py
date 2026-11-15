import math

import pytest

from macrolens_data.estimates import OfficialEstimate
from macrolens_data.gap_filling import (
    FillMethod,
    IncompleteSeriesError,
    SeriesKind,
    ar1_extend,
    complete_series,
    observed_values,
    pchip_interpolate,
)
from macrolens_data.missingness import Frequency, RawObservation, assess_missingness


def series(values, start=2000):
    rows = [RawObservation(str(start + i), v) for i, v in enumerate(values)]
    return assess_missingness(rows, Frequency.A, str(start), str(start + len(values) - 1))


def complete(values, kind=SeriesKind.RATE, **kwargs):
    return complete_series(series(values), Frequency.A, kind, **kwargs)


def estimate(period, value):
    return OfficialEstimate(
        period, value, "imf_weo", "PCPIPCH", "https://www.imf.org/external/datamapper/api/v1/PCPIPCH/USA"
    )


# --- PCHIP: shape-preserving interpolation -------------------------------


def test_pchip_reproduces_knots():
    xs, ys = [0, 1, 3, 4], [1.0, 5.0, 2.0, 2.5]
    assert pchip_interpolate(xs, ys, xs) == pytest.approx(ys)


def test_pchip_is_exact_on_linear_data():
    assert pchip_interpolate([0, 1, 3, 4], [1.0, 2.0, 4.0, 5.0], [2]) == pytest.approx([3.0])


def test_pchip_never_overshoots_a_step():
    # A cubic spline rings around steps; PCHIP stays inside the data range.
    xs, ys = [0, 1, 2, 4, 5, 6], [0.0, 0.0, 0.0, 10.0, 10.0, 10.0]
    targets = [x / 10 for x in range(61)]
    values = pchip_interpolate(xs, ys, targets)
    assert min(values) >= 0.0 and max(values) <= 10.0
    assert values == sorted(values)  # monotone data stays monotone


def test_pchip_creates_no_peak_between_equal_neighbours():
    # Neighbours are a local maximum: the fill must not rise above them.
    [value] = pchip_interpolate([0, 1, 3, 4], [1.0, 3.0, 3.0, 1.0], [2])
    assert value == pytest.approx(3.0)


def test_pchip_has_no_kink_at_knots():
    # Left and right derivative at an interior knot agree (C1), unlike linear.
    xs, ys = [0, 1, 2, 3, 4], [0.0, 1.0, 4.0, 9.0, 16.0]
    eps = 1e-6
    left, mid, right = pchip_interpolate(xs, ys, [2 - eps, 2, 2 + eps])
    assert (mid - left) / eps == pytest.approx((right - mid) / eps, rel=1e-3)


def test_pchip_rejects_unsorted_or_short_input():
    with pytest.raises(ValueError):
        pchip_interpolate([0], [1.0], [0])
    with pytest.raises(ValueError):
        pchip_interpolate([1, 0], [1.0, 2.0], [0.5])


# --- AR(1) extension ------------------------------------------------------


def test_ar1_recovers_exact_mean_reverting_process():
    values = [10.0]
    for _ in range(9):
        values.append(1.0 + 0.5 * values[-1])  # mean 2, phi 0.5
    expected = 1.0 + 0.5 * values[-1]
    assert ar1_extend(values, 1) == pytest.approx([expected])


def test_ar1_forecast_converges_monotonically_without_peaks():
    values = [5.0, 4.0, 3.5, 3.2, 3.1, 2.9, 3.0, 2.95, 3.05, 3.0, 4.0]
    path = ar1_extend(values, 5)
    steps = [b - a for a, b in zip([values[-1], *path], path)]
    assert all(step <= 0 for step in steps)  # decays back toward mean, never overshoots upward


def test_ar1_constant_series_stays_constant():
    assert ar1_extend([2.0] * 10, 3) == pytest.approx([2.0, 2.0, 2.0])


def test_ar1_requires_enough_history():
    with pytest.raises(IncompleteSeriesError, match="history"):
        ar1_extend([1.0, 2.0, 3.0], 1)


# --- complete_series ------------------------------------------------------


def test_official_estimate_fills_trailing_gap_with_attribution():
    rows = complete([2.1, 2.4, 1.8, 1.2, 4.7, 8.0, 4.1, 2.9, None], estimates={"2008": estimate("2008", 2.7)})
    last = rows[-1]
    assert last.value == 2.7
    assert last.fill_method is FillMethod.OFFICIAL_ESTIMATE
    assert last.fill_source == "imf_weo"
    assert last.quality_flags == ("estimate:imf_weo",)
    assert last.status == "estimate"


def test_official_estimate_takes_precedence_over_interpolation():
    rows = complete([1.0, None, 3.0], estimates={"2001": estimate("2001", 9.0)})
    assert rows[1].value == 9.0 and rows[1].fill_method is FillMethod.OFFICIAL_ESTIMATE


def test_interior_gap_uses_pchip_and_is_flagged():
    rows = complete([1.0, 2.0, None, 4.0, 5.0])
    assert rows[2].value == pytest.approx(3.0)
    assert rows[2].fill_method is FillMethod.PCHIP
    assert rows[2].quality_flags == ("imputed:pchip",)
    assert rows[2].status == "imputed"


def test_level_series_interpolates_in_logs():
    rows = complete([100.0, 200.0, None, 800.0, 1600.0], kind=SeriesKind.LEVEL)
    assert rows[2].value == pytest.approx(400.0)


def test_level_series_rejects_non_positive_values():
    with pytest.raises(ValueError, match="positive"):
        complete([100.0, 0.0, None, 800.0], kind=SeriesKind.LEVEL)


def test_trailing_gap_without_estimate_uses_ar1():
    rows = complete([3.0, 2.0, 2.5, 2.2, 2.4, 2.3, 2.35, 2.3, 2.32, None])
    assert rows[-1].fill_method is FillMethod.AR1
    assert rows[-1].quality_flags == ("imputed:ar1",)
    assert 2.0 <= rows[-1].value <= 3.0


def test_level_trailing_gap_continues_growth_rate():
    values = [100.0 * 1.02**i for i in range(10)] + [None]
    rows = complete(values, kind=SeriesKind.LEVEL)
    assert rows[-1].value == pytest.approx(100.0 * 1.02**10)


def test_leading_gap_is_backcast_with_ar1():
    values = [None] + [100.0 * 1.01**i for i in range(10)]
    rows = complete(values, kind=SeriesKind.LEVEL)
    assert rows[0].fill_method is FillMethod.AR1
    assert rows[0].value == pytest.approx(100.0 / 1.01)


def test_completed_series_has_no_missing_values():
    rows = complete([None, 1.0, 1.2, None, 1.1, 1.3, 1.2, 1.25, 1.3, 1.2, None])
    assert all(row.value is not None and math.isfinite(row.value) for row in rows)


def test_observed_rows_are_untouched():
    rows = complete([1.0, None, 3.0])
    assert rows[0].value == 1.0 and rows[0].fill_method is None and rows[0].quality_flags == ()


def test_empty_series_cannot_be_completed():
    with pytest.raises(IncompleteSeriesError):
        complete([None, None, None])


def test_daily_series_is_rejected():
    rows = assess_missingness([RawObservation("2025-01-02", 1.0)], Frequency.D, "2025-01-02", "2025-01-02")
    with pytest.raises(ValueError, match="daily"):
        complete_series(rows, Frequency.D, SeriesKind.RATE)


def test_observed_values_excludes_estimates_and_imputations():
    rows = complete([1.0, None, 3.0, None], estimates={"2003": estimate("2003", 4.0)})
    assert observed_values(rows) == [1.0, 3.0]
