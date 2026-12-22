import json
from datetime import date

import httpx
import pytest

from packages.data.releases import Releases, is_economic, parse_rss, parse_world_bank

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
    items = parse_rss(ECB, "ECB", "www.ecb.europa.eu", TODAY)
    assert [item["title"] for item in items] == ["ECB selects design"]
    assert items[0]["url"] == "https://www.ecb.europa.eu/press/pr/a.en.html"


def test_ecb_rejects_entity_declarations():
    with pytest.raises(ValueError):
        parse_rss(b'<!DOCTYPE r [<!ENTITY a "x">]><rss/>', "ECB", "www.ecb.europa.eu", TODAY)


def test_world_bank_keeps_publications_only():
    items = parse_world_bank(json.dumps(WB).encode(), TODAY)
    assert [(item["title"], item["url"]) for item in items] == [
        ("Yemen Economic Monitor", "https://documents.worldbank.org/en/publication/documents-reports/documentdetail/1")]


async def test_one_source_down_still_returns_the_other_and_caches():
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host != "search.worldbank.org":
            return httpx.Response(503)
        return httpx.Response(200, content=json.dumps(WB).encode())

    clock = [0.0]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        feed = Releases(client, clock=lambda: clock[0])
        first = await feed.latest()
        assert first["sources"] == {"ECB": "unavailable", "Fed": "unavailable", "BoE": "unavailable", "World Bank": "ok"}
        assert first["items"][0]["source"] == "World Bank"
        await feed.latest()
        assert len(calls) == 4
        clock[0] = 901
        await feed.latest()
        assert len(calls) == 8


async def test_failed_sources_keep_their_last_good_items():
    calls, down = [], set()

    def handler(request):
        calls.append(request.url.host)
        if request.url.host != "search.worldbank.org" or request.url.host in down:
            return httpx.Response(503)
        return httpx.Response(200, content=json.dumps(WB).encode())

    clock = [0.0]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        feed = Releases(client, clock=lambda: clock[0])
        first = await feed.latest()
        down.add("search.worldbank.org")
        clock[0] = 901
        second = await feed.latest()
        assert first["items"] and second["items"] == first["items"]
        assert set(second["sources"].values()) == {"unavailable"}
        # A total outage is still retried by the next visitor.
        await feed.latest()
        assert len(calls) == 12


@pytest.mark.parametrize(("title", "kept"), [
    ("Monetary policy decisions", True),
    ("Bank Rate maintained at 4% - December 2026 Monetary Policy Summary and Minutes", True),
    ("Federal Reserve Board and Federal Open Market Committee release economic projections", True),
    ("Yemen Economic Monitor : At a Crossroads", True),
    ("Port Reform Toolkit", False),
    ("General insurance stress test highlights value of rehearsing crisis response", False),
    ("ECB selects design for new euro banknotes", False),
    ("Monetary Policy Committee dates for 2028", False),
    ("Federal Reserve Board issues enforcement actions with former employee of BancFirst", False),
])
def test_keeps_economic_news_only(title, kept):
    assert is_economic(title) is kept


def test_speeches_are_labelled():
    raw = b"""<rss><channel>
<item><title>Philip R. Lane: The euro area outlook</title><link>https://www.ecb.europa.eu/a.html</link><pubDate>Mon, 14 Dec 2026 10:00:00 +0100</pubDate></item>
<item><title>Monetary policy decisions</title><link>https://www.ecb.europa.eu/b.html</link><pubDate>Mon, 14 Dec 2026 10:00:00 +0100</pubDate></item>
</channel></rss>"""
    assert [item["kind"] for item in parse_rss(raw, "ECB", "www.ecb.europa.eu", TODAY)] == ["Speech", "Press release"]


def test_feed_description_becomes_a_plain_summary():
    raw = b"""<rss><channel><item><title>Monetary policy decisions</title><link>https://www.ecb.europa.eu/p.html</link>
<description>&lt;p&gt;The Governing Council kept the three key  rates unchanged.&lt;/p&gt;</description>
<pubDate>Mon, 14 Dec 2026 14:15:00 +0100</pubDate></item></channel></rss>"""
    [item] = parse_rss(raw, "ECB", "www.ecb.europa.eu", TODAY)
    assert item["summary"] == "The Governing Council kept the three key rates unchanged."
