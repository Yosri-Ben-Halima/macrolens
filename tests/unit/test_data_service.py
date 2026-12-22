import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from packages.data.catalog import INDICATORS
from packages.data.service import DataService, DomainError


def live_handler(request):
    code = request.url.path.split("/")[-1]
    rows = [
        {"indicator": {"id": code}, "countryiso3code": c, "date": p, "value": v}
        for c in ["FRA", "DEU", "USA", "GBR", "TUN"]
        for p, v in [("2019", 100), ("2020", 110), ("2021", None)]
    ]
    return httpx.Response(200, json=[{"page": 1, "pages": 1, "lastupdated": "2026-10-08"}, rows])


async def test_snapshot_first_is_verified_offline_and_preserves_source_identity():
    def fail(request):
        raise AssertionError("Snapshot-first must not require a remote call")

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
        result = await DataService(client=client).series("gdp_growth", ["FRA"], "2015", "2025")
    assert result["observations"]
    assert result["lineage"][0]["source"] == "world_bank"
    assert result["lineage"][0]["data_mode"] == "snapshot"
    assert result["lineage"][0]["is_fallback"] is False
    assert result["coverage"]["FRA"]["last_observed_period"]


async def test_refresh_failure_is_actual_fallback():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(400))) as client:
        result = await DataService(client=client).series("population", ["FRA"], refresh=True)
    assert result["lineage"][0]["is_fallback"] is True
    assert result["warnings"]


async def test_unavailable_provider_without_snapshot_is_retryable_503(tmp_path):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(400))) as client:
        service = DataService(client=client, snapshot_dir=tmp_path)
        assert service.ready() is False
        with pytest.raises(DomainError) as error:
            await service.series("population", ["FRA"])
    assert error.value.status == 503
    assert error.value.retryable is True


async def test_index_base_can_be_outside_visible_window():
    async with httpx.AsyncClient(transport=httpx.MockTransport(live_handler)) as client:
        result = await DataService(client=client).series(
            "population", ["FRA"], "2020", "2020", "index_100", "2019", refresh=True
        )
    assert len(result["observations"]) == 1
    assert result["observations"][0]["value"] == 110
    assert result["calculation"]["inputs"][0]["operands"][1] == {"period": "2019", "value": 100}


async def test_partial_history_warns_about_unavailable_source_bounds():
    result = await DataService().series("population", ["FRA"], "1950", "2026")
    assert result["coverage"]["FRA"]["start"] == "1960"
    assert any("1950" in w and "1960" in w for w in result["warnings"])
    assert any("2026" in w and "2025" in w for w in result["warnings"])


async def test_corrupted_snapshot_is_not_served_even_if_normalized_json_is_valid(tmp_path):
    import shutil

    shutil.copytree("packages/data/snapshots", tmp_path, dirs_exist_ok=True)
    (tmp_path / "population.raw.1.json").write_bytes(b"tampered")
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(400))) as client:
        service = DataService(client=client, snapshot_dir=tmp_path)
        assert service.ready() is False
        with pytest.raises(DomainError) as error:
            await service.series("population", ["FRA"])
    assert error.value.status == 503


async def test_live_change_uses_preceding_year_outside_visible_range():
    async with httpx.AsyncClient(transport=httpx.MockTransport(live_handler)) as client:
        result = await DataService(client=client).series(
            "population", ["FRA"], "2020", "2021", "pct_change", refresh=True
        )
    assert result["observations"][0]["value"] == pytest.approx(10)
    assert result["observations"][1]["value"] is None
    assert result["lineage"][0]["data_mode"] == "live"
    assert result["calculation"]["inputs"][0]["operands"][1]["period"] == "2019"


