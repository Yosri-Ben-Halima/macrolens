"""Small, deterministic statements the narrator may quote without doing arithmetic."""

from calendar import month_name
from math import isfinite

from packages.analytics import compare, summarize


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _period(period):
    if "-Q" in period:
        return f"Q{period[6]} {period[:4]}"
    if len(period) == 7:
        year, month = map(int, period.split("-"))
        return f"{month_name[month]} {year}"
    return period


def _next(period):
    if len(period) == 4:
        return str(int(period) + 1)
    if "-Q" in period:
        year, quarter = int(period[:4]), int(period[6])
        return f"{year + (quarter == 4):04d}-Q{1 if quarter == 4 else quarter + 1}"
    year, month = map(int, period.split("-"))
    return f"{year + (month == 12):04d}-{1 if month == 12 else month + 1:02d}"


def _number(value):
    # Display rounding only; full precision remains in the evidence series.
    if not value:
        return "0"
    # Keep two significant digits for tiny values instead of rounding them to "0" or "-0".
    text = f"{value:,.2f}" if abs(value) >= 0.005 else f"{value:.2g}"
    return text.rstrip("0").rstrip(".") if "." in text and "e" not in text else text


def _value(value, unit):
    if unit.startswith("percent") and unit != "percentage points":
        return f"{_number(value)}%"
    if unit.startswith("index,"):
        return f"{_number(value)} ({unit})"
    if unit == "persons":
        for scale, name in ((1e9, "billion"), (1e6, "million")):
            if abs(value) >= scale:
                return f"{_number(value / scale)} {name} people"
        return f"{_number(value)} people"
    return f"{_number(value)} {unit}"


def level_facts(series: dict, labels: dict[str, str], base: str) -> list[dict]:
    """Real GDP against its level in a base year, by chaining annual growth rates."""
    facts = []
    for country in series["countries"]:
        rates = {row["period"]: row["value"] for row in series["observations"]
                 if row["country"] == country and _finite(row["value"]) and not row.get("quality_flag")}
        levels, level, period = {}, 100.0, _next(base)
        while period in rates:  # a missing year breaks the chain
            level *= 1 + rates[period] / 100
            levels[period] = level
            period = _next(period)
        if not levels:
            continue
        latest = max(levels)
        lowest = min(levels, key=levels.get)
        lowest = lowest if levels[lowest] < 100 else None
        returned = next((year for year, value in levels.items() if lowest and year > lowest and value >= 100), None)
        for year in dict.fromkeys((lowest, returned, latest)):
            if year is None:
                continue
            value = levels[year]
            display = f"{_number(abs(value - 100))}% {'above' if value >= 100 else 'below'} its {base} level"
            note = " (its lowest point)" if year == lowest else " (the first year back at or above it)" if year == returned else ""
            text = f"{labels.get(country, country)}: real GDP in {year} was {display}{note}, chained from annual growth rates."
            facts.append({"kind": "level", "country": country, "text": text, "quote": f"{display} in {year}{note}", "value": value, "period": year,
                          "unit": f"percent of {base} level", "display": display})
    return facts


