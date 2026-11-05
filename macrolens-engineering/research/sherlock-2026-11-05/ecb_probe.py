"""Bounded, credential-free ECB feasibility checks; uses only Python's stdlib.

Run: python ecb_probe.py --output ecb-probe-results.json
This is a research probe, not a production adapter or a full history downloader.
"""

import argparse
import csv
import hashlib
import io
import json
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


BASE = "https://data-api.ecb.europa.eu/service/"
MAX_BYTES = 1_000_000
CASES = [
    ("daily_fx_historical", "data/EXR/D.USD.EUR.SP00.A?startPeriod=2025-01-02&endPeriod=2025-01-08&format=csvdata", "text/csv"),
    ("current_hicp_historical", "data/HICP/M.FR+DE.N.000000.4D0.ANR?startPeriod=2025-01&endPeriod=2025-03&format=csvdata", "text/csv"),
    ("current_hicp_recent", "data/HICP/M.FR+DE.N.000000.4D0.ANR?lastNObservations=2&format=csvdata", "text/csv"),
    ("legacy_icp_recent", "data/ICP/M.FR+DE.N.000000.4.ANR?lastNObservations=2&format=csvdata", "text/csv"),
    ("hicp_structure", "datastructure/ECB/ECB_ICP3/1.0?references=none", "application/vnd.sdmx.structure+xml;version=2.1"),
]


def probe(name, path, accept):
    url = BASE + path
    result = {
        "name": name,
        "url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "request_headers": {"Accept": accept, "Origin": "http://localhost:5173"},
        "credentials_sent": False,
    }
    started = time.monotonic()
    try:
        request = urllib.request.Request(url, headers={
            "User-Agent": "MacroLens-feasibility/1.0",
            **result["request_headers"],
        })
        with urllib.request.urlopen(request, timeout=25) as response:
            body = response.read(MAX_BYTES + 1)
            result.update({
                "http_status": response.status,
                "content_type": response.headers.get("Content-Type"),
                "access_control_allow_origin": response.headers.get("Access-Control-Allow-Origin"),
                "bytes": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            })
        if len(body) > MAX_BYTES:
            raise ValueError("Response exceeds one-megabyte research budget")
        text = body.decode("utf-8-sig")
        if accept == "text/csv":
            reader = csv.DictReader(io.StringIO(text, newline=""))
            rows = list(reader)
            result["columns"] = reader.fieldnames
            result["observation_count"] = len(rows)
            result["null_value_count"] = sum(not r.get("OBS_VALUE") for r in rows)
            result["series"] = []
            for key in sorted({r["KEY"] for r in rows}):
                selected = sorted((r for r in rows if r["KEY"] == key), key=lambda r: r["TIME_PERIOD"])
                first = selected[0]
                result["series"].append({
                    "key": key,
                    "frequency": first.get("FREQ"),
                    "reference_area": first.get("REF_AREA"),
                    "unit": first.get("UNIT"),
                    "unit_multiplier": first.get("UNIT_MULT"),
                    "definition": first.get("TITLE_COMPL"),
                    "coverage_start": selected[0]["TIME_PERIOD"],
                    "coverage_end": selected[-1]["TIME_PERIOD"],
                    "observations": [{"period": r["TIME_PERIOD"], "value": float(r["OBS_VALUE"]) if r["OBS_VALUE"] else None, "status": r.get("OBS_STATUS")} for r in selected],
                })
        else:
            root = ET.fromstring(text)
            result["dimensions"] = [
                {"id": n.attrib.get("id"), "position": n.attrib.get("position")}
                for n in root.iter() if n.tag.rsplit("}", 1)[-1] in {"Dimension", "TimeDimension"}
            ]
    except urllib.error.HTTPError as error:
        result.update({"http_status": error.code, "error": str(error)})
    except Exception as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("ecb-probe-results.json"))
    parser.add_argument("--only", choices=[case[0] for case in CASES], help="Rerun one selected check and preserve the first report using --output")
    args = parser.parse_args()
    cases = [case for case in CASES if not args.only or case[0] == args.only]
    results = [probe(*case) for case in cases]
    report = {"scope": f"{len(cases)} bounded read-only requests; no credentials; TLS verification enabled", "results": results}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for result in results:
        print(f"{result['name']}: HTTP {result.get('http_status', 'unknown')}, {result.get('observation_count', 'metadata')} observations, {result.get('error', 'OK')}")
    return int(any(r.get("error") or r.get("http_status") != 200 for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
