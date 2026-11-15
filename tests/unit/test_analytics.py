import math

import pytest

from packages.analytics import compare, summarize, transform_observations


def obs(country, period, value):
    return {"country": country, "period": period, "value": value}


def test_annual_changes_require_adjacent_period_and_preserve_gaps():
    rows = [
        obs("FRA", "2020", 100),
        obs("FRA", "2021", 110),
        obs("FRA", "2023", 140),
        obs("FRA", "2024", None),
    ]
    result, calculation, warnings = transform_observations(rows, "pct_change")
    assert [r["value"] for r in result] == [None, pytest.approx(10), None, None]
    assert calculation["inputs"][1]["operands"] == [
        {"period": "2021", "value": 110},
        {"period": "2020", "value": 100},
    ]
    assert warnings


def test_yoy_annual_and_monthly_use_same_period_previous_year():
    annual, _, _ = transform_observations([obs("FRA", "2020", 100), obs("FRA", "2021", 120)], "yoy")
    assert annual[1]["value"] == pytest.approx(20)
    monthly, _, _ = transform_observations(
        [obs("FRA", "2024-01", 100), obs("FRA", "2024-12", 110), obs("FRA", "2025-01", 120)],
        "yoy",
        frequency="M",
    )
    assert monthly[-1]["value"] == pytest.approx(20)


@pytest.mark.parametrize("base,value", [("2019", 100), ("2020", 0), ("2020", -5), ("2020", None)])
def test_index_requires_observed_positive_base(base, value):
    with pytest.raises(ValueError):
        transform_observations([obs("FRA", "2020", value)], "index_100", base_period=base)


def test_index_is_per_country_and_missing_values_stay_null():
    rows = [obs("FRA", "2020", 10), obs("FRA", "2021", 15), obs("DEU", "2020", 20), obs("DEU", "2021", None)]
    result, calculation, _ = transform_observations(rows, "index_100", base_period="2020")
    assert [r["value"] for r in result] == [100, 150, 100, None]
    assert calculation["method"] == "index_100"


def test_already_published_rates_cannot_be_transformed():
    with pytest.raises(ValueError):
        transform_observations([obs("FRA", "2025-01", 2)], "yoy", frequency="M", allowed_transforms=["level"])


def test_changes_never_divide_by_zero_or_cross_a_missing_observation():
    rows = [obs("FRA", "2020", 0), obs("FRA", "2021", 10), obs("FRA", "2022", None), obs("FRA", "2023", 20)]
    transformed, _, _ = transform_observations(rows, "pct_change")
    assert [r["value"] for r in transformed] == [None, None, None, None]


def test_index_rejects_nonpositive_current_values_without_losing_flags():
    rows = [obs("FRA", "2020", 10), {**obs("FRA", "2021", -1), "status": "E"}]
    transformed, _, warnings = transform_observations(rows, "index_100", base_period="2020")
    assert transformed[1] == {"country": "FRA", "period": "2021", "value": None, "status": "E"}
    assert warnings


def test_summary_sample_stddev_and_aligned_endpoint_evidence():
    series = {
        "indicator": {"unit": "percent", "allowed_transforms": ["level"]},
        "countries": ["FRA", "DEU"],
        "transform": "level",
        "lineage": [{"source": "world_bank"}],
        "warnings": [],
        "observations": [
            obs("FRA", "2020", 1),
            obs("FRA", "2021", None),
            obs("FRA", "2022", 3),
            obs("DEU", "2020", 2),
            obs("DEU", "2021", 4),
            obs("DEU", "2022", None),
        ],
    }
    summary = summarize(series)
    assert summary[0]["n"] == 2
    assert summary[0]["mean"] == 2
    assert summary[0]["stddev"] == pytest.approx(math.sqrt(2))
    assert summary[0]["latest_period"] == "2022"
    result = compare(series)
    assert result["comparison"]["period"] == "2020"
    assert result["comparison"]["difference"] == -1
    assert result["comparison"]["unit"] == "percentage points"
    assert result["comparison"]["calculation"]["operands"] == [1, 2]
    assert result["comparison"]["calculation"]["sources"] == series["lineage"]


def test_no_overlap_and_singleton_summary_are_explicit():
    series = {
        "indicator": {"unit": "persons"},
        "countries": ["FRA", "DEU"],
        "transform": "level",
        "observations": [obs("FRA", "2020", 1), obs("DEU", "2021", 2)],
        "warnings": [],
    }
    assert summarize(series)[0]["stddev"] is None
    result = compare(series)
    assert result["comparison"]["difference"] is None
    assert result["warnings"]