def build_facts(series: dict, labels: dict[str, str], limit: int = 24, *, trajectory=False) -> list[dict]:
    """Bound narrative facts to observed values; reserve room for a shared-period comparison."""
    if limit <= 0:
        return []
    transform = series.get("transform", "level")
    unit = series["indicator"]["unit"]
    if transform in ("pct_change", "yoy"):
        unit = "percent"
    elif transform == "index_100":
        unit = "index points"
    change_unit = "percentage points" if unit.startswith("percent") else unit
    facts = []
    for summary in summarize(series):
        country = summary["country"]
        label = labels.get(country, country)
        rows = sorted(
            (r for r in series["observations"] if r["country"] == country and _finite(r["value"]) and not r.get("quality_flag")),
            key=lambda row: row["period"],
        )

        def add(kind, text, quote=None, value=None, period=None, fact_unit=None, from_period=None):
            fact = {"kind": kind, "country": country, "text": text, "quote": quote or text}
            if _finite(value):
                # Numeric fields let the narrator place the figure in a sentence and let comparisons be checked.
                fact.update(value=value, period=period, unit=fact_unit or unit, display=_value(value, fact_unit or unit))
                if from_period:
                    fact["from_period"] = from_period
            facts.append(fact)

        if not rows:
            add("missing", f"No observed values for {label} in the selected range.")
            continue
        first, latest = rows[0], rows[-1]
        if len(rows) == 1:
            # One observation has no minimum, recovery or change to report.
            quote = f"{_value(latest['value'], unit)} in {_period(latest['period'])}"
            add("latest", f"{label}: observed value was {quote}.", quote, latest["value"], latest["period"])
            continue
        minimum = min(rows, key=lambda row: row["value"])
        maximum = max(rows, key=lambda row: row["value"])
        if trajectory:
            selected = rows if len(rows) <= 12 else sorted(
                {row["period"]: row for row in [first, minimum, maximum, *rows[-8:]]}.values(),
                key=lambda row: row["period"],
            )
            points = "; ".join(f"{_period(row['period'])}: {_value(row['value'], unit)}" for row in selected)
            qualifier = "observed trajectory" if len(selected) == len(rows) else "selected observations (not a continuous trajectory)"
            add("trajectory", f"{label}: {qualifier} — {points}.", points)
        for kind, row in (("first", first), ("latest", latest), ("minimum", minimum)):
            quote = f"{_value(row['value'], unit)} in {_period(row['period'])}"
            add(kind, f"{label}: {kind} observed value was {quote}.", quote, row["value"], row["period"])
        next_period = _next(minimum["period"])
        following = next((r for r in rows if r["period"] == next_period), None)
        if following:
            add("next_after_minimum", f"{label}: the next calendar period after the minimum, {_period(next_period)}, recorded {_value(following['value'], unit)}.", f"{_value(following['value'], unit)} in {_period(next_period)}", following["value"], next_period)
            change = following["value"] - minimum["value"]
            if _finite(change):
                add("recovery", f"{label}: change from the minimum in {_period(minimum['period'])} to {_period(next_period)} was {_value(change, change_unit)}.", f"{_value(change, change_unit)} between {_period(minimum['period'])} and {_period(next_period)}", change, next_period, change_unit, minimum["period"])
        elif minimum is not latest:
            # Only report a gap inside the observed range; after the last observation it is just outside the selection.
            add("next_after_minimum", f"{label}: no observed value in {_period(next_period)}, the next calendar period after the minimum in {_period(minimum['period'])}; recovery change is unavailable.")
        add("maximum", f"{label}: maximum observed value was {_value(maximum['value'], unit)} in {_period(maximum['period'])}.", f"{_value(maximum['value'], unit)} in {_period(maximum['period'])}", maximum["value"], maximum["period"])
        add("mean", f"{label}: mean of {summary['n']} observed values from {_period(first['period'])} to {_period(latest['period'])} was {_value(summary['mean'], unit)}.", f"{_value(summary['mean'], unit)} across {summary['n']} observed periods from {_period(first['period'])} to {_period(latest['period'])}", summary["mean"], latest["period"], None, first["period"])
        change = latest["value"] - first["value"]
        if _finite(change):
            add("net_change", f"{label}: first-to-last change from {_period(first['period'])} to {_period(latest['period'])} was {_value(change, change_unit)}.", f"{_value(change, change_unit)} between {_period(first['period'])} and {_period(latest['period'])}", change, latest["period"], change_unit, first["period"])

    comparison_facts = []
    if len(series["countries"]) >= 2:
        comparison = compare(series)["comparison"]
        baseline = series["countries"][0]
        first = labels.get(baseline, baseline)
        values = comparison["values"]
        largest = None
        if len(values) > 2:
            ordered = sorted(values, key=values.get)
            low, high = ordered[0], ordered[-1]
            gap = values[high] - values[low]
            if _finite(gap):
                quote = f"{_value(gap, comparison['unit'])} in {_period(comparison['period'])} ({labels.get(high, high)} minus {labels.get(low, low)})"
                largest = {"kind": "largest_gap", "text": f"The largest gap across all selected countries was {quote}.", "quote": quote,
                           "value": gap, "period": comparison["period"], "unit": comparison["unit"], "display": _value(gap, comparison["unit"])}
        for country in series["countries"][1:limit + (0 if largest else 1)]:
            second = labels.get(country, country)
            difference = comparison["values"][baseline] - comparison["values"][country] if comparison["period"] else None
            if comparison["period"] and _finite(difference):
                text = f"{first} minus {second} at the latest shared observed period, {_period(comparison['period'])}, was {_value(difference, comparison['unit'])}."
                quote = f"{_value(difference, comparison['unit'])} in {_period(comparison['period'])} ({first} minus {second}, latest shared observation)"
            else:
                text = f"{first} and {second}: no finite difference is available at a shared observed period."
                quote = text
            entry = {"kind": "comparison", "text": text, "quote": quote}
            if comparison["period"] and _finite(difference):
                entry.update(value=difference, period=comparison["period"], unit=comparison["unit"], display=_value(difference, comparison["unit"]))
            comparison_facts.append(entry)
        if largest:
            comparison_facts.append(largest)
    if len(series["countries"]) > 2:
        order = ("trajectory", "latest", "missing", "minimum", "next_after_minimum", "recovery", "first", "maximum", "mean", "net_change")
        facts = [fact for kind in order for fact in facts if fact["kind"] == kind]
    return facts[: max(0, limit - len(comparison_facts))] + comparison_facts
