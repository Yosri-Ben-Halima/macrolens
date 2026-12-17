from packages.data.catalog import catalog
from packages.data.service import DataService


def test_catalog_includes_global_economies_and_provider_specific_coverage():
    metadata = catalog()
    countries = {country["code"] for country in metadata["countries"]}
    assert len(countries) >= 200
    assert {"CHN", "IND", "BRA", "JPN", "ZAF", "TUN"} <= countries
    assert not {"WLD", "EUU"} & countries
    monthly = next(i for i in metadata["indicators"] if i["id"] == "cpi_monthly")
    assert {"ESP", "ITA", "USA", "JPN"} <= set(monthly["countries"])
    assert "TUN" not in monthly["countries"]


async def test_new_countries_have_verified_offline_data_and_can_exceed_five():
    selected = ["FRA", "DEU", "CHN", "IND", "BRA", "JPN", "ZAF"]
    result = await DataService().series("population", selected)
    assert result["countries"] == selected
    assert all(result["coverage"][country]["last_observed_period"] for country in selected)
    assert all(lineage["data_mode"] == "snapshot" for lineage in result["lineage"])


async def test_full_country_catalog_is_a_valid_selection():
    countries = [country["code"] for country in catalog()["countries"]]
    result = await DataService().series("population", countries)
    assert len(result["coverage"]) == len(countries)
    assert {row["country"] for row in result["observations"]} == set(countries)
