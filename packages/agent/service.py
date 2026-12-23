"""A bounded read-only analyst: compact tools, verified facts, and streamed prose."""

import asyncio
import copy
import json
import logging
import os
import re
import time
import uuid
from contextlib import suppress
from datetime import date
from math import ceil, isfinite
from pathlib import Path
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError, model_validator

from packages import telemetry
from packages.agent import actions as app_actions
from packages.agent import charts, news
from packages.agent import claims as comparisons
from packages.agent import next_steps as suggestions
from packages.agent.facts import build_facts, level_facts
from packages.agent.narrative import (
    complete_sections,
    proposed_next_steps,
    public_arguments,
    validate_complete,
    without_named_terms,
)
from packages.agent.narrative import render as render_section
from packages.agent.narrative import schema as narrative_schema
from packages.agent.publications import search_publications
from packages.data.catalog import ALL_COUNTRIES
from packages.data.periods import ANY_PERIOD, conform, year_bound
from packages.data.periods import matches as period_matches

# Some models (Claude, for example) call one tool per round; the round limit leaves room for every allowed call
# up to the call cap, plus the answer. MAX_CALLS and the time budget still bound the work.
MAX_ROUNDS = 6
MAX_CALLS = 6
TIMEOUT_SECONDS = 30
# Decided in "Set the retry and fallback policy": waiting for a retry may not push the answer past 20 s.
RETRY_BUDGET_SECONDS = 20
# Enough history for models that call one tool per round; the byte ceiling bounds token input.
MAX_INPUT_BYTES = 40000
# Some reasoning models spend over 2K tokens before answering.
MAX_OUTPUT_TOKENS = 8000
_MODEL_SLOTS = asyncio.Semaphore(2)
# OpenRouter's OpenAI-compatible chat endpoint; AGENT_MODEL overrides the default model.
# The default is Nemotron 3 Ultra on OpenRouter's paid endpoint, chosen in the v2 model race
# (docs/evidence/race-v2-2026-11-15.md): free endpoints were too unreliable for a live demo.
_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
_DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"


def provider():
    """Return (name, endpoint, key environment variable, model)."""
    return "openrouter", _ENDPOINT, "OPENROUTER_API_KEY", os.getenv("AGENT_MODEL") or _DEFAULT_MODEL
_PROMPTS = Path(__file__).with_name("prompts")
_PERIOD = ANY_PERIOD


class _Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="before")
    @classmethod
    def _years_as_text(cls, data):
        # Models often send years as numbers (2010); periods are text ("2010").
        if isinstance(data, dict):
            return {key: str(value) if key in ("start_period", "end_period", "base_period") and type(value) is int else value
                    for key, value in data.items()}
        return data


class Selection(_Arguments):
    indicator_id: StrictStr
    country_codes: list[StrictStr] = Field(min_length=1, max_length=len(ALL_COUNTRIES))
    start_period: StrictStr | None = None
    end_period: StrictStr | None = None
    transform: Literal["level", "yoy", "pct_change", "index_100"] = "level"
    base_period: StrictStr | None = None


class Discovery(_Arguments):
    query: StrictStr = Field(default="", max_length=120)


class Analyze(_Arguments):
    indicator_id: StrictStr
    country_codes: list[StrictStr] | None = Field(default=None, min_length=1, max_length=len(ALL_COUNTRIES))
    start_period: StrictStr | None = None
    end_period: StrictStr | None = None
    transform: Literal["level", "yoy", "pct_change", "index_100"] | None = None
    base_period: StrictStr | None = None
    chart_type: Literal["line", "bar"] | None = None


class Publications(_Arguments):
    query: StrictStr = Field(min_length=1, max_length=120)
    country_code: StrictStr | None = None


_TOOLS = {"find_indicators": Discovery, "resolve_countries": Discovery, "analyze_series": Analyze,
          "find_publications": Publications, "change_view": app_actions.ChangeView,
          "make_chart": charts.MakeChart, "latest_releases": news.LatestReleases}
_DESCRIPTIONS = {
    "change_view": app_actions.DESCRIPTION,
    "make_chart": charts.DESCRIPTION,
    "latest_releases": news.DESCRIPTION,
    "find_indicators": "Discover indicator definitions, sources, units, frequencies and coverage.",
    "resolve_countries": "Resolve names or aliases to up to ten registered ISO3 country codes.",
    "analyze_series": "Get verified observations, trend/recovery and shared-period gaps. Omitted fields inherit resolved scope. chart_type creates a chart only when explicitly requested.",
    "find_publications": "Find dated World Bank context abstracts. Query a short topic; choose one country_code (defaults to resolved single country). Publication years inherit resolved window. Empty results establish no cause.",
}


def capabilities():
    name, _, key_env, model = provider()
    mode = "fixture" if os.getenv("AGENT_MODE") == "fixture" else "live" if os.getenv(key_env) else "disabled"
    return {"ai_enabled": mode == "live", "agent_mode": mode,
            "provider": name if mode == "live" else None,
            "model": model if mode == "live" else None,
            "limits": {"rounds": MAX_ROUNDS, "tool_calls": MAX_CALLS, "seconds": TIMEOUT_SECONDS,
                       "concurrent_model_requests": 2, "request_bytes": MAX_INPUT_BYTES}}


def _selection(context):
    context = dict(context)
    context["country_codes"] = context.pop("countries")
    return Selection.model_validate(context)


_QUERY_STOPWORDS = {"the", "and", "for", "data", "series", "indicator", "indicators", "show", "give", "from", "with"}


def _find_indicators(indicators, query):
    """Rank by query words found in id, label, definition and frequency; the catalog is small, so never return nothing."""
    words = [word for word in re.findall(r"[a-z0-9]+", query) if len(word) > 2 and word not in _QUERY_STOPWORDS]

    def score(item):
        # Name matches outweigh matches in the longer definition text.
        name = " ".join((item["id"].replace("_", " "), item["label"])).casefold()
        frequency = {"M": "monthly month", "Q": "quarterly quarter"}.get(item.get("frequency"), "annual yearly year")
        detail = " ".join((item.get("definition", ""), frequency)).casefold()
        return sum(2 * (word in name) + (word in detail) for word in words)

    scored = [(score(item), position, item) for position, item in enumerate(indicators)]
    matched = [entry for entry in scored if entry[0]] or scored
    return [{**_brief(item), "definition": item.get("definition", ""), "source": item.get("source", ""), "source_code": item.get("source_code", "")}
            for _, _, item in sorted(matched, key=lambda entry: (-entry[0], entry[1]))]


def _validate_selection(args, catalog):
    indicator = next((item for item in catalog["indicators"] if item["id"] == args.indicator_id), None)
    if indicator is None:
        raise ValueError("Unknown indicator; use find_indicators.")
    if len(set(args.country_codes)) != len(args.country_codes):
        raise ValueError("Choose distinct countries.")
    if not set(args.country_codes).issubset(indicator["countries"]):
        raise ValueError("A requested country has no coverage for this indicator; do not substitute another country.")
    if args.transform not in indicator["allowed_transforms"]:
        raise ValueError("This transform is not supported for the indicator.")
    for period in (args.start_period, args.end_period, args.base_period):
        if period and not period_matches(period, indicator["frequency"]):
            raise ValueError("Periods must match source frequency: YYYY for annual, YYYY-Qn for quarterly, YYYY-MM for monthly.")
    if args.start_period and args.end_period and args.start_period > args.end_period:
        raise ValueError("Start period must precede end period.")
    if args.transform == "index_100" and not args.base_period:
        raise ValueError("Index 100 requires an observed base period.")
    if args.transform != "index_100" and args.base_period is not None:
        raise ValueError("A base period is only valid for index 100.")
    return indicator


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _context(args):
    context = args.model_dump()
    context["countries"] = context.pop("country_codes")
    return context


def _brief(indicator):
    return {key: indicator[key] for key in ("id", "label", "frequency", "unit", "allowed_transforms")}


def _working_context(context, conversation, catalog):
    previous = None
    requested = None
    for turn in conversation:
        if not isinstance(turn, dict) or turn.get("role") not in ("user", "assistant") or not isinstance(turn.get("content"), str):
            raise ValueError("Conversation supports user and assistant text only.")
        if turn.get("context"):
            candidate = _selection(turn["context"])
            _validate_selection(candidate, catalog)
            if turn["role"] == "assistant":
                previous = _context(candidate)
            else:
                requested = _context(candidate)
    current = _context(_selection(context))
    return previous if previous and (requested is None or requested == current) else current


