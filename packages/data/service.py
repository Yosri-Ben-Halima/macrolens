"""Snapshot-first series service with bounded, process-local official-data refresh."""

import asyncio
import hashlib
import json
import logging
import time
from pathlib import Path

import httpx

from packages import telemetry
from packages.analytics import transform_observations
from packages.data.catalog import INDICATORS, catalog, find_indicator
from packages.data.missingness import Frequency, RawObservation, assess_missingness, parse_period
from packages.data.periods import matches
from packages.data.providers import ProviderError, fetch_oecd, fetch_world_bank
from packages.data.quality import annotate

SNAPSHOT_DIRECTORY = Path(__file__).parent / "snapshots"


class DomainError(Exception):
    def __init__(self, code, message, status=422, retryable=False):
        super().__init__(message)
        self.code, self.message, self.status, self.retryable = code, message, status, retryable


def _read_snapshots(directory):
    """Only load bundles whose manifest, raw responses and normalized bytes agree."""
    bundles, version = {}, "unavailable"
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        version = manifest["version"]
        for item in manifest["bundles"]:
            try:
                for entry in [*item["responses"], item["normalized"]]:
                    path = (directory / entry["file"]).resolve()
                    if not path.is_relative_to(directory.resolve()):
                        raise ValueError("Snapshot path escapes its directory.")
                    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
                        raise ValueError("Snapshot hash does not match.")
                payload = json.loads((directory / item["normalized"]["file"]).read_text(encoding="utf-8"))
                if payload["observations"] and item["retrieved_at"] and item["license"]:
                    bundles[item["indicator_id"]] = {**payload, "snapshot_version": version}
            except (OSError, ValueError, KeyError, TypeError):
                continue
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return bundles, version


def _fill_interior_gaps(rows, frequency):
    """Expose absent periods as gaps, bounded by each country's actual source rows.

    Every row without a value gets a ``missing_reason`` (see ``packages.data.missingness``); nothing is filled.
    """
    freq = Frequency(frequency)
    grouped = {}
    for row in rows:
        # Later duplicates replace earlier ones, as before; snapshots are validated upstream.
        grouped.setdefault(row["country"], {})[row["period"]] = row
    result = []
    for country, by_period in grouped.items():
        periods = sorted(by_period, key=lambda period: parse_period(period, freq))
        assessed = assess_missingness(
            [RawObservation(r["period"], r["value"], r.get("status")) for r in by_period.values()],
            freq,
            periods[0],
            periods[-1],
        )
        for item in assessed:
            row = by_period.get(item.period) or {
                "country": country,
                "period": item.period,
                "value": None,
                "status": "missing",
            }
            if item.missing_reason is not None:
                row = {**row, "missing_reason": str(item.missing_reason)}
            result.append(row)
    return result


