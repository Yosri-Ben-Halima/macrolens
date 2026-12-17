import json
from datetime import date

import httpx
import pytest

from packages.data.releases import Releases, parse_ecb, parse_world_bank

TODAY = date(2026, 12, 17)
ECB = b"""<?xml version="1.0"?><rss><channel>
<item><title> ECB selects design</title><link>https://www.ecb.europa.eu//press/pr/a.en.html</link><pubDate>Mon, 14 Dec 2026 17:40:00 +0100</pubDate></item>
<item><title>Elsewhere</title><link>https://evil.example/x</link><pubDate>Mon, 14 Dec 2026 17:40:00 +0100</pubDate></item>
<item><title>Future</title><link>https://www.ecb.europa.eu/f.html</link><pubDate>Thu, 31 Dec 2026 10:00:00 +0100</pubDate></item>
</channel></rss>"""
WB = {"documents": {
    "D1": {"docdt": "2026-12-16T05:00:00Z", "docty": "Report", "display_title": "Yemen Economic Monitor",
           "url": "http://documents.worldbank.org/curated/en/1"},
    "D2": {"docdt": "2026-12-16T05:00:00Z", "docty": "Access to Information Appeals Board Decision on Appeal",
           "display_title": "Appeal", "url": "http://documents.worldbank.org/curated/en/2"},
    "D3": {"docdt": "2026-12-31T05:00:00Z", "docty": "Report", "display_title": "Not yet",
           "url": "http://documents.worldbank.org/curated/en/3"},
    "facets": [],
}}


def test_ecb_keeps_own_site_links_and_drops_future_items():
    items = parse_ecb(ECB, TODAY)
    assert [item["title"] for item in items] == ["ECB selects design"]
    assert items[0]["url"] == "https://www.ecb.europa.eu/press/pr/a.en.html"


def test_ecb_rejects_entity_declarations():
    with pytest.raises(ValueError):
        parse_ecb(b'<!DOCTYPE r [<!ENTITY a "x">]><rss/>', TODAY)


def test_world_bank_keeps_publications_only():
    items = parse_world_bank(json.dumps(WB).encode(), TODAY)
    assert [(item["title"], item["url"]) for item in items] == [
        ("Yemen Economic Monitor", "https://documents.worldbank.org/curated/en/1")]


async def test_one_source_down_still_returns_the_other_and_caches():
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "www.ecb.europa.eu":
            return httpx.Response(503)
        return httpx.Response(200, content=json.dumps(WB).encode())

    clock = [0.0]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        feed = Releases(client, clock=lambda: clock[0])
        first = await feed.latest()
        assert first["sources"] == {"ECB": "unavailable", "World Bank": "ok"}
        assert first["items"][0]["source"] == "World Bank"
        await feed.latest()
        assert len(calls) == 2
        clock[0] = 901
        await feed.latest()
        assert len(calls) == 4
