import asyncio

import httpx
import pytest

from packages.data.providers import ProviderError, fetch_ecb, fetch_world_bank


def wb_row(country="FRA", year="2020", value=100):
    return {
        "indicator": {"id": "SP.POP.TOTL", "value": "Population, total"},
        "country": {"id": "FR", "value": "France"},
        "countryiso3code": country,
        "date": year,
        "value": value,
        "unit": "",
        "obs_status": "",
        "decimal": 0,
    }


async def test_world_bank_follows_pages_sorts_and_preserves_nulls():
    def handler(request):
        page = int(request.url.params.get("page", "1"))
        assert "date" not in request.url.params
        assert request.url.params["per_page"] == "5000"
        return httpx.Response(
            200,
            json=[
                {"page": page, "pages": 2, "total": 2, "lastupdated": "2026-10-08"},
                [wb_row(year="2021" if page == 1 else "2020", value=None if page == 1 else 100)],
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"])
    assert result["observations"] == [
        {"country": "FRA", "period": "2020", "value": 100.0},
        {"country": "FRA", "period": "2021", "value": None},
    ]
    assert len(result["raw_responses"]) == 2
    assert result["last_updated"] == "2026-10-08"


@pytest.mark.parametrize(
    "body",
    [
        [{"message": [{"id": "120", "value": "Invalid value"}]}],
        [{"page": 1, "pages": 1}, [wb_row(), wb_row()]],
        [{"page": 1, "pages": 1000}, [wb_row()]],
    ],
)
async def test_world_bank_rejects_error_envelopes_duplicates_and_unbounded_pagination(body):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    ) as client:
        with pytest.raises(ProviderError):
            await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"])


async def test_provider_retries_transient_failures_at_most_twice():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError):
            await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"], sleep=lambda _: asyncio.sleep(0))
    assert len(calls) == 3


@pytest.mark.parametrize("value", [float("nan"), float("inf"), True, "no data"])
async def test_nonfinite_and_invalid_numbers_are_provider_errors(value):
    import json

    body = json.dumps([{"page": 1, "pages": 1}, [wb_row(value=value)]]).encode()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=body, headers={"content-type": "application/json"})
        )
    ) as client:
        with pytest.raises(ProviderError):
            await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"])


async def test_nontransient_http_error_is_not_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError):
            await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"])
    assert len(calls) == 1


@pytest.mark.parametrize(
    "body,content_type",
    [
        (b"{}", "text/html"),
        (b"broken", "application/json"),
        (b"x" * (8 * 1024 * 1024 + 1), "application/json"),
    ],
)
async def test_invalid_type_json_and_oversize_payload_are_bounded(body, content_type):
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=body, headers={"content-type": content_type})
        )
    ) as client:
        with pytest.raises(ProviderError):
            await fetch_world_bank(client, "SP.POP.TOTL", ["FRA"])


async def test_ecb_current_flow_monthly_units_status_and_country_mapping():
    csv = "KEY,FREQ,REF_AREA,ADJUSTMENT,COICOP,DATA_PROVIDER,INFLATION, TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT,UNIT_MULT\nHICP.M.FR.N.000000.4D0.ANR,M,FR,N,000000,4D0,ANR,2026-10,1.2,E,PCCH,0\nHICP.M.DE.N.000000.4D0.ANR,M,DE,N,000000,4D0,ANR,2026-10,,M,PCCH,0\n"

    def handler(request):
        assert "/HICP/" in request.url.path
        assert "startPeriod" not in request.url.params
        assert "endPeriod" not in request.url.params
        return httpx.Response(200, text=csv, headers={"content-type": "text/csv"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_ecb(client, ["FRA", "DEU"])
    assert result["observations"] == [
        {"country": "DEU", "period": "2026-10", "value": None, "status": "M"},
        {"country": "FRA", "period": "2026-10", "value": 1.2, "status": "E"},
    ]
    assert result["provider_unit"] == "PCCH"
