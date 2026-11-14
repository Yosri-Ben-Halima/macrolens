"""Bounded retrieval of dated official World Bank report abstracts, never model URLs."""

import json
import re
from datetime import UTC, date, datetime
from html import unescape
from urllib.parse import urlsplit, urlunsplit

import httpx

ENDPOINT = "https://search.worldbank.org/api/v3/wds"
MAX_BYTES = 131_072


def _plain(value, limit):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())[:limit] if isinstance(value, str) else ""


async def search_publications(query, country, start_year, end_year, *, client=None):
    if not query.strip() or len(query) > 120 or not 1800 <= start_year <= end_year <= date.today().year:
        raise ValueError("Use a short topic and a valid publication-year interval.")
    params = {"format": "json", "qterm": query, "count_exact": country, "rows": 3,
              "fl": "docdt,abstracts,display_title,url", "lang_exact": "English",
              "strdate": f"{start_year}-01-01", "enddate": f"{end_year}-12-31"}
    if client is None:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as owned:
            return await search_publications(query, country, start_year, end_year, client=owned)
    async with client.stream("GET", ENDPOINT, params=params, follow_redirects=False, timeout=8) as response:
        if response.status_code != 200:
            raise ValueError("The official publication search is unavailable; no explanation source was retrieved.")
        raw = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=16_384):
            if len(raw) + len(chunk) > MAX_BYTES:
                raise ValueError("The official publication search exceeded its response limit.")
            raw.extend(chunk)
    payload = json.loads(raw)
    terms = set(re.findall(r"[a-z]{3,}", query.casefold())) - set(re.findall(r"[a-z]{3,}", country.casefold()))
    terms -= {"why", "did", "does", "the", "and", "what", "about", "explain", "happen", "happened"}
    publications = []
    for document in payload.get("documents", {}).values():
        if not isinstance(document, dict):
            continue
        title = _plain(document.get("display_title"), 180)
        abstracts = document.get("abstracts", {})
        abstract = _plain(abstracts.get("cdata!") if isinstance(abstracts, dict) else abstracts, 900)
        try:
            published = date.fromisoformat(document.get("docdt", "")[:10])
            url = urlsplit(document.get("url", ""))
            port = url.port
        except (ValueError, TypeError):
            continue
        if not (start_year <= published.year <= end_year and published <= date.today()
                and url.scheme in ("http", "https") and url.hostname == "documents.worldbank.org"
                and not url.username and not url.password and port in (None, 80, 443)
                and title and abstract and terms and any(term in (title + " " + abstract).casefold() for term in terms)):
            continue
        publications.append({"title": title, "abstract": abstract, "published_at": published.isoformat(),
                             "url": urlunsplit(("https", "documents.worldbank.org", url.path, url.query, "")),
                             "source": "World Bank", "abstract_truncated": len(abstract) == 900})
        if len(publications) == 2:
            break
    return {"kind": "publications", "publications": publications, "country": country,
            "publication_window": [start_year, end_year], "retrieved_at": datetime.now(UTC).isoformat(),
            "limitation": "Report abstracts provide context, not causal identification or a substitute for indicator observations."
            if publications else "No relevant dated English report abstract was found in this window. Do not infer a cause."}
