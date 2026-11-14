"""Streamable answer sections: model interpretation plus server-owned numerical claims."""

import json
import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError

_QUANTITY_UNIT = re.compile(r"\d\s*(?:%|percent\b|percentage|persons\b|people\b|dollars\b|USD\b|EUR\b|million\b|billion\b)|[$€£]\s*\d", re.I)

# The same measurements spelled out ("about one and a half percent") must also come from facts.
_WORD_QUANTITY = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
    r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|half|quarter|third)\b"
    r"[\w\s-]{0,24}?\b(?:percent|per\s+cent|percentage\s+points?|million|billion|trillion)\b", re.I)


def _quantity(text):
    return _QUANTITY_UNIT.search(text) or _WORD_QUANTITY.search(text)


# Hyphenated names such as COVID-19 or G-20 are words, not measurements.
_NAMED_TERM = re.compile(r"(?<![\w-])[A-Za-z]+-\d{1,2}(?![\w.,%])")


def without_named_terms(text):
    return _NAMED_TERM.sub(" ", text)


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: StrictStr = Field(max_length=2000)
    # A three-country comparison needs several facts per country in one section.
    fact_ids: list[StrictStr] = Field(max_length=12)
    evidence_ids: list[StrictStr] = Field(max_length=6)


def schema(facts, evidence):
    return {"type": "function", "function": {"name": "compose_answer",
        "description": "Finish with interpretation in text, fact_ids for measurements and evidence_ids for citations. Observed years are allowed in text; measurements are not.",
        "parameters": {"type": "object", "additionalProperties": False, "required": ["sections"], "properties": {
            "sections": {"type": "array", "maxItems": 6, "items": {"type": "object", "additionalProperties": False,
                "required": ["text", "fact_ids", "evidence_ids"], "properties": {
                    "text": {"type": "string", "description": "Explain significance. You may name observed years, but do not copy measurements or reference markers."},
                    "fact_ids": {"type": "array", "maxItems": 12, "items": {"type": "string", "enum": list(facts) or [""]}},
                    "evidence_ids": {"type": "array", "maxItems": 6, "items": {"type": "string", "enum": [item["evidence_id"] for item in evidence] or [""]}},
                }}}}}}}


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated answer field.")
        result[key] = value
    return result


_DECODER = json.JSONDecoder(object_pairs_hook=_object)


def complete_sections(raw):
    opening = re.match(r'\s*\{\s*"sections"\s*:\s*\[', raw)
    if not opening:
        return []
    sections, position = [], opening.end()
    while True:
        while position < len(raw) and raw[position].isspace():
            position += 1
        if position == len(raw) or raw[position] == "]":
            return sections
        if sections:
            if raw[position] != ",":
                return sections
            position += 1
            while position < len(raw) and raw[position].isspace():
                position += 1
        try:
            section, position = _DECODER.raw_decode(raw, position)
        except json.JSONDecodeError:
            return sections
        sections.append(section)
        if len(sections) > 6:
            raise ValueError("Answer section budget exceeded.")


def validate_complete(raw):
    payload = _DECODER.decode(raw)
    if not isinstance(payload, dict) or set(payload) != {"sections"} or not isinstance(payload["sections"], list) or not 1 <= len(payload["sections"]) <= 6:
        raise ValueError("Invalid structured answer.")
    return payload["sections"]


def public_arguments(raw):
    """Recognize only complete public compose calls; never unwrap reasoning or other tools."""
    if not isinstance(raw, str) or len(raw) > 20_000:
        return None
    tagged = re.fullmatch(r"\s*<function=compose_answer>\s*(\{.*\})\s*</function>\s*", raw, re.S)
    if tagged:
        return tagged[1]
    try:
        payload = _DECODER.decode(raw)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    if set(payload) == {"sections"}:
        return raw
    if payload.get("name") == "compose_answer" and set(payload) <= {"name", "arguments", "parameters"}:
        arguments = payload.get("arguments", payload.get("parameters"))
        return json.dumps(arguments) if isinstance(arguments, dict) else arguments if isinstance(arguments, str) else None
    return None


def _claim_key(fact):
    return fact["evidence_id"], fact.get("country"), fact.get("quote", fact["text"]), fact.get("publication_url")


