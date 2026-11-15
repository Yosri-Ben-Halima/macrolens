from datetime import date

import pytest

from macrolens_data.missingness import (
    Frequency,
    MissingReason,
    RawObservation,
    assess_missingness,
    format_period,
    parse_period,
    summarize,
    target_calendar,
)


def obs(period, value, status=None):
    return RawObservation(period=period, value=value, status=status)


def reasons(assessed):
    return {row.period: row.missing_reason for row in assessed}


# --- period parsing -------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "frequency"),
    [("2023", Frequency.A), ("2023-Q4", Frequency.Q), ("2023-12", Frequency.M), ("2025-01-02", Frequency.D)],
)
def test_period_round_trips(text, frequency):
    assert format_period(parse_period(text, frequency), frequency) == text


@pytest.mark.parametrize(
    ("text", "frequency"),
    [
        ("2023-12", Frequency.A),
        ("2023", Frequency.M),
        ("2023-Q5", Frequency.Q),
        ("2023-13", Frequency.M),
        ("2025-02-30", Frequency.D),
    ],
)
def test_period_rejects_wrong_shape(text, frequency):
    with pytest.raises(ValueError):
        parse_period(text, frequency)


def test_period_ordering_is_numeric_not_lexicographic():
    assert parse_period("2023-Q4", Frequency.Q) + 1 == parse_period("2024-Q1", Frequency.Q)
    assert parse_period("2023-12", Frequency.M) + 1 == parse_period("2024-01", Frequency.M)


# --- annual World Bank cases ---------------------------------------------


def test_trailing_null_is_after_latest_observation():
    # Recorded probe: USA CPI 2025 null, latest value 2024.
    rows = [obs("2023", 4.1), obs("2024", 2.9), obs("2025", None)]
    assessed = assess_missingness(rows, Frequency.A, "2023", "2025")
    assert reasons(assessed) == {
        "2023": None,
        "2024": None,
        "2025": MissingReason.AFTER_LATEST_OBSERVATION,
    }


def test_late_series_start_is_before_first_observation():
    # A series that starts after the requested window opens.
    rows = [obs("1982", None), obs("1984", 8.0), obs("1985", 7.0)]
    assessed = assess_missingness(rows, Frequency.A, "1982", "1985")
    assert reasons(assessed) == {
        "1982": MissingReason.BEFORE_FIRST_OBSERVATION,
        "1983": MissingReason.BEFORE_FIRST_OBSERVATION,
        "1984": None,
        "1985": None,
    }


def test_interior_null_and_absent_row_are_both_interior_gaps():
    rows = [obs("2010", 1.0), obs("2011", None), obs("2013", 4.0)]
    assessed = assess_missingness(rows, Frequency.A, "2010", "2013")
    assert reasons(assessed)["2011"] is MissingReason.INTERIOR_GAP
    assert reasons(assessed)["2012"] is MissingReason.INTERIOR_GAP


def test_output_is_ascending_even_when_provider_sends_descending():
    rows = [obs("2025", 1.0), obs("2024", 2.0), obs("2023", 3.0)]
    assessed = assess_missingness(rows, Frequency.A, "2023", "2025")
    assert [row.period for row in assessed] == ["2023", "2024", "2025"]


def test_nan_is_treated_as_missing():
    rows = [obs("2020", 1.0), obs("2021", float("nan")), obs("2022", 3.0)]
    assessed = assess_missingness(rows, Frequency.A, "2020", "2022")
    assert assessed[1].value is None
    assert assessed[1].missing_reason is MissingReason.INTERIOR_GAP


def test_no_values_in_window():
    rows = [obs("2020", None), obs("2021", None)]
    assessed = assess_missingness(rows, Frequency.A, "2020", "2021")
    assert {row.missing_reason for row in assessed} == {MissingReason.NO_DATA_IN_RANGE}


def test_provider_unavailable_marks_every_expected_period():
    assessed = assess_missingness([], Frequency.A, "2020", "2022", provider_available=False)
    assert [row.missing_reason for row in assessed] == [MissingReason.PROVIDER_UNAVAILABLE] * 3


def test_provider_unavailable_rejects_observations():
    with pytest.raises(ValueError):
        assess_missingness([obs("2020", 1.0)], Frequency.A, "2020", "2020", provider_available=False)


