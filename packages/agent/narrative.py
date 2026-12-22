"""Streamable answer sections: model interpretation plus server-owned numerical claims."""

import json
import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError

from packages.agent import claims as comparisons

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


_SLOT = re.compile(r"\{\{(F\d+)\}\}")
_DESCRIBING = re.compile(r"\b(?:sharp(?:ly)?|modest(?:ly)?|strong(?:ly)?|weak(?:ly)?|steep(?:ly)?|dramatic(?:ally)?|slight(?:ly)?|robust|sluggish|marked(?:ly)?)\b", re.I)


class Claim(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    relation: StrictStr
    left: StrictStr
    right: list[StrictStr] = Field(min_length=1, max_length=6)


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # Figures appear as {{F#}} slots that the server fills with verified values.
    text: StrictStr = Field(max_length=2000)
    # Legacy: facts to list after the text. A three-country comparison needs several facts per country.
    fact_ids: list[StrictStr] = Field(default_factory=list, max_length=12)
    evidence_ids: list[StrictStr] = Field(default_factory=list, max_length=6)
    claims: list[Claim] = Field(default_factory=list, max_length=6)


def schema(facts, evidence):
    return {"type": "function", "function": {"name": "compose_answer",
        "description": "Finish with sentences that place verified figures as {{F#}} slots, declared comparisons in claims, and evidence_ids for citations. Observed years are allowed in text; typed measurements are not.",
        "parameters": {"type": "object", "additionalProperties": False, "required": ["sections"], "properties": {
            "sections": {"type": "array", "maxItems": 6, "items": {"type": "object", "additionalProperties": False,
                "required": ["text", "evidence_ids"], "properties": {
                    "text": {"type": "string", "description": "Interpretation in plain sentences. Write each figure as a {{F#}} slot using a fact id, e.g. 'growth fell to {{F3}} in 2020'; never type numbers. Observed years are allowed."},
                    "claims": {"type": "array", "maxItems": 6, "description": "Every comparison the text makes between figures: higher or lower (greater, less), highest or lowest of several (max_of, min_of), about the same (about_same), or a rise or fall over time within one series (rose, fell; left is the earlier fact).",
                        "items": {"type": "object", "additionalProperties": False, "required": ["relation", "left", "right"], "properties": {
                            "relation": {"type": "string", "enum": list(comparisons.RELATIONS)},
                            "left": {"type": "string", "description": "A fact id, e.g. F3"},
                            "right": {"type": "array", "minItems": 1, "maxItems": 6, "items": {"type": "string"}}}}},
                    "evidence_ids": {"type": "array", "maxItems": 6, "items": {"type": "string", "enum": [item["evidence_id"] for item in evidence] or [""]}},
                }}},
            "next_steps": {"type": "array", "maxItems": 3, "description": "Up to three useful next steps: a follow-up question, a view change the app can make (request: a short instruction such as 'show unemployment for France and Germany as bars'), or opening sources.",
                "items": {"type": "object", "additionalProperties": False, "required": ["kind", "label"], "properties": {
                    "kind": {"type": "string", "enum": ["question", "view", "sources"]},
                    "label": {"type": "string", "maxLength": 80},
                    "request": {"type": "string", "maxLength": 160}}}}}}}}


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


def _unwrap_list(value):
    """Some providers do not enforce the schema and send an array as JSON text; a string that decodes to a list is accepted."""
    if isinstance(value, str):
        try:
            decoded = _DECODER.decode(value)
        except ValueError:
            return value
        return decoded if isinstance(decoded, list) else value
    return value


def _payload(raw):
    """Decode a compose_answer call. Some providers do not enforce the schema and send `sections` as JSON text,
    sometimes with the rest of the answer (next_steps) inside that text; both shapes are restored."""
    payload = _DECODER.decode(raw)
    if isinstance(payload, dict) and isinstance(payload.get("sections"), str):
        text = payload["sections"]
        unwrapped = _unwrap_list(text)
        if isinstance(unwrapped, list):
            payload["sections"] = unwrapped
        else:
            try:
                inner = _DECODER.decode('{"sections": ' + text + "}")
            except ValueError:
                inner = None
            if isinstance(inner, dict) and isinstance(inner.get("sections"), list) and set(inner) <= {"sections", "next_steps"}:
                payload.update(inner)
    if isinstance(payload, dict) and isinstance(payload.get("sections"), list):
        sections = [section for section in payload["sections"] if isinstance(section, dict)]
        for section in sections:
            if isinstance(section.get("claims"), str):
                section["claims"] = _unwrap_list(section["claims"])
        # Claims sent beside the sections instead of inside them go to the section that shows their figures.
        if "claims" in payload:
            loose = _unwrap_list(payload.pop("claims"))
            if not isinstance(loose, list) or not sections:
                raise ValueError("Invalid structured answer.")
            for claim in loose:
                ids = [claim.get("left"), *(claim.get("right") or [])] if isinstance(claim, dict) else []
                home = next((section for section in sections if any("{{" + str(fid) + "}}" in str(section.get("text", "")) for fid in ids)), sections[0])
                home.setdefault("claims", [])
                if isinstance(home["claims"], list):
                    home["claims"].append(claim)
    return payload


def proposed_next_steps(raw):
    """The model's suggested next steps, unvalidated; the server checks them before showing any."""
    try:
        payload = _payload(raw) if isinstance(raw, str) else None
    except ValueError:
        return []
    steps = _unwrap_list(payload.get("next_steps")) if isinstance(payload, dict) else None
    return steps[:6] if isinstance(steps, list) else []


def validate_complete(raw):
    payload = _payload(raw)
    if not isinstance(payload, dict) or "sections" not in payload or not set(payload) <= {"sections", "next_steps"} or not isinstance(payload["sections"], list) or not 1 <= len(payload["sections"]) <= 6:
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
    if "sections" in payload and set(payload) <= {"sections", "next_steps"}:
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


def _fail(run, reason):
    """A failing sentence gets one rewrite (the answer is re-requested with the reason); after that, its verified figures stand in."""
    if not getattr(run, "repaired", False):
        raise ValueError(reason)
    failures = getattr(run, "check_failures", None)
    if failures is not None:
        failures.append(reason)


def _covering(sentence, claims, run, labels):
    """The declared comparisons that involve at least two of the countries the sentence names."""
    code = {item["label"]: item["code"] for item in run.catalog["countries"]} if getattr(run, "catalog", None) else {}
    named = {code[label] for label in labels if label in code and re.search(r"\b" + re.escape(label) + r"\b", sentence)}
    covering = []
    for claim in claims:
        countries = {run.facts[fid].get("country") for fid in (claim.left, *claim.right) if fid in run.facts}
        if len(countries & named) >= 2:
            covering.append(claim)
    return covering


_DIRECTION_BEFORE = re.compile(r"\b(?:fell|fall|falls|dropped|drop|declined|decline|decreased|decrease|contracted|shrank|lost|down)\s+(?:by\s+)?$", re.I)


def _fill(sentence, run):
    """Fill each slot with its verified value; after a falling verb, show the size of the change without a minus sign."""
    def value(match):
        fact = run.facts[match[1]]
        display = fact["display"]
        before = sentence[:match.start()]
        if display.startswith("-") and _DIRECTION_BEFORE.search(before) and fact.get("kind") in ("net_change", "recovery", "comparison", "largest_gap"):
            return display[1:]
        return display
    return _SLOT.sub(value, sentence)


def _check_slotted(sentence, slots, relevant, run, years, labels, references=()):
    """Return (reason, text without slots); reason is None when every slot and comparison checks out."""
    stripped = _SLOT.sub(" ", sentence)
    if any(fid not in run.facts or "display" not in run.facts[fid] for fid in slots):
        return "A figure slot names a fact that does not exist.", stripped
    checked = without_named_terms(stripped)
    typed = (any(number not in years for number in re.findall(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?", checked))
             or _quantity(checked) or any(character.isnumeric() and not character.isdecimal() for character in stripped))
    if typed:
        return "A figure was typed instead of placed in a slot.", stripped
    for claim in relevant:
        reason = comparisons.check(claim.model_dump(), run.facts, sentence, run.evidence)
        if reason:
            return reason, stripped
    if not relevant and comparisons.undeclared(stripped, slots, run.facts, labels):
        return "A sentence ranks or orders figures without declaring the comparison in claims.", stripped
    reason = comparisons.persistent_order(stripped, run.evidence, set(references) | {run.facts[fid]["evidence_id"] for fid in slots}, _country_codes(run))
    if reason:
        return reason, stripped
    return None, stripped


def _country_codes(run):
    return {item["label"]: item["code"] for item in run.catalog["countries"]} if getattr(run, "catalog", None) else {}


def render(section, run):
    try:
        section = Section.model_validate(section)
    except ValidationError as error:
        raise ValueError("Invalid structured answer section.") from error
    if any(fid not in run.facts for fid in section.fact_ids):
        raise ValueError("Unknown fact marker.")
    slotted = [fid for fid in _SLOT.findall(section.text) if fid in run.facts]
    claimed = [fid for claim in section.claims for fid in (claim.left, *claim.right) if fid in run.facts]
    if set(section.evidence_ids) - {item["evidence_id"] for item in run.evidence}:
        raise ValueError("Unknown evidence citation.")
    references = set(section.evidence_ids) | {run.facts[fid]["evidence_id"] for fid in (*section.fact_ids, *slotted, *claimed)}
    years = {row["period"][:4] for item in run.evidence if item["evidence_id"] in references
             for row in item["data"].get("observations", []) if row.get("value") is not None}
    years |= {period[:4] for eid, selection in run.selections.items() if eid in references
              for period in (selection.get("start_period"), selection.get("end_period")) if period}
    years |= {publication["published_at"][:4] for item in run.evidence if item["evidence_id"] in references
              for publication in (*item["data"].get("publications", []), *item["data"].get("items", []))}
    # Years the user typed are their own words, not measurements (e.g. "no monthly data for 2024").
    years |= set(re.findall(r"(?<!\d)(?:1[89]|20)\d{2}(?!\d)", getattr(run, "message", "") or ""))
    # The resolved analysis range is the conversation's own interval, not a measurement.
    years |= {str(period)[:4] for period in ((getattr(run, "context", None) or {}).get("start_period"), (getattr(run, "context", None) or {}).get("end_period")) if period}
    retained, validation_parts, inline_ids = [], [], set()
    labels = [item["label"] for item in run.catalog["countries"]] if getattr(run, "catalog", None) else []
    attached = set()
    # Describing words need a figure somewhere in the answer; a summary section may come before the figures.
    if section.text and _DESCRIBING.search(section.text) and not slotted and not section.fact_ids:
        run.describing_pending = True
    if slotted or section.fact_ids:
        run.figures_shown = True
    for sentence in re.split(r"(?<=[.!?])\s+", section.text):
        normalized = unicodedata.normalize("NFKC", sentence)
        slots = _SLOT.findall(normalized)
        if slots:
            relevant = [claim for claim in section.claims if claim.left in slots or set(claim.right) & set(slots)]
            attached.update(id(claim) for claim in relevant)
            reason, stripped = _check_slotted(normalized, slots, relevant, run, years, labels, references)
            if reason is None:
                retained.append(_fill(normalized, run))
                validation_parts.append(stripped)
                inline_ids.update(slots)
            else:
                fallback = [fid for fid in dict.fromkeys([*slots, *(fid for claim in relevant for fid in (claim.left, *claim.right))]) if fid in run.facts]
                _fail(run, reason)
                fresh = [fid for fid in fallback if _claim_key(run.facts[fid]) not in run.rendered_claims and fid not in inline_ids]
                retained.extend(run.facts[fid]["statement"] + f" [{run.facts[fid]['evidence_id']}]" for fid in fresh)
                inline_ids.update(fallback)
            continue
        persistent = comparisons.persistent_order(normalized, run.evidence, references, _country_codes(run))
        if persistent:
            _fail(run, persistent)
            continue
        if comparisons.undeclared(normalized, [], run.facts, labels):
            covering = _covering(normalized, section.claims, run, labels)
            if not covering:
                _fail(run, "A sentence ranks or orders countries without declaring the comparison in claims.")
                continue
            attached.update(id(claim) for claim in covering)
            reason = next((reason for claim in covering if (reason := comparisons.check(claim.model_dump(), run.facts, normalized, run.evidence))), None)
            if reason:
                _fail(run, reason)
                continue
        checked = without_named_terms(normalized)
        numbers = re.findall(r"(?<!\w)[+-]?\d+(?:,\d{3})*(?:\.\d+)?", checked)
        copied_measurement = (any(character.isnumeric() and not unicodedata.normalize("NFKC", character).isdecimal() for character in sentence)
                              or any(number not in years for number in numbers)
                              or _quantity(checked))
        if copied_measurement:
            # Measurements have one representation; replace the whole assertion,
            # including any wrong attribution, with the selected scoped facts below.
            if not section.fact_ids:
                _fail(run, "A figure was typed instead of placed in a {{F#}} slot.")
                run.canonicalized_sentences += 1
                continue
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
            text += "".join(f" [{eid}]" for eid in refs if not text.rstrip().endswith(f"[{eid}]") and f"[{eid}]" not in text[-40:])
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
