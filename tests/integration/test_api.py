import asyncio

import httpx
from fastapi.testclient import TestClient

from apps.api.app.main import create_app
from packages.data.catalog import INDICATORS


def client():
    return TestClient(create_app())


def test_snapshot_dashboard_is_ready_without_upstream_or_ai(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with client() as api:
        assert api.get("/health/live").status_code == 200
        assert api.get("/health/ready").status_code == 200
        catalog = api.get("/api/v1/catalog").json()
        assert len(catalog["indicators"]) == len(INDICATORS) == 17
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
            "/api/v1/series/cpi_monthly?countries=TUN",
            "/api/v1/series/population?countries=FRA&start=2025&end=2015",
        ]:
            response = api.get(url)
            assert response.status_code in (404, 422), (url, response.text)
            assert response.json()["error"]["request_id"]


def test_context_validation():
    with client() as api:
        bad = api.post("/api/v1/ask", json={"message": "", "context": {"indicator_id": "population", "countries": []}})
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "INVALID_REQUEST"


def test_fixture_ask_is_labelled_and_preserves_selection(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "fixture")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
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


def test_api_unknown_routes_are_not_spa_and_ready_ignores_the_model_provider():
    with client() as api:
        assert api.get("/api/v1/does-not-exist").status_code == 404
        assert api.get("/api/v1/runtime/capabilities").json()["providers"] == ["world_bank", "oecd"]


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


async def test_render_visitors_behind_one_proxy_are_told_apart(monkeypatch):
    async def slow_answer(*args, **kwargs):
        await asyncio.sleep(0.04)
        return {"answer_markdown": "Executed"}

    monkeypatch.setattr("packages.agent.service.answer", slow_answer)
    payload = {"message": "Compare population", "context": {"indicator_id": "population", "countries": ["FRA"]}}

    async def ask_as(visitors):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test") as api:
            responses = await asyncio.gather(*(api.post("/api/v1/ask", json=payload, headers={"True-Client-IP": ip})
                                               for ip in visitors))
        return sorted(response.status_code for response in responses)

    monkeypatch.setenv("RENDER", "true")
    assert await ask_as(["1.1.1.1", "2.2.2.2"]) == [200, 200]
    # Off Render the header is client-controlled, so it must not split one client into many.
    monkeypatch.delenv("RENDER")
    assert await ask_as(["1.1.1.1", "2.2.2.2"]) == [200, 429]


def test_world_returns_each_countrys_latest_observation():
    with TestClient(create_app()) as api:
        body = api.get("/api/v1/world/gdp_growth").json()
        missing = api.get("/api/v1/world/nope")
    values = {row["country"]: row for row in body["values"]}
    assert len(values) > 150 and len(values) == len(body["values"])
    api_series = TestClient(create_app()).get("/api/v1/series/gdp_growth?countries=FRA").json()
    observed = [row["period"] for row in api_series["observations"] if row["value"] is not None and not row.get("quality_flag")]
    assert values["FRA"]["period"] == max(observed)
    assert missing.status_code == 404
