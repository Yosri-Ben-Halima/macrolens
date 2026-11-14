from packages.agent.facts import _number
from packages.agent.narrative import without_named_terms
from packages.data.catalog import catalog


def test_tiny_values_keep_significant_digits():
    assert _number(0.003) == "0.003"
    assert _number(-0.003) == "-0.003"
    assert _number(0) == "0"
    assert _number(1234.5) == "1,234.5"


def test_hyphenated_names_are_not_measurements():
    assert "19" not in without_named_terms("The COVID-19 shock in 2020")
    assert "20" not in without_named_terms("G-20 leaders met")
    kept = without_named_terms("Rates fell -5 between 2008-2009 and 3.5%")
    assert "-5" in kept and "2008-2009" in kept and "3.5%" in kept


def test_catalog_copies_are_independent():
    first = catalog()
    first["indicators"][0]["label"] = "mutated"
    first["countries"].clear()
    second = catalog()
    assert second["indicators"][0]["label"] != "mutated"
    assert second["countries"]
