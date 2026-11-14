import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from apps.api.app.main import AppState, AskRequest
from packages.agent.service import _messages
from packages.data.catalog import catalog

STATE = {
    "page": "explore",
    "theme": "dark",
    "explore": {
        "countries": ["FRA", "DEU"], "more_countries": 0, "years": [2010, 2024], "focus": "unemployment",
        "plots": [{"variable": "unemployment", "chart": "bar", "compare_open": True},
                  {"variable": "gdp_growth", "transform": "index_100", "base_period": "2010"}],
    },
    "sources": {"open": False},
}
CONTEXT = {"indicator_id": "unemployment", "countries": ["FRA", "DEU"], "start_period": "2010", "end_period": "2024", "transform": "level"}


def test_ask_request_accepts_app_state():
    request = AskRequest(message="What am I looking at?", context=CONTEXT, app_state=STATE)
    assert request.app_state.explore.plots[0].chart == "bar"
    assert AskRequest(message="Hi", context=CONTEXT).app_state is None


@pytest.mark.parametrize("change", [
    {"page": "settings"},
    {"explore": {**STATE["explore"], "countries": [f"C{i}" for i in range(13)]}},
    {"explore": {**STATE["explore"], "plots": [{"variable": "gdp_growth", "value": 1.2}]}},
    {"overview": {"country": "FRA", "cards": ["x" * 400] * 6}},
])
def test_app_state_rejects_unknown_pages_figures_and_oversize(change):
    with pytest.raises(ValidationError):
        AppState(**{**STATE, **change})


def test_model_receives_app_state():
    run = SimpleNamespace(context=CONTEXT, catalog=catalog(), economy=False, app_state=STATE)
    messages = _messages("What am I looking at?", CONTEXT, [], run)
    payload = json.loads(messages[-1]["content"])
    assert payload["app_state"]["explore"]["focus"] == "unemployment"
    assert "app_state" in messages[0]["content"]


def test_model_message_omits_absent_app_state():
    run = SimpleNamespace(context=CONTEXT, catalog=catalog(), economy=False, app_state=None)
    assert "app_state" not in json.loads(_messages("Hi", CONTEXT, [], run)[-1]["content"])
