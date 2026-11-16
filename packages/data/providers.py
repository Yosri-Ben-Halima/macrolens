"""Bounded HTTP adapters for World Bank v2, the current ECB HICP flow and OECD SDMX monthly series."""

import asyncio
import csv
import io
import json
import math
import re
from datetime import UTC, datetime

import httpx

from packages.data.catalog import ECB_COUNTRIES

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 10
WB_URL = "https://api.worldbank.org/v2/country/{countries}/indicator/{code}"
ECB_URL = "https://data-api.ecb.europa.eu/service/data/HICP/M.{countries}.N.000000.4D0.ANR"
OECD_URL = "https://sdmx.oecd.org/public/rest/data/{flow}/{key}"
OECD_CSV = "application/vnd.sdmx.data+csv; charset=utf-8"


def _accept(url):
    if "sdmx.oecd.org" in url:
        return OECD_CSV
    return "text/csv" if "ecb.europa" in url else "application/json"


class ProviderError(Exception):
    """A bounded provider request or payload validation failed."""


def _number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ProviderError("Boolean is not a numerical observation.")
    try:
        number = float(value)
    except (ValueError, TypeError) as error:
        raise ProviderError("Invalid numerical observation.") from error
    if not math.isfinite(number):
        raise ProviderError("Non-finite provider observation.")
    return number


def _validate_rows(rows):
    keys = [(r["country"], r["period"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise ProviderError("Provider returned duplicate country/period observations.")
    if not rows:
        raise ProviderError("Provider returned no observations.")
    return sorted(rows, key=lambda r: (r["country"], r["period"]))


async def _request(client, url, params, sleep=asyncio.sleep):
    for attempt in range(3):
        try:
            async with client.stream(
                "GET",
                url,
                params=params,
                headers={"Accept": _accept(url)},
            ) as response:
                if response.status_code == 429 or 500 <= response.status_code <= 599:
                    if attempt == 2:
                        raise ProviderError(f"Provider unavailable (HTTP {response.status_code}).")
                    try:
                        delay = min(
                            2.0, max(0.0, float(response.headers.get("retry-after", 0.25 * 2**attempt)))
                        )
                    except ValueError:
                        delay = 0.25 * 2**attempt
                    await sleep(delay)
                    continue
                if response.status_code != 200:
                    raise ProviderError(f"Provider rejected the request (HTTP {response.status_code}).")
                content_type = response.headers.get("content-type", "").lower()
                if "ecb.europa" in url and "csv" not in content_type:
                    raise ProviderError("ECB response is not CSV.")
                if "sdmx.oecd.org" in url and "csv" not in content_type:
                    raise ProviderError("OECD response is not SDMX CSV.")
                if "worldbank.org" in url and "json" not in content_type:
                    raise ProviderError("World Bank response is not JSON.")
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > MAX_BYTES:
                        raise ProviderError("Provider response exceeds the size limit.")
                return {
                    "query": str(response.url),
                    "body": bytes(data),
                    "retrieved_at": datetime.now(UTC).isoformat(),
                }
        except httpx.HTTPError as error:
            if attempt == 2:
                raise ProviderError("Provider transport failed or timed out.") from error
            await sleep(0.25 * 2**attempt)
    raise ProviderError("Provider attempts exhausted.")


def parse_world_bank(data, code, countries):
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeError) as error:
        raise ProviderError("Invalid World Bank JSON.") from error
    if (
        not isinstance(payload, list)
        or len(payload) != 2
        or not isinstance(payload[0], dict)
        or not isinstance(payload[1], list)
    ):
        raise ProviderError("World Bank returned an invalid envelope or an API error.")
    metadata, records = payload
    try:
        pages, page = int(metadata["pages"]), int(metadata["page"])
    except (ValueError, TypeError, KeyError) as error:
        raise ProviderError("World Bank pagination metadata is missing or invalid.") from error
    if not 1 <= page <= pages <= MAX_PAGES:
        raise ProviderError("World Bank pagination is outside bounded limits.")
    rows = []
    for record in records:
        if not isinstance(record, dict):
            raise ProviderError("Invalid World Bank record.")
        country, period = record.get("countryiso3code"), record.get("date")
        if (
            country not in countries
            or not isinstance(period, str)
            or not re.fullmatch(r"\d{4}", period)
            or record.get("indicator", {}).get("id") != code
        ):
            raise ProviderError(
                "World Bank record does not match the requested country, period or indicator."
            )
        row = {"country": country, "period": period, "value": _number(record.get("value"))}
        if record.get("obs_status"):
            row["status"] = record["obs_status"]
        rows.append(row)
    return rows, metadata


async def fetch_world_bank(client, code, countries, sleep=asyncio.sleep):
    url = WB_URL.format(countries=";".join(countries), code=code)
    params = {"format": "json", "per_page": 5000, "page": 1}
    raw, rows = [], []
    page, pages = 1, 1
    metadata = {}
    while page <= pages:
        response = await _request(client, url, {**params, "page": page}, sleep)
        parsed, metadata = parse_world_bank(response["body"], code, countries)
        if int(metadata["page"]) != page:
            raise ProviderError("World Bank pagination returned the wrong page.")
        next_pages = int(metadata["pages"])
        if page > 1 and next_pages != pages:
            raise ProviderError("World Bank pagination changed during retrieval.")
        pages = next_pages
        raw.append(response)
        rows.extend(parsed)
        page += 1
    return {
        "observations": _validate_rows(rows),
        "raw_responses": raw,
        "source_url": raw[0]["query"],
        "retrieved_at": raw[-1]["retrieved_at"],
        "last_updated": metadata.get("lastupdated"),
    }


def parse_ecb(data, countries):
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), skipinitialspace=True)
        if not {"REF_AREA", "TIME_PERIOD", "OBS_VALUE", "UNIT", "UNIT_MULT", "OBS_STATUS"}.issubset(
            reader.fieldnames or []
        ):
            raise ProviderError("ECB CSV is missing required observation columns.")
        rows = []
        reverse = {value: key for key, value in ECB_COUNTRIES.items()}
        for record in reader:
            country, period = reverse.get(record["REF_AREA"]), record["TIME_PERIOD"]
            if country not in countries or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period):
                raise ProviderError("ECB country or monthly period is invalid.")
            if record["UNIT"] != "PCCH" or record["UNIT_MULT"] != "0" or record.get("FREQ") != "M":
                raise ProviderError("ECB series is not an unscaled monthly annual inflation rate.")
            if record.get("KEY") != f"HICP.M.{ECB_COUNTRIES[country]}.N.000000.4D0.ANR":
                raise ProviderError("ECB returned an unexpected series key.")
            row = {"country": country, "period": period, "value": _number(record["OBS_VALUE"])}
            if record["OBS_STATUS"]:
                row["status"] = record["OBS_STATUS"]
            rows.append(row)
    except (UnicodeError, csv.Error, KeyError, TypeError) as error:
        raise ProviderError("Invalid ECB CSV.") from error
    return _validate_rows(rows)


