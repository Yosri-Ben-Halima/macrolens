"""Refresh country coverage from official providers before rebuilding snapshots."""

import csv
import io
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
        ecb = client.get(
            "https://data-api.ecb.europa.eu/service/data/HICP/M..N.000000.4D0.ANR",
            params={"format": "csvdata"},
        )
        ecb.raise_for_status()
    areas = {row["REF_AREA"] for row in csv.DictReader(io.StringIO(ecb.text))}
    countries = []
    for country in records:
        if country["region"]["id"] == "NA" or country["id"] in EXCLUDED:
            continue  # Regional/income aggregates are not countries or economies.
        entry = {"code": country["id"], "label": LABELS.get(country["id"], country["name"]), "iso2": country["iso2Code"]}
        if country["iso2Code"] in areas:
            entry["ecb_code"] = country["iso2Code"]
        countries.append(entry)
    if len(countries) < 200 or len({c["code"] for c in countries}) != len(countries):
        raise ValueError("Official country catalog is incomplete or contains duplicates.")
    payload = {
        "retrieved_at": datetime.now(UTC).isoformat(),
        "sources": [str(wb.url), str(ecb.url)],
        "countries": sorted(countries, key=lambda country: country["label"]),
    }
    (ROOT / "countries.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(countries)} World Bank economies; {sum('ecb_code' in c for c in countries)} ECB HICP countries")


if __name__ == "__main__":
    sync_countries()