def _bind_inline(sentence, fact_ids, run, years):
    """Accept exact observation quotations only within one explicit country/indicator."""
    facts = [(fid, run.facts[fid]) for fid in fact_ids]
    countries = {fact.get("country") for _, fact in facts}
    evidence_ids = {fact["evidence_id"] for _, fact in facts}
    if len(countries) != 1 or None in countries or len(evidence_ids) != 1:
        return None
    country = next(iter(countries))
    label = next((item["label"] for item in run.catalog["countries"] if item["code"] == country), country)
    data = next(item["data"] for item in run.evidence if item["evidence_id"] in evidence_ids)
    indicator = data.get("indicator", {}).get("label")
    if not indicator or not re.search(r"\b" + re.escape(label) + r"\b", sentence, re.I) or not re.search(re.escape(indicator), sentence, re.I):
        return None
    if any(item["code"] != country and re.search(r"\b" + re.escape(item["label"]) + r"\b", sentence, re.I) for item in run.catalog["countries"]):
        return None
    spans, seen = [], set()
    for fid, fact in facts:
        if fact["kind"] not in ("first", "latest", "minimum", "maximum", "next_after_minimum") or " in " not in fact.get("quote", ""):
            continue
        key = _claim_key(fact)
        if key in seen or key in run.rendered_claims:
            continue
        seen.add(key)
        amount, period = fact["quote"].rsplit(" in ", 1)
        amount_pattern = r"(?<![\w.,+\-])" + re.escape(amount).replace(r"\ ", r"\s+").replace("%", r"\s*%") + r"(?!\w)"
        full_pattern = amount_pattern + r"\s+in\s+" + re.escape(period).replace(r"\ ", r"\s+") + r"(?!\w)"
        matches = list(re.finditer(full_pattern, sentence, re.I))
        replacement = fact["quote"]
        if not matches and data.get("indicator", {}).get("frequency") == "A" and len(period) == 4:
            amounts = list(re.finditer(amount_pattern, sentence, re.I))
            without_amount = re.sub(amount_pattern, "", sentence, flags=re.I)
            mentioned_years = set(re.findall(r"(?<!\w)\d{4}(?!\w)", without_amount))
            if len(amounts) == 1 and mentioned_years == {period}:
                matches, replacement = amounts, amount
        for match in matches:
            if not any(match.start() < end and match.end() > start for start, end, _, _ in spans):
                spans.append((match.start(), match.end(), replacement, fid))
    if not spans:
        return None
    validation, rendered = sentence, sentence
    for start, end, replacement, _ in sorted(spans, reverse=True):
        validation = validation[:start] + " " + validation[end:]
        rendered = rendered[:start] + replacement + rendered[end:]
    checked = without_named_terms(validation)
    if any(number not in years for number in re.findall(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?", checked)) or _quantity(checked):
        return None
    return rendered, validation, {fid for _, _, _, fid in spans}


def render(section, run):
    try:
        section = Section.model_validate(section)
    except ValidationError as error:
        raise ValueError("Invalid structured answer section.") from error
    if any(fid not in run.facts for fid in section.fact_ids):
        raise ValueError("Unknown fact marker.")
    if set(section.evidence_ids) - {item["evidence_id"] for item in run.evidence}:
        raise ValueError("Unknown evidence citation.")
    references = set(section.evidence_ids) | {run.facts[fid]["evidence_id"] for fid in section.fact_ids}
    years = {row["period"][:4] for item in run.evidence if item["evidence_id"] in references
             for row in item["data"].get("observations", []) if row.get("value") is not None}
    years |= {period[:4] for eid, selection in run.selections.items() if eid in references
              for period in (selection.get("start_period"), selection.get("end_period")) if period}
    years |= {publication["published_at"][:4] for item in run.evidence if item["evidence_id"] in references
              for publication in item["data"].get("publications", [])}
    # Years the user typed are their own words, not measurements (e.g. "no monthly data for 2024").
    years |= set(re.findall(r"(?<!\d)(?:1[89]|20)\d{2}(?!\d)", getattr(run, "message", "") or ""))
    # The resolved analysis range is the conversation's own interval, not a measurement.
    years |= {str(period)[:4] for period in ((getattr(run, "context", None) or {}).get("start_period"), (getattr(run, "context", None) or {}).get("end_period")) if period}
    retained, validation_parts, inline_ids = [], [], set()
    for sentence in re.split(r"(?<=[.!?])\s+", section.text):
        normalized = unicodedata.normalize("NFKC", sentence)
        checked = without_named_terms(normalized)
        numbers = re.findall(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?", checked)
        copied_measurement = (any(character.isnumeric() and not unicodedata.normalize("NFKC", character).isdecimal() for character in sentence)
                              or any(number not in years for number in numbers)
                              or _quantity(checked))
        if copied_measurement:
            # Measurements have one representation; replace the whole assertion,
            # including any wrong attribution, with the selected scoped facts below.
            if not section.fact_ids:
                raise ValueError("Keep measurements in fact_ids and citations in evidence_ids.")
            bound = _bind_inline(normalized, section.fact_ids, run, years)
            if bound:
                rendered, validation, used = bound
                retained.append(rendered)
                validation_parts.append(validation)
                inline_ids.update(used)
            else:
                run.canonicalized_sentences += 1
        else:
            retained.append(normalized)
            validation_parts.append(normalized)
    text = " ".join(retained)
    run.expand(" ".join(validation_parts), allow_years=years)
    if not text and not section.fact_ids:
        raise ValueError("Empty answer section.")
    if text:
        refs = list(dict.fromkeys([*section.evidence_ids, *(run.facts[fid]["evidence_id"] for fid in inline_ids)]))
        if refs:
            text += " " + " ".join(f"[{eid}]" for eid in refs)
    parts = [text] if text else []
    new_claims = {_claim_key(run.facts[fid]) for fid in inline_ids}
    for fid in section.fact_ids:
        fact = run.facts[fid]
        key = _claim_key(fact)
        if key not in new_claims and key not in run.rendered_claims:
            parts.append(fact["statement"] + f" [{fact['evidence_id']}]")
            new_claims.add(key)
    run.rendered_claims.update(new_claims)
    return "\n\n".join(parts) + "\n\n" if parts else ""
