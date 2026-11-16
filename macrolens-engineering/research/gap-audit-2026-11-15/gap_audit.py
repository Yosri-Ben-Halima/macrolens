"""Audit missing values in the committed snapshots for every catalog indicator and country.

Run from the repository root (the hyphenated folder is not importable, so put the root on the path):
``PYTHONPATH=. uv run python macrolens-engineering/research/gap-audit-2026-11-15/gap_audit.py``.
Reads only local snapshot files and writes ``gap-audit.json`` next to this script.
"""

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from packages.data.catalog import ALL_COUNTRIES, INDICATORS
from packages.data.missingness import Frequency, RawObservation, assess_missingness, parse_period
from packages.data.service import SNAPSHOT_DIRECTORY, _read_snapshots


def runs(periods, frequency):
    """Lengths of consecutive runs in a sorted list of periods."""
    lengths, previous = [], None
    for period in periods:
        index = parse_period(period, frequency)
        if previous is not None and index == previous + 1:
            lengths[-1] += 1
        else:
            lengths.append(1)
        previous = index
    return lengths


def audit():
    bundles, version = _read_snapshots(SNAPSHOT_DIRECTORY)
    report = {"generated_at": datetime.now(UTC).isoformat(), "snapshot_version": version, "indicators": {}}
    for indicator in INDICATORS:
        frequency = Frequency(indicator["frequency"])
        payload = bundles.get(indicator["id"])
        if payload is None:
            report["indicators"][indicator["id"]] = {"error": "no verified snapshot"}
            continue
        by_country = {}
        for row in payload["observations"]:
            by_country.setdefault(row["country"], {})[row["period"]] = row
        series = {}
        for country in indicator["countries"]:
            rows = by_country.get(country)
            if not rows:
                series[country] = {
                    "first": None,
                    "latest": None,
                    "observed": 0,
                    "reasons": {"absent_from_source": 1},
                }
                continue
            periods = sorted(rows, key=lambda p: parse_period(p, frequency))
            assessed = assess_missingness(
                [RawObservation(p, r["value"], r.get("status")) for p, r in rows.items()],
                frequency,
                periods[0],
                periods[-1],
            )
            observed = [a.period for a in assessed if a.value is not None]
            interior = [a.period for a in assessed if a.missing_reason == "interior_gap"]
            series[country] = {
                "first": observed[0] if observed else None,
                "latest": observed[-1] if observed else None,
                "observed": len(observed),
                "reasons": dict(Counter(str(a.missing_reason) for a in assessed if a.missing_reason)),
                "interior_runs": runs(interior, frequency),
            }
        with_data = {c: s for c, s in series.items() if s["observed"]}
        interior_runs = [length for s in with_data.values() for length in s.get("interior_runs", [])]
        report["indicators"][indicator["id"]] = {
            "frequency": frequency.value,
            "kind": indicator["kind"],
            "countries_in_catalog": len(indicator["countries"]),
            "countries_with_data": len(with_data),
            "countries_without_data": sorted(set(indicator["countries"]) - set(with_data)),
            "first_period_distribution": dict(
                sorted(Counter(s["first"] for s in with_data.values()).items())
            ),
            "latest_period_distribution": dict(
                sorted(Counter(s["latest"] for s in with_data.values()).items())
            ),
            "series_with_interior_gaps": sum(bool(s.get("interior_runs")) for s in with_data.values()),
            "interior_missing_values": sum(interior_runs),
            "interior_gap_run_lengths": dict(sorted(Counter(interior_runs).items())),
            "series": series,
        }
    return report


if __name__ == "__main__":
    out = Path(__file__).with_name("gap-audit.json")
    result = audit()
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for name, item in result["indicators"].items():
        if "error" in item:
            print(name, item["error"])
            continue
        print(
            f"{name:18} {item['frequency']} with_data={item['countries_with_data']}/{item['countries_in_catalog']}"
            f" interior_series={item['series_with_interior_gaps']} interior_values={item['interior_missing_values']}"
            f" runs={item['interior_gap_run_lengths']}"
        )
        print("   latest:", item["latest_period_distribution"])
        print("   first :", item["first_period_distribution"])
    print("countries in catalog:", len(ALL_COUNTRIES))