def test_duplicate_period_is_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        assess_missingness([obs("2020", 1.0), obs("2020", 1.1)], Frequency.A, "2020", "2020")


def test_period_outside_window_is_rejected():
    with pytest.raises(ValueError, match="outside"):
        assess_missingness([obs("2019", 1.0)], Frequency.A, "2020", "2021")


def test_inverted_window_is_rejected():
    with pytest.raises(ValueError):
        assess_missingness([], Frequency.A, "2021", "2020")


# --- monthly ECB cases ----------------------------------------------------


def test_estimated_status_is_preserved_and_not_missing():
    rows = [obs("2026-09", 3.3, "A"), obs("2026-10", 2.8, "E")]
    assessed = assess_missingness(rows, Frequency.M, "2026-09", "2026-10")
    assert assessed[1].status == "E"
    assert assessed[1].missing_reason is None
    assert assessed[1].is_estimated


def test_absent_monthly_row_is_interior_gap():
    rows = [obs("2025-01", 2.8), obs("2025-03", 2.3)]
    assessed = assess_missingness(rows, Frequency.M, "2025-01", "2025-03")
    assert reasons(assessed)["2025-02"] is MissingReason.INTERIOR_GAP


# --- daily FX cases -------------------------------------------------------


def test_weekend_absence_is_no_observation_day():
    # Recorded ECB retry: 2025-01-02, -03, -06, -07, -08.
    rows = [obs(d, 1.03) for d in ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07", "2025-01-08"]]
    assessed = assess_missingness(rows, Frequency.D, "2025-01-02", "2025-01-08")
    assert reasons(assessed)["2025-01-04"] is MissingReason.NO_OBSERVATION_DAY
    assert reasons(assessed)["2025-01-05"] is MissingReason.NO_OBSERVATION_DAY
    assert summarize(assessed).missing_by_reason == {MissingReason.NO_OBSERVATION_DAY: 2}


def test_absent_weekday_is_interior_gap_with_default_calendar():
    rows = [obs("2025-01-06", 1.0), obs("2025-01-08", 1.0)]
    assessed = assess_missingness(rows, Frequency.D, "2025-01-06", "2025-01-08")
    assert reasons(assessed)["2025-01-07"] is MissingReason.INTERIOR_GAP


def test_target_calendar_closing_days():
    assert not target_calendar(date(2025, 1, 1))  # New Year
    assert not target_calendar(date(2025, 4, 18))  # Good Friday
    assert not target_calendar(date(2025, 4, 21))  # Easter Monday
    assert not target_calendar(date(2025, 5, 1))
    assert not target_calendar(date(2025, 12, 25))
    assert not target_calendar(date(2025, 12, 26))
    assert not target_calendar(date(2025, 1, 4))  # Saturday
    assert target_calendar(date(2025, 1, 2))


def test_target_holiday_is_no_observation_day_with_target_calendar():
    rows = [obs("2024-12-31", 1.04), obs("2025-01-02", 1.03)]
    assessed = assess_missingness(rows, Frequency.D, "2024-12-31", "2025-01-02", calendar=target_calendar)
    assert reasons(assessed)["2025-01-01"] is MissingReason.NO_OBSERVATION_DAY


def test_calendar_rejected_for_non_daily_frequency():
    with pytest.raises(ValueError):
        assess_missingness([], Frequency.A, "2020", "2020", calendar=target_calendar)


# --- summary --------------------------------------------------------------


def test_summary_reports_coverage_and_counts():
    rows = [obs("1983", None), obs("1984", 8.0), obs("1985", None), obs("1986", 6.0), obs("1987", None)]
    summary = summarize(assess_missingness(rows, Frequency.A, "1983", "1987"))
    assert summary.coverage_start == "1984"
    assert summary.coverage_end == "1986"
    assert summary.last_observed_period == "1986"
    assert summary.observed == 2
    assert summary.missing_by_reason == {
        MissingReason.BEFORE_FIRST_OBSERVATION: 1,
        MissingReason.INTERIOR_GAP: 1,
        MissingReason.AFTER_LATEST_OBSERVATION: 1,
    }


def test_summary_of_empty_series():
    summary = summarize(assess_missingness([], Frequency.A, "2020", "2021"))
    assert summary.coverage_start is None
    assert summary.last_observed_period is None
    assert summary.observed == 0
