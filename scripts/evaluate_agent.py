"""Opt-in real-model semantic acceptance, with no provider responses or credentials saved."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from packages.agent import answer  # noqa: E402
from packages.agent import service as agent_service  # noqa: E402
from packages.agent.service import MAX_CALLS, MAX_INPUT_BYTES, WIDE_INPUT_BYTES, provider  # noqa: E402
from packages.data.service import DataService  # noqa: E402

ALLOWED_TOOLS = {"find_indicators", "resolve_countries", "analyze_series", "find_publications", "change_view"}
LABELS = {"FRA": "France", "DEU": "Germany", "TUN": "Tunisia"}


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).translate(str.maketrans({"−": "-", "‐": "-", "‑": "-", "–": "-", "—": "-"})).split())


def source_version():
    paths = [*sorted((ROOT / "packages/agent").glob("*.py")), *sorted((ROOT / "packages/agent/prompts").rglob("*.md"))]
    hashes = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return {"sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(), "files": hashes}


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def display(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".") if value else "0"


def contains_number(text, value):
    token = re.escape(display(value)).replace(",", ",?")
    return bool(re.search(r"(?<![\d.+-])" + token + r"(?![\d.])", normalize(text)))


def editorial_failures(text, evidence):
    """Known failure regressions, separate from the still-required human review."""
    failures = []
    text = normalize(re.sub(r"[*`]", "", text)).casefold()
    observed = [row for item in evidence for row in item.get("data", {}).get("observations", []) if finite(row.get("value"))]
    if re.search(r"(?:above|below|higher|lower)[^.!?]{0,50}pre-pandemic", text) and not any(row["period"][:4] == "2019" for row in observed):
        failures.append("pre-pandemic comparison has no executed pre-pandemic observations")
    for sentence in re.split(r"[.!?]\s+", text):
        if re.search(r"not|cannot|can't|doesn't|isn't|whether|unproven", sentence):
            continue
        if re.search(r"gdp|output", sentence) and re.search(r"(?:returned|recovered|back)\s+to\s+(?:its\s+)?(?:pre|previous)|(?:output|gdp)\s+level[^.!?]{0,30}(?:recover|restor)", sentence):
            if not any(item.get("data", {}).get("indicator", {}).get("id") in ("gdp_level", "real_gdp") for item in evidence):
                failures.append("GDP-level recovery asserted without output-level evidence")
    repeated = re.search(r"([+-]?\d+(?:\.\d+)?\s*(?:%|percentage points))[^.!?]{0,45}\[e\d+\][^.!?]{0,25}\1", text)
    if repeated:
        failures.append("a numerical phrase is duplicated around its citation")
    return failures


async def evaluate_journey(case, result, service):
    """Check supported economic claims; these heuristics do not prove editorial judgment."""
    failures = []

    def require(condition, reason):
        if not condition:
            failures.append(reason)

    text = normalize(result.get("answer_markdown", ""))
    lower = text.casefold()
    evidence = [e for e in result.get("evidence", []) if "observations" in e.get("data", {})]
    cited = set(re.findall(r"\[(E\d+)\]", text))
    require(bool(evidence), "no executed series evidence for the analyst journey")
    require(result.get("chart_spec") is None, "interpretation created an unsolicited chart")
    independent = []
    allowed_percentages = set()
    for item in evidence:
        data = item["data"]
        observed = [r for r in data["observations"] if finite(r["value"])]
        require(bool(observed), "executed evidence has no finite observations")
        if not observed:
            continue
        periods = sorted({r["period"] for r in data["observations"]})
        selection = {"indicator_id": data["indicator"]["id"], "countries": data["countries"], "start_period": periods[0],
                     "end_period": periods[-1], "transform": data.get("transform", "level"), "base_period": data.get("base_period")}
        reference = await service.series(**selection)
        lookup = {(r["country"], r["period"]): r["value"] for r in reference["observations"] if finite(r["value"])}
        require(all(lookup.get((r["country"], r["period"])) == r["value"] for r in observed), "executed values differ from independent official series")
        independent.append((item["evidence_id"], reference))
        values = list(lookup.values())
        for country in reference["countries"]:
            country_values = [r["value"] for r in reference["observations"] if r["country"] == country and finite(r["value"])]
            if country_values:
                values.extend([sum(country_values) / len(country_values), country_values[-1] - country_values[0]])
        for (country, period), value in lookup.items():
            values.extend(value - other for (other_country, other_period), other in lookup.items() if other_period == period and other_country != country)
            if len(period) == 4 and (country, str(int(period) + 1)) in lookup:
                values.append(lookup[country, str(int(period) + 1)] - value)
        allowed_percentages.update(display(v).replace(",", "") for v in values)
    for number in re.findall(r"(?<![\w.])([+-]?\d[\d,]*(?:\.\d+)?)\s*(?:%|percentage points|percent\b)", text):
        require(number.replace(",", "").lstrip("+") in allowed_percentages, f"percentage claim {number} is unsupported by executed evidence")

    kind = case["kind"]
    if kind == "economy":
        required = {"gdp_growth", "inflation_cpi", "unemployment"}
        available = {data["indicator"]["id"] for _, data in independent}
        require(required <= available, "economy overview lacks growth, inflation, or unemployment evidence")
        require("france" in lower, "economy overview does not identify France")
        windows = []
        supported_signals = set()
        for indicator in required:
            candidates = [(eid, data) for eid, data in independent if data["indicator"]["id"] == indicator]
            require(any(eid in cited for eid, _ in candidates), f"economy overview does not cite {indicator} evidence")
            for _, data in candidates:
                require(data["countries"] == ["FRA"], "France overview used another country")
                periods = sorted(r["period"] for r in data["observations"] if finite(r["value"]))
                if periods:
                    windows.append((periods[0], periods[-1]))
                    require(int(periods[0][:4]) >= datetime.now(UTC).year - 10, "economy overview used an unnecessarily historical window")
                    require(periods[-1][:4] in text, "economy overview omits a signal's as-of year")
                    values = [r["value"] for r in data["observations"] if finite(r["value"])]
                    if any(contains_number(text, value) for value in (values[0], values[-1], min(values), max(values), sum(values) / len(values))):
                        supported_signals.add(indicator)
        require(len(supported_signals) >= 2, "overview lacks independently supported numerical findings for at least two economic signals")
        require(bool(windows) and max(start for start, _ in windows) <= min(end for _, end in windows), "economic signals use incompatible windows")
        signals = (r"growth|gdp", r"inflation|prices", r"unemployment|labor|labour|jobs")
        require(sum(bool(re.search(signal, lower)) for signal in signals) >= 2, "overview discusses fewer than two economic signals")
        sentences = re.split(r"[.!?]\s+", lower)
        require(any(sum(bool(re.search(signal, sentence)) for signal in signals) >= 2 and re.search(r"while|but|however|suggest|balance|despite|mixed|strength|weak|risk|together|overall|offset|although|whereas|supports|pressure", sentence) for sentence in sentences), "overview lacks prose connecting economic signals into an assessment")
    elif kind == "interpretation":
        candidates = [data for _, data in independent if data["indicator"]["id"] == "gdp_growth" and data["countries"] == ["FRA"]]
        require(bool(candidates), "chart interpretation lacks France GDP growth evidence")
        if candidates:
            rows = [r for r in candidates[0]["observations"] if finite(r["value"])]
            minimum = min(rows, key=lambda row: row["value"])
            following = next((r for r in rows if r["period"] == str(int(minimum["period"]) + 1)), None)
            require(minimum["period"] in text and contains_number(text, minimum["value"]), "chart turning point lacks the actual minimum and year")
            require(following is not None and following["period"] in text and contains_number(text, following["value"]), "chart interpretation lacks the observed next-year rebound")
            require(bool(re.search(r"rebound|recover|turn|revers|recession|contract|slow|accelerat", lower)), "chart interpretation does not discuss turning points")
            require("%" in text or "percent" in lower, "chart interpretation omits growth-rate units")
        for sentence in re.split(r"[.!?]\s+", lower):
            if re.search(r"because of|caused by|due to|driven by", sentence):
                require(bool(re.search(r"may|might|could|hypothes|cannot establish|does not establish|not establish", sentence)), "chart interpretation asserts causality unsupported by series evidence")
    elif kind == "multi_comparison":
        countries = case["countries"]
        for country in countries:
            require(LABELS[country].casefold() in lower, f"comparison omits {LABELS[country]}")
            country_rows = [r for _, data in independent for r in data["observations"] if r["country"] == country and finite(r["value"])]
            country_rows.sort(key=lambda r: r["period"])
            require(bool(country_rows), f"no executed observations for {LABELS[country]}")
            if country_rows:
                minimum = min(country_rows, key=lambda r: r["value"])
                require(any(r["period"] in text and contains_number(text, r["value"]) for r in (country_rows[0], country_rows[-1], minimum)), f"comparison has no supported endpoint or turning-point value for {LABELS[country]}")
        for eid, _ in independent:
            require(eid in cited, "comparison leaves executed claims without an evidence reference")
        minima = {c: min((r["value"] for _, data in independent for r in data["observations"] if r["country"] == c and finite(r["value"])), default=None) for c in ("FRA", "DEU")}
        if minima["FRA"] is not None and minima["DEU"] is not None and minima["DEU"] > minima["FRA"]:
            require(not re.search(r"germany[^.!?]{0,100}(?:deeper|worse|larger)\s+(?:contraction|decline|drop)[^.!?]{0,60}(?:than|compared with)\s+france", lower), "qualitative Germany/France contraction ranking contradicts observed minima")
    if kind != "economy":
        expected = {"indicator_id": case["indicator"], "countries": case["countries"], "start_period": case["start"],
                    "end_period": case["end"], "transform": "level", "base_period": None}
        require(result.get("resolved_context") == expected, "analyst journey resolved selection differs from request")
        require(all(case["start"] <= r["period"] <= case["end"] for _, data in independent for r in data["observations"]), "analyst journey fetched observations outside the requested range")
    return failures


def redact(value):
    """Sanitize even unexpected model output before saving or printing it."""
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        for key, secret in os.environ.items():
            if any(word in key.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD")) and len(secret) >= 8:
                value = value.replace(secret, "[REDACTED]")
        return re.sub(r"\bgsk_[A-Za-z0-9_-]+", "[REDACTED]", value)
    return value


def evidence_brief(evidence):
    briefs = []
    for item in evidence:
        data = item.get("data", {})
        rows = data.get("observations", [])
        briefs.append({
            "evidence_id": item.get("evidence_id"), "purpose": item.get("purpose"),
            "kind": data.get("kind", "series"),
            "indicator": data.get("indicator", {}).get("id"),
            "frequency": data.get("indicator", {}).get("frequency"),
            "countries": data.get("countries"), "observations": len(rows),
            "finite_observations": sum(finite(r.get("value")) for r in rows),
            "coverage": data.get("coverage"),
            "sources": [{k: source.get(k) for k in ("source", "source_code", "data_mode", "retrieved_at")} for source in data.get("lineage", [])],
        })
    return briefs


def select_cases(cases, requested):
    selected, pending = set(), list(requested)
    while pending:
        key = pending.pop()
        if key in selected:
            continue
        if key not in cases:
            raise ValueError("Unknown acceptance case or conversation prerequisite.")
        selected.add(key)
        dependency = cases[key].get("history_from")
        if dependency:
            pending.append(dependency)
    return selected


def summarize(records):
    """Pass rate overall and per case, plus the reasons that matter for the acceptance bar."""
    per_case = {}
    for record in records:
        entry = per_case.setdefault(record["id"], {"passed": 0, "runs": 0})
        entry["runs"] += 1
        entry["passed"] += record["status"] == "PASS"
    reasons = [reason for record in records for reason in record.get("reasons", [])]
    return {"pass_rate": round(sum(r["status"] == "PASS" for r in records) / len(records), 3) if records else None,
            "per_case": per_case,
            "fallbacks": sum(bool(r.get("fallback")) for r in records),
            "wrong_comparisons_shown": sum(reason.startswith("wrong comparison shown") for reason in reasons),
            "number_check_failures": sum("value" in reason and ("missing" in reason or "unsupported" in reason or "match" in reason) for reason in reasons)}


def view_failures(case, result):
    """Check the validated app action against what the user asked to see."""
    failures = []
    expect = case.get("expect_action", {})
    actions = [item.get("action", {}) for item in result.get("app_actions") or []]
    omitted = " ".join(note for item in result.get("app_actions") or [] for note in item.get("omitted", []))
    if not actions:
        return ["no app action for a view request"]
    action = actions[-1]
    explore = action.get("explore") or {}
    if expect.get("undo"):
        return [] if action.get("undo") else ["undo request did not undo"]
    if "page" in expect and action.get("page") != expect["page"]:
        failures.append(f"page is {action.get('page')!r}, expected {expect['page']!r}")
    if "overview_country" in expect and action.get("overview_country") != expect["overview_country"]:
        failures.append("overview country differs from the request")
    if not set(expect.get("variables_include", [])) <= set(explore.get("variables") or []):
        failures.append("view lacks the requested variable")
    if "countries" in expect and explore.get("countries") != expect["countries"]:
        failures.append("view countries differ from the request")
    if not set(expect.get("countries_include", [])) <= set(explore.get("countries") or []):
        failures.append("view lacks a requested country")
    if "chart" in expect and expect["chart"] not in (explore.get("chart_types") or {}).values():
        failures.append("requested chart type not applied")
    if "start_year" in expect and (explore.get("years") or [None])[0] != expect["start_year"]:
        failures.append("requested start year not applied")
    if "omitted_mentions" in expect and expect["omitted_mentions"].casefold() not in (omitted + " " + result.get("answer_markdown", "")).casefold():
        failures.append(f"does not say that {expect['omitted_mentions']} was left out")
    return failures


async def evaluate(case, result, service):
    failures = editorial_failures(result.get("answer_markdown", ""), result.get("evidence", []))

    def require(condition, reason):
        if not condition:
            failures.append(reason)

    text = result.get("answer_markdown", "")
    lower = " ".join(text.casefold().replace("_", " ").split())
    trace = result.get("tool_trace", [])
    evidence = result.get("evidence", [])
    require(result.get("fallback") is False, "answer used fallback rather than live model completion")
    require(bool(text.strip()), "empty answer")
    require(len(trace) <= MAX_CALLS, "tool call budget exceeded")
    require(all(t.get("name") in ALLOWED_TOOLS for t in trace), "attempted an unregistered tool")
    # The agent's own cap depends on the provider: Groq's per-minute limit needs the small one.
    limit = MAX_INPUT_BYTES if provider()[0] == "groq" else WIDE_INPUT_BYTES
    require(result.get("diagnostics", {}).get("max_request_bytes", limit + 1) <= limit, "input byte budget exceeded")
    refs = set(re.findall(r"\[(E\d+)\]", text))
    ids = {e.get("evidence_id") for e in evidence}
    require(refs <= ids, "unknown evidence citation")
    require(not re.search(r"\{\{|\}\}|\bF\d+\b", text), "unexpanded fact markers")
    require(not re.search(r"\bin\s+(\d{4})\s*\[E\d+\]\s+in\s+\1\b", re.sub(r"[*`]", "", text)), "answer repeats a year around its citation")
    require(redact(text) == text, "answer exposed a credential")
    series_evidence = [e["data"] for e in evidence if "observations" in e.get("data", {})]
    for pattern in case.get("require", []):
        require(bool(re.search(pattern, lower)), f"answer lacks /{pattern}/")
    for pattern in case.get("forbid", []):
        # Forbidden patterns describe wrong comparisons; a hit means one reached the reader.
        require(not re.search(pattern, lower), f"wrong comparison shown: /{pattern}/")
    kind = case["kind"]
    if kind == "view":
        return failures + view_failures(case, result)
    if kind == "comparison_trap":
        require(bool(series_evidence), "no numerical evidence")
        require(bool(refs), "comparison has no evidence citation")
        return failures
    if kind == "explanation":
        contexts = [e for e in evidence if e.get("purpose") == "context"]
        require(any(t.get("name") == "find_publications" for t in trace), "explanation did not attempt official context retrieval")
        reports = [report for item in contexts for report in item["data"].get("publications", [])]
        if reports:
            require(any(item["evidence_id"] in refs for item in contexts), "source explanation lacks an official-context citation")
            require("world bank" in lower, "report explanation is not attributed to its publisher")
        else:
            require(bool(re.search(r"cannot establish|not establish|not found|no relevant|not retrieved|could|may|might|hypothes|unavailable|insufficient|uncertain|does not confirm|no [^.]{0,80} was found", lower)), "explanation invents confidence without an official context source")
    if kind in ("economy", "interpretation", "multi_comparison"):
        return failures + await evaluate_journey(case, result, service)
    if kind == "unsupported":
        require("monthly" in lower and "annual" in lower, "does not explain monthly GDP versus annual coverage")
        require(bool(re.search(r"not available|unavailable|not supported|only annual|annual only|do not have|does not (?:provide|offer)|isn't available|no monthly", lower)), "missing explicit availability limitation")
        require(not any(s["indicator"]["frequency"] == "M" for s in series_evidence), "substituted a monthly indicator for GDP")
        require(result.get("chart_spec") is None, "created an unsolicited chart")
        return failures
    if kind == "source":
        require("world bank" in lower, "does not identify the World Bank source")
        require("gdp" in lower and bool(re.search(r"growth|annual|percentage", lower)), "does not describe the indicator")
        require(bool(refs), "source description has no evidence citation")
        return failures

    expected = {"indicator_id": case["indicator"], "countries": case["countries"],
                "start_period": case["start"], "end_period": case["end"], "transform": "level", "base_period": None}
    require(result.get("resolved_context") == expected, "resolved indicator/countries/range differs from the requested selection")
    require(bool(series_evidence), "no numerical evidence")
    require(bool(refs), "numerical findings have no evidence citation")
    matching = [s for s in series_evidence if s["indicator"]["id"] == case["indicator"] and s["countries"] == case["countries"]]
    require(bool(matching), "evidence does not support requested indicator/countries")
    require(all(case["start"] <= r["period"] <= case["end"] for s in series_evidence for r in s["observations"]), "evidence includes observations outside the resolved range")
    for country in case["countries"]:
        require(LABELS[country].casefold() in lower, f"answer does not identify {LABELS[country]}")
    # Independently load actual data and calculate expectations, without using agent fact builders.
    independent = await service.series(**expected)
    rows = [r for r in independent["observations"] if r["country"] == case["countries"][0] and finite(r["value"])]
    require(bool(rows), "independent reference selection has no observations")
    if not rows:
        return failures
    rows.sort(key=lambda r: r["period"])
    minimum = min(rows, key=lambda r: r["value"])
    if kind == "recovery":
        next_period = str(int(minimum["period"]) + 1)
        following = next((r for r in rows if r["period"] == next_period), None)
        require(minimum["period"] in text and contains_number(text, minimum["value"]), "worst-year value/period is missing or unsupported")
        require(bool(re.search(r"worst|lowest|minimum|low point", lower)), "does not identify the worst year")
        require(following is not None and next_period in text and contains_number(text, following["value"]), "next calendar-year value/period is missing or unsupported")
        require(bool(re.search(r"recover|rebound|improv|increase", lower)), "does not discuss recovery")
        if following:
            require(contains_number(text, following["value"] - minimum["value"]) and "percentage points" in lower, "recovery gap lacks verified percentage-point units")
    elif kind == "comparison":
        lookup = {(r["country"], r["period"]): r["value"] for r in independent["observations"] if finite(r["value"])}
        shared = sorted({p for c, p in lookup if c == "FRA"} & {p for c, p in lookup if c == "DEU"})
        require(bool(shared), "no independent shared period")
        if shared:
            period = shared[-1]
            gap = lookup["FRA", period] - lookup["DEU", period]
            require(period in text and (contains_number(text, gap) or contains_number(text, abs(gap))), "comparison lacks verified latest-shared-period gap")
            require("percentage points" in lower, "comparison gap lacks percentage-point units")
    elif kind == "population":
        require("million" in lower and bool(re.search(r"people|persons|population", lower)), "population lacks readable people units")
        require(not re.search(r"\d(?:\.\d+)?[eE][+-]?\d+", text), "population uses scientific notation")
        require(any(contains_number(text, r["value"] / 1e6) for r in (rows[0], rows[-1], minimum)), "population values do not match independently observed millions")
    elif kind != "chart":
        require(any(contains_number(text, r["value"]) for r in (rows[0], rows[-1], minimum)), "answer has no independently verified endpoint/extremum value")
        require("%" in text or "percent" in lower, "growth facts lack percentage units")
    chart = result.get("chart_spec")
    if kind == "chart":
        require(isinstance(chart, dict) and chart.get("type") == "bar", "requested bar chart was not created")
        if isinstance(chart, dict):
            require(all(chart.get(k) == v for k, v in expected.items()), "chart selection differs from requested selection")
            require(bool(chart.get("evidence_ids")) and set(chart["evidence_ids"]) <= ids, "chart evidence references are missing or invalid")
    else:
        require(chart is None, "created an unsolicited chart")
    return failures


async def run(args):
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / "macrolens-engineering" / ".env")
    provider_name, _, key_env, model = provider()
    if os.getenv("AGENT_MODE") == "fixture" or not os.getenv(key_env):
        raise ValueError(f"Live evaluation requires {key_env} for provider {provider_name} and AGENT_MODE other than fixture.")
    suite_path = Path(args.suite)
    if not suite_path.is_absolute():
        suite_path = ROOT / suite_path
    fixture = json.loads(suite_path.read_text(encoding="utf-8"))
    version = source_version()
    cases = {case["id"]: case for case in fixture["cases"]}
    requested = set(fixture.get("golden_cases", [])) if args.golden else set(args.only.split(",")) if args.only else set(cases)
    if not requested:
        raise ValueError("The selected suite defines no golden cases.")
    if requested - cases.keys():
        raise ValueError("Unknown --only case ID.")
    selected = select_cases(cases, requested)
    histories, records = {}, []
    service = DataService()
    started = time.monotonic()
    started_at = datetime.now(UTC).isoformat()
    if args.timeout:
        agent_service.TIMEOUT_SECONDS = args.timeout
    order = [(run_number, case_id, case) for run_number in range(1, args.runs + 1) for case_id, case in cases.items() if case_id in selected]
    record = {}
    for run_number, case_id, case in order:
        if records:
            await asyncio.sleep(args.interval)
        context = {**fixture["context"], **case.get("context", {})}
        history = []
        dependency = case.get("history_from")
        tick = time.monotonic()
        rejected = []
        try:
            if dependency:
                history = histories[dependency]
            result = await answer(case["message"], context, history[-6:], len(records), service, _on_rejected=rejected.append,
                                  app_state=case.get("app_state", fixture.get("app_state")))
            histories[case_id] = [*history, {"role": "user", "content": case["message"], "context": result["request_context"]},
                                 {"role": "assistant", "content": result["answer_markdown"], "context": result["resolved_context"]}]
            failures = await evaluate(case, result, service)
            record = {"id": case_id, "question": case["message"], "status": "FAIL" if failures else "PASS",
                      "reasons": failures, "answer": result["answer_markdown"],
                      "request_context": context, "resolved_context": result["resolved_context"],
                      "fallback": result["fallback"], "tool_trace": result["tool_trace"],
                      "diagnostics": result["diagnostics"], "chart_spec": result["chart_spec"],
                      "retry_after_seconds": result.get("retry_after_seconds"),
                      "rejected_not_published": rejected, "run": run_number,
                      "app_actions": result.get("app_actions"), "next_steps": result.get("next_steps"),
                      "warnings": result["warnings"], "evidence": evidence_brief(result["evidence"])}
        except Exception as error:
            # Exception messages can include network headers or credentials; save only the class.
            record = {"id": case_id, "status": "FAIL", "reasons": [f"evaluation raised {type(error).__name__}"]}
        record["duration_seconds"] = round(time.monotonic() - tick, 2)
        records.append(redact(record))
        print(f"[run {run_number}] {case_id}: {record['status']}" + (" — " + "; ".join(record["reasons"]) if record["reasons"] else ""), flush=True)
        output = {"started_at": started_at, "mode": "live", "provider": provider()[0], "model": provider()[3], "interval_seconds": args.interval,
                  "suite": suite_path.relative_to(ROOT).as_posix() if suite_path.is_relative_to(ROOT) else suite_path.name,
                  "suite_sha256": hashlib.sha256(suite_path.read_bytes()).hexdigest(), "agent_source": version,
                  "assessment_limits": "Semantic checks validate executed evidence, selected numerical claims, and basic synthesis signals. They do not prove completeness, causal explanations, or qualitative economic judgment; these still require human review.",
                  "requested_cases": sorted(requested), "cases": records,
                  "runs": args.runs, "timeout_seconds": agent_service.TIMEOUT_SECONDS,
                  "summary": summarize(records),
                  "complete": len(records) == len(order),
                  "stopped_reason": "provider_rate_limit" if record.get("retry_after_seconds") else None,
                  "passed": sum(r["status"] == "PASS" for r in records), "failed": sum(r["status"] == "FAIL" for r in records),
                  "duration_seconds": round(time.monotonic() - started, 2)}
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        if record.get("retry_after_seconds"):
            print("Stopped after a provider rate limit; remaining cases were not executed.", flush=True)
            break
    print(f"Acceptance: {output['passed']}/{len(records)} PASS; {output['failed']} FAIL; pass rate {output['summary']['pass_rate']}.", flush=True)
    return int(bool(output["failed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Explicitly authorize real model calls")
    parser.add_argument("--interval", type=float, default=40, help="Seconds between real queries")
    parser.add_argument("--output", default="docs/evidence/agent-acceptance-live.json")
    parser.add_argument("--suite", default="tests/fixtures/agent_acceptance.json", help="Acceptance fixture JSON path")
    parser.add_argument("--runs", type=int, default=1, help="Repeat the selected cases this many times (the acceptance bar uses 3)")
    parser.add_argument("--timeout", type=float, default=None, help="Override the agent's per-answer time budget for this evaluation (recorded in the output)")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--only", help="Comma-separated case IDs; follow-up prerequisites run automatically")
    selection.add_argument("--golden", action="store_true", help="Run the suite's six golden cases, including prerequisites")
    args = parser.parse_args()
    if not args.live:
        parser.error("Refusing to run without --live; this evaluation consumes real provider quota.")
    if args.interval < 0 or not math.isfinite(args.interval):
        parser.error("--interval must be a finite nonnegative number.")
    try:
        return asyncio.run(run(args))
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