class DataService:
    def __init__(self, client=None, *, clock=time.monotonic, snapshot_dir=None):
        self.client = client
        self.clock = clock
        self._snapshots, self.snapshot_version = _read_snapshots(
            Path(snapshot_dir) if snapshot_dir is not None else SNAPSHOT_DIRECTORY
        )
        self._cache = {}
        self._inflight = {}

    def catalog(self):
        return catalog()

    def ready(self):
        return len(self._snapshots) == len(INDICATORS)

    async def warm(self):
        """Fetch every catalog series once, so the globe and ranking show the same live data as any other
        long-running server instead of the bundled snapshot. Best effort: a failing provider keeps its snapshot."""
        gate = asyncio.Semaphore(4)  # a few at a time: faster than one by one, gentle on the providers

        async def one(indicator):
            async with gate:
                try:
                    await self._live(indicator)
                    return True
                except Exception:  # noqa: BLE001 - background warm-up must never take the server down
                    return False

        return sum(await asyncio.gather(*(one(indicator) for indicator in INDICATORS)))

    def _validate(self, indicator_id, countries, start, end, transform, base):
        indicator = find_indicator(indicator_id)
        if indicator is None:
            raise DomainError("unknown_indicator", "Unknown indicator id.", 404)
        if (
            not isinstance(countries, (list, tuple))
            or not 1 <= len(countries) <= len(indicator["countries"])
            or any(c not in indicator["countries"] for c in countries)
            or len(set(countries)) != len(countries)
        ):
            raise DomainError(
                "invalid_countries", "Choose distinct countries supported by this indicator."
            )
        for period in (start, end, base):
            if period is not None and not matches(period, indicator["frequency"]):
                raise DomainError(
                    "invalid_period",
                    "Periods must match the indicator frequency (YYYY, YYYY-Qn or YYYY-MM).",
                )
        if start and end and start > end:
            raise DomainError("invalid_range", "Start period must not follow end period.")
        if transform not in indicator["allowed_transforms"]:
            raise DomainError(
                "invalid_transform",
                "This indicator is already a rate; use its published values. Supported transforms: "
                + ", ".join(indicator["allowed_transforms"]),
            )
        if transform == "index_100" and not base:
            raise DomainError("missing_base_period", "Index 100 requires an observed positive base period.")
        return indicator

    async def _fetch(self, indicator):
        async def request(client):
            if indicator["source"] == "oecd":
                return await fetch_oecd(client, indicator, indicator["countries"])
            return await fetch_world_bank(client, indicator["source_code"], indicator["countries"])

        try:
            if self.client is not None:
                result = await request(self.client)
            else:
                async with httpx.AsyncClient(follow_redirects=False, timeout=httpx.Timeout(7, connect=4)) as client:
                    result = await request(client)
        except ProviderError as error:
            telemetry.log("source_fetch_failed", level=logging.WARNING, source=indicator["source"], indicator_id=indicator["id"], reason=str(error))
            raise
        # Cache is bounded by the allowlisted catalog indicators; raw responses are kept only in release snapshots.
        result = {k: v for k, v in result.items() if k != "raw_responses"}
        self._cache[indicator["id"]] = (self.clock(), result)
        return result

    def live_since(self, indicator):
        """When the live data now served was fetched; None while there is none, or it is too old."""
        cached = self._cache.get(indicator["id"])
        ttl = 86400 if indicator["source"] == "world_bank" else 3600
        return cached[0] if cached and self.clock() - cached[0] < ttl else None

    async def _live(self, indicator):
        key = indicator["id"]
        if self.live_since(indicator) is not None:
            return self._cache[key][1]
        if key not in self._inflight:
            self._inflight[key] = asyncio.create_task(self._fetch(indicator))
        task = self._inflight[key]
        try:
            return await asyncio.shield(task)
        finally:
            if task.done() and self._inflight.get(key) is task:
                self._inflight.pop(key, None)

    async def series(
        self,
        indicator_id,
        countries,
        start_period=None,
        end_period=None,
        transform="level",
        base_period=None,
        refresh=False,
    ):
        indicator = self._validate(indicator_id, countries, start_period, end_period, transform, base_period)
        warnings, fallback, mode = [], False, "snapshot"
        payload = self._snapshots.get(indicator_id)
        if self.live_since(indicator) is not None:
            payload, mode = self._cache[indicator_id][1], "live"
        elif indicator_id in self._inflight:
            refresh = True  # a fetch (the start-up warm-up) is already running: wait for it, not the older snapshot
        if refresh or payload is None:
            try:
                payload = await self._live(indicator)
                mode = "live"
            except ProviderError as error:
                payload = self._snapshots.get(indicator_id)
                if payload is None:
                    raise DomainError(
                        "data_unavailable",
                        "Official provider is unavailable and no verified snapshot exists.",
                        503,
                        True,
                    ) from error
                mode, fallback = "snapshot", True
                warnings.append("Official provider refresh failed; showing the verified bundled snapshot.")
        # Index by country once: per-country list scans were O(countries x rows), seconds for all 217.
        order = {country: index for index, country in enumerate(countries)}
        rows = [r for r in payload["observations"] if r["country"] in order]
        rows = annotate(_fill_interior_gaps(rows, indicator["frequency"]), indicator_id)
        try:
            transformed, calculation, transform_warnings = transform_observations(
                rows, transform, indicator["frequency"], base_period, indicator["allowed_transforms"]
            )
        except ValueError as error:
            raise DomainError("invalid_transform", str(error)) from error

        def visible(period):
            return (start_period is None or period >= start_period) and (
                end_period is None or period <= end_period
            )

        transformed = [row for row in transformed if visible(row["period"])]
        transformed.sort(key=lambda row: (order[row["country"]], row["period"]))
        source_periods_by, rows_by = {}, {}
        for r in rows:
            source_periods_by.setdefault(r["country"], []).append(r["period"])
        for r in transformed:
            rows_by.setdefault(r["country"], []).append(r)
        if calculation:
            calculation["inputs"] = [r for r in calculation["inputs"] if visible(r["period"])]
        # Transform warnings from the lookback outside the visible window are not selection warnings.
        warnings.extend(
            w for w in transform_warnings if any(f"{r['country']} {r['period']}:" in w for r in transformed)
        )
        if any(row["value"] is None for row in transformed):
            warnings.append("Missing observations remain gaps; no values are forward-filled.")
        if any(row.get("quality_flag") for row in transformed):
            warnings.append(
                "Some published values are flagged as placeholders, carried-forward copies or model backfills; "
                "they are shown but left out of calculations."
            )
        if any(row.get("status") == "E" for row in transformed):
            warnings.append("Some provider observations are estimates (status E).")
        coverage = {}
        lineage = []
        for country in countries:
            source_periods = source_periods_by.get(country, [])
            if source_periods and start_period and start_period < min(source_periods):
                warnings.append(
                    f"{country}: requested start {start_period} precedes available source coverage {min(source_periods)}."
                )
            if source_periods and end_period and end_period > max(source_periods):
                warnings.append(
                    f"{country}: requested end {end_period} follows the latest available source period {max(source_periods)}."
                )
            country_rows = rows_by.get(country, [])
            observed = [r for r in country_rows if r["value"] is not None]
            coverage[country] = {
                "start": country_rows[0]["period"] if country_rows else None,
                "end": country_rows[-1]["period"] if country_rows else None,
                "last_observed_period": observed[-1]["period"] if observed else None,
            }
            if not observed:
                warnings.append(f"{country}: no observed values in the selected window.")
            if indicator["source"] == "oecd" and indicator.get("oecd_ratio"):
                ratio = indicator["oecd_ratio"]
                source_code = " / ".join(
                    f"{indicator['oecd_flow']}/{ratio[part]['oecd_key'].format(country=country)}"
                    for part in ("numerator", "denominator")
                ) + " x 100"
            elif indicator["source"] == "oecd":
                source_code = f"{indicator['oecd_flow']}/{indicator['oecd_key'].format(country=country)}"
            else:
                source_code = indicator["source_code"]
            lineage.append(
                {
                    "country": country,
                    "source": indicator["source"],
                    "source_code": source_code,
                    "source_url": payload["source_url"],
                    "retrieved_at": payload["retrieved_at"],
                    "data_mode": mode,
                    "snapshot_version": payload.get("snapshot_version") if mode == "snapshot" else None,
                    "is_fallback": fallback,
                }
            )
        if calculation:
            calculation["sources"] = lineage
        result = {
            "indicator": indicator,
            "countries": list(countries),
            "transform": transform,
            "base_period": base_period if transform == "index_100" else None,
            "observations": [dict(row) for row in transformed],
            "lineage": lineage,
            "coverage": coverage,
            "warnings": list(dict.fromkeys(warnings)),
        }
        if calculation:
            result["calculation"] = calculation
        return result
