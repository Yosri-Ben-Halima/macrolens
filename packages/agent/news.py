"""Overview's "Latest releases" feed as agent evidence: each release becomes a quotable, linked fact."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

MAX_ITEMS = 10
_REQUEST = re.compile(r"\bnews\b|headline|latest release|recent release|press release|\breleases?\b|announce|"
                      r"what(?:'s| is| has)? (?:new|happen)|(?:central bank|\bECB\b|\bFed\b|\bBoE\b|World Bank)\b.*\b(?:said|say|publish|latest|recent)",
                      re.IGNORECASE)
DESCRIPTION = ("Get the latest official releases shown on Overview (ECB, Fed, BoE press releases and speeches, "
               "World Bank reports): source, kind, date, title, short summary when the feed has one. Optional source filter. "
               "Use for news summaries; cite each release with its {{F#}} slot, which renders “title” (source, date).")


class LatestReleases(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["ECB", "Fed", "BoE", "World Bank"] | None = None


def requested(message):
    return bool(_REQUEST.search(message))


def facts(feed, source, evidence_id, first_fact):
    """Releases (newest first) as facts plus the compact list the model sees."""
    items = [item for item in feed.get("items", []) if source in (None, item["source"])][:MAX_ITEMS]
    made, shown = {}, []
    for number, item in enumerate(items, start=first_fact):
        day = item["published_at"][:10]
        statement = f"{item['source']} {item['kind'].lower()}, {day}: “{item['title']}”"
        fid = f"F{number}"
        made[fid] = {"kind": "release", "evidence_id": evidence_id, "quote": item["title"], "text": statement,
                     "statement": statement, "display": f"“{item['title']}” ({item['source']}, {day})", "publication_url": item["url"]}
        shown.append({"id": fid, "source": item["source"], "kind": item["kind"], "published_at": day,
                      "title": item["title"], **({"summary": item["summary"]} if item.get("summary") else {})})
    return made, shown
