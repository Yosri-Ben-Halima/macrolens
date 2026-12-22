"""Data Foundry: assemble a custom dataset from verified series, with a transparent feasibility report.

Every value comes from DataService.series, so gaps, estimate flags and provenance match Explore.
Nothing is interpolated; a finer series becomes coarser only when every sub-period is observed.
"""

import asyncio
import csv
import io
import json

from packages.data.service import DomainError

MAX_ROWS = 250_000
PREVIEW_ROWS = 8
SIZE_SAMPLE = 20_000
LONG_COLUMNS = [
    ("country", "string", "ISO3 country code"),
    ("country_name", "string", "Country or economy name"),
    ("period", "string", "Observation period (YYYY, YYYY-Qn or YYYY-MM)"),
    ("variable", "string", "MacroLens indicator id"),
    ("variable_label", "string", "Indicator name"),
    ("value", "float", "Observed or transformed value; empty when missing"),
    ("unit", "string", "Unit after transform"),
    ("transform", "string", "Transform applied"),
    ("base_period", "string", "Index base period, if any"),
    ("status", "string", "Provider status: E estimate, missing, incomplete_period"),
    ("aggregation", "string", "How the value was derived from source periods"),
    ("source", "string", "Official provider"),
    ("source_code", "string", "Provider series code"),
    ("source_url", "string", "Provider request URL"),
    ("retrieved_at", "string", "When the provider data was retrieved"),
    ("data_mode", "string", "snapshot or live"),
    ("is_fallback", "bool", "True when a failed refresh fell back to the snapshot"),
]


def _unit(indicator, transform, base):
    if transform == "index_100":
        return f"index ({base} = 100)"
    return "percent change" if transform in ("pct_change", "yoy") else indicator["unit"]


PER_YEAR = {"A": 1, "Q": 4, "M": 12}
NAMES = {"A": "annual", "Q": "quarterly", "M": "monthly"}
ADVERBS = {"A": "annually", "Q": "quarterly", "M": "monthly"}
SOURCES = {"world_bank": "World Bank", "oecd": "OECD"}


def _periods(start, end, frequency):
    years = range(start, end + 1)
    if frequency == "A":
        return [str(y) for y in years]
    if frequency == "Q":
        return [f"{y}-Q{q}" for y in years for q in range(1, 5)]
    return [f"{y}-{m:02d}" for y in years for m in range(1, 13)]


def _bucket(period, target):
    """The coarser target period a source period falls in (target A, or target Q from monthly)."""
    return period[:4] if target == "A" else f"{period[:4]}-Q{(int(period[5:7]) - 1) // 3 + 1}"


def _aggregate(observations, source, target):
    """Mean of source values per target period, only when every sub-period is observed."""
    size = PER_YEAR[source] // PER_YEAR[target]
    buckets = {}
    for row in observations:
        buckets.setdefault(_bucket(row["period"], target), []).append(row)
    result = {}
    for period, rows in buckets.items():
        values = [r["value"] for r in rows if r["value"] is not None]
        if len(values) == size:
            estimate = any(r.get("status") == "E" for r in rows)
            result[period] = {"value": sum(values) / size, "status": "E" if estimate else "",
                              "aggregation": f"mean of {size} {NAMES[source]} values"}
        else:
            result[period] = {"value": None, "status": "incomplete_period",
                              "aggregation": f"only {len(values)} of {size} {NAMES[source]} values observed"}
    return result


