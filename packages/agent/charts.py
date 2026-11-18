"""Vega-Lite charts from the model: it writes the description, the server fills in verified rows."""

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictStr

MAX_CHARTS = 2
MAX_SPEC_CHARS = 6000
MARKS = {"bar", "line", "area", "point", "circle", "square", "tick", "rule", "rect", "boxplot",
         "errorbar", "errorband", "arc", "trail", "text"}
# Columns of every filled row; transforms may add more through "as".
FIELDS = {"country", "country_label", "period", "year", "date", "value", "indicator", "unit"}
# Outside resources, links, inline data and model-written styling never reach the browser.
FORBIDDEN_KEYS = {"url", "href", "usermeta", "datasets", "config", "datum", "$schema", "background", "padding", "autosize"}
_NUMBER = re.compile(r"(?<![\w.])[+-]?\d+(?:[.,]\d+)?%?")

_REQUEST = re.compile(r"chart|plot|graph|histogram|distribution|scatter|box ?plot|heat ?map|visuali[sz]", re.I)

DESCRIPTION = (
    "Draw a chart the app's line and bar charts cannot (histogram, scatter, box plot, heatmap, ranking, small multiples) "
    "as a Vega-Lite spec, only when the user asked for a chart. First get the data with analyze_series. "
    "Reference it by evidence id: \"data\": {\"name\": \"E1\"}; never write data values. "
    "Each row has country (ISO3), country_label, period, year (number), date (ISO), value, indicator and unit. "
    "Use Vega-Lite transforms (filter, bin, aggregate, fold, calculate, regression, window) for derived values. "
    "Titles and description use words and years only, no figures. Styling is applied by the app.")


class MakeChart(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    title: StrictStr = Field(min_length=3, max_length=120, description="Short chart title, words and years only.")
    description: StrictStr = Field(min_length=10, max_length=300, description="Alt text: what the chart shows, in words.")
    spec: dict[str, Any] = Field(description="Vega-Lite spec without data values, $schema, config or width.")


def requested(message):
    return bool(_REQUEST.search(message))


def _date(period):
    if re.fullmatch(r"\d{4}", period):
        return f"{period}-01-01"
    quarter = re.fullmatch(r"(\d{4})-Q([1-4])", period)
    if quarter:
        return f"{quarter[1]}-{3 * int(quarter[2]) - 2:02d}-01"
    return f"{period}-01" if re.fullmatch(r"\d{4}-\d{2}", period) else period


def rows(series, labels):
    indicator = series["indicator"]
    return [{"country": row["country"], "country_label": labels.get(row["country"], row["country"]),
             "period": row["period"], "year": int(row["period"][:4]), "date": _date(row["period"]),
             "value": row["value"], "indicator": indicator["label"], "unit": indicator["unit"]}
            for row in series["observations"] if row.get("value") is not None]


def _no_figures(text, where):
    for token in _NUMBER.findall(text):
        if not re.fullmatch(r"(?:18|19|20)\d{2}", token):
            raise ValueError(f"{where} must not contain figures other than years; describe them in words.")


def _walk(node, path, found):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FORBIDDEN_KEYS:
                raise ValueError(f"spec.{path}{key} is not allowed: data comes from evidence and styling from the app.")
            if key == "data":
                if not (isinstance(value, dict) and set(value) == {"name"} and isinstance(value["name"], str)):
                    raise ValueError(f"spec.{path}data must be {{\"name\": \"E#\"}} naming analyze_series evidence.")
                found["data"].add(value["name"])
            elif key == "mark":
                kind = value.get("type") if isinstance(value, dict) else value
                if kind not in MARKS:
                    raise ValueError(f"spec.{path}mark must be one of: {', '.join(sorted(MARKS))}.")
                if isinstance(value, dict) and "text" in value:
                    raise ValueError("A text mark takes its text from a field, not a typed value.")
                found["marks"] += 1
            elif key == "field" and isinstance(value, str):
                found["fields"].add(value.split(".")[0])
            elif key == "as":
                found["names"].update([value] if isinstance(value, str) else [item for item in value if isinstance(item, str)] if isinstance(value, list) else [])
            elif key == "title" and isinstance(value, (str, list)):
                for line in [value] if isinstance(value, str) else value:
                    if isinstance(line, str):
                        _no_figures(line, "Titles")
            elif key in ("text", "tooltip") and isinstance(value, dict) and "value" in value:
                raise ValueError("Text and tooltips take values from fields, not typed values.")
            _walk(value, f"{path}{key}.", found)
    elif isinstance(node, list):
        for item in node:
            _walk(item, path, found)


def prepare(args, evidence, labels):
    """Validate a model chart and return it with the verified rows it names; raise ValueError with a fixable reason."""
    _no_figures(args.title, "The title")
    _no_figures(args.description, "The description")
    if len(json.dumps(args.spec)) > MAX_SPEC_CHARS:
        raise ValueError("The spec is too long; simplify the chart.")
    found = {"data": set(), "marks": 0, "fields": set(), "names": set()}
    _walk(args.spec, "", found)
    if not found["marks"]:
        raise ValueError("The spec needs a mark (or layers with marks).")
    series = {item["evidence_id"]: item["data"] for item in evidence
              if isinstance(item.get("data"), dict) and "observations" in item["data"] and "indicator" in item["data"]}
    if not found["data"]:
        raise ValueError("Name the data: \"data\": {\"name\": \"E#\"} using analyze_series evidence.")
    unknown = found["data"] - set(series)
    if unknown:
        raise ValueError(f"Unknown data {', '.join(sorted(unknown))}; use evidence ids returned by analyze_series.")
    unknown = found["fields"] - FIELDS - found["names"]
    if unknown:
        raise ValueError(f"Unknown fields {', '.join(sorted(unknown))}; rows have {', '.join(sorted(FIELDS))}.")
    datasets = {eid: rows(series[eid], labels) for eid in sorted(found["data"])}
    if not any(datasets.values()):
        raise ValueError("The named evidence has no observed values to chart.")
    spec = {key: value for key, value in args.spec.items() if key not in ("width", "height")}
    return {"title": args.title, "description": args.description, "evidence_ids": sorted(datasets),
            "spec": {**spec, "datasets": datasets}}
