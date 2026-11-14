from apps.api.app.main import Selection
from packages.agent.service import Selection as AgentSelection
from packages.agent.service import _validate_selection
from packages.data.catalog import catalog
from packages.data.service import DataService


async def test_full_provider_history_is_available_offline_and_long_ranges_are_valid():
    context = {"indicator_id": "population", "countries": ["FRA"],
               "start_period": "1960", "end_period": "2025", "transform": "level"}
    Selection(**context)
    _validate_selection(AgentSelection(**{k: v for k, v in context.items() if k != "countries"},
                                       country_codes=context["countries"]), catalog())
    result = await DataService().series(**context)
    assert any(row["period"] == "1960" and row["value"] is not None for row in result["observations"])
    assert all(lineage["data_mode"] == "snapshot" for lineage in result["lineage"])


def test_catalog_exposes_country_specific_observed_history_for_slider_bounds():
    indicators = {item["id"]: item for item in catalog()["indicators"]}
    assert indicators["population"]["availability"]["FRA"]["start"] == "1960"
    assert indicators["unemployment"]["availability"]["FRA"]["start"] > "1960"
    assert indicators["hicp_annual_rate"]["availability"]["FRA"]["start"] < "2025-01"
