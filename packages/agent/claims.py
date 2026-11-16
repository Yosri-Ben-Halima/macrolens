"""Checks for comparisons the narrator declares between verified facts.

Rules (decided in the Ask agent map, "Which comparisons the agent may assert and how they are checked"):
- Both sides need verified figures. Across indicators only direction (rose, fell) is allowed.
- Country comparisons use the same period, or the sentence names both periods.
- Near-ties (under 0.2 percentage points, or 2% for levels) are "about the same", never plainly higher or lower;
  a hedged direction ("slightly higher", "edged up") is accepted when the direction is right.
- "Steadily", "every year" and "continuously" need every step to move in the stated direction.
- A sentence that ranks or orders two or more figures or countries must declare the comparison.
- "X stayed above Y throughout" (or consistently, every year) must hold in every shared period of the cited series.
"""

import re

RELATIONS = ("greater", "less", "max_of", "min_of", "about_same", "rose", "fell")
_ORDERING = ("greater", "less", "max_of", "min_of", "about_same")
_STEADY = re.compile(r"\b(?:steadily|every year|each year|continuously|consistently|year after year|without interruption)\b", re.I)
_ORDER_WORDS = re.compile(
    r"\b(?:strongest|weakest|deepest|shallowest|highest|lowest|largest|smallest|biggest|sharpest|steepest|fastest|slowest|best|worst"
    r"|(?:higher|lower|stronger|weaker|faster|slower|deeper|larger|smaller|bigger|greater|sharper|steeper) than"
    r"|more than|less than|exceed\w*|outpac\w*|ahead of|behind|outperform\w*|lagg?\w*)\b", re.I)
_HEDGE = re.compile(r"\b(?:slightly|marginally|barely|fractionally|a touch|a little|edg(?:ed|es|ing)|ticked|just (?:above|below|over|under))\b", re.I)
_VERB = {"rose": "rise", "fell": "fall"}
_YEAR = re.compile(r"(?<!\d)(?:1[89]|20)\d{2}(?!\d)")


def _percent_like(unit):
    return isinstance(unit, str) and (unit.startswith("percent") or unit == "percentage points")


def near_tie(a, b, unit):
    if _percent_like(unit):
        return abs(a - b) < 0.2
    return abs(a - b) <= 0.02 * max(abs(a), abs(b))


def _series_key(fact):
    return fact.get("indicator") or fact.get("evidence_id")


def _observations(evidence, fact):
    item = next((item for item in evidence if item.get("evidence_id") == fact.get("evidence_id")), None)
    rows = (item or {}).get("data", {}).get("observations", [])
    return sorted((row for row in rows if row.get("country") == fact.get("country") and isinstance(row.get("value"), (int, float))
                   and not row.get("quality_flag")),
                  key=lambda row: row["period"])


