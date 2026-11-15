from types import SimpleNamespace

import pytest

from packages.agent import claims
from packages.agent.narrative import render


def fact(country, period, value, unit="percent", indicator="gdp_growth", evidence="E1"):
    return {"country": country, "period": period, "value": value, "unit": unit, "indicator": indicator, "evidence_id": evidence,
            "display": f"{value}%" if unit == "percent" else f"{value} {unit}", "statement": f"{country} {indicator} was {value} in {period}.",
            "kind": "latest", "text": "", "quote": ""}


FACTS = {
    "F1": fact("FRA", "2020", -7.44), "F2": fact("DEU", "2020", -4.13), "F3": fact("TUN", "2020", -8.98),
    "F4": fact("FRA", "2021", 6.88), "F5": fact("DEU", "2021", 3.91), "F6": fact("TUN", "2021", 4.74),
    "F7": fact("FRA", "2024", 1.19), "F8": fact("FRA", "2019", 1.14),
    "F9": fact("FRA", "2022", 5.22, indicator="inflation_cpi", evidence="E2"), "F10": fact("FRA", "2024", 2.0, indicator="inflation_cpi", evidence="E2"),
    "F11": fact("DEU", "2023", -0.3), "F12": fact("FRA", "2022", 2.6),
}
EVIDENCE = [{"evidence_id": "E1", "data": {"observations": [
    {"country": "FRA", "period": p, "value": v} for p, v in (("2019", 1.14), ("2020", -7.44), ("2021", 6.88), ("2022", 2.6), ("2023", 1.44), ("2024", 1.19))]}}]


def check(relation, left, *right, sentence=""):
    return claims.check({"relation": relation, "left": left, "right": list(right)}, FACTS, sentence, EVIDENCE)


def test_true_comparisons_pass():
    assert check("max_of", "F4", "F6", "F5") is None          # France's 2021 rebound was the strongest
    assert check("min_of", "F3", "F1", "F2") is None          # Tunisia's 2020 fall was the deepest
    assert check("greater", "F4", "F5") is None
    assert check("fell", "F4", "F7") is None                  # France: 2021 to 2024


def test_the_live_tunisia_mistake_is_caught():
    assert "not the largest" in check("max_of", "F6", "F4", "F5")


def test_near_ties_cannot_be_called_higher():
    assert "about the same" in check("greater", "F7", "F8")
    assert check("about_same", "F7", "F8") is None
    assert "differ too much" in check("about_same", "F4", "F5")


def test_a_hedged_direction_is_accepted_for_a_near_tie_only_when_it_is_right():
    # F7 (1.19% in 2024) and F8 (1.14% in 2019) differ by 0.05 points.
    assert check("greater", "F7", "F8", sentence="Growth in 2024 was slightly higher than in 2019.") is None
    assert check("rose", "F8", "F7", sentence="Growth edged up from 2019 to 2024.") is None
    assert "about the same" in check("less", "F7", "F8", sentence="Growth in 2024 was slightly lower than in 2019.")
    assert "too small" in check("fell", "F8", "F7", sentence="Growth edged down from 2019 to 2024.")
    assert "too small" in check("rose", "F8", "F7", sentence="Growth rose from 2019 to 2024.")


def test_different_indicators_only_by_direction():
    assert "only be compared by direction" in check("greater", "F9", "F4")


def test_different_periods_must_be_named():
    assert "name both periods" in check("greater", "F7", "F11")
    assert check("greater", "F7", "F11", sentence="France grew in 2024 while Germany shrank in 2023.") is None


def test_rise_and_fall_need_one_series_in_time_order():
    assert "same series" in check("rose", "F1", "F5")
    assert check("fell", "F7", "F4") is None                  # listed later-first; still 2021 to 2024
    assert check("fell", "F4", "F4") is None                  # a figure compared with itself is ignored
    assert "did not rise" in check("rose", "F4", "F7")


def test_steadily_needs_every_step():
    assert check("fell", "F4", "F7", sentence="Growth fell from 2021 to 2024.") is None
    assert check("fell", "F4", "F7", sentence="Growth fell steadily from 2021 to 2024.") is None   # 6.88, 2.6, 1.44, 1.19
    assert check("rose", "F1", "F4", sentence="Growth rose steadily.") is None   # a single step, 2020 to 2021


def test_steadily_fails_when_a_step_reverses():
    assert check("rose", "F1", "F12", sentence="Growth rose from 2020 to 2022.") is None
    assert "every period" in check("rose", "F1", "F12", sentence="Growth rose steadily from 2020 to 2022.")


def test_unknown_relation_and_missing_facts():
    assert "Unknown comparison" in check("bigger", "F4", "F5")
    assert "does not exist" in check("greater", "F4", "F99")


@pytest.mark.parametrize("text, slots, expected", [
    ("Tunisia's rebound was the strongest, ahead of France and Germany.", [], True),
    ("Growth was strongest in 2021.", ["F4"], False),
    ("France grew faster than Germany.", [], True),
    ("A growth rebound does not prove a full recovery.", [], False),
])
def test_undeclared_detector_is_narrow(text, slots, expected):
    assert claims.undeclared(text, slots, FACTS, ["France", "Germany", "Tunisia"]) is expected


