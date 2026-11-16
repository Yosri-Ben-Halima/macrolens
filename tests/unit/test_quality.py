from packages.agent.facts import build_facts
from packages.analytics import compare, summarize, transform_observations
from packages.data.quality import QUALITY_FLAGS, annotate, is_usable
from packages.data.service import DataService


def test_registry_counts_match_the_inspection():
    kinds = {}
    for (indicator, _, _), (flag, _, _) in QUALITY_FLAGS.items():
        kinds[(indicator, str(flag))] = kinds.get((indicator, str(flag)), 0) + 1
    assert kinds == {
        ("exports_pct_gdp", "provider_placeholder"): 21,
        ("gdp_growth", "carried_forward"): 13,
        ("inflation_cpi", "carried_forward"): 2,
        ("unemployment", "model_backfill"): 15,
    }


def test_flag_applies_only_while_the_inspected_value_is_published():
    rows = [
        {"country": "VEN", "period": "1995", "value": 0.0},
        {"country": "VEN", "period": "2005", "value": 21.4},  # revised by the provider: not flagged
        {"country": "VEN", "period": "2012", "value": 0.0},  # outside the inspected range
        {"country": "VEN", "period": "1996", "value": None, "status": "missing"},
    ]
    result = annotate(rows, "exports_pct_gdp")
    assert result[0]["quality_flag"] == "provider_placeholder"
    assert result[0]["value"] == 0.0 and result[0]["quality_note"]
    assert all("quality_flag" not in row for row in result[1:])
    assert rows[0] == {"country": "VEN", "period": "1995", "value": 0.0}  # input not mutated
    assert [is_usable(row) for row in result] == [False, True, True, False]


def _series(rows, countries=("GRC",)):
    return {
        "indicator": {"unit": "percent"},
        "countries": list(countries),
        "transform": "level",
        "observations": rows,
    }


def test_statistics_and_comparison_skip_flagged_values():
    rows = annotate(
        [
            {"country": "GRC", "period": "1989", "value": 3.8},
            {"country": "GRC", "period": "1990", "value": 0.0},
            {"country": "GRC", "period": "1991", "value": 3.1},
            {"country": "FRA", "period": "1990", "value": 2.9},
        ],
        "gdp_growth",
    )
    summary = summarize(_series(rows))[0]
    assert summary["n"] == 2 and summary["min"] == 3.1
    assert [op["period"] for op in summary["calculation"]["operands"]] == ["1989", "1991"]
    # 1990 is the only shared period and GRC's value there is flagged, so nothing is compared.
    assert compare(_series(rows, ("GRC", "FRA")))["comparison"]["period"] is None


def test_narrative_facts_never_quote_a_flagged_value():
    rows = annotate(
        [
            {"country": "GRC", "period": "1989", "value": 3.8},
            {"country": "GRC", "period": "1990", "value": 0.0},
            {"country": "GRC", "period": "1991", "value": 3.1},
        ],
        "gdp_growth",
    )
    facts = build_facts(_series(rows), {"GRC": "Greece"})
    assert not [fact for fact in facts if fact.get("period") == "1990"]
    assert next(fact for fact in facts if fact["kind"] == "minimum")["value"] == 3.1


def test_transforms_carry_the_flag_to_values_computed_from_it():
    rows = [
        {"country": "XXX", "period": "2000", "value": 100.0},
        {"country": "XXX", "period": "2001", "value": 100.0, "quality_flag": "carried_forward"},
        {"country": "XXX", "period": "2002", "value": 110.0},
        {"country": "XXX", "period": "2003", "value": 121.0},
    ]
    result, _, _ = transform_observations(rows, "pct_change")
    assert [row.get("quality_flag") for row in result] == [None, "carried_forward", "carried_forward", None]


async def test_service_shows_flagged_values_and_warns():
    result = await DataService().series("exports_pct_gdp", ["VEN"], "1990", "2012")
    flagged = [row for row in result["observations"] if row.get("quality_flag")]
    assert [row["period"] for row in flagged] == [str(year) for year in range(1991, 2012)]
    assert all(row["value"] == 0.0 for row in flagged)
    assert any("left out of calculations" in warning for warning in result["warnings"])
    assert result["coverage"]["VEN"]["last_observed_period"]