async def assemble(service, recipe):
    """Return (report, rows). The report says what is feasible and why; rows are empty when blocked."""
    catalog = service.catalog()
    indicators = {item["id"]: item for item in catalog["indicators"]}
    names = {item["code"]: item["label"] for item in catalog["countries"]}
    variables, countries = recipe["variables"], recipe["countries"]
    interval, layout, start, end = recipe["interval"], recipe["layout"], recipe["start_year"], recipe["end_year"]
    checks = []

    def check(key, label, status, detail):
        checks.append({"id": key, "label": label, "status": status, "detail": detail})

    def report(**extra):
        failed = any(item["status"] == "fail" for item in checks)
        warned = any(item["status"] == "warn" for item in checks)
        return {"verdict": "blocked" if failed else "warnings" if warned else "ready", "checks": checks,
                "stats": None, "coverage": [], "columns": [], "preview": [], "lineage": [], **extra}

    # 1. Recipe
    problems = [f"Unknown variable {v['id']}." for v in variables if v["id"] not in indicators]
    problems += [f"{indicators[v['id']]['label']} does not allow {v['transform']}." for v in variables
                 if v["id"] in indicators and v["transform"] not in indicators[v["id"]]["allowed_transforms"]]
    problems += [f"Unknown country {c}." for c in countries if c not in names]
    if problems:
        check("recipe", "Recipe is valid", "fail", " ".join(problems))
        return report(), []
    check("recipe", "Recipe is valid", "pass",
          f"{len(variables)} variable{'s' * (len(variables) != 1)}, {len(countries)} "
          f"{'country' if len(countries) == 1 else 'countries'}, {start}–{end}, "
          f"{NAMES[interval]} interval, {layout} layout.")

    # 2. Interval
    def frequency(variable):
        return indicators[variable["id"]]["frequency"]

    too_coarse = [v for v in variables if PER_YEAR[frequency(v)] < PER_YEAR[interval]]
    aggregated = [v for v in variables if PER_YEAR[frequency(v)] > PER_YEAR[interval]]
    if too_coarse:
        check("interval", "Interval matches the sources", "fail", " ".join(
            f"{indicators[v['id']]['label']} is published {ADVERBS[frequency(v)]}." for v in too_coarse)
            + " MacroLens never splits values into finer periods: choose a coarser interval or remove "
            + ("it." if len(too_coarse) == 1 else "them."))
    elif aggregated:
        check("interval", "Interval matches the sources", "pass", " ".join(
            f"{indicators[v['id']]['label']} becomes the {NAMES[interval]} mean of its {NAMES[frequency(v)]} values."
            for v in aggregated) + " Only periods with every sub-period observed get a value; others stay empty.")
    else:
        check("interval", "Interval matches the sources", "pass",
              f"Every variable is published {ADVERBS[interval]}; values are used as published.")

    # 3. Country support
    usable = [v for v in variables if PER_YEAR[frequency(v)] >= PER_YEAR[interval]]
    covered = {v["id"]: [c for c in countries if c in indicators[v["id"]]["countries"]] for v in usable}
    unsupported = [(indicators[v["id"]]["label"], len(countries) - len(covered[v["id"]])) for v in usable
                   if len(covered[v["id"]]) < len(countries)]
    orphaned = [indicators[v["id"]]["label"] for v in usable if not covered[v["id"]]]
    if orphaned:
        check("countries", "Countries are covered", "fail",
              f"{', '.join(orphaned)} covers none of the chosen countries.")
    elif unsupported:
        check("countries", "Countries are covered", "warn", "; ".join(
            f"{label} is not published for {n} chosen {'country' if n == 1 else 'countries'}"
            for label, n in unsupported) + ". Those cells stay empty.")
    else:
        check("countries", "Countries are covered", "pass", "Every variable is published for every chosen country.")

    if any(item["status"] == "fail" for item in checks):
        return report(), []

    # Fetch every variable through the same path Explore uses.
    async def fetch(variable):
        source = _periods(start, end, frequency(variable))
        try:
            return await service.series(
                variable["id"], covered[variable["id"]], source[0], source[-1],
                variable["transform"], variable.get("base_period") if variable["transform"] == "index_100" else None)
        except DomainError as error:
            return error

    fetched = await asyncio.gather(*(fetch(v) for v in usable))
    transform_errors = [f"{indicators[v['id']]['label']}: {r.message}" for v, r in zip(usable, fetched)
                        if isinstance(r, DomainError)]
    if transform_errors:
        check("transforms", "Transforms can be computed", "fail", " ".join(transform_errors))
        return report(), []

    periods = _periods(start, end, interval)
    cells, coverage, lineage, columns_meta = {}, [], [], []
    for variable, series in zip(usable, fetched):
        indicator = indicators[variable["id"]]
        by_country = {}
        for row in series["observations"]:
            by_country.setdefault(row["country"], []).append(row)
        sources = {item["country"]: item for item in series["lineage"]}
        for country in countries:
            if country not in sources:
                coverage.append({"variable": variable["id"], "country": country, "supported": False,
                                 "observed": 0, "expected": len(periods), "first": None, "last": None})
                continue
            rows = by_country.get(country, [])
            if indicator["frequency"] != interval:
                values = _aggregate(rows, indicator["frequency"], interval)
            else:
                values = {r["period"]: {"value": r["value"], "status": r.get("status") or "",
                                        "aggregation": "as published"} for r in rows}
            observed = [p for p in periods if values.get(p, {}).get("value") is not None]
            coverage.append({"variable": variable["id"], "country": country, "supported": True,
                             "observed": len(observed), "expected": len(periods),
                             "first": observed[0] if observed else None, "last": observed[-1] if observed else None})
            for period in periods:
                cells[(variable["id"], country, period)] = values.get(
                    period, {"value": None, "status": "missing", "aggregation": "no source observation"})
        base = series.get("base_period")
        unit = _unit(indicator, variable["transform"], base)
        first = series["lineage"][0]
        lineage.append({"variable": variable["id"], "label": indicator["label"], "source": indicator["source"],
                        "source_code": indicator["source_code"], "source_url": first["source_url"],
                        "retrieved_at": first["retrieved_at"], "data_mode": first["data_mode"],
                        "snapshot_version": first.get("snapshot_version"),
                        "is_fallback": any(item["is_fallback"] for item in series["lineage"]),
                        "unit": unit, "transform": variable["transform"], "base_period": base,
                        "frequency": indicator["frequency"]})
        columns_meta.append((variable, indicator, unit, base, sources))

    # 4. Observations in the window
    grid = list(cells.values())
    observed_cells = sum(cell["value"] is not None for cell in grid)
    empty = [f"{indicators[c['variable']]['label']} · {names[c['country']]}" for c in coverage
             if c["supported"] and not c["observed"]]
    if not observed_cells:
        check("window", "Observations exist in the window", "fail",
              f"No observation exists for this recipe between {start} and {end}.")
    elif empty:
        check("window", "Observations exist in the window", "warn",
              f"{len(empty)} variable·country pair{'s' * (len(empty) != 1)} have no observation in {start}–{end}: "
              + ", ".join(empty[:4]) + ("…" if len(empty) > 4 else "."))
    else:
        check("window", "Observations exist in the window", "pass",
              f"Every supported variable·country pair has observations in {start}–{end}.")

    # 5. Completeness (over the full requested grid, including unsupported pairs)
    grid_size = len(variables) * len(countries) * len(periods)
    completeness = observed_cells / grid_size if grid_size else 0
    check("completeness", "Completeness", "warn" if completeness < 0.5 else "pass",
          f"{observed_cells:,} of {grid_size:,} requested cells are observed ({completeness:.1%}). "
          "Missing cells stay empty; nothing is interpolated or forward-filled.")

    # Rows
    rows = []
    if layout == "long":
        for variable, indicator, unit, base, sources in columns_meta:
            for country in countries:
                if country not in sources:
                    continue
                source = sources[country]
                for period in periods:
                    cell = cells[(variable["id"], country, period)]
                    rows.append({"country": country, "country_name": names[country], "period": period,
                                 "variable": variable["id"], "variable_label": indicator["label"],
                                 "value": cell["value"], "unit": unit, "transform": variable["transform"],
                                 "base_period": base or "", "status": cell["status"],
                                 "aggregation": cell["aggregation"], "source": source["source"],
                                 "source_code": source["source_code"], "source_url": source["source_url"],
                                 "retrieved_at": source["retrieved_at"], "data_mode": source["data_mode"],
                                 "is_fallback": source["is_fallback"]})
        columns = [{"name": name, "type": kind, "description": text} for name, kind, text in LONG_COLUMNS]
    else:
        names_by_variable = {}
        columns = [{"name": name, "type": kind, "description": text} for name, kind, text in LONG_COLUMNS[:3]]
        for variable, indicator, unit, base, _ in columns_meta:
            name = variable["id"] if variable["transform"] == "level" else f"{variable['id']}__{variable['transform']}"
            names_by_variable[variable["id"]] = name
            columns.append({"name": name, "type": "float", "unit": unit,
                            "description": f"{indicator['label']} ({unit})"})
        for country in countries:
            for period in periods:
                row = {"country": country, "country_name": names[country], "period": period}
                for variable, *_ in columns_meta:
                    row[names_by_variable[variable["id"]]] = cells.get(
                        (variable["id"], country, period), {"value": None})["value"]
                rows.append(row)
    if recipe["missing"] == "drop":
        value_names = ["value"] if layout == "long" else [c["name"] for c in columns[3:]]
        rows = [row for row in rows if all(row[name] is not None for name in value_names)]

    # 6. Size
    if not rows:
        check("size", "Dataset size", "fail",
              "Dropping incomplete rows leaves no rows. Keep gaps, widen the years or choose fewer variables.")
    elif len(rows) > MAX_ROWS:
        check("size", "Dataset size", "fail",
              f"{len(rows):,} rows exceeds the {MAX_ROWS:,}-row limit. Narrow the years or countries.")
    else:
        check("size", "Dataset size", "pass", f"{len(rows):,} rows × {len(columns)} columns.")

    # 7. Provenance
    fallback = [item["label"] for item in lineage if item["is_fallback"]]
    estimates = sum(cell["status"] == "E" for cell in grid)
    modes = sorted({item["data_mode"] for item in lineage})
    detail = f"Data mode: {', '.join(modes)}. Sources: " + ", ".join(
        sorted({SOURCES.get(item["source"], item["source"]) for item in lineage})) + "."
    if estimates:
        detail += f" {estimates:,} provider estimate{'s' * (estimates != 1)} are flagged (status E)."
    if fallback:
        check("provenance", "Provenance is traceable", "warn",
              f"Provider refresh failed for {', '.join(fallback)}; the verified snapshot is used. " + detail)
    else:
        check("provenance", "Provenance is traceable", "pass", detail)

    blocked = any(item["status"] == "fail" for item in checks)
    stats = {"rows": len(rows), "columns": len(columns), "grid_cells": grid_size,
             "observed_cells": observed_cells, "completeness": completeness, "periods": len(periods)}
    result = report(stats=stats, coverage=coverage, columns=columns, lineage=lineage,
                    preview=rows[:PREVIEW_ROWS])
    return result, [] if blocked else rows


