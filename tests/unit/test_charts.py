import pytest

from packages.agent import charts
from packages.agent import service as agent
from tests.unit.test_agent_service import Data, call, response, scripted

SERIES = {"indicator": {"id": "gdp_growth", "label": "GDP growth", "unit": "percent", "frequency": "A"},
          "observations": [{"country": "FRA", "period": "2020", "value": -7.44},
                           {"country": "FRA", "period": "2021", "value": 6.88},
                           {"country": "FRA", "period": "2022", "value": None}]}
EVIDENCE = [{"evidence_id": "E1", "purpose": "requested_analysis", "data": SERIES},
            {"evidence_id": "E2", "purpose": "discovery", "data": {"kind": "countries", "countries": []}}]
HISTOGRAM = {"data": {"name": "E1"}, "mark": "bar",
             "encoding": {"x": {"field": "value", "bin": {"step": 1}, "title": "GDP growth (%)"},
                          "y": {"aggregate": "count", "title": "Years"}}}


def prepare(spec, title="France GDP growth distribution, 1991–2024", description="How often each growth range occurred."):
    return charts.prepare(charts.MakeChart(title=title, description=description, spec=spec), EVIDENCE, {"FRA": "France"})


def test_named_evidence_is_filled_with_verified_rows_only():
    chart = prepare({**HISTOGRAM, "width": 900})
    assert chart["evidence_ids"] == ["E1"]
    assert "width" not in chart["spec"]
    assert chart["spec"]["datasets"]["E1"] == [
        {"country": "FRA", "country_label": "France", "period": "2020", "year": 2020, "date": "2020-01-01",
         "value": -7.44, "indicator": "GDP growth", "unit": "percent"},
        {"country": "FRA", "country_label": "France", "period": "2021", "year": 2021, "date": "2021-01-01",
         "value": 6.88, "indicator": "GDP growth", "unit": "percent"}]


@pytest.mark.parametrize("spec, reason", [
    ({**HISTOGRAM, "data": {"values": [{"value": 99}]}}, "data must be"),
    ({**HISTOGRAM, "data": {"url": "https://example.com/x.json"}}, "data must be"),
    ({**HISTOGRAM, "transform": [{"lookup": "year", "from": {"data": {"url": "https://example.com/x.json"}, "key": "year"}}]}, "data must be"),
    ({**HISTOGRAM, "data": {"name": "E2"}}, "Unknown data E2"),
    ({**HISTOGRAM, "data": {"name": "E9"}}, "Unknown data E9"),
    ({**HISTOGRAM, "mark": "image"}, "mark must be"),
    ({**HISTOGRAM, "encoding": {"x": {"field": "gdp"}}}, "Unknown fields gdp"),
    ({**HISTOGRAM, "encoding": {**HISTOGRAM["encoding"], "href": {"field": "country"}}}, "href"),
    ({**HISTOGRAM, "encoding": {"y": {"datum": 3}}}, "datum"),
    ({**HISTOGRAM, "mark": {"type": "text", "text": "27 years"}}, "typed value"),
    ({**HISTOGRAM, "encoding": {"text": {"value": "1.77%"}}}, "typed values"),
    ({**HISTOGRAM, "config": {"background": "red"}}, "config"),
    ({**HISTOGRAM, "title": "Median 1.77%"}, "figures"),
    ({"data": {"name": "E1"}, "encoding": {}}, "needs a mark"),
    ({"mark": "bar"}, "Name the data"),
])
def test_unsafe_or_unverified_specs_are_refused_with_a_fixable_reason(spec, reason):
    with pytest.raises(ValueError, match=reason):
        prepare(spec)


def test_transform_outputs_count_as_fields_and_titles_allow_years():
    spec = {"data": {"name": "E1"}, "transform": [{"calculate": "datum.value * 2", "as": "double"}],
            "mark": "point", "encoding": {"x": {"field": "year"}, "y": {"field": "double"}}}
    assert prepare(spec, title="Doubled growth since 1991")["spec"]["transform"]


def test_title_with_figures_is_refused():
    with pytest.raises(ValueError, match="title"):
        prepare(HISTOGRAM, title="27 of 34 years grew")


def test_chart_requests_cover_kinds_beyond_line_and_bar():
    assert all(charts.requested(text) for text in ("Show a histogram of growth", "distribution of inflation", "scatter of GDP vs jobs"))
    assert not charts.requested("Summarize France's growth")


async def test_model_chart_is_returned_and_tool_offered_only_for_chart_requests(monkeypatch):
    analysis = call(args={"indicator_id": "gdp_growth", "country_codes": ["FRA"]})
    chart = call("make_chart", {"title": "France GDP growth distribution", "description": "How often each growth range occurred.",
                                "spec": HISTOGRAM}, call_id="call_2")
    result, bodies, _ = await scripted(monkeypatch, [response([analysis]), response([chart]),
                                                     response(content="The histogram is shown.")],
                                       message="Show me a histogram of France's GDP growth", data=Data())
    assert not result["fallback"], result["diagnostics"]
    assert "make_chart" in {tool["function"]["name"] for tool in bodies[0]["tools"]}
    [drawn] = result["charts"]
    assert drawn["chart_id"] == "C1" and drawn["evidence_ids"] == ["E1"]
    assert [row["value"] for row in drawn["spec"]["datasets"]["E1"]] == [2.5, 1.5, 1.8]


async def test_chart_tool_refused_when_no_chart_was_asked(monkeypatch):
    run = agent._Run(Data(), {"indicator_id": "gdp_growth", "countries": ["FRA"], "start_period": None,
                              "end_period": None, "transform": "level", "base_period": None}, "Summarize growth")
    result = await run.execute("make_chart", {"title": "x chart", "description": "Some description.", "spec": HISTOGRAM})
    assert result == {"error": "The user did not ask for a chart."}
    assert run.charts == []
