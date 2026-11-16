"""Reviewed country and indicator metadata; published rates are never regrown."""

import json
from copy import deepcopy
from functools import cache
from pathlib import Path

_COUNTRY_METADATA = json.loads(Path(__file__).with_name("countries.json").read_text(encoding="utf-8"))
COUNTRIES = [{"code": c["code"], "label": c["label"]} for c in _COUNTRY_METADATA["countries"]]
ECB_COUNTRIES = {c["code"]: c["ecb_code"] for c in _COUNTRY_METADATA["countries"] if "ecb_code" in c}
ALL_COUNTRIES = [c["code"] for c in COUNTRIES]
LEVEL_TRANSFORMS = ["level", "pct_change", "yoy", "index_100"]


def _wb(identifier, label, definition, category, unit, code, level=False):
    return {
        "id": identifier,
        "label": label,
        "definition": definition,
        "category": category,
        "unit": unit,
        "frequency": "A",
        "source": "world_bank",
        "source_code": code,
        "countries": ALL_COUNTRIES,
        "allowed_transforms": LEVEL_TRANSFORMS if level else ["level"],
        # Gap filling works in logs for levels and on the raw value for rates.
        "kind": "level" if level else "rate",
    }


INDICATORS = [
    _wb(
        "gdp_growth",
        "GDP growth",
        "Annual percentage growth of GDP at market prices based on constant local currency.",
        "Growth",
        "percent",
        "NY.GDP.MKTP.KD.ZG",
    ),
    _wb(
        "inflation_cpi",
        "Consumer price inflation",
        "Annual percentage change in the consumer price index; distinct from monthly HICP annual rates.",
        "Prices",
        "percent",
        "FP.CPI.TOTL.ZG",
    ),
    _wb(
        "unemployment",
        "Unemployment",
        "Unemployed share of the total labor force, modeled ILO estimate.",
        "Labor",
        "percent of labor force",
        "SL.UEM.TOTL.ZS",
    ),
    _wb(
        "gdp_per_capita",
        "GDP per capita",
        "Gross domestic product divided by midyear population, in current US dollars; nominal and exchange-rate-sensitive.",
        "Income",
        "current USD",
        "NY.GDP.PCAP.CD",
        True,
    ),
    _wb(
        "population",
        "Population",
        "Total population, de facto definition of residency, midyear estimates.",
        "People",
        "persons",
        "SP.POP.TOTL",
        True,
    ),
    _wb(
        "exports_pct_gdp",
        "Exports of goods and services",
        "Exports of goods and services as a share of gross domestic product.",
        "Trade",
        "percent of GDP",
        "NE.EXP.GNFS.ZS",
    ),
    {
        "id": "hicp_annual_rate",
        "label": "HICP annual inflation rate",
        "definition": "Monthly harmonised consumer price inflation, percentage change from the same month in the previous year, Eurostat via current ECB HICP flow. Estimated observations retain their flags.",
        "category": "Prices",
        "unit": "percent change from same month previous year",
        "frequency": "M",
        "source": "ecb",
        "source_code": "HICP/M.{country}.N.000000.4D0.ANR",
        "countries": list(ECB_COUNTRIES),
        "allowed_transforms": ["level"],
        "kind": "rate",
    },
]


@cache
def _catalog():
    # Snapshots are committed and read-only at runtime; parse the manifest once per process.
    result = {"indicators": deepcopy(INDICATORS), "countries": COUNTRIES}
    try:
        manifest = json.loads(Path(__file__).with_name("snapshots").joinpath("manifest.json").read_text(encoding="utf-8"))
        availability = {bundle["indicator_id"]: bundle.get("availability", {}) for bundle in manifest["bundles"]}
        for indicator in result["indicators"]:
            indicator["availability"] = availability.get(indicator["id"], {})
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return result


def catalog():
    # Callers may mutate their copy; the cached original stays pristine.
    return deepcopy(_catalog())
