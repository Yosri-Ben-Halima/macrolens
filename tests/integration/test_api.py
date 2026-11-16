import asyncio
import csv
import io

import httpx
from fastapi.testclient import TestClient

from apps.api.app.main import create_app
from packages.data.catalog import INDICATORS


def client():
    return TestClient(create_app())


def test_snapshot_dashboard_is_ready_without_upstream_or_ai(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with client() as api:
        assert api.get("/health/live").status_code == 200
        assert api.get("/health/ready").status_code == 200
        catalog = api.get("/api/v1/catalog").json()
        assert len(catalog["indicators"]) == len(INDICATORS) == 18
        response = api.get("/api/v1/overview?country=FRA")
        assert response.status_code == 200
        overview = response.json()
        assert len(overview["cards"]) == 6
        assert all(card["period"] and card["lineage"]["data_mode"] == "snapshot" for card in overview["cards"])


def test_invalid_selection_returns_public_error_envelope():
    with client() as api:
        for url in [
            "/api/v1/series/unknown?countries=FRA",
            "/api/v1/series/gdp_growth?countries=ZZZ",
            "/api/v1/series/gdp_growth?countries=FRA&transform=index_100&base=2020",
            "/api/v1/series/hicp_annual_rate?countries=USA",
            "/api/v1/series/population?countries=FRA&start=2025&end=2015",
        ]:
            response = api.get(url)
            assert response.status_code in (404, 422), (url, response.text)
            assert response.json()["error"]["request_id"]


def test_csv_reproduces_transformed_chart_values_and_lineage():
    with client() as api:
        params = "countries=FRA,DEU&start=2018&end=2023&transform=index_100&base_period=2018"
        series = api.get(f"/api/v1/series/population?{params}").json()
        response = api.get(f"/api/v1/series/population/export.csv?{params}")
        assert response.status_code == 200
        assert "attachment" in response.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(response.text)))
        assert len(rows) == len(series["observations"])
        assert {float(row["value"]) for row in rows if row["period"] == "2018"} == {100.0}
        assert all(row["source_url"].startswith("https://") and row["transform"] == "index_100" for row in rows)


def test_compare_and_context_validation():
    with client() as api:
        result = api.post("/api/v1/analytics/compare", json={
            "indicator_id": "inflation_cpi", "countries": ["FRA", "DEU"],
            "start_period": "2020", "end_period": "2024", "transform": "level",
        })
        assert result.status_code == 200
        assert len(result.json()["summary"]) == 2
        bad = api.post("/api/v1/ask", json={"message": "", "context": {"indicator_id": "population", "countries": []}})
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "INVALID_REQUEST"


def test_fixture_ask_is_labelled_and_preserves_selection(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "fixture")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with client() as api:
        capabilities = api.get("/api/v1/runtime/capabilities").json()
        assert capabilities["agent_mode"] == "fixture"
        assert capabilities["ai_enabled"]
        response = api.post("/api/v1/ask", json={
            "message": "Compare population", "context_revision": 12,
            "context": {"indicator_id": "population", "countries": ["FRA", "DEU"], "transform": "level"},
        })
        assert response.status_code == 200
        result = response.json()
        assert result["context_revision"] == 12
        assert result["evidence"] and result["tool_trace"]
        assert "fixture" in str(result["warnings"]).lower()


def test_api_unknown_routes_are_not_spa_and_ready_ignores_groq():
    with client() as api:
        assert api.get("/api/v1/does-not-exist").status_code == 404
        assert api.get("/api/v1/runtime/capabilities").json()["providers"] == ["world_bank", "ecb", "oecd"]


def test_whitespace_only_questions_and_oversized_bodies_are_rejected():
    with client() as api:
        invalid = {"message": "  ", "context": {"indicator_id": "population", "countries": ["FRA"]}}
        assert api.post("/api/v1/ask", json=invalid).status_code == 422
        assert api.post("/api/v1/ask", content="x" * 40000).status_code == 413
        invalid["message"] = "Compare population"
        invalid["context"]["base_period"] = "2018"
        assert api.post("/api/v1/ask", json=invalid).status_code == 422


async def test_overlapping_questions_from_one_client_are_rejected(monkeypatch):
    async def slow_answer(*args, **kwargs):
        await asyncio.sleep(0.04)
        return {"answer_markdown": "Executed"}

    monkeypatch.setattr("packages.agent.service.answer", slow_answer)
    payload = {"message": "Compare population", "context": {"indicator_id": "population", "countries": ["FRA"]}}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test") as api:
        responses = await asyncio.gather(*(api.post("/api/v1/ask", json=payload) for _ in range(3)))
    assert sorted(response.status_code for response in responses) == [200, 429, 429]
