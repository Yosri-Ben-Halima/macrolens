"""Latest official economic releases: central-bank press feeds and World Bank reports, links kept on each source's own site."""

import asyncio
import json
import re
import time
import xml.etree.ElementTree as ElementTree
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlsplit, urlunsplit

import httpx

# name -> (RSS feed, the only host its links may point to)
FEEDS = {
    "ECB": ("https://www.ecb.europa.eu/rss/press.html", "www.ecb.europa.eu"),
    "Fed": ("https://www.federalreserve.gov/feeds/press_all.xml", "www.federalreserve.gov"),
    "BoE": ("https://www.bankofengland.co.uk/rss/news", "www.bankofengland.co.uk"),
}
WORLD_BANK_SEARCH = "https://search.worldbank.org/api/v3/wds"
MAX_BYTES = 262_144
TTL_SECONDS = 900
# World Bank's newest documents are mostly procurement and legal paperwork; keep the publications.
WORLD_BANK_TYPES = {"Report", "Working Paper", "Policy Research Working Paper", "Brief", "Publication", "Book"}
# Feeds mix economic news with admin notices (toolkits, appointments, banknote designs); keep the economic ones.
ECONOMIC = re.compile(r"monetary|interest rate|bank rate|inflation|\bcpi\b|prices|fomc|econom|growth|\bgdp\b|recession|"
                      r"employment|labou?r market|financial stability|outlook|forecast|projections|fiscal|budget|"
                      r"\bdebt\b|stress test|exchange rate|\btrade\b", re.IGNORECASE)
NOT_NEWS = re.compile(r"\bdates\b|appoint|nominat|banknote|enforcement|court of directors|insur|securiti[sz]ation|"
                      r"\bproject\b|taskforce", re.IGNORECASE)
PER_SOURCE = 6


def is_economic(title):
    return bool(ECONOMIC.search(title)) and not NOT_NEWS.search(title)


def _plain(value, limit=200):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())[:limit] if isinstance(value, str) else ""


def _link(value, host):
    """An https link on the source's own host, or None."""
    try:
        url = urlsplit((value or "").strip())
        port = url.port
    except ValueError:
        return None
    if url.scheme not in ("http", "https") or url.hostname != host or url.username or url.password or port not in (None, 80, 443):
        return None
    return urlunsplit(("https", host, re.sub(r"/{2,}", "/", url.path), url.query, ""))


async def _get(client, url, params=None):
    async with client.stream("GET", url, params=params, follow_redirects=False, timeout=8) as response:
        if response.status_code != 200:
            raise ValueError(f"{url} returned {response.status_code}")
        raw = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=16_384):
            raw.extend(chunk)
            if len(raw) > MAX_BYTES:
                raise ValueError(f"{url} exceeded its response limit")
    return bytes(raw)


def parse_rss(raw, source, host, today=None):
    # Entity declarations are the XML bomb vector; a press feed never needs them.
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError(f"{source} feed contained a document type declaration")
    today = today or date.today()
    items = []
    for item in ElementTree.fromstring(raw).iter("item"):
        title = _plain(item.findtext("title"))
        url = _link(item.findtext("link"), host)
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(UTC)
        except (TypeError, ValueError):
            continue
        if title and url and published.date() <= today:
            # Central-bank feeds title speeches and interviews "Speaker: Topic".
            kind = "Interview" if re.match(r"[^:]{3,60}: Interview", title) else "Speech" if re.match(r"[A-Z][\w.' -]{2,40}: ", title) else "Press release"
            summary = _plain(item.findtext("description"), 300)
            items.append({"source": source, "kind": kind, "title": title, "url": url,
                          "published_at": published.isoformat(), **({"summary": summary} if summary and summary != title else {})})
    return items


def parse_world_bank(raw, today=None):
    today = today or date.today()
    items = []
    for document in json.loads(raw).get("documents", {}).values():
        if not isinstance(document, dict) or document.get("docty") not in WORLD_BANK_TYPES:
            continue
        title = _plain(document.get("display_title"))
        url = _link(document.get("url"), "documents.worldbank.org")
        # Link the document page itself; the API's /curated/ address only redirects there.
        url = url and url.replace("/curated/en/", "/en/publication/documents-reports/documentdetail/")
        try:
            published = date.fromisoformat((document.get("docdt") or "")[:10])
        except ValueError:
            continue
        if title and url and published <= today:
            items.append({"source": "World Bank", "kind": document["docty"], "title": title, "url": url,
                          "published_at": datetime(published.year, published.month, published.day, tzinfo=UTC).isoformat()})
    return items


class Releases:
    """Merged feed, cached so every visitor shares one fetch per source every 15 minutes."""

    def __init__(self, client=None, *, clock=time.monotonic):
        self.client, self.clock = client, clock
        self._cache = None
        self._last_good = {}
        self._lock = asyncio.Lock()

    async def _fetch(self, client):
        async def rss(name):
            url, host = FEEDS[name]
            return parse_rss(await _get(client, url), name, host)

        async def world_bank():
            params = {"format": "json", "rows": 25, "fl": "docdt,display_title,url,docty", "sort": "docdt",
                      "order": "desc", "lang_exact": "English", "majdocty_exact": "Publications & Research"}
            return parse_world_bank(await _get(client, WORLD_BANK_SEARCH, params))

        names = (*FEEDS, "World Bank")
        results = await asyncio.gather(*(rss(name) for name in FEEDS), world_bank(), return_exceptions=True)
        sources = {name: "ok" if not isinstance(result, BaseException) else "unavailable"
                   for name, result in zip(names, results, strict=True)}
        # A source that fails keeps its last good items; `sources` still reports it as unavailable.
        self._last_good.update((name, result) for name, result in zip(names, results, strict=True)
                               if not isinstance(result, BaseException))
        # A few per source, so one busy source cannot push the others off the list.
        items = [item for result in self._last_good.values()
                 for item in sorted((item for item in result if is_economic(item["title"])),
                                    key=lambda item: item["published_at"], reverse=True)[:PER_SOURCE]]
        items.sort(key=lambda item: item["published_at"], reverse=True)
        # The World Bank posts a report and its summary separately; show the title once.
        seen = set()
        items = [item for item in items if (key := re.sub(r"\(.*?\)|\W", "", item["title"].lower())) not in seen
                 and not seen.add(key)]
        return {"items": items[:20], "sources": sources, "retrieved_at": datetime.now(UTC).isoformat()}

    async def latest(self):
        async with self._lock:
            if self._cache and self.clock() - self._cache[0] < TTL_SECONDS:
                return self._cache[1]
            if self.client is not None:
                result = await self._fetch(self.client)
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(8, connect=4), headers={"User-Agent": "MacroLens/1.0"}) as client:
                    result = await self._fetch(client)
            # A total outage is not cached, so the next visitor retries.
            if result["items"] and "ok" in result["sources"].values():
                self._cache = (self.clock(), result)
            return result
