"""Reviewed country and indicator metadata; published rates are never regrown."""

import json
from copy import deepcopy
from functools import cache
from pathlib import Path

_COUNTRY_METADATA = json.loads(Path(__file__).with_name("countries.json").read_text(encoding="utf-8"))
COUNTRIES = [{"code": c["code"], "label": c["label"], "iso2": c["iso2"]} for c in _COUNTRY_METADATA["countries"]]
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


def _oecd(
    identifier, label, definition, category, unit, flow, key, unit_measure, countries,
    level=False, frequency="M", family=None,
):
    """One OECD SDMX series per country; ``{country}`` in ``key`` is the REF_AREA slot."""
    return {
        "id": identifier,
        "label": label,
        "definition": definition,
        "category": category,
        "unit": unit,
        "frequency": frequency,
        "source": "oecd",
        "source_code": f"{flow}/{key}",
        "oecd_flow": flow,
        "oecd_key": key,
        "oecd_unit_measure": unit_measure,
        # Reviewed against the OECD responses of 2026-11-16; aggregates (EA20, G7, OECD...) are not countries.
        # Only economies in countries.json; the OECD lists may name excluded ones.
        "countries": [code for code in countries.split() if code in ALL_COUNTRIES],
        "allowed_transforms": LEVEL_TRANSFORMS if level else ["level"],
        "kind": "level" if level else "rate",
        "family": family or identifier,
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
    _oecd(
        "unemployment_monthly",
        "Unemployment rate, monthly",
        "Unemployed persons aged 15 and over as a share of the labour force, seasonally adjusted, OECD harmonised "
        "(ILO definition). Distinct from the annual modeled ILO estimate.",
        "Labor",
        "percent of labor force",
        "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0",
        "{country}.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M",
        "PT_LF_SUB",
        "AUS AUT BEL BGR CAN CHL COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IRL ISL ISR ITA JPN KOR "
        "LTU LUX LVA MEX NLD NOR POL PRT ROU SVK SVN SWE TUR USA",
        family="unemployment",
    ),
    _oecd(
        "cpi_monthly",
        "Consumer price inflation, monthly",
        "Change in the national consumer price index from the same month a year earlier, not seasonally adjusted. "
        "National definitions differ: the United Kingdom series is CPIH. OECD stopped updating most countries at "
        "December 2025; for current EU figures use HICP.",
        "Prices",
        "percent change from same month previous year",
        "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
        "{country}.M.N.CPI.PA._T.N.GY",
        "PA",
        "ARG AUS AUT BEL BGR BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IDN IND "
        "IRL ISL ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR POL PRT RUS SAU SVK SVN SWE TUR USA ZAF",
        family="inflation_cpi",
    ),
    _oecd(
        "yield_10y",
        "10-year government bond yield",
        "Long-term interest rate: monthly average yield on government bonds with about ten years to maturity.",
        "Financial markets",
        "percent per year",
        "OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0",
        "{country}.M.IRLT.PA._Z._Z._Z._Z.N",
        "PA",
        "AUS AUT BEL BGR BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IDN IND IRL "
        "ISL ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT ROU RUS SVK SVN SWE USA ZAF",
    ),
    _oecd(
        "industrial_production",
        "Industrial production",
        "Volume of output in mining, manufacturing and energy (ISIC B-E), seasonally adjusted index, 2015 = 100.",
        "Activity",
        "index, 2015 = 100",
        "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0",
        "{country}.M.PRVM.IX.BTE.Y._Z",
        "IX",
        "AUT BEL BRA CAN CHE CHL COL CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IND IRL ISL ISR ITA JPN KOR "
        "LTU LUX LVA MEX NLD NOR POL PRT RUS SVK SVN SWE TUR USA",
        level=True,
    ),
    _oecd(
        "retail_volume",
        "Retail trade volume",
        "Volume of retail sales (ISIC G47), seasonally adjusted index, 2015 = 100.",
        "Activity",
        "index, 2015 = 100",
        "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0",
        "{country}.M.TOVM.IX.G47.Y._Z",
        "IX",
        "AUT BEL BRA CAN CHE COL CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IRL ISL ISR ITA JPN KOR LTU LUX "
        "LVA MEX NLD NOR POL PRT RUS SVK SVN SWE TUR USA ZAF",
        level=True,
    ),
    _oecd(
        "consumer_confidence",
        "Consumer confidence",
        "OECD standardised consumer confidence indicator, amplitude adjusted; 100 is the long-term average and "
        "values above 100 signal optimism.",
        "Sentiment",
        "index, long-term average = 100",
        "OECD.SDD.STES,DSD_STES@DF_CLI,4.1",
        "{country}.M.CCICP.IX._Z.AA.IX._Z.H",
        "IX",
        "AUS AUT BEL BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HUN IDN IND IRL ISR ITA "
        "JPN KOR LTU LUX LVA MEX NLD NZL POL PRT RUS SVK SVN SWE TUR USA ZAF",
    ),
    _oecd(
        "business_confidence",
        "Business confidence",
        "OECD standardised business confidence indicator for manufacturing, amplitude adjusted; 100 is the "
        "long-term average and values above 100 signal optimism.",
        "Sentiment",
        "index, long-term average = 100",
        "OECD.SDD.STES,DSD_STES@DF_CLI,4.1",
        "{country}.M.BCICP.IX._Z.AA.IX._Z.H",
        "IX",
        "AUS AUT BEL BGR BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IDN IND IRL "
        "ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT ROU RUS SVK SVN SWE TUR USA ZAF",
    ),
    _oecd(
        "gdp_growth_quarterly",
        "GDP growth, quarterly",
        "Real GDP growth from the same quarter a year earlier, seasonally adjusted, OECD quarterly national "
        "accounts. The quarterly view of annual GDP growth.",
        "Growth",
        "percent change from same quarter previous year",
        "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1",
        "Q.Y.{country}.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102",
        "PC",
        "ARG AUS AUT BEL BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HUN IDN IND IRL ISL "
        "ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT RUS SAU SVK SVN SWE TUR USA ZAF",
        frequency="Q",
        family="gdp_growth",
    ),
    _oecd(
        "gdp_growth_qoq",
        "GDP growth, quarter on quarter",
        "Real GDP growth from the previous quarter, seasonally adjusted and not annualised, OECD quarterly "
        "national accounts.",
        "Growth",
        "percent change from previous quarter",
        "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1",
        "Q.Y.{country}.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102",
        "PC",
        "ARG AUS AUT BEL BRA CAN CHE CHL CHN COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HUN IDN IND IRL ISL "
        "ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT RUS SAU SVK SVN SWE TUR USA ZAF",
        frequency="Q",
    ),
    {
        **_oecd(
            "exports_pct_gdp_quarterly",
            "Exports of goods and services, quarterly",
            "Exports of goods and services as a share of GDP, both at current prices in national currency and "
            "seasonally adjusted. MacroLens divides the two OECD quarterly national-accounts series; OECD does "
            "not publish the ratio itself.",
            "Trade",
            "percent of GDP",
            "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1",
            "Q.Y.{country}.S1.S1.P6._Z._Z._Z.XDC.V.N.T0102",
            "XDC",
            "ARG AUS AUT BEL BGR BRA CAN CHE CHL COL CRI CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IDN IND IRL "
            "ISL ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT ROU RUS SVK SVN SWE TUR USA ZAF",
            frequency="Q",
            family="exports_pct_gdp",
        ),
        "oecd_ratio": {
            "numerator": {"oecd_key": "Q.Y.{country}.S1.S1.P6._Z._Z._Z.XDC.V.N.T0102", "oecd_unit_measure": "XDC"},
            "denominator": {"oecd_key": "Q.Y.{country}.S1.S1.B1GQ._Z._Z._Z.XDC.V.N.T0102", "oecd_unit_measure": "XDC"},
        },
    },
    _oecd(
        "house_prices",
        "House prices",
        "Nominal residential property price index, seasonally adjusted, 2015 = 100, OECD analytical house price "
        "database.",
        "Housing",
        "index, 2015 = 100",
        "OECD.ECO.MPD,DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES,1.0",
        "{country}.Q.HPI.IX",
        "IX",
        "AUS AUT BEL BGR BRA CAN CHE CHL CHN COL CZE DEU DNK ESP EST FIN FRA GBR GRC HRV HUN IDN IND IRL ISL "
        "ISR ITA JPN KOR LTU LUX LVA MEX NLD NOR NZL POL PRT ROU RUS SAU SVK SVN SWE TUR USA ZAF",
        level=True,
        frequency="Q",
    ),
]

for _indicator in INDICATORS:
    # Variants of one concept at different frequencies share a family; the annual one names it.
    _indicator.setdefault("family", _indicator["id"])


@cache
def _catalog():
    # Snapshots are committed and read-only at runtime; parse the manifest once per process.
    result = {"indicators": deepcopy(INDICATORS), "countries": COUNTRIES}
    try:
        manifest = json.loads(Path(__file__).with_name("snapshots").joinpath("manifest.json").read_text(encoding="utf-8"))
        availability = {bundle["indicator_id"]: bundle.get("availability", {}) for bundle in manifest["bundles"]}
        for indicator in result["indicators"]:
            # shortcut: snapshots may still hold rows for excluded economies until rebuilt; hide them here.
            indicator["availability"] = {
                code: span for code, span in availability.get(indicator["id"], {}).items() if code in indicator["countries"]
            }
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return result


def catalog():
    # Callers may mutate their copy; the cached original stays pristine.
    return deepcopy(_catalog())
