"""Refresh country coverage from official providers before rebuilding snapshots."""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1] / "packages" / "data"
# Display names that differ from the World Bank name; the code stays the provider's.
LABELS = {"PSE": "Palestine"}
# Economies the product does not cover.
EXCLUDED = {"ISR"}


def sync_countries():
    with httpx.Client(timeout=45, follow_redirects=False) as client:
        wb = client.get("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400})
        wb.raise_for_status()
        metadata, records = wb.json()
        if metadata["pages"] != 1:
            raise ValueError("Country metadata requires pagination; do not publish a partial catalog.")
    countries = []
    for country in records:
        if country["region"]["id"] == "NA" or country["id"] in EXCLUDED:
            continue  # Regional/income aggregates are not countries or economies.
        entry = {"code": country["id"], "label": LABELS.get(country["id"], country["name"]), "iso2": country["iso2Code"],
                 "region": country["region"]["value"].strip(), "income": country["incomeLevel"]["value"].strip()}
        countries.append(entry)
    if len(countries) < 200 or len({c["code"] for c in countries}) != len(countries):
        raise ValueError("Official country catalog is incomplete or contains duplicates.")
    payload = {
        "retrieved_at": datetime.now(UTC).isoformat(),
        "sources": [str(wb.url)],
        "countries": sorted(countries, key=lambda country: country["label"]),
    }
    (ROOT / "countries.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(countries)} World Bank economies")


if __name__ == "__main__":
    sync_countries()