async def fetch_ecb(client, countries, sleep=asyncio.sleep):
    url = ECB_URL.format(countries="+".join(ECB_COUNTRIES[c] for c in countries))
    response = await _request(
        client,
        url,
        {"format": "csvdata"},
        sleep,
    )
    return {
        "observations": parse_ecb(response["body"], countries),
        "raw_responses": [response],
        "source_url": response["query"],
        "retrieved_at": response["retrieved_at"],
        "provider_unit": "PCCH",
        "unit_multiplier": 0,
    }


def _oecd_dataflow(flow):
    # A request for "AGENCY,ID,VERSION" is echoed as "AGENCY:ID(VERSION)".
    agency, identifier, version = flow.split(",")
    return f"{agency}:{identifier}({version})"


def parse_oecd(data, indicator, countries):
    """Every row must be a requested country's monthly series in the indicator's unscaled unit."""
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        required = {"DATAFLOW", "REF_AREA", "FREQ", "UNIT_MEASURE", "TIME_PERIOD", "OBS_VALUE"}
        if not required.issubset(reader.fieldnames or []):
            raise ProviderError("OECD CSV is missing required observation columns.")
        dataflow = _oecd_dataflow(indicator["oecd_flow"])
        rows = []
        for record in reader:
            country, period = record["REF_AREA"], record["TIME_PERIOD"]
            if country not in countries or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period):
                raise ProviderError("OECD country or monthly period is invalid.")
            if (
                record["DATAFLOW"] != dataflow
                or record["FREQ"] != "M"
                or record["UNIT_MEASURE"] != indicator["oecd_unit_measure"]
                or record.get("UNIT_MULT") not in (None, "", "0")
            ):
                raise ProviderError("OECD series is not the expected unscaled monthly measure.")
            row = {"country": country, "period": period, "value": _number(record["OBS_VALUE"])}
            # "A" is a normal observation; E, P, B and U (estimate, provisional, break, low reliability) are kept.
            if record.get("OBS_STATUS") and record["OBS_STATUS"] != "A":
                row["status"] = record["OBS_STATUS"]
            rows.append(row)
    except (UnicodeError, csv.Error, KeyError, TypeError) as error:
        raise ProviderError("Invalid OECD CSV.") from error
    return _validate_rows(rows)


async def fetch_oecd(client, indicator, countries, sleep=asyncio.sleep):
    key = indicator["oecd_key"].format(country="+".join(countries))
    response = await _request(
        client,
        OECD_URL.format(flow=indicator["oecd_flow"], key=key),
        {"dimensionAtObservation": "AllDimensions"},
        sleep,
    )
    return {
        "observations": parse_oecd(response["body"], indicator, countries),
        "raw_responses": [response],
        "source_url": response["query"],
        "retrieved_at": response["retrieved_at"],
        "provider_unit": indicator["oecd_unit_measure"],
        "unit_multiplier": 0,
    }
