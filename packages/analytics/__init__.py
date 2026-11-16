"""Pure, auditable calculations over normalized observations."""

from collections import defaultdict
from math import isfinite
from statistics import mean, stdev


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _usable(row):
    """Finite and not flagged as a placeholder, copy or backfill (see packages.data.quality)."""
    return _finite(row["value"]) and not row.get("quality_flag")


def _previous(period, frequency, annual):
    if frequency == "A":
        return str(int(period) - 1)
    if frequency != "M":
        raise ValueError("Only annual and monthly observations are supported.")
    year, month = map(int, period.split("-"))
    if annual:
        return f"{year - 1:04d}-{month:02d}"
    return f"{year - (month == 1):04d}-{12 if month == 1 else month - 1:02d}"


def transform_observations(observations, transform, frequency="A", base_period=None, allowed_transforms=None):
    """Return (rows, calculation, warnings), preserving gaps and observation flags."""
    allowed = (
        allowed_transforms if allowed_transforms is not None else ["level", "pct_change", "yoy", "index_100"]
    )
    if transform not in allowed or transform not in ("level", "pct_change", "yoy", "index_100"):
        raise ValueError(
            "This transformation is not valid for this indicator; published rates stay as published."
        )
    if transform == "level":
        return [dict(row) for row in observations], None, []
    if transform == "index_100" and not base_period:
        raise ValueError("Choose an observed positive base period for index 100.")
    lookup = {(r["country"], r["period"]): r["value"] for r in observations}
    flagged = {(r["country"], r["period"]): r for r in observations if r.get("quality_flag")}
    if len(lookup) != len(observations):
        raise ValueError("Duplicate country/period observations cannot be transformed.")
    if transform == "index_100":
        for country in {r["country"] for r in observations}:
            base = lookup.get((country, base_period))
            if not _finite(base) or base <= 0:
                raise ValueError(f"{country} has no observed positive value in base period {base_period}.")
    result, inputs, warnings = [], [], []
    for row in observations:
        period = row["period"]
        denominator_period = (
            base_period if transform == "index_100" else _previous(period, frequency, transform == "yoy")
        )
        numerator = row["value"]
        denominator = lookup.get((row["country"], denominator_period))
        value = None
        if _finite(numerator) and _finite(denominator) and denominator != 0:
            if transform == "index_100":
                value = 100 * numerator / denominator if numerator > 0 else None
            else:
                value = 100 * (numerator / denominator - 1)
            if value is not None and not isfinite(value):
                value = None
        if value is None:
            warnings.append(
                f"{row['country']} {period}: missing or invalid operands for {transform}; left as a gap."
            )
        derived = {**row, "value": value}
        # A result computed from a flagged operand inherits the flag, so it is shown but not used.
        source = flagged.get((row["country"], period)) or flagged.get((row["country"], denominator_period))
        if source and value is not None:
            derived.update(quality_flag=source["quality_flag"], quality_note=source.get("quality_note"))
        result.append(derived)
        inputs.append(
            {
                "country": row["country"],
                "period": period,
                "operands": [
                    {"period": period, "value": numerator},
                    {"period": denominator_period, "value": denominator},
                ],
                "result": value,
            }
        )
    formula = "100 * value / base_value" if transform == "index_100" else "100 * (value / previous_value - 1)"
    return result, {"method": transform, "formula": formula, "inputs": inputs}, warnings


def summarize(series):
    """Descriptive statistics use only finite, unflagged observations and sample standard deviation."""
    grouped = defaultdict(list)
    for row in series["observations"]:
        if _usable(row):
            grouped[row["country"]].append(row)
    result = []
    for country in series["countries"]:
        rows = sorted(grouped[country], key=lambda row: row["period"])
        values = [r["value"] for r in rows]
        result.append(
            {
                "country": country,
                "n": len(values),
                "start": rows[0]["period"] if rows else None,
                "end": rows[-1]["period"] if rows else None,
                "mean": mean(values) if values else None,
                "min": min(values) if values else None,
                "max": max(values) if values else None,
                "stddev": stdev(values) if len(values) > 1 else None,
                "latest": values[-1] if values else None,
                "latest_period": rows[-1]["period"] if rows else None,
                "calculation": {
                    "method": "finite_observation_sample_summary",
                    "formula": {"mean": "sum(values) / n", "stddev": "sqrt(sum((value - mean)^2) / (n - 1))"},
                    "operands": [{"period": r["period"], "value": r["value"]} for r in rows],
                    "sources": series.get("lineage", []),
                },
            }
        )
    return result


def compare(series):
    """Compare at the latest shared finite period; difference is first minus second."""
    countries = series["countries"]
    grouped = {country: {} for country in countries}
    for row in series["observations"]:
        if row["country"] in grouped and _usable(row):
            grouped[row["country"]][row["period"]] = row["value"]
    shared = set.intersection(*(set(grouped[c]) for c in countries)) if countries else set()
    period = max(shared) if shared else None
    values = {c: grouped[c][period] for c in countries} if period else {}
    warnings = list(series.get("warnings", []))
    if not period:
        warnings.append("No common observed period; an endpoint difference cannot be calculated.")
    if len(countries) < 2:
        warnings.append("Select at least two countries for an endpoint difference.")
    difference = values[countries[0]] - values[countries[1]] if period and len(countries) >= 2 else None
    unit = series["indicator"]["unit"]
    if series.get("transform") in ("pct_change", "yoy") or (
        series.get("transform", "level") == "level" and unit.startswith("percent")
    ):
        unit = "percentage points"
    elif series.get("transform") == "index_100":
        unit = "index points"
    operands = [values[c] for c in countries[:2]] if period else []
    comparison = {
        "period": period,
        "countries": list(countries),
        "values": values,
        "difference": difference,
        "unit": unit,
        "calculation": {
            "method": "aligned_endpoint_difference",
            "formula": "first_country_value - second_country_value",
            "operands": operands,
            "period": period,
            "sources": series.get("lineage", []),
        },
    }
    if len(countries) > 2:
        warnings.append(
            "Endpoint difference uses the first two countries; displayed values share a period across all selected countries."
        )
    return {"series": series, "summary": summarize(series), "comparison": comparison, "warnings": warnings}