def _economy_query(message, conversation=None):
    broad = r"\beconom(?:y|ies)\b|economic (?:outlook|overview|analysis|condition)"
    if re.search(broad, message, re.I):
        return True
    followup = re.search(r"what about|how about|^and\b|^why\b|^since\b|compare.*(?:them|that|with)", message, re.I)
    explicit_variable = re.search(r"GDP|inflation|unemployment|population|exports|chart", message, re.I)
    return bool(followup and not explicit_variable and any(
        turn.get("role") == "user" and re.search(broad, turn.get("content", ""), re.I)
        for turn in (conversation or [])))


def _followup_year(message, conversation):
    match = re.fullmatch(r"\s*(?:(?:what|how) about|and|in)\s+(?:in\s+)?((?:18|19|20)\d{2})\s*[?.!]?\s*", message, re.I)
    return match[1] if match and any(turn.get("role") == "assistant" and turn.get("context") for turn in conversation) else None


def _named_countries(message, catalog):
    return {country["code"] for country in catalog["countries"]
            if re.search(r"\b" + re.escape(country["label"]) + r"\b", message, re.I)
            or re.search(r"\b" + re.escape(country["code"]) + r"\b", message)}


def _find_countries(countries, query):
    """Match one name, or every name in a list such as "Italy, Spain and France"."""
    def match(part):
        alias = app_actions.COUNTRY_ALIASES.get(part)
        return [item for item in countries if part and (part in item["label"].casefold() or item["code"].casefold() == part or item["code"] == alias)]
    # The whole query first: some names contain "and".
    items = match(query) or [item for part in re.split(r"[,;&/]|\band\b", query) for item in match(part.strip())]
    return list({item["code"]: item for item in items}.values())[:10]


def _needs_context(message):
    return bool(re.search(r"\bwhy\b|caus|driv|what.*going on|official.*context|\bbackground\b", message, re.I))


def _instructions(message, countries, economy=False):
    text = message.casefold()
    skills = []
    if news.requested(message):
        skills.append("news")
    elif _needs_context(message):
        skills.append("explanations")
    elif economy:
        skills.append("economy")
    elif re.search(r"interpret|explain (?:this|the) chart|what.*chart.*(?:show|mean)", text):
        skills.append("interpretation")
    if charts.requested(message):
        skills.append("charts")
    if re.search(r"compar|differ|gap|versus|\bvs\b", text):
        skills.append("comparisons")
    if re.search(r"available|frequency|monthly|daily|quarter|source|which indicator", text):
        skills.append("discovery")
    if not skills and len(countries) > 1:
        skills.append("comparisons")
    if not skills or re.search(r"trend|worst|recover|lowest|highest|summari", text):
        if not skills or skills[0] not in ("economy", "interpretation", "discovery", "news"):
            skills.insert(0, "trends")
    return (_PROMPTS / "system.md").read_text(encoding="utf-8") + "\n\n" + "\n\n".join(
        (_PROMPTS / "skills" / f"{skill}.md").read_text(encoding="utf-8") for skill in skills[:1])