async def test_annual_interior_gaps_are_null_and_changes_keep_adjacent_lookbacks():
    def handler(request):
        rows = [
            {
                "indicator": {"id": "SP.POP.TOTL"},
                "countryiso3code": country,
                "date": period,
                "value": value,
                "obs_status": status,
            }
            for country, period, value, status in [
                ("FRA", "2019", 100, "E"),
                ("FRA", "2021", 110, "A"),
                ("FRA", "2022", 121, "A"),
                ("DEU", "2020", 80, "A"),
                ("DEU", "2021", 90, "A"),
            ]
        ]
        return httpx.Response(200, json=[{"page": 1, "pages": 1}, rows])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = DataService(client=client)
        level = await service.series("population", ["FRA", "DEU"], "2018", "2023", refresh=True)
        changed = await service.series("population", ["FRA"], "2021", "2022", "pct_change")
    assert level["observations"] == [
        {"country": "FRA", "period": "2019", "value": 100, "status": "E"},
        {"country": "FRA", "period": "2020", "value": None, "status": "missing", "missing_reason": "interior_gap"},
        {"country": "FRA", "period": "2021", "value": 110, "status": "A"},
        {"country": "FRA", "period": "2022", "value": 121, "status": "A"},
        {"country": "DEU", "period": "2020", "value": 80, "status": "A"},
        {"country": "DEU", "period": "2021", "value": 90, "status": "A"},
    ]
    assert any("Missing observations" in warning for warning in level["warnings"])
    assert [row["value"] for row in changed["observations"]] == [None, pytest.approx(10)]
    assert changed["calculation"]["inputs"][0]["operands"][1] == {"period": "2020", "value": None}
    assert changed["calculation"]["inputs"][1]["operands"][1] == {"period": "2021", "value": 110}
    assert level["lineage"][0]["data_mode"] == "live"


OECD_TYPE = "application/vnd.sdmx.data+csv; charset=utf-8"


def oecd_csv(*rows):
    """OECD SDMX CSV for the consumer confidence flow, one line per 'REF_AREA,FREQ,MEASURE,UNIT,PERIOD,VALUE,STATUS,MULT'."""
    header = "DATAFLOW,REF_AREA,FREQ,MEASURE,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MULT\n"
    return header + "".join(f"OECD.SDD.STES:DSD_STES@DF_CLI(4.1),{row}\n" for row in rows)

async def test_monthly_interior_gap_crosses_year_boundary_without_extending_source_bounds():
    csv = oecd_csv("FRA,M,CCICP,IX,2025-11,99.1,A,0", "FRA,M,CCICP,IX,2026-01,99.2,E,0", "DEU,M,CCICP,IX,2026-01,98.0,E,0")
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, text=csv, headers={"content-type": OECD_TYPE})
        )
    ) as client:
        result = await DataService(client=client).series(
            "consumer_confidence", ["FRA", "DEU"], "2025-10", "2026-02", refresh=True
        )
    assert result["observations"] == [
        {"country": "FRA", "period": "2025-11", "value": 99.1},
        {"country": "FRA", "period": "2025-12", "value": None, "status": "missing", "missing_reason": "interior_gap"},
        {"country": "FRA", "period": "2026-01", "value": 99.2, "status": "E"},
        {"country": "DEU", "period": "2026-01", "value": 98.0, "status": "E"},
    ]
    assert result["coverage"]["FRA"] == {
        "start": "2025-11",
        "end": "2026-01",
        "last_observed_period": "2026-01",
    }
    assert any("Missing observations" in warning for warning in result["warnings"])
    assert result["lineage"][0]["source"] == "oecd"


async def test_canonical_refresh_deduplicates_and_world_bank_cache_expires_at_24h():
    calls = []
    now = [0]

    async def handler(request):
        calls.append(request)
        await asyncio.sleep(0.01)
        return live_handler(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = DataService(client=client, clock=lambda: now[0])
        first, second = await asyncio.gather(
            service.series("population", ["FRA"], refresh=True),
            service.series("population", ["DEU"], refresh=True),
        )
        assert first["observations"][0]["country"] == "FRA"
        assert second["observations"][0]["country"] == "DEU"
        now[0] = 86399
        await service.series("population", ["FRA"], refresh=True)
        assert len(calls) == 1
        now[0] = 86401
        await service.series("population", ["FRA"], refresh=True)
        assert len(calls) == 2


async def test_oecd_cache_expires_at_one_hour():
    csv = oecd_csv("FRA,M,CCICP,IX,2026-10,99.2,E,0")
    calls, now = [], [0]

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text=csv, headers={"content-type": OECD_TYPE})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = DataService(client=client, clock=lambda: now[0])
        await service.series("consumer_confidence", ["FRA"], refresh=True)
        now[0] = 3599
        await service.series("consumer_confidence", ["FRA"], refresh=True)
        assert len(calls) == 1
        now[0] = 3601
        result = await service.series("consumer_confidence", ["FRA"], refresh=True)
        assert len(calls) == 2
        assert any("estimates" in warning for warning in result["warnings"])