def to_csv(columns, rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=[c["name"] for c in columns])
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "" if value is None else str(value).lower() if isinstance(value, bool) else value
                         for key, value in row.items()})
    return output.getvalue()


def file_size(report, rows, file_format):
    """Bytes of the file `rows` would build. A CSV above SIZE_SAMPLE rows is estimated from evenly spaced rows."""
    if not rows:
        return None
    columns = report["columns"]
    if file_format == "parquet":
        return {"bytes": len(to_parquet(columns, rows, report)), "estimated": False}
    sample = rows[::-(-len(rows) // SIZE_SAMPLE)]
    header = len(to_csv(columns, []).encode())
    body = len(to_csv(columns, sample).encode()) - header
    return {"bytes": header + round(body * len(rows) / len(sample)), "estimated": len(sample) < len(rows)}


def to_parquet(columns, rows, report):
    import pyarrow as pa
    import pyarrow.parquet as pq

    types = {"string": pa.string(), "float": pa.float64(), "bool": pa.bool_()}
    schema = pa.schema([pa.field(c["name"], types[c["type"]], metadata={"description": c["description"]})
                        for c in columns])
    # Provenance travels inside the file, not only in the UI.
    schema = schema.with_metadata({"macrolens": json.dumps(
        {"lineage": report["lineage"], "checks": report["checks"], "stats": report["stats"]}, ensure_ascii=False)})
    table = pa.Table.from_pylist(rows, schema=schema)
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    return buffer.getvalue()