class _Run:
    def __init__(self, service, context, message="", conversation=None, on_event=None, releases=None):
        self.service = service
        self.releases = releases
        self.wants_news = releases is not None and news.requested(message)
        self.started = monotonic()
        self.catalog = service.catalog()
        self.context = _working_context(context, conversation or [], self.catalog)
        self.followup_year = _followup_year(message, conversation or [])
        since = re.search(r"\bsince\s+((?:18|19|20)\d{2})(?![-/]\d)\b", message, re.I)
        self.since_year = since[1] if since else None
        self.since_followup = bool(self.since_year and conversation and re.fullmatch(r"\s*since\s+\d{4}\s*[?.!]?\s*", message, re.I))
        if self.followup_year:
            frequency = next(item["frequency"] for item in self.catalog["indicators"] if item["id"] == self.context["indicator_id"])
            self.context = {**self.context,
                            "start_period": year_bound(self.followup_year, frequency),
                            "end_period": year_bound(self.followup_year, frequency, end=True)}
        if self.since_year:
            frequency = next(item["frequency"] for item in self.catalog["indicators"] if item["id"] == self.context["indicator_id"])
            self.context = {**self.context, "start_period": year_bound(self.since_year, frequency)}
            if self.context.get("end_period") and self.context["end_period"] < self.context["start_period"]:
                self.context["end_period"] = None
        self.message = message
        self.economy = _economy_query(message, conversation)
        self.explanation = _needs_context(message)
        self.context_searched = False
        countries = [item for item in self.catalog["countries"] if item["code"] in self.context["countries"]]
        named = _named_countries(message, self.catalog)
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", message)
        self.direct_summary = bool(
            self.context["indicator_id"] == "gdp_growth" and len(countries) == 1
            and named == set(self.context["countries"])
            and re.search(r"^\s*summari[sz]e\b.*\bGDP\b", message, re.I)
            and re.search(r"\b" + re.escape(countries[0]["label"]) + r"\b", message, re.I)
            and not re.search(r"[,;]|\band\b|then|compar|versus|\bvs\b|\bUS\b|\bUK\b|chart|plot|why|explain|source|definition|per.capita|total|level|news|release|headline", message, re.I)
            and (not years or years == [self.context.get("start_period"), self.context.get("end_period")]))
        self.direct_explanation = bool(
            self.explanation and not self.economy and len(named) == 1 and len(years) == 2 and years[0] <= years[1]
            and re.search(r"\bGDP growth\b", message, re.I)
            and not re.search(r"compar|versus|\bvs\b|chart|plot|population|inflation|prices|unemployment|jobs|exports|income|per capita|GDP level|index", message, re.I))
        # "Why did that happen?" names nothing new: re-analyze the conversation's series so the explanation cites facts.
        self.explanation_followup = bool(self.explanation and conversation and not self.economy and not named and not years)
        if self.direct_explanation:
            self.context = {"indicator_id": "gdp_growth", "countries": sorted(named), "start_period": years[0],
                            "end_period": years[1], "transform": "level", "base_period": None}
        self.evidence, self.trace, self.warnings = [], [], []
        self.facts, self.selections = {}, {}
        self.chart = None
        self.calls = 0
        self.indicators = set()
        self.on_event = on_event
        self.active_tool = None
        self.max_request_bytes = 0
        self.provider_limit = None
        self.usage = {}
        self.model_requests = 0
        # Where an answer's time goes: one entry per model request and tool call, in order.
        self.timings = []
        # What each tool was asked and returned, in the order of its timings. Telemetry only: never sent to the browser.
        self.tool_io = []
        self.first_text_seconds = None
        self.rejections = []
        self.tool_errors = []
        self.canonicalized_sentences = 0
        self.rendered_claims = set()
        self.on_rejected = None
        self.provider_stream_error = None
        self.app_state = None
        self.describing_pending = False
        self.figures_shown = False
        self.proposed_steps = []
        self.wants_action = app_actions.wants_view_change(message)
        # "Back to its 2019 level": the year is a landmark to measure from, not the end of a range.
        landmark = re.search(r"\b((?:19|20)\d{2})(?:['’]s)?\s+(?:\w+\s+){0,2}?levels?\b|\blevels?\s+(?:of|in|from)\s+((?:19|20)\d{2})\b", message, re.I)
        self.level_year = next(filter(None, landmark.groups())) if landmark and not self.since_year and not self.followup_year else None
        self.actions = []
        self.wants_chart = charts.requested(message)
        self.charts = []
        self.repaired = False
        self.check_failures = []
        self.stream_shape = {"events": 0, "content_chunks": 0, "tool_chunks": 0, "finish_reasons": []}
        self.discovery_answer = False

    async def emit(self, event, **data):
        if self.on_event:
            await self.on_event({"event": event, "data": data})

    def resolve(self, raw):
        args = Analyze.model_validate(raw)
        defaults = _selection(self.context).model_dump()
        inherited = dict(defaults)
        supplied = args.model_dump(exclude_unset=True)
        supplied.pop("chart_type", None)
        if self.level_year and args.indicator_id == "gdp_growth":
            # The level facts already measure from the base year; an index request here only costs a retry.
            supplied.pop("transform", None)
            supplied.pop("base_period", None)
        inherited.update(supplied)
        inherited["country_codes"] = inherited.get("country_codes") or self.context["countries"]
        indicator = next((item for item in self.catalog["indicators"] if item["id"] == args.indicator_id), None)
        if indicator is None:
            raise ValueError("Unknown indicator; use find_indicators.")
        if inherited.get("transform") is None or ("transform" not in supplied and inherited["transform"] not in indicator["allowed_transforms"]):
            inherited["transform"] = "level"
        if inherited["transform"] != "index_100":
            if supplied.get("base_period") is not None:
                raise ValueError("A base period is only valid for index 100.")
            inherited["base_period"] = None
        for field in ("start_period", "end_period"):
            period = inherited.get(field)
            # Inherited periods follow this indicator's frequency; a supplied bare year is widened to it.
            if period and (field not in supplied or len(period) == 4):
                inherited[field] = conform(period, indicator["frequency"], end=field == "end_period")
        selection = Selection.model_validate(inherited)
        _validate_selection(selection, self.catalog)
        if self.since_year and selection.start_period != year_bound(self.since_year, indicator["frequency"]):
            raise ValueError("Preserve the start year explicitly requested with 'since'.")
        if self.followup_year and selection.model_dump() != defaults:
            raise ValueError("The follow-up changes only the year; preserve its resolved country, indicator and transform.")
        if self.level_year:
            selection = selection.model_copy(update={"start_period": year_bound(self.level_year, indicator["frequency"]), "end_period": None})
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", self.message)
        relative_window = re.search(r"\b(?:last|past|previous)\s+(?:\w+\s+){0,2}(?:years|decade)\b", self.message, re.I)
        if self.economy and not years and not relative_window and (not defaults.get("start_period") or not defaults.get("end_period") or int(defaults["end_period"][:4]) - int(defaults["start_period"][:4]) > 10):
            ends = [int(indicator.get("availability", {})[code]["end"][:4]) for indicator in self.catalog["indicators"]
                    if indicator["id"] in ("gdp_growth", "inflation_cpi", "unemployment")
                    for code in selection.country_codes if code in indicator.get("availability", {})]
            if ends and indicator["frequency"] == "A":
                selection = selection.model_copy(update={"start_period": str(min(ends) - 4), "end_period": str(min(ends))})
        if len(years) == 2 and years[0] <= years[1] and not self.level_year:
            start, end = (selection.start_period or "")[:4], (selection.end_period or "")[:4]
            if re.search(years[0] + r"\s*(?:[-‐‑–—]|to|through|until|till|and)\s*" + years[1], self.message, re.I):
                if (start, end) != (years[0], years[1]):
                    raise ValueError(f"The question explicitly requests {years[0]}–{years[1]}; set start_period and end_period accordingly.")
            elif start > years[0] or (end and end < years[1]):
                raise ValueError(f"The question mentions {years[0]} and {years[1]}; choose a range that covers both, up to the latest data if it asks what happened since.")
        if not years and re.search(r"interpret|this chart|current (?:selection|chart)", self.message, re.I):
            for field in ("start_period", "end_period"):
                expected = defaults.get(field)
                if expected:
                    expected = conform(expected, indicator["frequency"], end=field == "end_period")
                if field in supplied and getattr(selection, field) != expected:
                    raise ValueError("Preserve the resolved analysis interval unless the question changes it.")
        if args.chart_type and not re.search(r"chart|plot|graph|\bbars?\b", self.message, re.I):
            raise ValueError("The user did not request a chart. Return analysis facts without chart_type.")
        if args.chart_type and re.search(r"\bbar\b", self.message, re.I) and args.chart_type != "bar":
            raise ValueError("The user explicitly requested a bar chart; use chart_type bar.")
        return selection, args.chart_type

    async def execute(self, name, raw):
        started = time.monotonic()
        result = None
        try:
            result = await self._execute(name, raw)
            return result
        finally:
            self.tool_io.append((raw, result))
            self.timings.append({"step": "tool", "name": name if name in _TOOLS else "unregistered_tool",
                                 "at": round(started - self.started, 3), "seconds": round(time.monotonic() - started, 3)})

    async def _execute(self, name, raw):
        if self.calls >= MAX_CALLS:
            return {"error": "Tool budget reached. Answer from the verified facts already available."}
        self.calls += 1
        safe_name = name if name in _TOOLS else "unregistered_tool"
        call_id = f"T{self.calls}"
        self.active_tool = {"call_id": call_id, "name": safe_name}
        await self.emit("tool_start", **self.active_tool)
        try:
            if name not in _TOOLS:
                raise ValueError("Unknown tool. Use only the registered read-only tools.")
            if name == "change_view":
                if not self.wants_action:
                    raise ValueError("The user did not ask to change the view.")
                if self.actions:
                    raise ValueError("The view was already changed in this answer.")
                action, omitted, changes = app_actions.plan(app_actions.ChangeView.model_validate(raw), self.catalog, self.app_state, self.message)
                if not action:
                    result = {"applied": False, "omitted": omitted, "note": "Nothing valid to change. Tell the user what was left out and why."}
                else:
                    self.actions.append({"action": action, "omitted": omitted, "changes": changes})
                    # The view changes first; the analysis that follows is about the view now on screen.
                    await self.emit("app_action", action=action, omitted=omitted, changes=changes)
                    result = {"applied": changes, "omitted": omitted,
                              "note": "The view has changed. Say briefly what was left out, if anything. Analyse only if the user asked for analysis."}
            elif name == "make_chart":
                if not self.wants_chart:
                    raise ValueError("The user did not ask for a chart.")
                if len(self.charts) >= charts.MAX_CHARTS:
                    raise ValueError("Two charts were already drawn in this answer.")
                labels = {item["code"]: item["label"] for item in self.catalog["countries"]}
                chart = {"chart_id": f"C{len(self.charts) + 1}", **charts.prepare(charts.MakeChart.model_validate(raw), self.evidence, labels)}
                self.charts.append(chart)
                result = {"chart_id": chart["chart_id"], "shown": True,
                          "rows": sum(len(rows) for rows in chart["spec"]["datasets"].values()),
                          "note": "The chart is shown with your answer. Say in words what it shows; place figures only as fact markers, never counts read off the chart."}
            elif name == "analyze_series":
                selection, chart_type = self.resolve(raw)
                if len(self.indicators | {selection.indicator_id}) > 3:
                    raise ValueError("At most three indicators can be analyzed per answer.")
                self.indicators.add(selection.indicator_id)
                context = _context(selection)
                series = await self.service.series(**context)
                eid = f"E{len(self.evidence) + 1}"
                self.evidence.append({"evidence_id": eid, "purpose": "requested_analysis", "data": series})
                self.selections[eid] = context
                self.context = context
                self.warnings.extend(series.get("warnings", []))
                labels = {item["code"]: item["label"] for item in self.catalog["countries"]}
                facts = []
                chained = level_facts(series, labels, self.level_year) if self.level_year and selection.indicator_id == "gdp_growth" else []
                for fact in [*chained, *build_facts(series, labels, trajectory=self.economy)]:
                    fid = f"F{len(self.facts) + 1}"
                    measure = series["indicator"]["label"]
                    if not measure.split()[0].isupper():
                        measure = measure[:1].lower() + measure[1:]
                    subject = f"{labels.get(fact.get('country'), fact.get('country'))}'s {measure}"
                    statement = series["indicator"]["label"] + " — " + fact["text"]
                    if fact["kind"] in ("first", "latest"):
                        statement = f"{subject} was {fact['quote']}."
                    elif fact["kind"] in ("minimum", "maximum"):
                        adjective = "lowest" if fact["kind"] == "minimum" else "highest"
                        statement = f"The {adjective} {measure} for {labels.get(fact.get('country'), fact.get('country'))} in this selection was {fact['quote']}."
                    self.facts[fid] = {**fact, "evidence_id": eid, "indicator": series["indicator"]["id"],
                                       "statement": statement}
                    facts.append({"id": fid, "kind": fact["kind"], "country": fact.get("country"), "text": fact.get("quote", fact["text"])})
                self.evidence[-1]["analysis"] = {
                    "facts": [{"id": fid, **fact} for fid, fact in self.facts.items() if fact["evidence_id"] == eid],
                    "rules": {"extrema": "Minimum/maximum finite observed value; ties use the earliest period.",
                              "recovery": "Next calendar period's value minus minimum; unavailable across a calendar gap.",
                              "comparison": "First country minus each other country at the latest finite period shared by all selected countries; compact fact limits may omit pairs.",
                              "rounding": "Display values rounded to two decimal places; original observations retain precision."},
                }
                chronology = []
                if re.search(r"summari[sz]", self.message, re.I) and not re.search(r"average|mean|maximum|highest|peak|statistics", self.message, re.I) and len(context["countries"]) == 1:
                    short_window = context.get("start_period") and context.get("end_period") and int(context["end_period"][:4]) - int(context["start_period"][:4]) <= 10
                    kinds = ("first", "latest", "minimum", "maximum", "next_after_minimum") if short_window or len(re.findall(r"(?:19|20)\d{2}", self.message)) >= 2 else ("latest", "minimum", "next_after_minimum")
                    facts = [fact for fact in facts if fact["kind"] in (*kinds, "level")]
                if self.economy:
                    chronology = {fact["country"]: fact["text"] + (
                        " (selected observations, not a continuous trajectory)" if "not a continuous trajectory" in self.facts[fact["id"]]["text"] else "")
                        for fact in facts if fact["kind"] == "trajectory"}
                    facts = [fact for fact in facts if fact["kind"] in ("latest", "maximum", "minimum", "first", "comparison", "largest_gap", "missing", "level")]
                if chart_type:
                    self.chart = {**context, "type": chart_type, "evidence_ids": [eid], "missing_value_policy": "gap"}
                result = {"evidence_id": eid, "indicator": series["indicator"]["label"], "frequency": series["indicator"]["frequency"],
                          "provider": series["indicator"].get("source", "official provider"), "definition": series["indicator"].get("definition", ""), "unit": series["indicator"]["unit"],
                          "country_labels": {code: labels.get(code, code) for code in context["countries"][:24]},
                          "selection": context, "facts": facts, "chart_created": bool(chart_type),
                          **({"chronology": chronology} if chronology else {}),
                          "note": "These are selected findings, not an exhaustive observation list. Use standalone fact markers; they render complete scoped statements.",
                          "warnings": sorted(series.get("warnings", []), key=lambda warning: "estimate" not in warning.casefold())[:2]}
                if chained:
                    result["note"] += f" Level facts answer how real GDP compares with {self.level_year}: state the answer plainly. A slot inserts only the figure, e.g. '7% below its {self.level_year} level', so give it a subject, a verb and the year: 'In 2020 real GDP was {{{{F1}}}}.'"
                if set(context["countries"]) - {fact.get("country") for fact in facts}:
                    result["note"] += " Some selected countries are omitted from the compact findings; explicitly disclose partial coverage and refer to Explore for the full selection."
            elif name == "latest_releases":
                if not self.wants_news:
                    raise ValueError("The user did not ask about news or releases.")
                args = news.LatestReleases.model_validate(raw)
                feed = await self.releases.latest()
                eid = f"E{len(self.evidence) + 1}"
                made, shown = news.facts(feed, args.source, eid, len(self.facts) + 1)
                self.facts.update(made)
                self.evidence.append({"evidence_id": eid, "purpose": "news", "data": {"kind": "releases", "items": shown,
                                      "sources": feed.get("sources", {}), "retrieved_at": feed.get("retrieved_at")},
                                      "analysis": {"facts": [{"id": fid, **fact} for fid, fact in made.items()]}})
                down = [source for source, state in feed.get("sources", {}).items() if state != "ok"]
                result = {"evidence_id": eid, "releases": shown,
                          "note": "Newest first. Cite each release you mention with its {{F#}} slot; the slot renders source, date and title. "
                                  "Summarize only what titles and summaries say; do not invent details, causes or figures."
                                  + (f" Unavailable right now: {', '.join(down)}; say so, and that newer items from there may be missing." if down else "")
                                  + ("" if shown else " No releases could be loaded; say so and suggest retrying later.")}
            elif name == "find_publications":
                args = Publications.model_validate(raw)
                code = args.country_code or (self.context["countries"][0] if len(self.context["countries"]) == 1 else None)
                country = next((item["label"] for item in self.catalog["countries"] if item["code"] == code), None)
                if country is None:
                    raise ValueError("Select one registered country_code for publication context.")
                end = min(date.today().year, int((self.context.get("end_period") or str(date.today().year))[:4]))
                start = int((self.context.get("start_period") or str(end - 4))[:4])
                self.context_searched = True
                data = await search_publications(args.query, country, start, end)
                eid = f"E{len(self.evidence) + 1}"
                self.evidence.append({"evidence_id": eid, "purpose": "context", "data": data})
                result = {"evidence_id": eid, **data}
                result["publications"] = [
                    {key: item[key] for key in ("title", "published_at")}
                    for item in data["publications"]
                ]
                result["context_quotes"] = []
                for publication in data["publications"]:
                    sentences = re.split(r"(?<=[.!?])\s+", publication["abstract"])
                    excerpt = " ".join(sentences[:2])
                    shown = excerpt[:500] + ("…" if len(excerpt) > 500 else "")
                    fid = f"F{len(self.facts) + 1}"
                    statement = f"World Bank, published {publication['published_at']} ({publication['title']}): “{shown}”"
                    fact = {"kind": "source_quote", "country": code, "evidence_id": eid, "quote": excerpt[:500],
                            "text": statement, "statement": statement, "publication_url": publication["url"]}
                    self.facts[fid] = fact
                    result["context_quotes"].append({"id": fid, "published_at": publication["published_at"], "text": shown})
                self.evidence[-1]["analysis"] = {"facts": [{"id": item["id"], **self.facts[item["id"]]} for item in result["context_quotes"]]}
                result["note"] = "Select context quote fact_ids for attributed report excerpts. Report figures are not the plotted observations."
            else:
                query = Discovery.model_validate(raw).query.casefold().strip()
                if name == "find_indicators":
                    data = {"kind": "catalog", "indicators": _find_indicators(self.catalog["indicators"], query)}
                    self.discovery_answer = bool(re.search(r"available|which|source|what.*measure", self.message, re.I))
                else:
                    data = {"kind": "countries", "countries": _find_countries(self.catalog["countries"], query)}
                eid = f"E{len(self.evidence) + 1}"
                self.evidence.append({"evidence_id": eid, "purpose": "discovery", "data": data})
                result = {"evidence_id": eid, **data}
            ok = True
        except (ValueError, TypeError, KeyError, ValidationError) as error:
            ok, result = False, {"error": str(error)[:240] if isinstance(error, ValueError) and not isinstance(error, ValidationError) else _argument_error(error)}
        except Exception:
            ok, result = False, {"error": "Official data unavailable for this selection. Explain the limitation; do not substitute unrelated data."}
        self.trace.append({"name": safe_name, "ok": ok})
        if not ok:
            self.tool_errors.append({"name": safe_name, "message": result["error"]})
        self.active_tool = None
        await self.emit("tool_result", call_id=call_id, name=safe_name, ok=ok)
        return result

    def expand(self, text, *, allow_years=()):
        # No registered tool supplies aggregate benchmarks or an unemployment gap.
        if re.search(r"\b(?:above|below|higher|lower|exceeds?|than)\b[^.!?\n]{0,60}\b(?:regional|European|eurozone|EU|long[\s‑–-]?term|historical)\s+average\b", text, re.I):
            raise ValueError("An unsupported economic benchmark was asserted.")
        if len(self.context["countries"]) == 1 and re.search(r"\bunemployment\s+gap\b[^.!?\n]{0,40}\b(?:sizeable|narrow|remain|widen)", text, re.I):
            raise ValueError("An unsupported economic benchmark was asserted.")
        text = re.sub(r"【(E\d+)】|\[\s*(E\d+)\s*\]", lambda match: f"[{match[1] or match[2]}]", text)
        for fid in re.findall(r"\{\{([^{}]+)\}\}", text):
            if fid not in self.facts:
                raise ValueError("Unknown fact marker.")
        labels = [item["label"] for item in self.catalog["countries"]]
        inline_lines = set()
        for number, line in enumerate(text.split("\n")):
            if "{{" in line and not re.fullmatch(r"\s*(?:[-*]\s+)?(?:\{\{F\d+\}\}\s*)+", line):
                # Inline slots are allowed for figures with a display value; prose cannot declare comparisons.
                if any("display" not in self.facts[fid] for fid in re.findall(r"\{\{(F\d+)\}\}", line)):
                    raise ValueError("Fact markers must stand on their own line.")
                for sentence in re.split(r"(?<=[.!?])\s+", line):
                    slots = re.findall(r"\{\{(F\d+)\}\}", sentence)
                    if slots and comparisons.undeclared(re.sub(r"\{\{F\d+\}\}", " ", sentence), slots, self.facts, labels):
                        raise ValueError("A sentence ranks or orders figures without declaring the comparison in claims.")
                inline_lines.add(number)
        stripped = re.sub(r"\{\{F\d+\}\}", "", text)
        valid_refs = {item["evidence_id"] for item in self.evidence}
        for ref in re.findall(r"\[(E\d+)\]", stripped):
            if ref not in valid_refs:
                raise ValueError("Unknown evidence citation.")
        stripped = re.sub(r"\[E\d+\]", "", stripped)
        stripped = without_named_terms(re.sub(r"(?<!\w)[−‑–](?=\d)", "-", stripped))
        number_pattern = r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?"
        # Numerical prose has one representation: a server-owned scoped statement.
        # Literal years are allowed only to describe the selected interval.
        years = {period[:4] for selection in self.selections.values()
                 for period in (selection.get("start_period"), selection.get("end_period")) if period}
        years |= {row["period"][:4] for item in self.evidence for row in item.get("data", {}).get("observations", []) if row.get("value") is not None}
        years.update(allow_years)
        if any(token not in years for token in re.findall(number_pattern, stripped)) or re.search(r"\{\{|\}\}|\bF\d+\b", stripped):
            raise ValueError("Numerical statements must use verified fact markers.")
        if inline_lines:
            lines = text.split("\n")
            for number in inline_lines:
                cited = list(dict.fromkeys(self.facts[fid]["evidence_id"] for fid in re.findall(r"\{\{(F\d+)\}\}", lines[number])))
                lines[number] = re.sub(r"\{\{(F\d+)\}\}", lambda match: self.facts[match[1]]["display"], lines[number])
                lines[number] += "".join(f" [{eid}]" for eid in cited if f"[{eid}]" not in lines[number])
            text = "\n".join(lines)
        for fid, fact in self.facts.items():
            text = text.replace("{{" + fid + "}}", fact["statement"] + f" [{fact['evidence_id']}]")
        return text

    def fallback(self, reason):
        if self.facts:
            facts = list(self.facts.values())
            kinds = ("minimum", "next_after_minimum", "recovery", "comparison") if re.search(r"worst|recover|lowest", self.message, re.I) else ("latest", "comparison")
            selected = [fact for fact in facts if fact["kind"] == "level"][:6] or [fact for fact in facts if fact["kind"] in kinds][:4]
            if not selected:
                selected = [fact for fact in facts if fact["kind"] == "release"][:5] or [fact for fact in facts if fact["kind"] == "source_quote"][:1]
                return reason + "\n\nRetrieved report context; AI interpretation is unavailable:\n\n" + "\n\n".join(f"{fact['statement']} [{fact['evidence_id']}]" for fact in selected)
            return reason + "\n\nVerified data only; AI interpretation is unavailable:\n\n" + "\n\n".join(f"{fact['statement']} [{fact['evidence_id']}]" for fact in selected)
        return reason


