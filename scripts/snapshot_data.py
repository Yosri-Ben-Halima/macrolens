"""Regenerate verified public snapshots: uv run python scripts/snapshot_data.py.

Only explicit execution changes snapshots. Original response bytes, exact queries,
retrieval dates, licensing notes and SHA256 hashes are committed together.
"""

import asyncio
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from packages.data.catalog import INDICATORS  # noqa: E402
from packages.data.providers import fetch_ecb, fetch_world_bank  # noqa: E402

OUTPUT = Path(__file__).resolve().parents[1] / "packages" / "data" / "snapshots"
LICENSES = {
    "world_bank": {
        "name": "World Bank datasets: Creative Commons Attribution 4.0, subject to dataset-specific terms",
        "url": "https://datacatalog.worldbank.org/public-licenses",
        "attribution": "World Bank, World Development Indicators; underlying national and international statistical sources, including ILO for modeled unemployment. Retain indicator metadata and source attribution.",
    },
    "ecb": {
        "name": "ECB public statistical information: free reuse subject to attribution and applicable third-party rights",
        "url": "https://www.ecb.europa.eu/services/disclaimer/html/index.en.html",
        "attribution": "European Central Bank Data Portal, HICP; data provider Eurostat (4D0). Reuse is subject to ECB disclaimer and applicable Eurostat terms; no endorsement implied.",
    },
}


def _write(directory, name, data):
    (directory / name).write_bytes(data)
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


async def build_snapshots(directory=OUTPUT):
    directory.mkdir(parents=True, exist_ok=True)
    version = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    manifest = {"version": version, "generated_at": datetime.now(UTC).isoformat(), "bundles": []}
    # Seven bounded sequential requests avoid bursts against public statistical APIs.
    async with httpx.AsyncClient(follow_redirects=False, timeout=httpx.Timeout(45, connect=7)) as client:
        for indicator in INDICATORS:
            if indicator["source"] == "ecb":
                result = await fetch_ecb(client, indicator["countries"])
            else:
                result = await fetch_world_bank(client, indicator["source_code"], indicator["countries"])
            responses = []
            for index, response in enumerate(result.pop("raw_responses"), 1):
                extension = "csv" if indicator["source"] == "ecb" else "json"
                entry = _write(directory, f"{indicator['id']}.raw.{index}.{extension}", response["body"])
                responses.append(
                    {**entry, "query": response["query"], "retrieved_at": response["retrieved_at"]}
                )
            normalized = _write(
                directory,
                f"{indicator['id']}.json",
                json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8"),
            )
            availability = {}
            for row in result["observations"]:
                if row["value"] is None:
                    continue
                bounds = availability.setdefault(row["country"], {"start": row["period"], "end": row["period"]})
                bounds["start"] = min(bounds["start"], row["period"])
                bounds["end"] = max(bounds["end"], row["period"])
            manifest["bundles"].append(
                {
                    "indicator_id": indicator["id"],
                    "source": indicator["source"],
                    "source_code": indicator["source_code"],
                    "retrieved_at": result["retrieved_at"],
                    "responses": responses,
                    "normalized": normalized,
                    "license": LICENSES[indicator["source"]],
                    "countries": indicator["countries"],
                    "availability": availability,
                    "observation_count": len(result["observations"]),
                    "coverage_start": min(r["period"] for r in result["observations"]),
                    "coverage_end": max(r["period"] for r in result["observations"]),
                }
            )
            print(f"{indicator['id']}: {len(result['observations'])} verified observations")
    # Publish manifest last, so partially regenerated bundles fail hash verification.
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    asyncio.run(build_snapshots())
