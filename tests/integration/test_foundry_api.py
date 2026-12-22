import csv
import io

import pyarrow.parquet as pq
from fastapi.testclient import TestClient

from apps.api.app.main import create_app
from packages.data import foundry

RECIPE = {
    "variables": [{"id": "gdp_growth"}, {"id": "population", "transform": "index_100", "base_period": "2015"}],
    "countries": ["FRA", "DEU"],
    "start_year": 2015, "end_year": 2020,
}


def client():
    return TestClient(create_app())


def test_check_is_ready_and_build_matches_series_values():
    with client() as api:
        report = api.post("/api/v1/foundry/check", json=RECIPE).json()
        assert report["verdict"] == "ready", report["checks"]
        assert report["stats"]["rows"] == 2 * 2 * 6
        series = api.get("/api/v1/series/gdp_growth?countries=FRA&start=2015&end=2020").json()
        response = api.post("/api/v1/foundry/build?format=csv", json=RECIPE)
        assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(response.text)))
        gdp = {r["period"]: float(r["value"]) for r in rows if r["variable"] == "gdp_growth" and r["country"] == "FRA"}
        assert gdp == {o["period"]: o["value"] for o in series["observations"]}
        assert {float(r["value"]) for r in rows if r["variable"] == "population" and r["period"] == "2015"} == {100.0}
        assert all(r["source_url"].startswith("https://") for r in rows)


def test_monthly_interval_blocks_annual_variables_and_build_refuses():
    recipe = {**RECIPE, "variables": [{"id": "gdp_growth"}, {"id": "cpi_monthly"}], "interval": "M"}
    with client() as api:
        report = api.post("/api/v1/foundry/check", json=recipe).json()
        assert report["verdict"] == "blocked"
        assert next(c for c in report["checks"] if c["id"] == "interval")["status"] == "fail"
        assert api.post("/api/v1/foundry/build", json=recipe).json()["error"]["code"] == "DATASET_BLOCKED"


def test_annual_interval_averages_only_complete_monthly_years():
    recipe = {"variables": [{"id": "cpi_monthly"}], "countries": ["FRA"], "start_year": 2015,
              "end_year": 2016, "layout": "long"}
    with client() as api:
        report = api.post("/api/v1/foundry/check", json=recipe).json()
        monthly = api.get("/api/v1/series/cpi_monthly?countries=FRA&start=2015-01&end=2015-12").json()
        values = [o["value"] for o in monthly["observations"]]
        row = next(r for r in report["preview"] if r["period"] == "2015")
        assert abs(row["value"] - sum(values) / 12) < 1e-9 and row["aggregation"] == "mean of 12 monthly values"


def test_wide_parquet_carries_schema_and_provenance():
    recipe = {**RECIPE, "countries": ["FRA", "TUN"], "variables": [*RECIPE["variables"], {"id": "cpi_monthly"}],
              "layout": "wide", "missing": "drop"}
    with client() as api:
        report = api.post("/api/v1/foundry/check", json=recipe).json()
        assert report["verdict"] == "warnings"  # TUN has no monthly CPI
        assert next(c for c in report["checks"] if c["id"] == "countries")["status"] == "warn"
        response = api.post("/api/v1/foundry/build?format=parquet", json=recipe)
        table = pq.read_table(io.BytesIO(response.content))
        assert table.column_names == ["country", "country_name", "period", "gdp_growth",
                                      "population__index_100", "cpi_monthly"]
        assert set(table.column("country").to_pylist()) == {"FRA"}  # TUN rows are incomplete and dropped
        assert b"lineage" in table.schema.metadata[b"macrolens"]


def test_invalid_recipes_are_rejected():
    with client() as api:
        for recipe in [
            {**RECIPE, "start_year": 2021, "end_year": 2020},
            {**RECIPE, "variables": [{"id": "population", "transform": "index_100"}]},
            {**RECIPE, "variables": []},
        ]:
            assert api.post("/api/v1/foundry/check", json=recipe).status_code == 422
        report = api.post("/api/v1/foundry/check", json={**RECIPE, "variables": [{"id": "gdp_growth", "transform": "yoy"}]}).json()
        assert report["verdict"] == "blocked"


def test_quarterly_interval_aggregates_monthly_and_blocks_annual():
    recipe = {"variables": [{"id": "house_prices"}, {"id": "cpi_monthly"}], "countries": ["FRA"],
              "start_year": 2018, "end_year": 2019, "interval": "Q"}
    with client() as api:
        report = api.post("/api/v1/foundry/check", json=recipe).json()
        assert report["verdict"] in ("ready", "warnings"), report["checks"]
        assert report["stats"]["periods"] == 8
        monthly = api.get("/api/v1/series/cpi_monthly?countries=FRA&start=2018-01&end=2018-03").json()
        values = [o["value"] for o in monthly["observations"]]
        rows = list(csv.DictReader(io.StringIO(api.post("/api/v1/foundry/build", json=recipe).text)))
        q1 = next(r for r in rows if r["variable"] == "cpi_monthly" and r["period"] == "2018-Q1")
        assert abs(float(q1["value"]) - sum(values) / 3) < 1e-9 and q1["source"] == "oecd"
        blocked = api.post("/api/v1/foundry/check", json={**recipe, "variables": [{"id": "gdp_growth"}]}).json()
        assert blocked["verdict"] == "blocked"


def test_every_catalog_source_and_frequency_can_be_built_annually():
    with client() as api:
        catalog = api.get("/api/v1/catalog").json()
        variables = [{"id": item["id"]} for item in catalog["indicators"]][:12]
        sources = {item["source"] for item in catalog["indicators"][:12]}
        recipe = {"variables": variables, "countries": ["FRA", "DEU"], "start_year": 2015, "end_year": 2020}
        report = api.post("/api/v1/foundry/check", json=recipe).json()
        assert report["verdict"] != "blocked", report["checks"]
        assert {item["source"] for item in report["lineage"]} == sources


def test_check_reports_the_size_of_the_file_build_returns():
    with client() as api:
        for file_format in ("csv", "parquet"):
            file = api.post(f"/api/v1/foundry/check?format={file_format}", json=RECIPE).json()["file"]
            built = api.post(f"/api/v1/foundry/build?format={file_format}", json=RECIPE)
            assert file == {"bytes": len(built.content), "estimated": False}
        blocked = {**RECIPE, "variables": [{"id": "gdp_growth"}], "interval": "M"}
        assert api.post("/api/v1/foundry/check", json=blocked).json()["file"] is None


def test_large_csv_size_is_estimated_from_a_sample(monkeypatch):
    report = {"columns": [{"name": "n"}, {"name": "text"}]}
    rows = [{"n": i, "text": "é" * (i % 7)} for i in range(1000)]
    exact = foundry.file_size(report, rows, "csv")
    assert exact == {"bytes": len(foundry.to_csv(report["columns"], rows).encode()), "estimated": False}
    monkeypatch.setattr(foundry, "SIZE_SAMPLE", 300)
    sampled = foundry.file_size(report, rows, "csv")
    assert sampled["estimated"] and abs(sampled["bytes"] / exact["bytes"] - 1) < 0.02
