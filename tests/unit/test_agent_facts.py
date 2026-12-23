from packages.agent.facts import build_facts, level_facts


def series(rows, countries=None, unit="percent", transform="level"):
    return {
        "countries": countries or ["FRA"],
        "indicator": {"unit": unit},
        "transform": transform,
        "observations": [dict(country=c, period=p, value=v) for c, p, v in rows],
    }


LABELS = {"FRA": "France", "DEU": "Germany"}


def by_kind(facts, kind):
    return next(f["text"] for f in facts if f["kind"] == kind)

def by_kind_fact(facts, kind):
    return next(f for f in facts if f["kind"] == kind)



def test_worst_year_and_calendar_recovery_have_units_and_actual_periods():
    facts = build_facts(series([("FRA", "2019", 1.8), ("FRA", "2020", -7.44), ("FRA", "2021", 6.82)]), LABELS)
    assert "-7.44% in 2020" in by_kind(facts, "minimum")
    assert "2021" in by_kind(facts, "next_after_minimum")
    assert "14.26 percentage points" in by_kind(facts, "recovery")
    assert "mean of 3 observed values" in by_kind(facts, "mean")
    assert all(set(f) <= {"kind", "country", "text", "quote", "value", "period", "unit", "display", "from_period"} for f in facts)
    assert by_kind_fact(facts, "minimum")["value"] == -7.44 and by_kind_fact(facts, "minimum")["display"] == "-7.44%"
    quotes = {f["kind"]: f["quote"] for f in facts}
    assert quotes["minimum"] == "-7.44% in 2020"
    assert quotes["next_after_minimum"] == "6.82% in 2021"
    assert quotes["recovery"] == "14.26 percentage points between 2020 and 2021"
    assert quotes["net_change"] == "5.02 percentage points between 2019 and 2021"
    assert quotes["mean"] == "0.39% across 3 observed periods from 2019 to 2021"


def test_missing_next_calendar_period_cannot_claim_recovery():
    facts = build_facts(series([("FRA", "2020", -7), ("FRA", "2021", None), ("FRA", "2022", 3)]), LABELS)
    assert not any(f["kind"] == "recovery" for f in facts)
    assert "no observed value in 2021" in by_kind(facts, "next_after_minimum")


def test_monthly_calendar_rollover_uses_readable_dates():
    facts = build_facts(series([("FRA", "2020-12", -2), ("FRA", "2021-01", 3)]), LABELS)
    assert "December 2020" in by_kind(facts, "minimum")
    assert "January 2021" in by_kind(facts, "next_after_minimum")
    assert "5 percentage points" in by_kind(facts, "recovery")
    assert next(f["quote"] for f in facts if f["kind"] == "recovery") == "5 percentage points between December 2020 and January 2021"


def test_comparison_uses_latest_shared_finite_period_and_survives_limit():
    data = series([
        ("FRA", "2020", 1), ("FRA", "2021", 5), ("FRA", "2022", 9),
        ("DEU", "2020", 4), ("DEU", "2021", 7), ("DEU", "2022", None),
    ], ["FRA", "DEU"])
    facts = build_facts(data, LABELS, limit=3)
    assert len(facts) == 3
    assert by_kind(facts, "comparison") == "France minus Germany at the latest shared observed period, 2021, was -2 percentage points."
    assert len(build_facts(data, LABELS)) <= 24


def test_population_is_readable_and_level_difference_is_people():
    facts = build_facts(series([("FRA", "2020", 6.87203e7), ("FRA", "2021", 6.97203e7)], unit="persons"), LABELS)
    assert "68.72 million people" in by_kind(facts, "first")
    assert "1 million people" in by_kind(facts, "net_change")


def test_transformed_percent_changes_and_indexes_use_their_own_units():
    rows = [("FRA", "2020", 2), ("FRA", "2021", 5)]
    percent = build_facts(series(rows, unit="persons", transform="pct_change"), LABELS)
    assert "2%" in by_kind(percent, "first")
    assert "3 percentage points" in by_kind(percent, "net_change")
    index = build_facts(series(rows, unit="persons", transform="index_100"), LABELS)
    assert "3 index points" in by_kind(index, "net_change")


def test_nonfinite_values_are_never_reported_as_observations_or_zero():
    facts = build_facts(series([("FRA", "2020", None), ("FRA", "2021", float("nan")), ("FRA", "2022", float("inf"))]), LABELS)
    assert facts == [{"kind": "missing", "country": "FRA", "text": "No observed values for France in the selected range.", "quote": "No observed values for France in the selected range."}]
    assert build_facts(series([]), LABELS, limit=0) == []


def test_economy_trajectory_includes_intermediate_peak_and_preserves_gaps():
    facts = build_facts(series([("FRA", "2021", 1), ("FRA", "2022", 6),
                               ("FRA", "2023", None), ("FRA", "2024", 2)]), LABELS, trajectory=True)
    text = by_kind(facts, "trajectory")
    assert "2022: 6%" in text
    assert "2023" not in text
    assert "2021: 1%" in text and "2024: 2%" in text


def test_long_trajectory_is_explicitly_sampled_and_keeps_extrema():
    rows = [("FRA", str(1960 + n), 100 if n == 10 else n) for n in range(60)]
    text = by_kind(build_facts(series(rows), LABELS, trajectory=True), "trajectory")
    assert "not a continuous trajectory" in text
    assert "1970: 100%" in text
    assert "1960: 0%" in text and "2019: 59%" in text


def test_multi_country_gaps_cover_each_country_at_the_same_shared_period():
    data = series([("FRA", "2023", 2), ("DEU", "2023", -1), ("TUN", "2023", 0.5),
                   ("FRA", "2024", 9)], ["FRA", "DEU", "TUN"])
    comparisons = [fact["text"] for fact in build_facts(data, {**LABELS, "TUN": "Tunisia"}) if fact["kind"] == "comparison"]
    assert len(comparisons) == 2
    assert "France minus Germany" in comparisons[0] and "3 percentage points" in comparisons[0]
    assert "France minus Tunisia" in comparisons[1] and "1.5 percentage points" in comparisons[1]
    assert all("2023" in text and "2024" not in text for text in comparisons)
    assert len(build_facts(data, LABELS, limit=1)) == 1


def test_largest_gap_is_calculated_across_all_selected_countries_not_only_baseline_pairs():
    data = series([("FRA", "2024", 1.2), ("DEU", "2024", -0.5), ("TUN", "2024", 1.6)], ["FRA", "DEU", "TUN"])
    facts = build_facts(data, {**LABELS, "TUN": "Tunisia"})
    largest = next(fact for fact in facts if fact["kind"] == "largest_gap")
    assert "Tunisia minus Germany" in largest["text"]
    assert "2.1 percentage points" in largest["text"] and "2024" in largest["text"]


def test_level_facts_chain_growth_and_stop_at_a_gap():
    rows = [("FRA", "2019", 2.0), ("FRA", "2020", -5), ("FRA", "2021", -5), ("FRA", "2022", 12),
            ("DEU", "2020", -4), ("DEU", "2022", 9)]
    facts = level_facts(series(rows, ["FRA", "DEU"]), LABELS, "2019")
    assert [(f["country"], f["period"], f["display"]) for f in facts] == [
        ("FRA", "2021", "9.75% below its 2019 level"), ("FRA", "2022", "1.08% above its 2019 level"),
        ("DEU", "2020", "4% below its 2019 level")]
    assert "lowest point" in facts[0]["quote"] and "first year back" in facts[1]["quote"]
