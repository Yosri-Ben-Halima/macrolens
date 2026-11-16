import pytest

from packages.agent.actions import ChangeView, plan, wants_view_change
from packages.data.catalog import catalog

CATALOG = catalog()
STATE = {"page": "explore", "explore": {"countries": ["FRA"], "focus": "gdp_growth", "plots": [{"variable": "gdp_growth"}]}}


@pytest.mark.parametrize("message, expected", [
    ("Show unemployment for France and Germany since 2010 as bars", True),
    ("Make a bar chart of population for France", True),
    ("Undo that", True),
    ("Switch to dark mode", True),
    ("Summarize growth, then explain its source and definition", False),
    ("Interpret this GDP growth chart for France", False),
    ("Why did inflation rise in 2022?", False),
])
def test_only_view_requests_offer_actions(message, expected):
    assert wants_view_change(message) is expected


def test_show_adds_a_variable_sets_countries_years_and_bars():
    action, omitted, changes = plan(ChangeView(variables=["unemployment"], countries=["FRA", "DEU"], start_year=2010, end_year=2024, chart_type="bar"),
                                    CATALOG, STATE, "Show unemployment for France and Germany since 2010 as bars")
    assert action["page"] == "explore"
    explore = action["explore"]
    assert explore["variables"] == ["unemployment"] and explore["replace_variables"] is False
    assert explore["countries"] == ["FRA", "DEU"] and explore["years"] == [2010, 2024]
    assert explore["chart_types"] == {"unemployment": "bar"} and explore["focus"] == "unemployment"
    assert not omitted and {change["label"] for change in changes} == {"Variables", "Countries", "Years", "Chart"}


def test_only_replaces_variables():
    action, _, _ = plan(ChangeView(variables=["unemployment"]), CATALOG, STATE, "Show only unemployment")
    assert action["explore"]["replace_variables"] is True


def test_partly_invalid_request_runs_the_valid_part_and_says_what_was_left_out():
    action, omitted, _ = plan(ChangeView(variables=["hicp_annual_rate"], countries=["FRA", "TUN"]), CATALOG, STATE, "Show HICP inflation for France and Tunisia")
    assert action["explore"]["countries"] == ["FRA", "TUN"]
    assert any("no data for Tunisia" in note for note in omitted)


def test_unknown_names_and_too_many_countries():
    codes = [item["code"] for item in CATALOG["countries"]][:15]
    action, omitted, _ = plan(ChangeView(variables=["gdp_level_xyz"], countries=[*codes, "ZZZ"]), CATALOG, STATE, "Show these")
    assert len(action["explore"]["countries"]) == 12
    assert any("at most 12" in note for note in omitted)
    assert any("no variable" in note for note in omitted) and any("'ZZZ'" in note for note in omitted)


def test_bad_years_are_left_out():
    action, omitted, _ = plan(ChangeView(start_year=2024, end_year=2010), CATALOG, STATE, "Show 2024 to 2010")
    assert "explore" not in action and any("valid range" in note for note in omitted)


def test_undo_by_text_or_flag():
    assert plan(ChangeView(undo=True), CATALOG, STATE, "x")[0] == {"undo": True}
    assert plan(ChangeView(), CATALOG, STATE, "Undo that")[0] == {"undo": True}


def test_page_theme_overview_and_sources():
    action, _, _ = plan(ChangeView(overview_country="TUN", theme="dark"), CATALOG, STATE, "Show Tunisia's overview in dark mode")
    assert action == {"page": "overview", "overview_country": "TUN", "theme": "dark"}
    action, _, _ = plan(ChangeView(sources_open=True), CATALOG, STATE, "Open the sources for this chart")
    assert action["sources"] == {"open": True, "variable": "gdp_growth"}


def test_numeric_years_are_accepted_and_bad_fields_are_named():
    from pydantic import ValidationError

    from packages.agent.service import Analyze, _argument_error
    assert Analyze.model_validate({"indicator_id": "unemployment", "start_period": 2010, "end_period": 2024}).start_period == "2010"
    try:
        Analyze.model_validate({"indicator_id": "unemployment", "chart": "bar"})
    except ValidationError as error:
        assert "chart" in _argument_error(error)
    else:
        raise AssertionError("unknown field accepted")



@pytest.mark.parametrize("message, expected", [
    ("Show unemployment for France and Germany since 2010 as bars", {"variables": ["unemployment"], "countries": ["FRA", "DEU"], "start_year": 2010, "chart_type": "bar"}),
    ("Show inflation for Tunisia from 2015 to 2020", {"variables": ["inflation_cpi"], "countries": ["TUN"], "start_year": 2015, "end_year": 2020}),
    ("Show monthly HICP inflation for Germany", {"variables": ["hicp_annual_rate"], "countries": ["DEU"]}),
    ("Show GDP per capita for the US and the UK", {"variables": ["gdp_per_capita"], "countries": ["USA", "GBR"]}),
    ("Switch to dark mode", {"theme": "dark"}),
    ("Show monthly unemployment for Japan", {"variables": ["unemployment_monthly"], "countries": ["JPN"]}),
    ("Compare consumer confidence and business confidence in Germany", {"variables": ["consumer_confidence", "business_confidence"], "countries": ["DEU"]}),
    ("Show 10-year bond yields for Italy", {"variables": ["yield_10y"], "countries": ["ITA"]}),
    ("Show industrial production and retail sales for the US", {"variables": ["industrial_production", "retail_volume"], "countries": ["USA"]}),
    ("Show monthly CPI inflation for Brazil", {"variables": ["cpi_monthly"], "countries": ["BRA"]}),
    ("Show quarterly GDP growth for Japan", {"variables": ["gdp_growth_quarterly"], "countries": ["JPN"]}),
    ("Show quarter-on-quarter GDP growth for France", {"variables": ["gdp_growth_qoq"], "countries": ["FRA"]}),
    ("Show house prices and quarterly exports for Spain", {"variables": ["house_prices", "exports_pct_gdp_quarterly"], "countries": ["ESP"]}),
])
def test_rule_reader_understands_plain_view_requests(message, expected):
    from packages.agent.actions import parse
    request = parse(message, CATALOG).model_dump(exclude_none=True)
    for key, value in expected.items():
        assert request[key] == value, (key, request)


def test_rule_reader_returns_none_for_non_view_text():
    from packages.agent.actions import parse
    assert parse("Hmm, interesting", CATALOG) is None
    assert parse("Undo that", CATALOG).undo is True


def test_focusing_a_variable_that_is_not_shown_adds_it():
    action, _, _ = plan(ChangeView(focus="hicp_annual_rate", countries=["FRA"]), CATALOG, STATE, "Show HICP for France")
    assert action["explore"]["variables"] == ["hicp_annual_rate"] and action["explore"]["focus"] == "hicp_annual_rate"


def test_country_names_are_accepted_where_codes_are_expected():
    action, omitted, _ = plan(ChangeView(overview_country="Tunisia"), CATALOG, STATE, "Take me to Tunisia's overview")
    assert action == {"page": "overview", "overview_country": "TUN"} and omitted == []
    action, omitted, _ = plan(ChangeView(variables=["gdp_growth"], countries=["france", "Germany", "fra"]), CATALOG, STATE, "Show growth for France and Germany")
    assert action["explore"]["countries"] == ["FRA", "DEU"] and omitted == []