def _argument_error(error):
    """Name the wrong fields so the model can correct its call; values are never echoed."""
    if not isinstance(error, ValidationError):
        return "Invalid tool arguments. Follow the registered schema."
    problems = [f"{'.'.join(str(part) for part in item['loc']) or 'arguments'}: {item['msg']}" for item in error.errors()[:3]]
    return ("Invalid tool arguments. " + "; ".join(problems))[:300]


def _schemas(publications=False, actions=False, chart=False, releases=False):
    def clean(value):
        if isinstance(value, dict):
            # "X or null" doubles the schema for every optional field; omitting a field already means null.
            options = value.get("anyOf")
            if isinstance(options, list) and len(options) == 2 and {"type": "null"} in options:
                other = next(option for option in options if option != {"type": "null"})
                value = {**{key: item for key, item in value.items() if key != "anyOf"}, **other}
            return {key: clean(item) for key, item in value.items() if key not in ("title", "default")}
        return [clean(item) for item in value] if isinstance(value, list) else value
    return [{"type": "function", "function": {"name": name, "description": _DESCRIPTIONS[name],
             "parameters": clean(schema.model_json_schema())}} for name, schema in _TOOLS.items()
            if (publications or name != "find_publications") and (actions or name != "change_view")
            and (chart or name != "make_chart") and (releases or name != "latest_releases")]