@pytest.mark.parametrize(
    "indicator,countries,start,end,transform,base",
    [
        ("unknown", ["FRA"], None, None, "level", None),
        ("population", [], None, None, "level", None),
        ("population", ["XXX"], None, None, "level", None),
        ("population", ["FRA"], "2020-01", None, "level", None),
        ("population", ["FRA"], "2025", "2020", "level", None),
        ("gdp_growth", ["FRA"], None, None, "yoy", None),
        ("cpi_monthly", ["TUN"], None, None, "level", None),
        ("population", ["FRA"], None, None, "index_100", None),
    ],
)
async def test_invalid_selections_are_domain_errors(indicator, countries, start, end, transform, base):
    with pytest.raises(DomainError) as error:
        await DataService().series(indicator, countries, start, end, transform, base)
    assert error.value.status in (404, 422)


def test_snapshot_manifest_hashes_and_observation_horizons():
    directory = Path("packages/data/snapshots")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert [b["indicator_id"] for b in manifest["bundles"]] == [i["id"] for i in INDICATORS]
    for bundle in manifest["bundles"]:
        assert bundle["retrieved_at"] and bundle["license"]
        for response in bundle["responses"]:
            data = (directory / response["file"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == response["sha256"]
            assert response["query"].startswith("https://")


def test_every_missing_row_says_why_without_filling():
    from packages.data.service import _fill_interior_gaps

    rows = [
        {"country": "FRA", "period": "2018", "value": None, "status": ""},
        {"country": "FRA", "period": "2019", "value": 1.0, "status": "A"},
        {"country": "FRA", "period": "2021", "value": 2.0, "status": "A"},
        {"country": "FRA", "period": "2022", "value": None, "status": ""},
        {"country": "DEU", "period": "2020", "value": None, "status": ""},
    ]
    result = {(r["country"], r["period"]): r for r in _fill_interior_gaps(rows, "A")}
    assert [r["value"] for r in result.values()].count(None) == 4  # nothing is filled
    assert result[("FRA", "2018")]["missing_reason"] == "before_first_observation"
    assert result[("FRA", "2020")]["missing_reason"] == "interior_gap"
    assert result[("FRA", "2020")]["status"] == "missing"
    assert result[("FRA", "2022")]["missing_reason"] == "after_latest_observation"
    assert result[("DEU", "2020")]["missing_reason"] == "no_data_in_range"
    assert "missing_reason" not in result[("FRA", "2019")]


def test_warm_caches_every_series_and_survives_a_failing_provider(monkeypatch):
    service = DataService()
    failing = INDICATORS[0]["id"]

    async def live(indicator):
        if indicator["id"] == failing:
            raise httpx.ConnectError("provider down")
        service._cache[indicator["id"]] = (service.clock(), {"observations": []})

    monkeypatch.setattr(service, "_live", live)
    assert asyncio.run(service.warm()) == len(INDICATORS) - 1
    assert failing not in service._cache and len(service._cache) == len(INDICATORS) - 1


def test_series_waits_for_a_fetch_already_in_flight():
    service = DataService()
    indicator = next(item for item in INDICATORS if item["id"] == "gdp_growth")
    live = {"observations": [{**row, "value": 99.0} for row in service._snapshots["gdp_growth"]["observations"]]}
    live = {**service._snapshots["gdp_growth"], **live}

    async def run():
        async def fetch():
            await asyncio.sleep(0.01)
            service._cache["gdp_growth"] = (service.clock(), live)
            return live

        service._inflight["gdp_growth"] = asyncio.create_task(fetch())
        return await service.series("gdp_growth", ["FRA"])

    result = asyncio.run(run())
    assert result["lineage"][0]["data_mode"] == "live"
    assert indicator["id"] not in service._inflight
