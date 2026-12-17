"""Latest official releases: ECB press releases and World Bank reports, links kept on each source's own site."""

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

ECB_FEED = "https://www.ecb.europa.eu/rss/press.html"
WORLD_BANK_SEARCH = "https://search.worldbank.org/api/v3/wds"
MAX_BYTES = 262_144
TTL_SECONDS = 900
# World Bank's newest documents are mostly procurement and legal paperwork; keep the publications.
WORLD_BANK_TYPES = {"Report", "Working Paper", "Policy Research Working Paper", "Brief", "Publication", "Book"}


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


def parse_ecb(raw, today=None):
    # Entity declarations are the XML bomb vector; a press feed never needs them.
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("ECB feed contained a document type declaration")
    today = today or date.today()
    items = []
    for item in ElementTree.fromstring(raw).iter("item"):
        title = _plain(item.findtext("title"))
        url = _link(item.findtext("link"), "www.ecb.europa.eu")
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(UTC)
        except (TypeError, ValueError):
            continue
        if title and url and published.date() <= today:
            items.append({"source": "ECB", "kind": "Press release", "title": title, "url": url,
                          "published_at": published.isoformat()})
    return items


def parse_world_bank(raw, today=None):
    today = today or date.today()
    items = []
    for document in json.loads(raw).get("documents", {}).values():
        if not isinstance(document, dict) or document.get("docty") not in WORLD_BANK_TYPES:
            continue
        title = _plain(document.get("display_title"))
        url = _link(document.get("url"), "documents.worldbank.org")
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
        self._lock = asyncio.Lock()

    async def _fetch(self, client):
        async def ecb():
            return parse_ecb(await _get(client, ECB_FEED))

        async def world_bank():
            params = {"format": "json", "rows": 25, "fl": "docdt,display_title,url,docty", "sort": "docdt",
                      "order": "desc", "lang_exact": "English", "majdocty_exact": "Publications & Research"}
            return parse_world_bank(await _get(client, WORLD_BANK_SEARCH, params))

        results = await asyncio.gather(ecb(), world_bank(), return_exceptions=True)
        sources = {name: "ok" if not isinstance(result, BaseException) else "unavailable"
                   for name, result in zip(("ECB", "World Bank"), results, strict=True)}
        # Ten per source, so World Bank's daily volume cannot push ECB releases off the list.
        items = [item for result in results if not isinstance(result, BaseException)
                 for item in sorted(result, key=lambda item: item["published_at"], reverse=True)[:10]]
        items.sort(key=lambda item: item["published_at"], reverse=True)
        return {"items": items[:20], "sources": sources, "retrieved_at": datetime.now(UTC).isoformat()}

    async def latest(self):
        async with self._lock:
            if self._cache and self.clock() - self._cache[0] < TTL_SECONDS:
                return self._cache[1]
            if self.client is not None:
                result = await self._fetch(self.client)
            else:
                async with httpx.AsyncClient(timeout=httpx.Timeout(8, connect=4)) as client:
                    result = await self._fetch(client)
            # A total outage is not cached, so the next visitor retries.
            if result["items"]:
                self._cache = (self.clock(), result)
            return result
