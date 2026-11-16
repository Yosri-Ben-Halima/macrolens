import pytest

from packages.analytics import transform_observations
from packages.data.catalog import INDICATORS
from packages.data.periods import conform, matches, previous, year_bound
from packages.data.providers import ProviderError, oecd_ratio


@pytest.mark.parametrize(
    "period, frequency, expected",
    [("2024", "A", True), ("2024-Q3", "Q", True), ("2024-Q5", "Q", False), ("2024-03", "Q", False),
     ("2024-12", "M", True), ("2024-13", "M", False), ("2024", "Q", False), ("0000", "A", False)],
)
def test_matches(period, frequency, expected):
    assert matches(period, frequency) is expected


@pytest.mark.parametrize(
    "period, frequency, end, expected",
    [("2024", "Q", False, "2024-Q1"), ("2024", "Q", True, "2024-Q4"), ("2024-05", "Q", False, "2024-Q2"),
     ("2024-Q2", "M", False, "2024-04"), ("2024-Q2", "M", True, "2024-06"), ("2024-Q3", "A", False, "2024"),
     ("2024-11", "A", True, "2024"), ("2024", "M", True, "2024-12"), ("2024-Q1", "Q", True, "2024-Q1")],
)
def test_conform_keeps_the_same_span(period, frequency, end, expected):
    assert conform(period, frequency, end) == expected


def test_year_bound_and_previous_quarter():
    assert (year_bound(2020, "Q"), year_bound(2020, "Q", end=True)) == ("2020-Q1", "2020-Q4")
    assert previous("2024-Q1", "Q") == "2023-Q4"
    assert previous("2024-Q3", "Q", same_period_last_year=True) == "2023-Q3"
    assert previous("2024-01", "M") == "2023-12"


def test_quarterly_transforms_use_the_previous_quarter_and_the_same_quarter_a_year_earlier():
    rows = [{"country": "USA", "period": p, "value": v}
            for p, v in [("2023-Q3", 100.0), ("2023-Q4", 102.0), ("2024-Q1", 105.0), ("2024-Q3", 110.0)]]
    by_period = {r["period"]: r["value"] for r in transform_observations(rows, "pct_change", "Q")[0]}
    assert by_period["2024-Q1"] == pytest.approx(100 * (105 / 102 - 1))
    assert by_period["2024-Q3"] is None  # 2024-Q2 is absent: no previous quarter
    yoy = {r["period"]: r["value"] for r in transform_observations(rows, "yoy", "Q")[0]}
    assert yoy["2024-Q3"] == pytest.approx(10.0)


def test_ratio_divides_matching_units_and_keeps_gaps_and_status():
    top = [{"country": "DEU", "period": "2025-Q1", "value": 400.0, "unit_mult": "6", "currency": "EUR", "status": "P"},
           {"country": "DEU", "period": "2025-Q2", "value": None, "unit_mult": "6", "currency": "EUR"},
           {"country": "DEU", "period": "2025-Q3", "value": 1.0, "unit_mult": "6", "currency": "EUR"}]
    bottom = [{"country": "DEU", "period": "2025-Q1", "value": 1000.0, "unit_mult": "6", "currency": "EUR"},
              {"country": "DEU", "period": "2025-Q2", "value": 1000.0, "unit_mult": "6", "currency": "EUR"}]
    assert oecd_ratio(top, bottom) == [
        {"country": "DEU", "period": "2025-Q1", "value": 40.0, "status": "P"},
        {"country": "DEU", "period": "2025-Q2", "value": None},
    ]
    with pytest.raises(ProviderError):
        oecd_ratio(top[:1], [{**bottom[0], "unit_mult": "3"}])


def test_each_family_has_one_variant_per_frequency_named_by_its_annual_member():
    families = {}
    for indicator in INDICATORS:
        families.setdefault(indicator["family"], []).append(indicator)
    for family, members in families.items():
        assert any(member["id"] == family for member in members), family
        assert len({member["frequency"] for member in members}) == len(members), family
    assert {m["frequency"] for m in families["gdp_growth"]} == {"A", "Q"}
    assert {m["frequency"] for m in families["unemployment"]} == {"A", "M"}
