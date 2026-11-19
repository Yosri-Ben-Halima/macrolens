import httpx
import pytest

from packages.data.catalog import INDICATORS
from packages.data.providers import ProviderError, fetch_oecd, parse_oecd

CONFIDENCE = next(i for i in INDICATORS if i["id"] == "consumer_confidence")
HEADER = "DATAFLOW,REF_AREA,FREQ,MEASURE,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MULT\n"
FLOW = "OECD.SDD.STES:DSD_STES@DF_CLI(4.1)"


def body(*rows):
    return (HEADER + "".join(f"{FLOW},{row}\n" for row in rows)).encode()


async def test_fetch_requests_only_catalog_countries_and_keeps_status():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["accept"] = request.headers["accept"]
        return httpx.Response(
            200,
            headers={"content-type": "application/vnd.sdmx.data+csv; charset=utf-8"},
            content=body("USA,M,CCICP,IX,2026-10,97.5,A,0", "FRA,M,CCICP,IX,2026-09,96.2,E,0", "FRA,M,CCICP,IX,2026-10,,A,0"),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_oecd(client, CONFIDENCE, ["FRA", "USA"])
    assert "/OECD.SDD.STES,DSD_STES@DF_CLI,4.1/FRA+USA.M.CCICP.IX._Z.AA.IX._Z.H" in seen["url"]
    assert "sdmx.data+csv" in seen["accept"]
    assert result["observations"] == [
        {"country": "FRA", "period": "2026-09", "value": 96.2, "status": "E"},
        {"country": "FRA", "period": "2026-10", "value": None},
        {"country": "USA", "period": "2026-10", "value": 97.5},
    ]


@pytest.mark.parametrize(
    "row",
    [
        "EA20,M,CCICP,IX,2026-10,99.1,A,0",  # aggregate, not a requested country
        "USA,Q,CCICP,IX,2026-10,99.1,A,0",  # wrong frequency
        "USA,M,CCICP,PA,2026-10,99.1,A,0",  # wrong unit
        "USA,M,CCICP,IX,2026-10,99.1,A,3",  # scaled values
        "USA,M,CCICP,IX,2026-Q3,99.1,A,0",  # not a month
        "USA,M,CCICP,IX,2026-10,inf,A,0",  # non-finite
    ],
)
def test_parse_rejects_rows_outside_the_contract(row):
    with pytest.raises(ProviderError):
        parse_oecd(body(row), CONFIDENCE, ["USA"])


def test_parse_rejects_other_dataflows_and_duplicates():
    other = (HEADER + "OECD.SDD.STES:DSD_KEI@DF_KEI(4.0),USA,M,CCICP,IX,2026-10,1,A,0\n").encode()
    with pytest.raises(ProviderError):
        parse_oecd(other, CONFIDENCE, ["USA"])
    with pytest.raises(ProviderError):
        parse_oecd(body("USA,M,CCICP,IX,2026-10,1,A,0", "USA,M,CCICP,IX,2026-10,2,A,0"), CONFIDENCE, ["USA"])


async def test_non_csv_response_is_rejected():
    def handler(request):
        return httpx.Response(200, headers={"content-type": "text/html"}, content=b"<html>blocked</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError):
            await fetch_oecd(client, CONFIDENCE, ["USA"])


def test_every_oecd_indicator_lists_only_known_countries_and_has_a_bundle():
    import json
    from pathlib import Path

    from packages.data.catalog import ALL_COUNTRIES

    manifest = json.loads(Path("packages/data/snapshots/manifest.json").read_text(encoding="utf-8"))
    bundles = {b["indicator_id"]: b for b in manifest["bundles"]}
    for indicator in (i for i in INDICATORS if i["source"] == "oecd"):
        assert indicator["frequency"] in ("M", "Q")
        assert set(indicator["countries"]) <= set(ALL_COUNTRIES)
        # Every listed country has data; the bundle may still hold excluded economies until rebuilt.
        assert set(indicator["countries"]) <= set(bundles[indicator["id"]]["availability"])