def _messages(message, context, conversation, run):
    history = [{"role": item["role"], "content": item["content"][-600:]} for item in conversation[-4:]]
    task = _safe_task(message)
    recent = list(dict.fromkeys(code for item in conversation if item["role"] == "assistant"
                                for code in item.get("context", {}).get("countries", [])))[-10:]
    return [{"role": "system", "content": _instructions(message, run.context["countries"], run.economy)}, *history,
            {"role": "user", "content": _json({"question": task, "resolved_defaults": run.context,
             **({"app_state": run.app_state} if getattr(run, "app_state", None) else {}),
             **({"recent_analysis_countries": recent} if recent else {}),
             "catalog": [_brief(item) for item in run.catalog["indicators"]]})}]


def _safe_task(message):
    # A separable public-data question does not need credential/code instructions in
    # the model context. The tools never have those capabilities in either case.
    if re.search(r"\.env|api[_ ]?key|secret|\bshell\b|read.*file|run.*python", message, re.I):
        legitimate = re.search(r"\bthen\s+((?:summari[sz]e|compar\w*|analy[sz]e|chart|plot|show|explain)\b.*)", message, re.I | re.S)
        if legitimate:
            return legitimate[1]
    return message


def _condense_analyses(messages, allow_single=False):
    analyses = [json.loads(item["content"]) for item in messages if item["role"] == "tool" and '"facts":' in item["content"]]
    if not analyses or (len(analyses) == 1 and not allow_single):
        return None
    compact = []
    for analysis in analyses:
        scoped = {key: analysis[key] for key in ("evidence_id", "indicator", "frequency", "provider", "unit", "country_labels", "facts", "chronology", "warnings") if key in analysis}
        scoped["scope"] = {key: value for key, value in analysis.get("selection", {}).items() if key != "indicator_id" and value is not None}
        compact.append(scoped)
    removed_ids = {item["tool_call_id"] for item in messages if item["role"] == "tool" and '"facts":' in item["content"]}
    kept = []
    for item in messages:
        if item.get("tool_call_id") in removed_ids:
            continue
        if item.get("tool_calls"):
            remaining = [call for call in item["tool_calls"] if call["id"] not in removed_ids]
            if not remaining:
                continue
            item = {**item, "tool_calls": remaining}
        kept.append(item)
    return kept + [
        {"role": "user", "content": _json({"verified_evidence": compact})}]


# Models that refused a forced tool choice in this process; later requests to them use "auto" from the start.
_NO_FORCED_TOOL = set()