def _run(repaired=False):
    return SimpleNamespace(
        facts=FACTS, evidence=EVIDENCE + [{"evidence_id": "E2", "data": {}}], selections={}, rendered_claims=set(), canonicalized_sentences=0,
        message="Compare the three countries.", context={}, catalog={"countries": [{"code": "FRA", "label": "France"}, {"code": "DEU", "label": "Germany"}, {"code": "TUN", "label": "Tunisia"}]},
        expand=lambda text, allow_years=(): text, repaired=repaired, check_failures=[],
    )


def test_slots_are_filled_with_verified_values():
    section = {"text": "France's rebound to {{F4}} in 2021 was the strongest, ahead of Tunisia at {{F6}} and Germany at {{F5}}.",
               "claims": [{"relation": "max_of", "left": "F4", "right": ["F6", "F5"]}], "evidence_ids": ["E1"]}
    out = render(section, _run())
    assert "6.88%" in out and "4.74%" in out and "{{" not in out


def test_false_comparison_asks_for_a_rewrite_first():
    section = {"text": "Tunisia's rebound to {{F6}} was the strongest.", "claims": [{"relation": "max_of", "left": "F6", "right": ["F4", "F5"]}], "evidence_ids": ["E1"]}
    with pytest.raises(ValueError, match="not the largest"):
        render(section, _run())


def test_after_the_rewrite_a_failing_sentence_becomes_plain_facts():
    section = {"text": "Tunisia's rebound to {{F6}} was the strongest.", "claims": [{"relation": "max_of", "left": "F6", "right": ["F4", "F5"]}], "evidence_ids": ["E1"]}
    run = _run(repaired=True)
    out = render(section, run)
    assert "strongest" not in out
    assert "TUN gdp_growth was 4.74 in 2021." in out and "FRA gdp_growth was 6.88 in 2021." in out
    assert run.check_failures and "not the largest" in run.check_failures[0]


def test_typed_number_next_to_a_slot_is_rejected():
    section = {"text": "France grew {{F4}}, about 7 percent, in 2021.", "claims": [], "evidence_ids": ["E1"]}
    with pytest.raises(ValueError, match="typed"):
        render(section, _run())


def test_undeclared_ranking_without_slots_is_rejected():
    section = {"text": "Tunisia's rebound was the strongest, ahead of France and Germany.", "claims": [], "evidence_ids": ["E1"]}
    with pytest.raises(ValueError, match="without declaring"):
        render(section, _run())


def test_describing_words_are_checked_over_the_whole_answer():
    # A summary section may describe before a later section shows the figures; the answer as a whole is checked.
    run_ = _run()
    run_.describing_pending, run_.figures_shown = False, False
    render({"text": "Growth swung sharply and then settled at a modest pace.", "claims": [], "evidence_ids": ["E1"]}, run_)
    assert run_.describing_pending and not run_.figures_shown
    render({"text": "It fell to {{F1}} in 2020.", "claims": [], "evidence_ids": ["E1"]}, run_)
    assert run_.figures_shown


def test_a_falling_verb_shows_the_size_of_a_negative_change():
    facts = {**FACTS, "F20": {**fact("DEU", "2025", -3.33, unit="percentage points"), "kind": "net_change", "display": "-3.33 percentage points"}}
    run_ = _run()
    run_.facts = facts
    out = render({"text": "Germany's unemployment fell by {{F20}} over the period.", "claims": [], "evidence_ids": ["E1"]}, run_)
    assert "fell by 3.33 percentage points" in out


def test_fallback_statements_are_not_repeated():
    run_ = _run(repaired=True)
    section = {"text": "Tunisia's rebound to {{F6}} was the strongest. Tunisia's rebound to {{F6}} led the group.",
               "claims": [{"relation": "max_of", "left": "F6", "right": ["F4", "F5"]}], "evidence_ids": ["E1"]}
    out = render(section, run_)
    assert out.count("TUN gdp_growth was 4.74 in 2021.") == 1


GROWTH = [{"evidence_id": "E1", "data": {"observations": [
    {"country": country, "period": period, "value": value}
    for country, rows in (("FRA", (("2019", 2.03), ("2020", -7.44), ("2021", 6.88), ("2024", 1.19))),
                          ("DEU", (("2019", 0.98), ("2020", -4.13), ("2021", 3.91), ("2024", -0.5))))
    for period, value in rows]}}]
CODES = {"France": "FRA", "Germany": "DEU", "Tunisia": "TUN"}


def test_above_throughout_must_hold_in_every_shared_period():
    # The live gpt-oss sentence: France was below Germany in 2020.
    reason = claims.persistent_order("France rebounded strongly, keeping it above Germany throughout the period.", GROWTH, {"E1"}, CODES)
    assert "2020" in reason
    # The country named first is the subject: Germany was below France except in 2020.
    assert "2020" in claims.persistent_order("Germany was consistently below France.", GROWTH, {"E1"}, CODES)
    # Named years limit the periods checked.
    assert claims.persistent_order("Since 2021 France has consistently grown faster than Germany.", GROWTH, {"E1"}, CODES) is None
    # No persistence word, or evidence not cited: nothing to check here.
    assert claims.persistent_order("France grew faster than Germany in 2024.", GROWTH, {"E1"}, CODES) is None
    assert claims.persistent_order("France stayed above Germany throughout.", GROWTH, {"E2"}, CODES) is None
