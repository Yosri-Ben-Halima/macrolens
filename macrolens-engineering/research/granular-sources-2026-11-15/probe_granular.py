"""Bounded, credential-free probes of keyless monthly/quarterly/daily macro sources.

Countries: FRA, DEU, USA, GBR. Standard library only (urllib, json, csv, xml).
Run from the repository root:

    python -I macrolens-engineering/research/granular-sources-2026-11-15/probe_granular.py

Writes granular-probe-results.json next to this file. Use --recompute to rebuild
the derived sections (consistency, panel window) from an existing results file
without touching the network. This is a research probe, not a production adapter.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "granular-probe-results.json"
TODAY = date(2026, 11, 15)  # research reference date; see last_closed_period()
UA = "MacroLens-research-probe/1.0 (read-only)"
# The Bank of England edge returned 403 for a UA containing "python-urllib" (see boe_ua_python_urllib_check).
UA_PYTHON = "MacroLens-research-probe/1.0 (python-urllib; read-only)"
TIMEOUT = 60
RETRIES = 2
MAX_BYTES = 5_000_000
TAIL_N = {"D": 90, "M": 48, "Q": 24}

ISO = {"FR": "FRA", "DE": "DEU", "GB": "GBR", "UK": "GBR", "US": "USA",
       "XM": "EA", "U2": "EA", "FRA": "FRA", "DEU": "DEU", "GBR": "GBR", "USA": "USA"}
C4 = ["FRA", "DEU", "USA", "GBR"]

OECD = "https://sdmx.oecd.org/public/rest/data/"
ESTAT = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
ECB = "https://data-api.ecb.europa.eu/service/data/"
BIS = "https://stats.bis.org/api/v1/data/"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
ONS = "https://www.ons.gov.uk/"
BOE = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?"
       "csv.x=yes&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
OC = "FRA+DEU+USA+GBR"

CASES = []


def case(name, source, series, freq, role, parser, url, meta, **kw):
    CASES.append(dict(name=name, source=source, series=series, freq=freq, role=role,
                      parser=parser, url=url, meta=meta, **kw))


# ---------------------------------------------------------------- OECD (all four)
def oecd(series, flow, key, freq, meta, recent):
    base = f"{OECD}{flow}/{key}?format=csvfile"
    case(f"oecd_{series}_recent", "oecd", series, freq, "recent", "oecd_csv",
         f"{base}&startPeriod={recent}", meta, accept="text/csv")
    case(f"oecd_{series}_first", "oecd", series, freq, "first", "oecd_csv",
         f"{base}&firstNObservations=1", meta, accept="text/csv")


oecd("gdp_qoq", "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1",
     f"Q.Y.{OC}.S1.S1.B1GQ._Z._Z._Z.PC.L.G1.T0102", "Q",
     {"unit": "% change on previous quarter", "sa": "SA (Y)", "definition": "GDP chain-linked volume, G1"}, "2022-Q1")
oecd("gdp_yoy", "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA_EXPENDITURE_GROWTH_OECD,1.1",
     f"Q.Y.{OC}.S1.S1.B1GQ._Z._Z._Z.PC.L.GY.T0102", "Q",
     {"unit": "% change on same quarter previous year", "sa": "SA (Y)", "definition": "GDP chain-linked volume, GY"}, "2022-Q1")
oecd("cpi_yoy", "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
     f"{OC}.M.N.CPI.PA._T.N.GY", "M",
     {"unit": "% per annum (YoY)", "sa": "NSA", "definition": "National CPI all items, methodology N"}, "2023-01")
oecd("cpi_index", "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
     f"{OC}.M.N.CPI.IX._T.N._Z", "M",
     {"unit": "index 2015=100", "sa": "NSA", "definition": "National CPI all items"}, "2023-01")
oecd("core_cpi_yoy", "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0",
     f"{OC}.M.N.CPI.PA._TXCP01_NRG.N.GY", "M",
     {"unit": "% per annum (YoY)", "sa": "NSA", "definition": "CPI excl. food and energy"}, "2023-01")
oecd("unemployment", "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0",
     f"{OC}.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M", "M",
     {"unit": "% of labour force", "sa": "SA (Y)", "definition": "Harmonised unemployment rate, 15+"}, "2023-01")
oecd("exports_cp", "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1",
     f"Q.Y.{OC}.S1.S1.P6._Z._Z._Z.XDC.V.N.T0102", "Q",
     {"unit": "national currency, current prices (UNIT_MULT in response)", "sa": "SA (Y)", "definition": "Exports of goods and services P6"}, "2022-Q1")
oecd("gdp_cp", "OECD.SDD.NAD,DSD_NAMAIN1@DF_QNA,1.1",
     f"Q.Y.{OC}.S1.S1.B1GQ._Z._Z._Z.XDC.V.N.T0102", "Q",
     {"unit": "national currency, current prices", "sa": "SA (Y)", "definition": "GDP B1GQ (denominator for exports share)"}, "2022-Q1")
oecd("yield_10y", "OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0",
     f"{OC}.M.IRLT.PA._Z._Z._Z._Z.N", "M",
     {"unit": "% per annum", "sa": "n/a", "definition": "Long-term government bond yield (IRLT), monthly average"}, "2023-01")
oecd("industrial_production", "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0",
     f"{OC}.M.PRVM.IX.BTE.Y._Z", "M",
     {"unit": "index 2015=100", "sa": "SA (Y)", "definition": "Production volume, industry B-E"}, "2023-01")
oecd("retail_volume", "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0",
     f"{OC}.M.TOVM.IX.G47.Y._Z", "M",
     {"unit": "index 2015=100", "sa": "SA (Y)", "definition": "Retail trade volume G47"}, "2023-01")
oecd("consumer_confidence", "OECD.SDD.STES,DSD_KEI@DF_KEI,4.0",
     f"{OC}.M.CCICP.PB._Z.Y._Z", "M",
     {"unit": "balance (PB)", "sa": "SA (Y)", "definition": "Consumer confidence indicator, KEI"}, "2023-01")
oecd("consumer_confidence_std", "OECD.SDD.STES,DSD_STES@DF_CLI,4.1",
     f"{OC}.M.CCICP.IX._Z.AA.IX._Z.H", "M",
     {"unit": "index, long-term average = 100", "sa": "amplitude adjusted (AA)", "definition": "Standardised consumer confidence (CLI dataflow)"}, "2023-01")
oecd("house_prices", "OECD.ECO.MPD,DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES,1.0",
     f"{OC}.Q.HPI.IX", "Q",
     {"unit": "index 2015=100", "sa": "per ADJUSTMENT attribute", "definition": "Nominal house price index"}, "2022-Q1")

# ---------------------------------------------------------------- Eurostat (FR/DE; UK/US checked)
def estat(series, dataset, query, freq, meta, geos=("FR", "DE", "UK")):
    g = "".join(f"&geo={x}" for x in geos)
    case(f"estat_{series}_full", "eurostat", series, freq, "full", "jsonstat",
         f"{ESTAT}{dataset}?{query}{g}", meta)


estat("gdp_qoq", "namq_10_gdp", "unit=CLV_PCH_PRE&s_adj=SCA&na_item=B1GQ", "Q",
      {"unit": "% change on previous period", "sa": "SCA", "definition": "Chain-linked volumes"})
estat("gdp_yoy", "namq_10_gdp", "unit=CLV_PCH_SM&s_adj=SCA&na_item=B1GQ", "Q",
      {"unit": "% change on same period previous year", "sa": "SCA", "definition": "Chain-linked volumes"})
estat("hicp_yoy", "prc_hicp_minr", "unit=RCH_A&coicop18=TOTAL", "M",
      {"unit": "annual rate of change", "sa": "NSA", "definition": "HICP ECOICOP ver.2 all items"})
estat("hicp_index", "prc_hicp_minr", "unit=I15&coicop18=TOTAL", "M",
      {"unit": "index 2015=100", "sa": "NSA", "definition": "HICP ECOICOP ver.2 all items"})
case("estat_hicp_yoy_legacy_recent", "eurostat", "hicp_yoy_legacy", "M", "recent", "jsonstat",
     f"{ESTAT}prc_hicp_manr?coicop=CP00&geo=FR&geo=DE&lastTimePeriod=3",
     {"unit": "annual rate of change", "sa": "NSA", "definition": "Legacy HICP (COICOP 1999) table"})
estat("unemployment", "une_rt_m", "age=TOTAL&sex=T&unit=PC_ACT&s_adj=SA", "M",
      {"unit": "% of active population", "sa": "SA", "definition": "ILO unemployment, 15-74"},
      geos=("FR", "DE", "UK", "US"))
estat("exports_pct_gdp", "namq_10_gdp", "unit=PC_GDP&s_adj=SCA&na_item=P6", "Q",
      {"unit": "% of GDP", "sa": "SCA", "definition": "Exports of goods and services, current prices"})
estat("yield_10y", "irt_lt_mcby_m", "int_rt=MCBY", "M",
      {"unit": "% per annum", "sa": "n/a", "definition": "EMU convergence criterion bond yield"})
estat("industrial_production", "sts_inpr_m", "indic_bt=PRD&nace_r2=B-D&s_adj=SCA&unit=I21", "M",
      {"unit": "index 2021=100", "sa": "SCA", "definition": "Industrial production volume B-D"})
estat("retail_volume", "sts_trtu_m", "indic_bt=VOL_SLS&nace_r2=G47&s_adj=SCA&unit=I21", "M",
      {"unit": "index 2021=100", "sa": "SCA", "definition": "Retail trade volume of sales G47"})
estat("consumer_confidence", "ei_bsco_m", "indic=BS-CSMCI&s_adj=SA&unit=BAL", "M",
      {"unit": "balance", "sa": "SA", "definition": "EC consumer confidence indicator"})
estat("house_prices", "prc_hpi_q", "purchase=TOTAL&unit=I15_Q", "Q",
      {"unit": "index 2015=100", "sa": "NSA", "definition": "House price index, all dwellings"})

# ---------------------------------------------------------------- ECB
def ecb(series, key, freq, meta, recent):
    case(f"ecb_{series}_recent", "ecb", series, freq, "recent", "sdmx_csv",
         f"{ECB}{key}?startPeriod={recent}&format=csvdata", meta, accept="text/csv")
    case(f"ecb_{series}_first", "ecb", series, freq, "first", "sdmx_csv",
         f"{ECB}{key}?firstNObservations=1&format=csvdata", meta, accept="text/csv")


ecb("policy_dfr", "FM/D.U2.EUR.4F.KR.DFR.LEV", "D",
    {"unit": "% per annum", "sa": "n/a", "definition": "ECB deposit facility rate, daily level"}, "2026-08-01")
ecb("policy_mro", "FM/D.U2.EUR.4F.KR.MRR_FR.LEV", "D",
    {"unit": "% per annum", "sa": "n/a", "definition": "ECB main refinancing operations rate, daily level"}, "2026-08-01")
ecb("yield_10y", "IRS/M.FR+DE+GB.L.L40.CI.0000.EUR.N.Z", "M",
    {"unit": "% per annum", "sa": "n/a", "definition": "Long-term interest rate for convergence purposes"}, "2023-01")
ecb("hicp_yoy", "HICP/M.FR+DE.N.000000.4D0.ANR", "M",
    {"unit": "% annual rate", "sa": "NSA", "definition": "HICP overall index, annual rate"}, "2023-01")

# ---------------------------------------------------------------- BIS
def bis(series, key, freq, meta, recent):
    case(f"bis_{series}_recent", "bis", series, freq, "recent", "sdmx_csv",
         f"{BIS}{key}/all?startPeriod={recent}&format=csv", meta, accept="text/csv")
    case(f"bis_{series}_first", "bis", series, freq, "first", "sdmx_csv",
         f"{BIS}{key}/all?firstNObservations=1&format=csv", meta, accept="text/csv")


bis("policy_rate", "WS_CBPOL/D.GB+US+XM", "D",
    {"unit": "% per annum", "sa": "n/a", "definition": "Central bank policy rate, daily"}, "2026-08-01")
bis("policy_rate_m", "WS_CBPOL/M.GB+US+XM", "M",
    {"unit": "% per annum", "sa": "n/a", "definition": "Central bank policy rate, end of month"}, "2023-01")
bis("house_prices_nominal", "WS_SPP/Q.FR+DE+US+GB.N.628", "Q",
    {"unit": "index 2010=100", "sa": "per national source", "definition": "Selected residential property prices, nominal"}, "2022-Q1")
bis("house_prices_real", "WS_SPP/Q.FR+DE+US+GB.R.628", "Q",
    {"unit": "index 2010=100", "sa": "per national source", "definition": "Selected residential property prices, real"}, "2022-Q1")

# ---------------------------------------------------------------- FRED (keyless graph CSV)
def fred(series, fid, freq, meta, daily_recent=None):
    if daily_recent:
        case(f"fred_{fid}_recent", "fred", series, freq, "recent", "fred_csv",
             f"{FRED}{fid}&cosd={daily_recent}", meta, fid=fid)
        case(f"fred_{fid}_first", "fred", series, freq, "first", "fred_csv",
             f"{FRED}{fid}&coed=1966-12-31", meta, fid=fid)
    else:
        case(f"fred_{fid}_full", "fred", series, freq, "full", "fred_csv", f"{FRED}{fid}", meta, fid=fid)


fred("gdp_qoq_saar", "A191RL1Q225SBEA", "Q", {"unit": "% change, SAAR", "sa": "SAAR", "definition": "BEA real GDP"})
fred("gdp_yoy", "A191RO1Q156NBEA", "Q", {"unit": "% change from year ago", "sa": "SA", "definition": "BEA real GDP"})
fred("cpi_index_nsa", "CPIAUCNS", "M", {"unit": "index 1982-84=100", "sa": "NSA", "definition": "BLS CPI-U all items"})
fred("cpi_index_sa", "CPIAUCSL", "M", {"unit": "index 1982-84=100", "sa": "SA", "definition": "BLS CPI-U all items"})
fred("core_cpi_index_sa", "CPILFESL", "M", {"unit": "index 1982-84=100", "sa": "SA", "definition": "BLS CPI-U less food and energy"})
fred("unemployment", "UNRATE", "M", {"unit": "%", "sa": "SA", "definition": "BLS CPS U-3, 16+"})
fred("exports_saar", "EXPGS", "Q", {"unit": "billions USD, SAAR", "sa": "SAAR", "definition": "BEA exports of goods and services"})
fred("gdp_nominal_saar", "GDP", "Q", {"unit": "billions USD, SAAR", "sa": "SAAR", "definition": "BEA nominal GDP"})
fred("fed_funds_m", "FEDFUNDS", "M", {"unit": "%", "sa": "NSA", "definition": "Effective federal funds rate, monthly average"})
fred("fed_funds_d", "DFF", "D", {"unit": "%", "sa": "NSA", "definition": "Effective federal funds rate, daily (7-day)"}, daily_recent="2026-08-01")
fred("fed_target_upper", "DFEDTARU", "D", {"unit": "%", "sa": "NSA", "definition": "FOMC target range upper limit"}, daily_recent="2026-08-01")
fred("fed_target_lower", "DFEDTARL", "D", {"unit": "%", "sa": "NSA", "definition": "FOMC target range lower limit"}, daily_recent="2026-08-01")
fred("yield_10y_d", "DGS10", "D", {"unit": "%", "sa": "NSA", "definition": "10-year Treasury constant maturity, daily"}, daily_recent="2026-08-01")
fred("yield_10y_m", "GS10", "M", {"unit": "%", "sa": "NSA", "definition": "10-year Treasury constant maturity, monthly average"})
fred("industrial_production", "INDPRO", "M", {"unit": "index 2017=100", "sa": "SA", "definition": "Federal Reserve G.17 industrial production"})
fred("retail_real", "RRSFS", "M", {"unit": "millions of 1982-84 CPI-adjusted USD", "sa": "SA", "definition": "Advance real retail and food services sales"})
fred("consumer_sentiment", "UMCSENT", "M", {"unit": "index 1966Q1=100", "sa": "NSA", "definition": "University of Michigan sentiment (not an official statistic)"})
fred("house_prices_q", "USSTHPI", "Q", {"unit": "index 1980Q1=100", "sa": "NSA", "definition": "FHFA all-transactions HPI"})
fred("house_prices_m", "HPIPONM226S", "M", {"unit": "index 1991-01=100", "sa": "SA", "definition": "FHFA purchase-only HPI"})
fred("avg_hourly_earnings", "CES0500000003", "M", {"unit": "USD per hour", "sa": "SA", "definition": "BLS CES average hourly earnings, total private"})

# ---------------------------------------------------------------- BLS v1 (keyless, window-limited)
case("bls_v1_batch_recent", "bls", "batch", "M", "recent", "bls_json",
     "https://api.bls.gov/publicAPI/v1/timeseries/data/",
     {"unit": "see per-series map", "sa": "per series"},
     body={"seriesid": ["CUUR0000SA0", "CUSR0000SA0", "LNS14000000", "CES0500000003"],
           "startyear": "2023", "endyear": "2026"},
     bls_map={"CUUR0000SA0": "cpi_index_nsa", "CUSR0000SA0": "cpi_index_sa",
              "LNS14000000": "unemployment", "CES0500000003": "avg_hourly_earnings"})

# ---------------------------------------------------------------- ONS time series JSON (full history per CDID)
def ons(series, path, freq, meta):
    case(f"ons_{series}_full", "ons", series, freq, "full", "ons_json", f"{ONS}{path}/data", meta)


ons("gdp_qoq", "economy/grossdomesticproductgdp/timeseries/ihyq/pn2", "Q", {"unit": "%", "sa": "SA", "definition": "IHYQ GDP QoQ CVM, first quarterly estimate dataset PN2"})
ons("gdp_qoq_qna", "economy/grossdomesticproductgdp/timeseries/ihyq/qna", "Q", {"unit": "%", "sa": "SA", "definition": "IHYQ in QNA dataset (quarterly national accounts)"})
ons("gdp_yoy", "economy/grossdomesticproductgdp/timeseries/ihyr/pn2", "Q", {"unit": "%", "sa": "SA", "definition": "IHYR GDP q-on-q4 CVM"})
ons("gdp_nominal", "economy/grossdomesticproductgdp/timeseries/ybha/pn2", "Q", {"unit": "GBP million", "sa": "SA", "definition": "YBHA GDP current prices"})
ons("cpi_yoy", "economy/inflationandpriceindices/timeseries/d7g7/mm23", "M", {"unit": "%", "sa": "NSA", "definition": "D7G7 CPI 12-month rate"})
ons("cpi_index", "economy/inflationandpriceindices/timeseries/d7bt/mm23", "M", {"unit": "index 2015=100", "sa": "NSA", "definition": "D7BT CPI index"})
ons("cpih_yoy", "economy/inflationandpriceindices/timeseries/l55o/mm23", "M", {"unit": "%", "sa": "NSA", "definition": "L55O CPIH 12-month rate"})
ons("core_cpi_yoy", "economy/inflationandpriceindices/timeseries/dko8/mm23", "M", {"unit": "%", "sa": "NSA", "definition": "DKO8 CPI excl. energy, food, alcohol & tobacco"})
ons("unemployment", "employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms", "M", {"unit": "%", "sa": "SA", "definition": "MGSX LFS 16+, rolling 3-month average labelled by final month"})
ons("exports_m", "economy/nationalaccounts/balanceofpayments/timeseries/ikbh/mret", "M", {"unit": "GBP million", "sa": "SA", "definition": "IKBH total trade exports, BoP basis, current prices"})
ons("exports_q", "economy/nationalaccounts/balanceofpayments/timeseries/ikbh/mret", "Q", {"unit": "GBP million", "sa": "SA", "definition": "IKBH quarterly aggregate"})
ons("industrial_production", "economy/economicoutputandproductivity/output/timeseries/k222/diop", "M", {"unit": "index 2022=100 (per ONS)", "sa": "SA", "definition": "K222 index of production B-E CVM"})
ons("retail_volume", "businessindustryandtrade/retailindustry/timeseries/j5ek/drsi", "M", {"unit": "index", "sa": "SA", "definition": "J5EK retail sales volume incl. fuel"})
ons("avg_weekly_earnings", "employmentandlabourmarket/peopleinwork/earningsandworkinghours/timeseries/kab9/lms", "M", {"unit": "GBP per week", "sa": "SA", "definition": "KAB9 average weekly earnings, whole economy, total pay"})
case("ons_beta_api_datasets", "ons", "beta_api_catalogue", "-", "access", "raw",
     "https://api.beta.ons.gov.uk/v1/datasets?limit=1", {"definition": "ONS beta API dataset catalogue"})

# ---------------------------------------------------------------- Bank of England IADB CSV
case("boe_ua_python_urllib_check", "boe", "ua_check", "D", "access", "raw",
     f"{BOE}&Datefrom=01/Nov/2026&Dateto=now&SeriesCodes=IUDBEDR",
     {"definition": "Same IADB request with a User-Agent containing python-urllib"}, user_agent=UA_PYTHON)
# Quirk: a Datefrom of 01/Jan/1960 (before these series start) returned an HTML error page with HTTP 200.
case("boe_daily_recent", "boe", "daily", "D", "recent", "boe_csv",
     f"{BOE}&Datefrom=01/Aug/2026&Dateto=now&SeriesCodes=IUDBEDR,IUDMNPY",
     {"unit": "% per annum", "sa": "n/a"},
     boe_map={"IUDBEDR": "bank_rate_d", "IUDMNPY": "yield_10y_d"})
case("boe_daily_first", "boe", "daily", "D", "first", "boe_csv",
     f"{BOE}&Datefrom=01/Jan/1975&Dateto=31/Dec/1985&SeriesCodes=IUDBEDR,IUDMNPY",
     {"unit": "% per annum", "sa": "n/a"},
     boe_map={"IUDBEDR": "bank_rate_d", "IUDMNPY": "yield_10y_d"})
case("boe_monthly_full", "boe", "monthly", "M", "full", "boe_csv",
     f"{BOE}&Datefrom=01/Jan/1975&Dateto=now&SeriesCodes=IUMABEDR,IUMAMNPY",
     {"unit": "% per annum", "sa": "n/a"},
     boe_map={"IUMABEDR": "bank_rate_m", "IUMAMNPY": "yield_10y_m"})

# ---------------------------------------------------------------- Others: access checks
case("imf_cpi_yoy_recent", "imf", "cpi_yoy", "M", "recent", "imf_xml",
     "https://api.imf.org/external/sdmx/2.1/data/IMF.STA,CPI/FRA+DEU+USA+GBR.CPI._T.YOY_PCH_PA_PT.M?startPeriod=2023-01",
     {"unit": "% YoY", "sa": "NSA", "definition": "IMF CPI dataset, all items, YoY"})
case("insee_cpi2025_yoy_recent", "insee", "cpi_yoy", "M", "recent", "imf_xml",
     "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/011814632?startPeriod=2023-01",
     {"unit": "% YoY", "sa": "NSA", "definition": "INSEE CPI base 2025, all households, France, YoY (idbank 011814632)"}, country="FRA")
case("insee_cpi2025_yoy_first", "insee", "cpi_yoy", "M", "first", "imf_xml",
     "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/011814632?firstNObservations=1",
     {"unit": "% YoY", "sa": "NSA", "definition": "INSEE CPI base 2025 YoY, first observation"}, country="FRA")
case("insee_bdm_cpi_legacy", "insee", "cpi_index_2015", "M", "recent", "imf_xml",
     "https://bdm.insee.fr/series/sdmx/data/SERIES_BDM/001759970?lastNObservations=3",
     {"unit": "index 2015=100", "definition": "INSEE BDM idbank 001759970 (CPI all items, base 2015)"}, country="FRA")
case("insee_api_cpi_legacy", "insee", "cpi_index_2015_api", "M", "recent", "imf_xml",
     "https://api.insee.fr/series/BDM/data/SERIES_BDM/001759970?lastNObservations=3",
     {"unit": "index 2015=100", "definition": "Same idbank via api.insee.fr without credentials"}, country="FRA")
case("destatis_genesis_noauth", "destatis", "genesis_table", "-", "access", "raw",
     "https://www-genesis.destatis.de/genesisWS/rest/2020/data/table?name=61111-0002&area=all&format=ffcsv&language=en",
     {"definition": "GENESIS-Online REST 2020 without credentials"})
case("bea_api_nokey", "bea", "dataset_list", "-", "access", "raw",
     "https://apps.bea.gov/api/data?method=GETDATASETLIST&ResultFormat=JSON",
     {"definition": "BEA API without UserID"})
case("hmlr_ukhpi_csv", "hmlr", "ukhpi", "M", "access", "raw",
     "https://landregistry.data.gov.uk/app/ukhpi/download/new.csv?from=2026-01-01&to=2026-11-01"
     "&location=http%3A%2F%2Flandregistry.data.gov.uk%2Fid%2Fregion%2Funited-kingdom"
     "&thm%5B%5D=property_type&in%5B%5D=hpi&in%5B%5D=pct&lang=en",
     {"definition": "HM Land Registry UK HPI CSV download (guessed parameters)"})


# ================================================================ fetch
def fetch(c):
    rec = {"name": c["name"], "source": c["source"], "series": c["series"], "role": c["role"],
           "url": c["url"], "credentials_sent": False, "attempts": []}
    headers = {"User-Agent": c.get("user_agent", UA), "Accept": c.get("accept", "*/*")}
    rec["user_agent"] = headers["User-Agent"]
    data = None
    if c.get("body") is not None:
        data = json.dumps(c["body"]).encode()
        headers["Content-Type"] = "application/json"
        rec["method"] = "POST"
        rec["request_body"] = c["body"]
    body = None
    for attempt in range(RETRIES + 1):
        started = time.monotonic()
        att = {"attempt": attempt + 1, "at": datetime.now(timezone.utc).isoformat()}
        try:
            req = urllib.request.Request(c["url"], data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                body = r.read(MAX_BYTES + 1)
                att.update(status=r.status, content_type=r.headers.get("Content-Type"))
            att["elapsed_s"] = round(time.monotonic() - started, 3)
            rec["attempts"].append(att)
            break
        except urllib.error.HTTPError as e:
            att.update(status=e.code, error=f"HTTPError {e.code}: {e.read(300).decode('utf-8', 'replace')}",
                       elapsed_s=round(time.monotonic() - started, 3))
            rec["attempts"].append(att)
            if e.code not in (429, 500, 502, 503, 504):
                break
        except Exception as e:  # timeouts, TLS, DNS
            att.update(error=f"{type(e).__name__}: {e}", elapsed_s=round(time.monotonic() - started, 3))
            rec["attempts"].append(att)
            if "CERTIFICATE" in str(e):
                break
        time.sleep(3 * (attempt + 1))
    last = rec["attempts"][-1]
    rec.update(http_status=last.get("status"), elapsed_s=last.get("elapsed_s"),
               content_type=last.get("content_type"), error=last.get("error"))
    if body is not None:
        rec.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        if len(body) > MAX_BYTES:
            rec["error"] = "response exceeds research byte budget"
            body = None
    return rec, body


# ================================================================ parsing helpers
MON = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def norm_period(p, freq):
    p = p.strip()
    if freq == "D":
        if len(p) == 11 and p[2] == " ":  # 05 Nov 2026 (BoE)
            return datetime.strptime(p, "%d %b %Y").date().isoformat()
        return p[:10]
    if freq == "M":
        if len(p) == 11 and p[2] == " ":  # BoE month-end
            d = datetime.strptime(p, "%d %b %Y").date()
            return f"{d.year}-{d.month:02d}"
        if " " in p:  # ONS "2026 SEP"
            y, m = p.split()
            return f"{y}-{MON[m.upper()[:3]]:02d}"
        if "-M" in p:  # IMF 2026-M09
            y, m = p.split("-M")
            return f"{y}-{int(m):02d}"
        return p[:7]
    if freq == "Q":
        if " " in p:  # ONS "2026 Q3"
            y, q = p.split()
            return f"{y}-{q}"
        if "-Q" in p:
            return p
        y, m = int(p[:4]), int(p[5:7])  # FRED quarter start date
        return f"{y}-Q{(m - 1) // 3 + 1}"
    return p


def fnum(v):
    try:
        if v is None or str(v).strip() in ("", ".", "NaN", "NA"):
            return None
        return float(v)
    except ValueError:
        return None


def add(out, key, period, value, status=None, meta=None):
    s = out.setdefault(key, {"obs": {}, "status": {}, "meta": {}})
    if value is not None:
        s["obs"][period] = value
        if status:
            s["status"][period] = status
    if meta:
        s["meta"].update({k: v for k, v in meta.items() if v not in (None, "")})


def parse(c, body):
    """Return {(series_name, country): {obs, status, meta}}."""
    text = body.decode("utf-8-sig", "replace")
    out, f, p = {}, c["freq"], c["parser"]
    if p in ("oecd_csv", "sdmx_csv"):
        for row in csv.DictReader(io.StringIO(text, newline="")):
            cc = ISO.get(row.get("REF_AREA"), row.get("REF_AREA"))
            add(out, (c["series"], cc), norm_period(row["TIME_PERIOD"], f), fnum(row.get("OBS_VALUE")),
                row.get("OBS_STATUS"),
                {k: row.get(k) for k in ("UNIT_MEASURE", "UNIT_MULT", "BASE_PER", "UNIT", "ADJUSTMENT",
                                         "DECIMALS", "KEY", "TITLE", "CURRENCY")})
    elif p == "jsonstat":
        d = json.loads(text)
        ids, size, dims = d["id"], d["size"], d["dimension"]
        cats = [sorted(dims[k]["category"]["index"].items(), key=lambda kv: kv[1]) for k in ids]
        stride = [1] * len(ids)
        for i in range(len(ids) - 2, -1, -1):
            stride[i] = stride[i + 1] * size[i + 1]
        vals = d.get("value", {})
        items = vals.items() if isinstance(vals, dict) else enumerate(vals)
        st = d.get("status", {}) or {}
        meta = {"dataset_label": d.get("label"), "updated": d.get("updated")}
        for flat, v in items:
            flat = int(flat)
            coord = {ids[i]: cats[i][(flat // stride[i]) % size[i]][0] for i in range(len(ids))}
            sflag = st.get(str(flat)) if isinstance(st, dict) else (st[flat] if flat < len(st) else None)
            add(out, (c["series"], ISO.get(coord["geo"], coord["geo"])), norm_period(coord["time"], f),
                fnum(v), sflag, meta)
        for g, _ in cats[ids.index("geo")]:  # record geos with no data at all
            out.setdefault((c["series"], ISO.get(g, g)), {"obs": {}, "status": {}, "meta": meta})
    elif p == "fred_csv":
        rows = list(csv.reader(io.StringIO(text, newline="")))
        for r in rows[1:]:
            add(out, (c["series"], "USA"), norm_period(r[0], f), fnum(r[1]), None, {"fred_id": c["fid"]})
        if len(rows) <= 1:
            out.setdefault((c["series"], "USA"), {"obs": {}, "status": {}, "meta": {"fred_id": c["fid"]}})
    elif p == "bls_json":
        d = json.loads(text)
        if d.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError(f"BLS status {d.get('status')}: {d.get('message')}")
        for s in d["Results"]["series"]:
            name = c["bls_map"].get(s["seriesID"], s["seriesID"])
            for o in s["data"]:
                if not o["period"].startswith("M") or o["period"] == "M13":
                    continue
                fl = ",".join(x.get("code", "") for x in o.get("footnotes", []) if x) or None
                add(out, (name, "USA"), f"{o['year']}-{o['period'][1:]}", fnum(o["value"]), fl,
                    {"bls_series": s["seriesID"], "bls_messages": "; ".join(d.get("message", []))})
    elif p == "ons_json":
        d = json.loads(text)
        arr = d.get({"M": "months", "Q": "quarters"}[f], [])
        de = d.get("description", {})
        meta = {k: de.get(k) for k in ("cdid", "title", "unit", "datasetId", "releaseDate", "nextRelease", "preUnit")}
        for o in arr:
            add(out, (c["series"], "GBR"), norm_period(o["date"], f), fnum(o["value"]), None, meta)
    elif p == "boe_csv":
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
        if rows and "DATE" not in rows[0]:
            raise ValueError("BoE response is not the expected CSV")
        for code, name in c["boe_map"].items():
            out.setdefault((name, "GBR"), {"obs": {}, "status": {}, "meta": {"boe_code": code}})
            for r in rows:
                add(out, (name, "GBR"), norm_period(r["DATE"], c["freq"]), fnum(r.get(code)), None, {"boe_code": code})
    elif p == "imf_xml":
        root = ET.fromstring(body)
        for s in root.iter():
            if not s.tag.endswith("Series"):
                continue
            cc = c.get("country") or ISO.get(s.attrib.get("COUNTRY"), s.attrib.get("COUNTRY"))
            out.setdefault((c["series"], cc), {"obs": {}, "status": {}, "meta": dict(s.attrib)})
            for o in s:
                if o.tag.endswith("Obs"):
                    add(out, (c["series"], cc), norm_period(o.attrib.get("TIME_PERIOD", ""), "M"),
                        fnum(o.attrib.get("OBS_VALUE")), o.attrib.get("OBS_STATUS") or o.attrib.get("OBS_QUAL"))
    elif p == "raw":
        out[("_raw", "-")] = {"obs": {}, "status": {}, "meta": {"preview": text[:300]}}
    return out


# ================================================================ derived analysis
def series_summary(s, freq):
    periods = sorted(s["obs"])
    tail = periods[-TAIL_N.get(freq, 48):]
    return {
        "n_obs_seen": len(periods),
        "first_period_seen": periods[0] if periods else None,
        "latest_period_seen": periods[-1] if periods else None,
        "status_flags_seen": sorted({v for v in s["status"].values() if v}),
        "status_tail": {p: s["status"][p] for p in tail if p in s["status"]},
        "tail_obs": [[p, s["obs"][p]] for p in tail],
        "meta": s["meta"],
    }


def shift(period, freq, n):
    if freq == "M":
        y, m = map(int, period.split("-"))
        k = y * 12 + (m - 1) + n
        return f"{k // 12}-{k % 12 + 1:02d}"
    if freq == "Q":
        y, q = period.split("-Q")
        k = int(y) * 4 + int(q) - 1 + n
        return f"{k // 4}-Q{k % 4 + 1}"
    raise ValueError(freq)


def transform(obs, freq, how):
    if how == "level":
        return dict(obs)
    if how == "yoy":
        lag = {"M": 12, "Q": 4}[freq]
        return {p: (v / obs[shift(p, freq, -lag)] - 1) * 100 for p, v in obs.items()
                if shift(p, freq, -lag) in obs and obs[shift(p, freq, -lag)]}
    if how == "saar_to_qoq":
        return {p: ((1 + v / 100) ** 0.25 - 1) * 100 for p, v in obs.items()}
    raise ValueError(how)


def last_closed_period(freq, today=TODAY):
    if freq == "D":
        return (today - timedelta(days=1)).isoformat()
    if freq == "M":
        return shift(f"{today.year}-{today.month:02d}", "M", -1)
    if freq == "Q":
        return shift(f"{today.year}-Q{(today.month - 1) // 3 + 1}", "Q", -1)


# (label, freq, a, transform_a, b, transform_b, window, definitional note)
COMPARISONS = [
    ("US CPI YoY: OECD vs BLS v1 (CPI-U NSA)", "M", "oecd/cpi_yoy/USA", "level", "bls/cpi_index_nsa/USA", "yoy", 24, "Same CPI-U NSA concept; BLS YoY computed from index"),
    ("US CPI YoY: OECD vs FRED CPIAUCNS", "M", "oecd/cpi_yoy/USA", "level", "fred/cpi_index_nsa/USA", "yoy", 24, "FRED mirrors BLS"),
    ("US CPI YoY: OECD vs IMF CPI", "M", "oecd/cpi_yoy/USA", "level", "imf/cpi_yoy/USA", "level", 24, "IMF CPI dataset"),
    ("US CPI index: BLS v1 vs FRED (NSA)", "M", "bls/cpi_index_nsa/USA", "level", "fred/cpi_index_nsa/USA", "level", 24, "Identical series id CUUR0000SA0"),
    ("US unemployment: OECD vs BLS v1", "M", "oecd/unemployment/USA", "level", "bls/unemployment/USA", "level", 24, "OECD 15+ harmonised vs BLS 16+"),
    ("US unemployment: OECD vs FRED UNRATE", "M", "oecd/unemployment/USA", "level", "fred/unemployment/USA", "level", 24, ""),
    ("US unemployment: Eurostat vs FRED UNRATE", "M", "eurostat/unemployment/USA", "level", "fred/unemployment/USA", "level", 24, "Eurostat US mirror"),
    ("FR HICP YoY: Eurostat vs ECB", "M", "eurostat/hicp_yoy/FRA", "level", "ecb/hicp_yoy/FRA", "level", 24, "Same HICP"),
    ("DE HICP YoY: Eurostat vs ECB", "M", "eurostat/hicp_yoy/DEU", "level", "ecb/hicp_yoy/DEU", "level", 24, "Same HICP"),
    ("FR CPI(national) vs HICP YoY: OECD vs Eurostat", "M", "oecd/cpi_yoy/FRA", "level", "eurostat/hicp_yoy/FRA", "level", 24, "Definitional: national CPI vs HICP"),
    ("DE CPI(national) vs HICP YoY: OECD vs Eurostat", "M", "oecd/cpi_yoy/DEU", "level", "eurostat/hicp_yoy/DEU", "level", 24, "Definitional: national CPI (VPI) vs HICP"),
    ("UK CPI YoY: OECD vs ONS D7G7", "M", "oecd/cpi_yoy/GBR", "level", "ons/cpi_yoy/GBR", "level", 24, "Same ONS CPI"),
    ("UK CPI YoY: ONS D7G7 vs IMF", "M", "ons/cpi_yoy/GBR", "level", "imf/cpi_yoy/GBR", "level", 24, ""),
    ("UK: OECD national CPI vs ONS CPIH L55O", "M", "oecd/cpi_yoy/GBR", "level", "ons/cpih_yoy/GBR", "level", 24, "Tests whether OECD GBR 'national CPI' is CPIH"),
    ("FR CPI YoY: INSEE base 2025 vs OECD", "M", "insee/cpi_yoy/FRA", "level", "oecd/cpi_yoy/FRA", "level", 24, "OECD FRA stops at 2025-12"),
    ("FR CPI YoY: INSEE base 2025 vs IMF", "M", "insee/cpi_yoy/FRA", "level", "imf/cpi_yoy/FRA", "level", 24, ""),
    ("FR CPI vs HICP YoY: INSEE vs Eurostat", "M", "insee/cpi_yoy/FRA", "level", "eurostat/hicp_yoy/FRA", "level", 24, "Definitional: CPI vs HICP"),
    ("UK CPI vs CPIH YoY (ONS)", "M", "ons/cpi_yoy/GBR", "level", "ons/cpih_yoy/GBR", "level", 24, "Definitional: CPIH adds owner-occupier housing"),
    ("FR unemployment: OECD vs Eurostat", "M", "oecd/unemployment/FRA", "level", "eurostat/unemployment/FRA", "level", 24, ""),
    ("DE unemployment: OECD vs Eurostat", "M", "oecd/unemployment/DEU", "level", "eurostat/unemployment/DEU", "level", 24, ""),
    ("UK unemployment: OECD vs ONS MGSX", "M", "oecd/unemployment/GBR", "level", "ons/unemployment/GBR", "level", 24, "ONS is 3-month rolling, 16+"),
    ("FR GDP QoQ: OECD vs Eurostat", "Q", "oecd/gdp_qoq/FRA", "level", "eurostat/gdp_qoq/FRA", "level", 8, ""),
    ("DE GDP QoQ: OECD vs Eurostat", "Q", "oecd/gdp_qoq/DEU", "level", "eurostat/gdp_qoq/DEU", "level", 8, ""),
    ("UK GDP QoQ: OECD vs ONS IHYQ (PN2)", "Q", "oecd/gdp_qoq/GBR", "level", "ons/gdp_qoq/GBR", "level", 8, ""),
    ("US GDP QoQ: OECD vs FRED (de-annualised)", "Q", "oecd/gdp_qoq/USA", "level", "fred/gdp_qoq_saar/USA", "saar_to_qoq", 8, "BEA publishes SAAR"),
    ("US GDP YoY: OECD vs FRED", "Q", "oecd/gdp_yoy/USA", "level", "fred/gdp_yoy/USA", "level", 8, ""),
    ("FR exports % GDP: OECD (derived) vs Eurostat", "Q", "oecd/exports_pct_gdp/FRA", "level", "eurostat/exports_pct_gdp/FRA", "level", 8, ""),
    ("DE exports % GDP: OECD (derived) vs Eurostat", "Q", "oecd/exports_pct_gdp/DEU", "level", "eurostat/exports_pct_gdp/DEU", "level", 8, ""),
    ("UK exports % GDP: OECD (derived) vs ONS (derived)", "Q", "oecd/exports_pct_gdp/GBR", "level", "ons/exports_pct_gdp/GBR", "level", 8, ""),
    ("US exports % GDP: OECD (derived) vs FRED (derived)", "Q", "oecd/exports_pct_gdp/USA", "level", "fred/exports_pct_gdp/USA", "level", 8, ""),
    ("FR 10y yield: OECD vs ECB IRS", "M", "oecd/yield_10y/FRA", "level", "ecb/yield_10y/FRA", "level", 24, ""),
    ("DE 10y yield: OECD vs ECB IRS", "M", "oecd/yield_10y/DEU", "level", "ecb/yield_10y/DEU", "level", 24, ""),
    ("FR 10y yield: Eurostat vs ECB IRS", "M", "eurostat/yield_10y/FRA", "level", "ecb/yield_10y/FRA", "level", 24, ""),
    ("US 10y yield: OECD vs FRED GS10", "M", "oecd/yield_10y/USA", "level", "fred/yield_10y_m/USA", "level", 24, ""),
    ("UK 10y yield: OECD vs BoE IUMAMNPY", "M", "oecd/yield_10y/GBR", "level", "boe/yield_10y_m/GBR", "level", 24, "BoE nominal par yield"),
    ("UK Bank Rate daily: BIS vs BoE IUDBEDR", "D", "bis/policy_rate/GBR", "level", "boe/bank_rate_d/GBR", "level", 60, ""),
    ("EA policy rate daily: BIS vs ECB DFR", "D", "bis/policy_rate/EA", "level", "ecb/policy_dfr/EA", "level", 60, ""),
    ("EA policy rate daily: BIS vs ECB MRO", "D", "bis/policy_rate/EA", "level", "ecb/policy_mro/EA", "level", 60, ""),
    ("US policy rate daily: BIS vs FRED target midpoint", "D", "bis/policy_rate/USA", "level", "fred/fed_target_mid/USA", "level", 60, ""),
    ("US policy: FRED effective FF vs target midpoint", "D", "fred/fed_funds_d/USA", "level", "fred/fed_target_mid/USA", "level", 60, "Effective rate trades inside range"),
    ("FR IP YoY: OECD vs Eurostat", "M", "oecd/industrial_production/FRA", "yoy", "eurostat/industrial_production/FRA", "yoy", 24, "Different base years; YoY compared"),
    ("DE IP YoY: OECD vs Eurostat", "M", "oecd/industrial_production/DEU", "yoy", "eurostat/industrial_production/DEU", "yoy", 24, ""),
    ("UK IP YoY: OECD vs ONS K222", "M", "oecd/industrial_production/GBR", "yoy", "ons/industrial_production/GBR", "yoy", 24, ""),
    ("US IP YoY: OECD vs FRED INDPRO", "M", "oecd/industrial_production/USA", "yoy", "fred/industrial_production/USA", "yoy", 24, ""),
    ("FR retail YoY: OECD vs Eurostat", "M", "oecd/retail_volume/FRA", "yoy", "eurostat/retail_volume/FRA", "yoy", 24, ""),
    ("DE retail YoY: OECD vs Eurostat", "M", "oecd/retail_volume/DEU", "yoy", "eurostat/retail_volume/DEU", "yoy", 24, ""),
    ("UK retail YoY: OECD vs ONS J5EK", "M", "oecd/retail_volume/GBR", "yoy", "ons/retail_volume/GBR", "yoy", 24, ""),
    ("US retail YoY: OECD vs FRED RRSFS", "M", "oecd/retail_volume/USA", "yoy", "fred/retail_real/USA", "yoy", 24, "RRSFS is CPI-deflated sales incl. food services"),
    ("FR consumer confidence: OECD vs Eurostat", "M", "oecd/consumer_confidence/FRA", "level", "eurostat/consumer_confidence/FRA", "level", 24, "Check scaling"),
    ("DE consumer confidence: OECD vs Eurostat", "M", "oecd/consumer_confidence/DEU", "level", "eurostat/consumer_confidence/DEU", "level", 24, ""),
    ("US consumer confidence: OECD KEI CCICP vs FRED UMCSENT", "M", "oecd/consumer_confidence/USA", "level", "fred/consumer_sentiment/USA", "level", 24, "Scale check: KEI US is not a balance"),
    ("FR consumer confidence: OECD standardised vs KEI", "M", "oecd/consumer_confidence_std/FRA", "level", "oecd/consumer_confidence/FRA", "level", 24, "Different scales by design"),
    ("FR house prices YoY: OECD vs Eurostat", "Q", "oecd/house_prices/FRA", "yoy", "eurostat/house_prices/FRA", "yoy", 8, ""),
    ("DE house prices YoY: OECD vs Eurostat", "Q", "oecd/house_prices/DEU", "yoy", "eurostat/house_prices/DEU", "yoy", 8, ""),
    ("FR house prices YoY: BIS nominal vs Eurostat", "Q", "bis/house_prices_nominal/FRA", "yoy", "eurostat/house_prices/FRA", "yoy", 8, ""),
    ("UK house prices YoY: OECD vs BIS nominal", "Q", "oecd/house_prices/GBR", "yoy", "bis/house_prices_nominal/GBR", "yoy", 8, ""),
    ("US house prices YoY: OECD vs FRED USSTHPI", "Q", "oecd/house_prices/USA", "yoy", "fred/house_prices_q/USA", "yoy", 8, "FHFA all-transactions NSA"),
    ("US house prices YoY: BIS nominal vs FRED USSTHPI", "Q", "bis/house_prices_nominal/USA", "yoy", "fred/house_prices_q/USA", "yoy", 8, ""),
]

# Recommended primary source per family and country (sid), used for the panel window.
RECOMMENDED = {
    "gdp_qoq": {c: f"oecd/gdp_qoq/{c}" for c in C4},
    # National CPI definitions; USA history from FRED CPIAUCNS (identical to BLS CUUR0000SA0), YoY derived.
    "inflation_cpi_yoy": {"FRA": "insee/cpi_yoy/FRA", "DEU": "oecd/cpi_yoy/DEU", "USA": "fred/cpi_index_nsa/USA", "GBR": "ons/cpi_yoy/GBR"},
    "unemployment": {c: f"oecd/unemployment/{c}" for c in C4},
    "exports_pct_gdp": {c: f"oecd/exports_pct_gdp/{c}" for c in C4},
    "policy_rate_daily": {"FRA": "ecb/policy_dfr/EA", "DEU": "ecb/policy_dfr/EA", "USA": "fred/fed_target_mid/USA", "GBR": "boe/bank_rate_d/GBR"},
    "yield_10y_monthly": {c: f"oecd/yield_10y/{c}" for c in C4},
    "industrial_production": {"FRA": "oecd/industrial_production/FRA", "DEU": "oecd/industrial_production/DEU", "USA": "oecd/industrial_production/USA", "GBR": "ons/industrial_production/GBR"},
    "retail_volume": {"FRA": "oecd/retail_volume/FRA", "DEU": "oecd/retail_volume/DEU", "USA": "oecd/retail_volume/USA", "GBR": "ons/retail_volume/GBR"},
    "consumer_confidence": {c: f"oecd/consumer_confidence_std/{c}" for c in C4},
    "house_prices": {c: f"oecd/house_prices/{c}" for c in C4},
}
FAMILY_FREQ = {"gdp_qoq": "Q", "inflation_cpi_yoy": "M", "unemployment": "M", "exports_pct_gdp": "Q",
               "policy_rate_daily": "D", "yield_10y_monthly": "M", "industrial_production": "M",
               "retail_volume": "M", "consumer_confidence": "M", "house_prices": "Q"}


def derive(series):
    """Add derived series (exports % GDP, FOMC target midpoint) from tail observations."""
    def obs(sid):
        s = series.get(sid)
        return dict(map(tuple, s["tail_obs"])) if s else {}

    def put(sid, values, freq, note, first=None):
        ps = sorted(values)
        series[sid] = {"source": sid.split("/")[0], "series": sid.split("/")[1], "country": sid.split("/")[2],
                       "freq": freq, "derived": note, "n_obs_seen": len(ps),
                       "first_period_seen": first or (ps[0] if ps else None),
                       "latest_period_seen": ps[-1] if ps else None, "status_flags_seen": [],
                       "tail_obs": [[p, round(values[p], 4)] for p in ps], "meta": {}}

    for cc in C4:
        a, b = obs(f"oecd/exports_cp/{cc}"), obs(f"oecd/gdp_cp/{cc}")
        put(f"oecd/exports_pct_gdp/{cc}", {p: a[p] / b[p] * 100 for p in a if b.get(p)}, "Q",
            "100 * oecd/exports_cp / oecd/gdp_cp",
            max(filter(None, [series.get(f"oecd/exports_cp/{cc}", {}).get("first_period_seen"),
                              series.get(f"oecd/gdp_cp/{cc}", {}).get("first_period_seen")]), default=None))
    a, b = obs("ons/exports_q/GBR"), obs("ons/gdp_nominal/GBR")
    put("ons/exports_pct_gdp/GBR", {p: a[p] / b[p] * 100 for p in a if b.get(p)}, "Q", "100 * IKBH / YBHA",
        max(filter(None, [series.get("ons/exports_q/GBR", {}).get("first_period_seen"),
                          series.get("ons/gdp_nominal/GBR", {}).get("first_period_seen")]), default=None))
    a, b = obs("fred/exports_saar/USA"), obs("fred/gdp_nominal_saar/USA")
    put("fred/exports_pct_gdp/USA", {p: a[p] / b[p] * 100 for p in a if b.get(p)}, "Q", "100 * EXPGS / GDP",
        max(filter(None, [series.get("fred/exports_saar/USA", {}).get("first_period_seen"),
                          series.get("fred/gdp_nominal_saar/USA", {}).get("first_period_seen")]), default=None))
    upper, lower = obs("fred/fed_target_upper/USA"), obs("fred/fed_target_lower/USA")
    put("fred/fed_target_mid/USA", {p: (upper[p] + lower[p]) / 2 for p in upper if p in lower}, "D",
        "(DFEDTARU + DFEDTARL) / 2; range series start 2008-12-16",
        series.get("fred/fed_target_lower/USA", {}).get("first_period_seen"))


def compare(series):
    rows = []
    for label, freq, a, ta, b, tb, window, note in COMPARISONS:
        sa, sb = series.get(a), series.get(b)
        row = {"label": label, "a": a, "b": b, "transform_a": ta, "transform_b": tb, "note": note}
        if not sa or not sb:
            row["result"] = "missing series"
            rows.append(row)
            continue
        oa = transform(dict(map(tuple, sa["tail_obs"])), freq, ta)
        ob = transform(dict(map(tuple, sb["tail_obs"])), freq, tb)
        common = sorted(set(oa) & set(ob))[-window:]
        diffs = [abs(oa[p] - ob[p]) for p in common]
        row.update(n_overlap=len(common), window=f"{common[0]}..{common[-1]}" if common else None,
                   max_abs_diff=round(max(diffs), 4) if diffs else None,
                   mean_abs_diff=round(sum(diffs) / len(diffs), 4) if diffs else None,
                   worst_period=common[diffs.index(max(diffs))] if diffs else None)
        rows.append(row)
    return rows


def panel(series):
    out = {}
    for fam, by_c in RECOMMENDED.items():
        f = FAMILY_FREQ[fam]
        firsts = {c: series.get(sid, {}).get("first_period_seen") for c, sid in by_c.items()}
        latests = {c: series.get(sid, {}).get("latest_period_seen") for c, sid in by_c.items()}
        ok_f = [v for v in firsts.values() if v]
        ok_l = [v for v in latests.values() if v]
        out[fam] = {"freq": f, "primary": by_c, "first_by_country": firsts, "latest_by_country": latests,
                    "common_start": max(ok_f) if len(ok_f) == 4 else None,
                    "common_latest_available": min(ok_l) if len(ok_l) == 4 else None,
                    "last_closed_period": last_closed_period(f)}
    by_freq = {}
    for fam, v in out.items():
        b = by_freq.setdefault(v["freq"], {"families": [], "common_start": None, "common_latest_available": None})
        b["families"].append(fam)
        if v["common_start"]:
            b["common_start"] = max(filter(None, [b["common_start"], v["common_start"]]))
        if v["common_latest_available"]:
            b["common_latest_available"] = min(filter(None, [b["common_latest_available"], v["common_latest_available"]]))
        b["last_closed_period"] = v["last_closed_period"]
    return {"by_family": out, "by_frequency": by_freq,
            "rule": "panel end = min(last_closed_period, common_latest_available); start = latest first period across countries"}


def run(cases):
    requests, merged = [], {}
    last_host = {}
    for c in cases:
        host = c["url"].split("/")[2]
        gap = 2.0 if "oecd" in host else 0.5
        wait = gap - (time.monotonic() - last_host.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        rec, body = fetch(c)
        last_host[host] = time.monotonic()
        parsed_keys = []
        if body is not None and rec.get("http_status") == 200:
            try:
                parsed = parse(c, body)
                for (name, cc), s in parsed.items():
                    if name == "_raw":
                        rec["preview"] = s["meta"]["preview"]
                        continue
                    sid = f"{c['source']}/{name}/{cc}"
                    parsed_keys.append(sid)
                    rec.setdefault("series_in_response", {})[sid] = series_summary(s, c["freq"])
                    m = merged.setdefault(sid, {"obs": {}, "status": {}, "meta": {}, "freq": c["freq"],
                                                "roles": set(), "cases": []})
                    m["obs"].update(s["obs"])
                    m["status"].update(s["status"])
                    m["meta"].update(s["meta"])
                    m["meta"].update({"declared_" + k: v for k, v in c["meta"].items()})
                    m["roles"].add(c["role"])
                    m["cases"].append(c["name"])
            except Exception as e:
                rec["parse_error"] = f"{type(e).__name__}: {e}"
        rec["parsed_series"] = parsed_keys
        if body is not None and not rec.get("preview") and rec.get("http_status") != 200:
            rec["preview"] = body[:300].decode("utf-8", "replace")
        requests.append(rec)
        print(f"{rec.get('http_status')!s:>4} {rec.get('elapsed_s')!s:>6}s {rec.get('bytes', 0):>8} {c['name']}"
              + (f"  ERR {rec['error'][:90]}" if rec.get("error") else "")
              + (f"  PARSE {rec['parse_error'][:90]}" if rec.get("parse_error") else ""), flush=True)
    series = {}
    for sid, m in merged.items():
        s = series_summary(m, m["freq"])
        src, name, cc = sid.split("/")
        first_ok = bool(m["roles"] & {"first", "full"})
        s.update(source=src, series=name, country=cc, freq=m["freq"], cases=m["cases"],
                 first_period_established=first_ok)
        if not first_ok:
            s["first_period_seen_note"] = "request window-limited; true first period not established by this probe"
        series[sid] = s
    return requests, series


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recompute", action="store_true", help="rebuild derived sections from existing JSON")
    ap.add_argument("--only", help="comma-separated case-name prefixes to re-run and merge into the existing JSON")
    args = ap.parse_args()
    if args.recompute:
        doc = json.loads(OUT.read_text(encoding="utf-8"))
        series = {k: v for k, v in doc["series"].items() if not v.get("derived")}
    elif args.only:
        prefixes = tuple(args.only.split(","))
        doc = json.loads(OUT.read_text(encoding="utf-8"))
        requests, new_series = run([c for c in CASES if c["name"].startswith(prefixes)])
        rerun = {r["name"] for r in requests}
        doc.setdefault("superseded_requests", []).extend(r for r in doc["requests"] if r["name"] in rerun)
        doc["requests"] = [r for r in doc["requests"] if r["name"] not in rerun] + requests
        doc["n_requests"] = len(doc["requests"])
        doc.setdefault("partial_reruns", []).append({"at": datetime.now(timezone.utc).isoformat(), "cases": sorted(rerun)})
        series = {k: v for k, v in doc["series"].items() if not v.get("derived")}
        for c in CASES:  # drop stale entries for re-run series, then add fresh ones
            if c["name"] in rerun:
                for k in [k for k, v in series.items() if c["name"] in v.get("cases", [])]:
                    series.pop(k)
        series.update(new_series)
    else:
        requests, series = run(CASES)
        doc = {"generated_at": datetime.now(timezone.utc).isoformat(), "reference_date": TODAY.isoformat(),
               "python": sys.version.split()[0], "user_agent": UA, "credentials_sent": False,
               "timeout_s": TIMEOUT, "max_retries": RETRIES, "n_requests": len(requests), "requests": requests}
    derive(series)
    doc["series"] = dict(sorted(series.items()))
    doc["consistency"] = compare(series)
    doc["panel_window"] = panel(series)
    doc["recomputed_at"] = datetime.now(timezone.utc).isoformat() if args.recompute else None
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False, default=sorted), encoding="utf-8")
    fails = [r["name"] for r in doc.get("requests", []) if r.get("http_status") != 200 or r.get("parse_error")]
    print(f"wrote {OUT} ; series={len(series)} ; failed_or_unparsed={fails}")


if __name__ == "__main__":
    main()
