"""Regenerate verified public snapshots: uv run python scripts/snapshot_data.py [--only ID ...].

With ``--only``, only the named bundles are fetched again; every other bundle keeps its files and manifest
entry. The manifest gets a new version either way.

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

from packages.data.catalog import ALL_COUNTRIES, INDICATORS  # noqa: E402
from packages.data.coverage import well_covered  # noqa: E402
from packages.data.providers import fetch_oecd, fetch_world_bank  # noqa: E402

OUTPUT = Path(__file__).resolve().parents[1] / "packages" / "data" / "snapshots"
LICENSES = {
    "world_bank": {
        "name": "World Bank datasets: Creative Commons Attribution 4.0, subject to dataset-specific terms",
        "url": "https://datacatalog.worldbank.org/public-licenses",
        "attribution": "World Bank, World Development Indicators; underlying national and international statistical sources, including ILO for modeled unemployment. Retain indicator metadata and source attribution.",
    },
    "oecd": {
        "name": "OECD Terms and Conditions, Data: reuse for any purpose, including commercial, with citation; third-party restrictions may apply",
        "url": "https://www.oecd.org/en/about/terms-conditions.html",
        "attribution": "OECD (2026), OECD Data Explorer (sdmx.oecd.org), dataflow as named in each query (accessed on the retrieval date). Some series are compiled from national statistical offices.",
    },
}


def _write(directory, name, data):
    (directory / name).write_bytes(data)
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def _well_covered(directory, bundles):
    """The Data Foundry "Well covered" preset, recomputed from the annual World Bank bundles on every build."""
    annual = {
        bundle["indicator_id"]: json.loads((directory / bundle["normalized"]["file"]).read_text(encoding="utf-8"))["observations"]
        for bundle in bundles
        if bundle["source"] == "world_bank"
    }
    return well_covered(annual, ALL_COUNTRIES)


async def _fetch(client, indicator):
    if indicator["source"] == "oecd":
        result = await fetch_oecd(client, indicator, indicator["countries"])
        await asyncio.sleep(5)  # OECD answers bursts with HTTP 429.
        return result
    return await fetch_world_bank(client, indicator["source_code"], indicator["countries"])


async def build_snapshots(directory=OUTPUT, only=None):
    directory.mkdir(parents=True, exist_ok=True)
    version = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    manifest = {"version": version, "generated_at": datetime.now(UTC).isoformat(), "bundles": []}
    kept = {}
    if only:
        unknown = set(only) - {indicator["id"] for indicator in INDICATORS}
        if unknown:
            raise SystemExit(f"Unknown indicator ids: {sorted(unknown)}")
        previous = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        kept = {bundle["indicator_id"]: bundle for bundle in previous["bundles"]}
    # Bounded sequential requests avoid bursts against public statistical APIs.
    async with httpx.AsyncClient(follow_redirects=False, timeout=httpx.Timeout(45, connect=7)) as client:
        for indicator in INDICATORS:
            if only and indicator["id"] not in only:
                if indicator["id"] not in kept:
                    raise SystemExit(f"{indicator['id']} has no existing bundle; include it in --only.")
                manifest["bundles"].append(kept[indicator["id"]])
                continue
            result = await _fetch(client, indicator)
            responses = []
            for index, response in enumerate(result.pop("raw_responses"), 1):
                extension = "json" if indicator["source"] == "world_bank" else "csv"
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
    manifest["well_covered"] = _well_covered(directory, manifest["bundles"])
    # Publish manifest last, so partially regenerated bundles fail hash verification.
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1 :] if "--only" in sys.argv else None
    asyncio.run(build_snapshots(only=only))
