"""Bounded, read-only feasibility probe; run with Python 3.12+ (stdlib only)."""

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE = "https://api.worldbank.org/v2"
COUNTRIES = ["FRA", "DEU", "USA", "GBR", "TUN"]
CATALOG = Path(__file__).resolve().parents[2] / "specs" / "indicator-catalog.json"
MAX_BYTES = 2_000_000


def fetch(url):
    started = time.monotonic()
    result = {"url": url, "requested_at": datetime.now(timezone.utc).isoformat()}
    try:
        request = Request(url, headers={"Accept": "application/json"})
        with urlopen(request, timeout=25) as response:
            body = response.read(MAX_BYTES + 1)
            result.update(status=response.status, content_type=response.headers.get("Content-Type"))
        if len(body) > MAX_BYTES:
            raise ValueError("Response exceeded bounded probe size")
        result.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        data = json.loads(body)
        if not isinstance(data, list) or len(data) != 2 or not isinstance(data[0], dict):
            raise ValueError("Expected [pagination metadata, rows], received another API envelope")
        if not isinstance(data[1], list):
            raise ValueError("API returned no row array")
        result.update(metadata=data[0], rows=data[1])
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as error:
        if isinstance(error, HTTPError):
            result["status"] = error.code
        result["error"] = str(error)
    result["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return result


def probe_indicator(item):
    name, spec = item
    url = f"{BASE}/country/{';'.join(COUNTRIES)}/indicator/{spec['code']}?format=json&date=2015:2025&per_page=1000"
    response = fetch(url)
    rows = response.pop("rows", [])
    response.update(indicator_id=name, provider_code=spec["code"], declared_frequency=spec["frequency"])
    response["countries"] = {}
    identities = [(row["countryiso3code"], row["date"]) for row in rows]
    response["duplicate_observations"] = len(identities) - len(set(identities))
    response["all_rows_match_indicator"] = bool(rows) and all(row["indicator"]["id"] == spec["code"] for row in rows)
    response["all_periods_annual"] = bool(rows) and all(len(row["date"]) == 4 and row["date"].isdigit() for row in rows)
    response["all_requested_rows_received"] = bool(rows) and response.get("metadata", {}).get("total") == len(rows)
    for country in COUNTRIES:
        selected = [row for row in rows if row["countryiso3code"] == country]
        finite = sorted((row for row in selected if row["value"] is not None), key=lambda row: row["date"])
        response["countries"][country] = {
            "returned": len(selected), "non_null": len(finite),
            "missing_periods": sorted(row["date"] for row in selected if row["value"] is None),
            "first_non_null_period": finite[0]["date"] if finite else None,
            "latest_observation": {key: finite[-1][key] for key in ["date", "value", "unit", "obs_status", "decimal"]} if finite else None,
        }
    return response


def main():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=3) as pool:
        indicators = list(pool.map(probe_indicator, catalog["world_bank"].items()))
    countries = fetch(f"{BASE}/country/{';'.join(COUNTRIES)}?format=json&per_page=20")
    countries["countries"] = [{key: row[key] for key in ["id", "iso2Code", "name"]} for row in countries.pop("rows", [])]
    pagination = []
    for page in [1, 2]:
        response = fetch(f"{BASE}/country/FRA/indicator/SP.POP.TOTL?format=json&date=2020:2024&per_page=2&page={page}")
        response["periods"] = [row["date"] for row in response.pop("rows", [])]
        pagination.append(response)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Six catalog indicators, five countries, 2015-2025; no credentials, no retries, three concurrent indicator requests maximum",
        "limitations": ["Single run is not a service-level or latency guarantee", "Series outside the selected window were not tested", "Provider lastupdated is not the observation period", "This is an exploratory probe, not a production adapter or verified snapshot manifest"],
        "indicators": indicators, "country_metadata": countries, "pagination": pagination,
    }
    target = Path(__file__).with_name("wb-live-results.json")
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(target), "indicator_statuses": {row["indicator_id"]: row.get("status", row.get("error")) for row in indicators}, "covered_country_series": sum(sum(country["non_null"] > 0 for country in row["countries"].values()) for row in indicators), "country_status": countries.get("status"), "pagination_statuses": [row.get("status") for row in pagination]}))
    return int(any(row.get("error") for row in [*indicators, countries, *pagination]))


if __name__ == "__main__":
    raise SystemExit(main())