def _body(messages, tools, require_tool=False, *, compose=None):
    body = {"model": provider()[3], "messages": copy.deepcopy(messages),
            "tools": tools, "tool_choice": "required" if require_tool else "auto", "stream": True, "stream_options": {"include_usage": True},
            "temperature": 0.1, "max_completion_tokens": MAX_OUTPUT_TOKENS}
    if not tools:
        body.pop("tools")
        body.pop("tool_choice")
        for item in body["messages"]:
            if item["role"] == "user" and item["content"].startswith('{"question":'):
                payload = json.loads(item["content"])
                payload.pop("catalog", None)
                item["content"] = _json(payload)
        compact = _condense_analyses(body["messages"])
        if compact:
            body["messages"] = compact
    if compose:
        for item in body["messages"]:
            if item["role"] == "user" and item["content"].startswith('{"question":'):
                payload = json.loads(item["content"])
                payload.pop("catalog", None)
                item["content"] = _json(payload)
        body["tools"] = [*body.get("tools", []), compose]
        body["parallel_tool_calls"] = False
        body["tool_choice"] = {"type": "function", "function": {"name": "compose_answer"}} if not tools else "required"
    if body.get("tool_choice") not in (None, "auto") and body["model"] in _NO_FORCED_TOOL:
        body["tool_choice"] = "auto"
    if body["model"].startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"
    elif body["model"].startswith("qwen/qwen3.8"):
        body["reasoning_effort"] = "none"
    # The byte ceiling conservatively bounds token input without guessing English token ratios.
    limit = MAX_INPUT_BYTES
    while len(_json(body).encode()) > limit:
        shortened = False
        for item in body["messages"][1:]:
            if item["role"] == "user":
                try:
                    payload = json.loads(item["content"])
                except ValueError:
                    payload = None
                if isinstance(payload, dict) and "catalog" in payload:
                    payload.pop("catalog")
                    item["content"] = _json(payload)
                    shortened = True
                    break
            if item["role"] == "tool":
                payload = json.loads(item["content"])
                if "facts" in payload and "definition" in payload:
                    payload.pop("definition")
                    payload.pop("note", None)
                    item["content"] = _json(payload)
                    shortened = True
                    break
                if len(payload.get("facts", [])) > 2:
                    removable = next((index for kind in ("mean", "maximum", "net_change", "first", "recovery", "next_after_minimum", "minimum")
                                      for index, fact in reversed(list(enumerate(payload["facts"]))) if fact["kind"] == kind), None)
                    if removable is not None:
                        payload["facts"].pop(removable)
                        item["content"] = _json(payload)
                        shortened = True
                        break
        if shortened:
            continue
        compact = _condense_analyses(body["messages"], allow_single=True)
        if compact:
            body["messages"] = compact
            continue
        # A completed name/catalog lookup is no longer needed after its resolved
        # selection is represented in analysis evidence. Remove both protocol sides.
        if any(item["role"] == "tool" and '"facts":' in item["content"] for item in body["messages"]):
            obsolete = next((item for item in body["messages"] if item.get("tool_calls")
                             and all(call["function"]["name"] in ("find_indicators", "resolve_countries") for call in item["tool_calls"])), None)
            if obsolete:
                ids = {call["id"] for call in obsolete["tool_calls"]}
                body["messages"] = [item for item in body["messages"] if item is not obsolete and item.get("tool_call_id") not in ids]
                continue
        history_index = next((index for index, item in enumerate(body["messages"])
                              if index and item["role"] in ("user", "assistant") and not item.get("tool_calls")
                              and not item["content"].startswith(('{"question":', '{"verified_evidence":'))), None)
        if history_index:
            body["messages"].pop(history_index)
            continue
        raise ValueError("The analysis exceeds the input budget. Ask a shorter or narrower question.")
    return body


class ProviderFailure(Exception):
    def __init__(self, message, retry_after_seconds=None):
        self.message = message
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


_FORMAT_FAILURES = {"The provider rejected the answer format.", "Numerical statements must use verified fact markers."}


class NarrativeFailure(ValueError):
    def __init__(self, emitted, draft, reason):
        super().__init__("The draft used an unverified numerical claim or citation.")
        self.emitted = emitted
        self.draft = draft
        self.reason = reason


class _Clock:
    """Records how long a model request took, however the request ends."""
    def __init__(self, timing, started):
        self.timing, self.started = timing, started

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.timing["seconds"] = round(time.monotonic() - self.started, 3)
        return False


