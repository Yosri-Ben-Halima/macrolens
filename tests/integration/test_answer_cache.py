import copy
import time

from fastapi.testclient import TestClient

from apps.api.app.main import create_app
from packages.data.catalog import INDICATORS
from packages.data.service import DataService

WORLD = "/api/v1/world/gdp_growth"
OVERVIEW = "/api/v1/overview?country=FRA"


def test_live_answers_are_reused_until_newer_data_arrives():
    now = [0.0]
    service = DataService(clock=lambda: now[0])
    calls = []
    original = service.series

    async def counted(*args, **kwargs):
        calls.append(kwargs["indicator_id"])
        return await original(*args, **kwargs)

    service.series = counted
    with TestClient(create_app(service)) as api:
        snapshot = api.get(WORLD).json()
        assert api.get(WORLD).json() == snapshot
        assert len(calls) == 2  # snapshot answers are rebuilt, so live data shows as soon as it lands

        for indicator in INDICATORS:
            service._cache[indicator["id"]] = (0.0, service._snapshots[indicator["id"]])
        live, overview = api.get(WORLD).json(), api.get(OVERVIEW).json()
        assert live["lineage"]["data_mode"] == "live" and live["values"] == snapshot["values"]
        calls.clear()
        assert api.get(WORLD).json() == live and api.get(OVERVIEW).json() == overview
        assert calls == []
        assert api.get("/api/v1/overview?country=DEU").json()["country"] == "DEU"

        newer = copy.deepcopy(service._snapshots["gdp_growth"])
        for row in newer["observations"]:
            if row["value"] is not None:
                row["value"] = 1.5
        now[0] = 10.0
        service._cache["gdp_growth"] = (10.0, newer)
        assert {row["value"] for row in api.get(WORLD).json()["values"]} == {1.5}
        assert api.get(OVERVIEW).json() != overview

        now[0] = 90000.0  # older than a day: back to the labelled snapshot, not a stale "live" answer
        assert api.get(WORLD).json()["lineage"]["data_mode"] == "snapshot"


def test_start_up_builds_every_globe_map_before_the_first_visitor():
    service = DataService()
    calls = []
    original = service.series

    async def warm():
        for key, payload in service._snapshots.items():
            service._cache[key] = (service.clock(), payload)

    async def counted(*args, **kwargs):
        calls.append(kwargs["indicator_id"])
        return await original(*args, **kwargs)

    service.warm, service.series = warm, counted
    maps = [item["id"] for item in INDICATORS if item["source"] == "world_bank"]
    with TestClient(create_app(service, warm=True)) as api:
        deadline = time.monotonic() + 20
        while len(calls) < 2 * len(maps) and time.monotonic() < deadline:
            api.get("/health/live")
        assert len(maps) == 6 and sorted(calls) == sorted(maps * 2)  # France's six cards, then the six maps
        calls.clear()
        for indicator_id in maps:
            assert api.get(f"/api/v1/world/{indicator_id}").json()["lineage"]["data_mode"] == "live"
        assert api.get(OVERVIEW).status_code == 200
        assert calls == []


def test_hashed_assets_are_cached_for_a_year_but_the_page_is_not(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "index-abc123.js").write_text("1", encoding="utf-8")
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path))
    with TestClient(create_app()) as api:
        assert "immutable" in api.get("/assets/index-abc123.js").headers["cache-control"]
        assert "cache-control" not in api.get("/assets/index-gone.js").headers
        assert api.get("/").headers["cache-control"] == "no-cache"