def check(claim, facts, sentence, evidence):
    """Return None when the declared comparison holds, otherwise a short reason."""
    relation, left, right = claim.get("relation"), claim.get("left"), list(claim.get("right") or [])
    if relation not in RELATIONS:
        return f"Unknown comparison {relation!r}."
    # A figure compared with itself says nothing; ignore it.
    right = [fid for fid in right if fid != left]
    if not right and claim.get("right"):
        return None
    ids = [left, *right]
    if not right or any(fid not in facts for fid in ids):
        return "A comparison refers to a figure that does not exist."
    items = [facts[fid] for fid in ids]
    if any(not isinstance(item.get("value"), (int, float)) for item in items):
        return "A comparison needs a verified figure on both sides."
    first, others = items[0], items[1:]
    units = {item.get("unit") for item in items}
    if relation in _ORDERING:
        if len({_series_key(item) for item in items}) > 1:
            return "Different indicators may only be compared by direction (rose or fell)."
        if len(units) > 1:
            return "The figures compared have different units."
        if len({item.get("country") for item in items}) > 1 and len({item.get("period") for item in items}) > 1:
            named = set(_YEAR.findall(sentence))
            if not {str(item.get("period"))[:4] for item in items} <= named:
                return "The figures come from different periods; name both periods."
    unit = first.get("unit")
    a = first["value"]
    if relation in ("greater", "less"):
        b = others[0]["value"]
        holds = a > b if relation == "greater" else a < b
        if near_tie(a, b, unit) and not (holds and _HEDGE.search(sentence)):
            return "The figures are about the same; do not call one higher or lower. Say they were about the same and declare about_same."
        return None if holds else f"{first.get('display')} is not {'greater' if relation == 'greater' else 'less'} than {others[0].get('display')}."
    if relation in ("max_of", "min_of"):
        values = [item["value"] for item in others]
        best = max(values) if relation == "max_of" else min(values)
        if near_tie(a, best, unit):
            return "The top figures are about the same; do not rank them."
        holds = a > best if relation == "max_of" else a < best
        return None if holds else f"{first.get('display')} is not the {'largest' if relation == 'max_of' else 'smallest'} of the figures compared."
    if relation == "about_same":
        return None if near_tie(a, others[0]["value"], unit) else "The figures differ too much to be called about the same."
    # rose or fell: two periods of one series. The order the model lists them in does not matter.
    later = others[0]
    if first.get("country") != later.get("country") or _series_key(first) != _series_key(later):
        return "A rise or fall must compare two periods of the same series."
    if not first.get("period") or not later.get("period") or str(first["period"]) == str(later["period"]):
        return "A rise or fall must compare two different periods."
    if str(first["period"]) > str(later["period"]):
        first, later = later, first
        a = first["value"]
    b = later["value"]
    if near_tie(a, b, unit) and not ((b > a) == (relation == "rose") and b != a and _HEDGE.search(sentence)):
        return "The change is too small to call a rise or a fall. Say the value was about the same and declare about_same."
    if (b > a) != (relation == "rose"):
        return f"The series did not {_VERB[relation]} between {first['period']} and {later['period']}."
    if _STEADY.search(sentence):
        rows = [row for row in _observations(evidence, first) if str(first["period"]) <= row["period"] <= str(later["period"])]
        steps = [current["value"] - previous["value"] for previous, current in zip(rows, rows[1:])]
        if not steps or any((step <= 0) if relation == "rose" else (step >= 0) for step in steps):
            return f"The series did not {_VERB[relation]} in every period between {first['period']} and {later['period']}."
    return None


def undeclared(text, slots, facts, country_labels):
    """True when a sentence ranks or orders two or more figures or countries without declaring a comparison."""
    if not _ORDER_WORDS.search(text):
        return False
    countries = {facts[fid].get("country") for fid in slots if fid in facts} - {None}
    named = {label for label in country_labels if re.search(r"\b" + re.escape(label) + r"\b", text)}
    return len(set(slots)) >= 2 or len(countries) >= 2 or len(named) >= 2


_ALWAYS = re.compile(r"\b(?:throughout|every year|each year|every period|in all years|consistently|always|at all times|without exception)\b", re.I)
_ABOVE = re.compile(r"\b(?:above|higher than|ahead of|stronger than|faster than|greater than|outpac\w*|outperform\w*|exceed\w*)\b", re.I)
_BELOW = re.compile(r"\b(?:below|lower than|behind|weaker than|slower than|trail\w*|lagg?\w*)\b", re.I)


def persistent_order(sentence, evidence, references, countries):
    """For "X stayed above Y throughout", check every shared period of each cited series. Returns a reason or None.

    countries maps a country's label to its code. The country named first is the one said to be above or below.
    Years named in the sentence ("since 2010", "2019-2024") limit the periods checked.
    """
    if not _ALWAYS.search(sentence):
        return None
    above, below = _ABOVE.search(sentence), _BELOW.search(sentence)
    if bool(above) == bool(below):
        return None
    found = []
    for label, code in countries.items():
        match = re.search(r"\b" + re.escape(label) + r"\b", sentence)
        if match:
            found.append((match.start(), code, label))
    found = sorted(found)
    named = list(dict.fromkeys((code, label) for _, code, label in found))
    if len(named) != 2:
        return None
    (subject, subject_label), (other, other_label) = named
    years = sorted(_YEAR.findall(sentence))
    start, end = (years[0], years[-1] if len(years) > 1 else "9999") if years else ("0000", "9999")
    for item in evidence:
        if item.get("evidence_id") not in references:
            continue
        values = {}
        for row in (item.get("data") or {}).get("observations", []):
            if isinstance(row.get("value"), (int, float)) and start <= str(row.get("period"))[:4] <= end:
                values.setdefault(str(row["period"]), {})[row.get("country")] = row["value"]
        shared = [(period, pair) for period, pair in sorted(values.items()) if subject in pair and other in pair]
        if len(shared) < 2:
            continue
        broken = [period for period, pair in shared if (pair[subject] <= pair[other] if above else pair[subject] >= pair[other])]
        if broken:
            side = "above" if above else "below"
            return f"{subject_label} was not {side} {other_label} in every period ({broken[0]} is an exception); describe the periods separately."
    return None