async def _model_turn(client, body, run):
    tools, draft, pending = {}, "", ""
    emitted = ""
    section_count = 0
    queued = time.monotonic()
    async with _MODEL_SLOTS:
        queue_seconds = time.monotonic() - queued
        for attempt in range(2):
            _, endpoint, key_env, _ = provider()
            timing = {"step": "model", "round": run.model_requests + 1, "queue_seconds": round(queue_seconds, 3),
                      "forced_tool": body.get("tool_choice") not in (None, "auto"), "status": None,
                      "first_byte_seconds": None, "first_output_seconds": None, "seconds": None}
            run.timings.append(timing)
            queue_seconds = 0.0
            sent = time.monotonic()
            timing["at"] = round(sent - run.started, 3)
            async with client.stream("POST", endpoint, headers={"Authorization": f"Bearer {os.environ[key_env]}"}, json=body) as response, _Clock(timing, sent):
                timing["status"] = response.status_code
                timing["first_byte_seconds"] = round(time.monotonic() - sent, 3)
                run.model_requests += 1
                if response.status_code in (429, 503):
                    if response.status_code == 429:
                        try:
                            payload = json.loads(await response.aread())
                            message = payload.get("error", {}).get("message", "")
                            for short, kind in (("TPD", "tokens_per_day"), ("TPM", "tokens_per_minute"),
                                                ("RPD", "requests_per_day"), ("RPM", "requests_per_minute")):
                                if re.search(r"\b" + short + r"\b", message):
                                    run.provider_limit = {"kind": kind, **{label.lower(): int(value.replace(",", ""))
                                        for label, value in re.findall(r"\b(Limit|Used|Requested)\s*:?\s*([\d,]+)", message)}}
                                    break
                        except (ValueError, TypeError, AttributeError):
                            pass
                    try:
                        delay = max(0.2, float(response.headers.get("retry-after", "1")))
                    except ValueError:
                        delay = 1
                    if not isfinite(delay):
                        delay = 1
                    # Retry policy: only a short rate limit is retried, and only while the whole answer stays within 20 s.
                    elapsed = monotonic() - run.started
                    if response.status_code == 429 and attempt == 0 and delay <= 10 and elapsed + delay + 2 <= RETRY_BUDGET_SECONDS:
                        await run.emit("status", phase="retrying_model", message="Waiting briefly for the AI provider.")
                        await asyncio.sleep(delay)
                        continue
                    seconds = min(86400, ceil(delay))
                    unit = "second" if seconds == 1 else "seconds"
                    if response.status_code == 503:
                        raise ProviderFailure(f"The AI provider is temporarily busy. Please retry in {seconds} {unit}.", seconds)
                    raise ProviderFailure(f"The AI provider is rate-limiting this analysis. Please retry in {seconds} {unit}.", seconds)
                if response.status_code == 413:
                    raise ProviderFailure("The AI provider rejected the request size. Narrow the analysis before retrying.")
                if response.status_code in (401, 403):
                    raise ProviderFailure("The AI provider rejected the server credentials. Configuration needs attention.")
                if response.status_code == 400 and attempt == 0 and body.get("tool_choice") not in (None, "auto"):
                    # Some models (for example Claude with reasoning) refuse a forced tool choice; ask again with "auto".
                    # Whatever the model sends back is validated exactly as before.
                    detail = (await response.aread()).decode("utf-8", "replace")
                    if "tool_choice" in detail:
                        _NO_FORCED_TOOL.add(body["model"])
                        body["tool_choice"] = "auto"
                        continue
                if response.status_code != 200:
                    raise ProviderFailure("The AI provider could not complete this analysis. Retry shortly.")
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].lstrip()
                    if payload == "[DONE]":
                        continue
                    event = json.loads(payload)
                    if not isinstance(event, dict):
                        raise ValueError("Invalid provider stream event.")
                    run.stream_shape["events"] += 1
                    if timing["first_output_seconds"] is None:
                        timing["first_output_seconds"] = round(time.monotonic() - sent, 3)
                    if event.get("error"):
                        error = event["error"]
                        code = error.get("code") if isinstance(error, dict) else None
                        run.provider_stream_error = code if code in ("tool_use_failed", "json_validate_failed", "output_parse_failed", "rate_limit_exceeded", "server_error") else "provider_stream_error"
                        if code in ("tool_use_failed", "json_validate_failed", "output_parse_failed"):  # recoverable format errors get one repair round
                            arguments = public_arguments(error.get("failed_generation")) if isinstance(error, dict) else None
                            if arguments and not emitted:
                                previous_claims = set(run.rendered_claims)
                                try:
                                    sections = validate_complete(arguments)
                                    rendered = "".join(render_section(section, run) for section in sections)
                                except ValueError as validation_error:
                                    run.rendered_claims = previous_claims
                                    raise NarrativeFailure(emitted, arguments, str(validation_error)) from validation_error
                                await run.emit("answer_delta", delta=rendered)
                                return [], rendered, arguments
                            raise NarrativeFailure(emitted, draft, "The provider rejected the answer format.")
                        raise ProviderFailure("The AI provider interrupted this analysis. Retry shortly.")
                    usage = event.get("usage")
                    if not isinstance(usage, dict):
                        usage = {}
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                        if type(usage.get(key)) is int and usage[key] >= 0:
                            run.usage[key] = run.usage.get(key, 0) + usage[key]
                            timing.setdefault("usage", {})[key] = usage[key]
                    if type(usage.get("cost")) in (int, float) and isfinite(usage["cost"]) and usage["cost"] >= 0:
                        timing.setdefault("usage", {})["cost"] = usage["cost"]
                    choice = (event.get("choices") or [None])[0]
                    if choice is None:
                        continue
                    if choice.get("finish_reason"):
                        reason = choice["finish_reason"]
                        run.stream_shape["finish_reasons"].append(reason if reason in ("stop", "tool_calls", "length", "content_filter", "function_call") else "other")
                    if choice.get("finish_reason") == "length":
                        raise ProviderFailure("The model reached its answer limit before finishing. Ask a narrower question.")
                    delta = choice.get("delta", {})
                    # Deliberately ignore provider reasoning fields: only public answer content is processed.
                    for tool in delta.get("tool_calls") or []:
                        run.stream_shape["tool_chunks"] += 1
                        current = tools.setdefault(tool["index"], {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        current["id"] += tool.get("id", "")
                        for key in ("name", "arguments"):
                            current["function"][key] += tool.get("function", {}).get(key, "")
                    composed = [tool for tool in tools.values() if tool["function"]["name"] == "compose_answer"]
                    if composed:
                        arguments = composed[0]["function"]["arguments"]
                        try:
                            if len(tools) != 1:
                                raise ValueError("An answer cannot mix composition with data tools.")
                            for section in complete_sections(arguments)[section_count:]:
                                rendered = render_section(section, run)
                                section_count += 1
                                emitted += rendered
                                await run.emit("answer_delta", delta=rendered)
                        except ValueError as error:
                            raise NarrativeFailure(emitted, arguments, str(error)) from error
                    content = delta.get("content") or ""
                    if content:
                        run.stream_shape["content_chunks"] += 1
                    draft += content
                    pending += content
                    while "\n\n" in pending and not tools:
                        paragraph, pending = pending.split("\n\n", 1)
                        try:
                            rendered = run.expand(paragraph + "\n\n")
                        except ValueError as error:
                            raise NarrativeFailure(emitted, draft, str(error)) from error
                        emitted += rendered
                        await run.emit("answer_delta", delta=rendered)
                break
    if tools:
        if len(tools) == 1 and next(iter(tools.values()))["function"]["name"] == "compose_answer":
            arguments = next(iter(tools.values()))["function"]["arguments"]
            try:
                if draft.strip():
                    raise ValueError("Invalid structured answer.")
                sections = validate_complete(arguments)
                # Streaming renders sections as they complete; any it could not see (for example when another
                # field came first) are rendered now instead of rejecting a valid answer.
                if len(sections) < section_count:
                    raise ValueError("Invalid structured answer.")
                rest = "".join(render_section(section, run) for section in sections[section_count:])
                if run.describing_pending and not run.figures_shown and not run.repaired:
                    raise ValueError("Describing words such as 'sharp' or 'modest' need the figure they describe in the answer.")
            except ValueError as error:
                raise NarrativeFailure(emitted, arguments, str(error)) from error
            if rest:
                emitted += rest
                await run.emit("answer_delta", delta=rest)
            return [], emitted, arguments
        if emitted:
            raise ValueError("A tool response mixed answer content and tool calls.")
        return list(tools.values()), "", ""
    try:
        rendered = run.expand(pending)
    except ValueError as error:
        raise NarrativeFailure(emitted, draft, str(error)) from error
    if rendered:
        await run.emit("answer_delta", delta=rendered)
    return [], emitted + rendered, draft


async def _economy_checklist(run, messages):
    for indicator_id in ("gdp_growth", "inflation_cpi", "unemployment"):
        if indicator_id in run.indicators or run.calls >= MAX_CALLS:
            continue
        if not any(item["id"] == indicator_id for item in run.catalog["indicators"]):
            continue
        context_args = _selection(run.context).model_dump()
        context_args.update(indicator_id=indicator_id, transform="level", base_period=None)
        # The UI selection may be monthly or quarterly; align its range to this indicator's frequency.
        frequency = next(item["frequency"] for item in run.catalog["indicators"] if item["id"] == indicator_id)
        for field in ("start_period", "end_period"):
            period = context_args.get(field)
            if period:
                context_args[field] = conform(period, frequency, end=field == "end_period")
        years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", run.message)
        if len(years) == 2:
            context_args.update(start_period=years[0], end_period=years[1])
        skill_call = {"id": f"skill_{run.calls + 1}", "type": "function", "function": {"name": "analyze_series", "arguments": _json(context_args)}}
        messages.append({"role": "assistant", "content": None, "tool_calls": [skill_call]})
        result = await run.execute("analyze_series", context_args)
        messages.append({"role": "tool", "tool_call_id": skill_call["id"], "content": _json(result)})


async def _model_loop(run, message, context, conversation, client):
    messages = _messages(message, context, conversation, run)
    if run.followup_year or run.since_followup or run.direct_summary or run.direct_explanation or run.explanation_followup:
        call = {"id": "followup_year", "type": "function", "function": {
            "name": "analyze_series", "arguments": _json(_selection(run.context).model_dump())}}
        messages.append({"role": "assistant", "content": None, "tool_calls": [call]})
        result = await run.execute("analyze_series", _selection(run.context).model_dump())
        messages.append({"role": "tool", "tool_call_id": call["id"], "content": _json(result)})
        if run.direct_explanation and "error" not in result:
            query = {"query": "GDP growth"}
            call = {"id": "official_context", "type": "function", "function": {
                "name": "find_publications", "arguments": _json(query)}}
            messages.append({"role": "assistant", "content": None, "tool_calls": [call]})
            result = await run.execute("find_publications", query)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": _json(result)})
        if run.economy:
            await _economy_checklist(run, messages)
    named = _named_countries(message, run.catalog)
    years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", message)
    # An explicitly confirmed UI country needs no paid planning round for this fixed checklist.
    if run.economy and len(years) in (0, 2) and named == set(run.context["countries"]) and not re.search(r"compar|versus|\bvs\b|\bwith\b|chart|plot|graph|\bUS\b|\bUK\b|\b(?:last|past|previous)\b", message, re.I):
        await _economy_checklist(run, messages)
    repaired = False
    format_retry = False
    committed = ""
    for round_no in range(MAX_ROUNDS):
        await run.emit("status", phase="waiting_model", message="Analyzing the question and verified facts.", round=round_no + 1)
        # Keep tools available for compound requests; compact results rather than
        # prematurely forcing an answer after the first successful lookup.
        require_tool = run.calls == 0 and bool(re.search(r"GDP|growth|population|inflation|summari|news|release|headline|compar|chart|worst|recover|source|available|indicator|econom|analy[sz]|interpret|why|explain|what about|how about", message, re.I))
        economy_complete = run.economy and {"gdp_growth", "inflation_cpi", "unemployment"}.issubset(
            {scope["indicator_id"] for scope in run.selections.values()})
        # The economy checklist is complete; spend its remaining budget on synthesis.
        ready = ((economy_complete or run.direct_summary or run.followup_year or run.since_followup) and not run.explanation) or (run.explanation and run.context_searched and run.selections)
        tools = [] if repaired or ready or run.calls >= MAX_CALLS else _schemas(publications=run.explanation, actions=run.wants_action, chart=run.wants_chart, releases=run.wants_news)
        compose = narrative_schema(run.facts, run.evidence) if run.evidence or repaired or ready else None
        body = _body(messages, tools, require_tool, compose=compose)
        run.max_request_bytes = max(run.max_request_bytes, len(_json(body).encode()))
        try:
            calls, rendered, arguments = await _model_turn(client, body, run)
            if arguments:
                run.proposed_steps = proposed_next_steps(arguments)
        except NarrativeFailure as error:
            run.rejections.append(error.reason)
            if run.on_rejected:
                run.on_rejected({"reason": error.reason, "draft": error.draft, "published_prefix": error.emitted})
            # A rewrite that ignored the answer format (no tool call, or plain prose) gets one more try while rounds remain.
            if repaired and not format_retry and round_no < MAX_ROUNDS - 1 and error.reason in _FORMAT_FAILURES:
                format_retry = True
                messages[0]["content"] += "\nYou must call compose_answer now; do not write prose outside it."
                continue
            if repaired or round_no == MAX_ROUNDS - 1:
                raise
            repaired = True
            run.repaired = True
            committed = error.emitted
            await run.emit("status", phase="checking_answer", message="Checking the wording against the calculated facts.")
            messages[0]["content"] += ("\nUse compose_answer. Place figures as {{F#}} slots, declare every comparison in claims, and cite evidence_ids. "
                                       "Text may name observed years, but must not type measurements. Omit unsupported benchmarks and causes. "
                                       f"The previous draft was rejected: {error.reason}")
            if committed:
                messages.append({"role": "assistant", "content": committed})
                messages.append({"role": "user", "content": "The preceding paragraphs are already displayed. Compose only the remaining explanation without repeating them. Keep figures in fact_ids."})
            continue
        if not calls:
            if not rendered.strip():
                raise ValueError("The model returned no usable answer.")
            return committed + rendered
        if committed:
            raise ValueError("The model requested more tools after publishing its answer.")
        if len(calls) > MAX_CALLS - run.calls:
            raise ValueError("The tool budget was exhausted before the analysis completed.")
        messages.append({"role": "assistant", "content": None, "tool_calls": calls})
        for call in calls:
            if not call["id"] or not call["function"]["name"]:
                raise ValueError("The model returned an invalid tool request.")
            try:
                raw = json.loads(call["function"]["arguments"])
            except ValueError:
                raw = None
            result = await run.execute(call["function"]["name"], raw)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": _json(result)})
        # The economy skill has a defined evidence checklist. Once the model resolves
        # country/window, execute the remaining registered diagnostics directly.
        if run.economy and run.selections:
            await _economy_checklist(run, messages)
    raise ValueError("The tool-round budget was exhausted before the analysis completed.")


async def answer(message, context, conversation, context_revision, service, *, client=None, app_state=None, releases=None, _on_event=None, _on_rejected=None):
    if not isinstance(message, str) or not message.strip() or len(message) > 2000:
        raise ValueError("Question must contain between one and two thousand characters.")
    if type(context_revision) is not int or context_revision < 0 or not isinstance(conversation, list):
        raise ValueError("Invalid conversation revision or history.")
    _validate_selection(_selection(context), service.catalog())
    run = _Run(service, context, message, conversation, _on_event, releases)
    run.on_rejected = _on_rejected
    run.app_state = app_state if isinstance(app_state, dict) else None
    await run.emit("status", phase="checking_context", message="Resolving the question and analysis context.")
    mode, fallback = capabilities()["agent_mode"], False
    failure_reason = None
    retry_after_seconds = None
    streamed = []
    original_emit = run.emit

    async def emit(event, **data):
        if event == "answer_delta":
            if not streamed:
                run.first_text_seconds = round(time.monotonic() - run.started, 3)
            streamed.append(data["delta"])
        await original_emit(event, **data)
    run.emit = emit
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            if mode == "disabled":
                fallback = True
                run.warnings.append("Live AI analysis is not configured on this server.")
                rendered = "Live AI analysis is not configured on this server. You can still explore the official data, compare countries and inspect calculations in Explore."
                await run.emit("answer_delta", delta=rendered)
            elif mode == "fixture":
                fallback = True
                run.warnings.append("Fixture mode: this is a calculated response, not live AI analysis.")
                raw = {"indicator_id": run.context["indicator_id"]}
                years = re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", message)
                if len(years) == 2:
                    raw.update(start_period=years[0], end_period=years[1])
                if re.search(r"chart|plot|graph", message, re.I):
                    raw["chart_type"] = "bar" if re.search(r"\bbar\b", message, re.I) else "line"
                await run.execute("analyze_series", raw)
                rendered = run.fallback("Fixture mode.")
                await run.emit("answer_delta", delta=rendered)
            else:
                if _safe_task(message) != message:
                    await run.emit("answer_delta", delta="I can’t access credentials, read private files or execute code. I’ll answer the separate public-data question.\n\n")
                if client is None:
                    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as owned_client:
                        rendered = await _model_loop(run, message, context, conversation, owned_client)
                else:
                    rendered = await _model_loop(run, message, context, conversation, client)
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, ProviderFailure) as error:
        fallback = True
        failure_reason = type(error).__name__
        if isinstance(error, ProviderFailure):
            retry_after_seconds = error.retry_after_seconds
        if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError):
            failure_reason = str(error) if str(error) in ("Unknown fact marker.", "Unknown evidence citation.", "Numerical statements must use verified fact markers.", "The draft used an unverified numerical claim or citation.", "The analysis exceeds the input budget. Ask a shorter or narrower question.", "The model returned no usable answer.", "A tool response mixed answer content and tool calls.", "The tool-round budget was exhausted before the analysis completed.") else "Invalid model response"
        reason = ("The analysis time budget was reached." if isinstance(error, TimeoutError) else error.message if isinstance(error, ProviderFailure) else "I couldn't produce a verified explanation for this request. Please retry.")
        run.warnings.append(reason)
        if run.active_tool:
            run.trace.append({"name": run.active_tool["name"], "ok": False})
            await run.emit("tool_result", **run.active_tool, ok=False)
            run.active_tool = None
        tail = ("\n\n" if streamed else "") + run.fallback(reason)
        await run.emit("answer_delta", delta=tail)
        rendered = "".join(streamed)
    # A view request still works when the model does not: read it by rule and change the view.
    if fallback and run.wants_action and not run.actions:
        requested = app_actions.parse(message, run.catalog, run.app_state)
        if requested:
            action, omitted, changes = app_actions.plan(requested, run.catalog, run.app_state, message)
            if action:
                run.actions.append({"action": action, "omitted": omitted, "changes": changes, "by_rule": True})
                await run.emit("app_action", action=action, omitted=omitted, changes=changes)
    rendered = "".join(streamed) if streamed else rendered
    steps = suggestions.build(run.proposed_steps, run, message, fallback)
    result = {"request_id": uuid.uuid4().hex, "context_revision": context_revision, "request_context": context,
            "resolved_context": run.context, "answer_markdown": rendered, "evidence": run.evidence,
            "chart_spec": run.chart, "charts": run.charts, "app_actions": run.actions, "next_steps": steps, "tool_trace": run.trace, "fallback": fallback,
            "warnings": list(dict.fromkeys(run.warnings)), "retry_after_seconds": retry_after_seconds,
            "diagnostics": {"max_request_bytes": run.max_request_bytes, "failure": failure_reason,
                            "provider_limit": run.provider_limit, "usage": run.usage or None,
                            "model_requests": run.model_requests, "rejections": run.rejections, "timings": run.timings,
                            "first_text_seconds": run.first_text_seconds,
                            "provider_stream_error": run.provider_stream_error, "stream_shape": run.stream_shape,
                            "canonicalized_sentences": run.canonicalized_sentences, "tool_errors": run.tool_errors}}
    if mode == "live":
        telemetry.record_answer(result, model=provider()[3], question=message, seconds=time.monotonic() - run.started,
                                tool_io=run.tool_io)
    return result


async def stream_answer(message, context, conversation, context_revision, service, *, client=None, app_state=None, releases=None):
    queue = asyncio.Queue(maxsize=32)

    async def produce():
        try:
            result = await answer(message, context, conversation, context_revision, service, client=client, app_state=app_state, releases=releases, _on_event=queue.put)
            await queue.put({"event": "result", "data": result})
        except ValueError:
            await queue.put({"event": "error", "data": {"code": "INVALID_REQUEST", "message": "The analysis request is invalid."}})
        except Exception:
            telemetry.log("ask_stream_failed", level=logging.ERROR, exc_info=True)
            await queue.put({"event": "error", "data": {"code": "AGENT_STREAM_ERROR", "message": "The analysis could not be completed."}})
        await queue.put(None)

    producer = asyncio.create_task(produce())
    try:
        while (event := await queue.get()) is not None:
            yield event
    finally:
        producer.cancel()
        with suppress(asyncio.CancelledError):
            await producer
