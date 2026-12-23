"""Same-origin MacroLens API and static application."""

import asyncio
import json
import logging
import os
import re
import time
import uuid
from collections import OrderedDict, deque
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from packages import telemetry
from packages.data import foundry
from packages.data.catalog import ALL_COUNTRIES
from packages.data.releases import Releases
from packages.data.service import DataService, DomainError

ROOT = Path(__file__).resolve().parents[3]
# Local settings live in one file; real environment variables (Render) win over it.
load_dotenv(ROOT / "macrolens-engineering" / ".env")
PERIOD = re.compile(r"^(\d{4})(?:-(0[1-9]|1[0-2]|Q[1-4]))?$")


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    indicator_id: str = Field(min_length=1, max_length=80)
    countries: list[str] = Field(min_length=1, max_length=len(ALL_COUNTRIES))
    start_period: str | None = None
    end_period: str | None = None
    transform: Literal["level", "pct_change", "yoy", "index_100"] = "level"
    base_period: str | None = None

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set(self.countries)) != len(self.countries):
            raise ValueError("Choose distinct countries")
        if any(not re.fullmatch(r"[A-Z]{3}", country) for country in self.countries):
            raise ValueError("Countries must be uppercase ISO3 identifiers")
        for period in [self.start_period, self.end_period, self.base_period]:
            if period is not None and not PERIOD.fullmatch(period):
                raise ValueError("Periods must be YYYY or YYYY-MM")
        if self.start_period and self.end_period:
            if (
                len(self.start_period) != len(self.end_period)
                or ("Q" in self.start_period) != ("Q" in self.end_period)
                or self.start_period > self.end_period
            ):
                raise ValueError("Choose an ascending period range with one frequency")
        if self.transform == "index_100" and not self.base_period:
            raise ValueError("Choose an observed base period for index_100")
        if self.transform != "index_100" and self.base_period is not None:
            raise ValueError("A base period is only used for index_100")
        return self


class ConversationTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)
    context: Selection | None = None


class PlotState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variable: str = Field(min_length=1, max_length=80)
    transform: Literal["level", "pct_change", "yoy", "index_100"] = "level"
    base_period: str | None = Field(default=None, max_length=7)
    chart: Literal["line", "bar"] = "line"
    error: str | None = Field(default=None, max_length=160)


class ExploreState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    countries: list[str] = Field(default_factory=list, max_length=12)
    more_countries: int = Field(default=0, ge=0, le=len(ALL_COUNTRIES))
    years: tuple[int, int] | None = None
    focus: str | None = Field(default=None, max_length=80)
    plots: list[PlotState] = Field(default_factory=list, max_length=12)


class OverviewState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: str = Field(min_length=1, max_length=8)
    cards: list[str] = Field(default_factory=list, max_length=12)


class SourcesState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    open: bool = False
    target: str | None = Field(default=None, max_length=80)


class AppState(BaseModel):
    """What the user has on screen: settings only, never figures."""
    model_config = ConfigDict(extra="forbid")
    page: Literal["overview", "explore", "foundry", "about"]
    theme: Literal["light", "dark"] = "light"
    explore: ExploreState | None = None
    overview: OverviewState | None = None
    sources: SourcesState | None = None

    @model_validator(mode="after")
    def small(self):
        if len(self.model_dump_json(exclude_none=True)) > 2000:
            raise ValueError("App state is too large.")
        return self


class FoundryVariable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=80)
    transform: Literal["level", "pct_change", "yoy", "index_100"] = "level"
    base_period: str | None = Field(default=None, pattern=r"^\d{4}(-(0[1-9]|1[0-2]|Q[1-4]))?$")


class FoundryRecipe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variables: list[FoundryVariable] = Field(min_length=1, max_length=12)
    countries: list[str] = Field(min_length=1, max_length=len(ALL_COUNTRIES))
    start_year: int = Field(ge=1900, le=2100)
    end_year: int = Field(ge=1900, le=2100)
    interval: Literal["A", "Q", "M"] = "A"
    layout: Literal["long", "wide"] = "long"
    missing: Literal["keep", "drop"] = "keep"

    @model_validator(mode="after")
    def validate_recipe(self):
        if len({v.id for v in self.variables}) != len(self.variables):
            raise ValueError("Choose each variable once")
        if len(set(self.countries)) != len(self.countries):
            raise ValueError("Choose distinct countries")
        if self.start_year > self.end_year:
            raise ValueError("Start year must not follow end year")
        if any(v.transform == "index_100" and not v.base_period for v in self.variables):
            raise ValueError("Index 100 needs a base year")
        return self


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    context: Selection
    context_revision: int = Field(default=0, ge=0)
    conversation: list[ConversationTurn] = Field(default_factory=list, max_length=6)
    app_state: AppState | None = None


def query_selection(
    indicator_id: str,
    countries: str = "FRA",
    start: str | None = None,
    end: str | None = None,
    transform: str = "level",
    base_period: str | None = None,
):
    try:
        return Selection(
            indicator_id=indicator_id, countries=countries.split(","),
            start_period=start, end_period=end, transform=transform, base_period=base_period,
        )
    except ValueError as exc:
        raise DomainError("INVALID_REQUEST", str(exc), 422) from exc


class _ReleasingStream(StreamingResponse):
    """Release the per-client ask lock even if the body generator never starts (early disconnect)."""

    def __init__(self, *args, release, **kwargs):
        super().__init__(*args, **kwargs)
        self._release = release

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._release()


def create_app(service=None, releases=None, warm=False):
    data = service if service is not None else DataService()

    @asynccontextmanager
    async def lifespan(_app):
        # Off in tests (no network); on for the served app, so a fresh install matches a long-running server.
        if warm:
            telemetry.setup()
        task = asyncio.create_task(prepare()) if warm else None
        yield
        if task:
            task.cancel()
            await asyncio.to_thread(telemetry.shutdown)

    app = FastAPI(title="MacroLens", version="0.1.0", lifespan=lifespan, telemetry=telemetry.FASTAPI)
    feed = releases if releases is not None else Releases()
    app.state.data = data
    rate_windows = OrderedDict()
    active_asks = set()
    answers = OrderedDict()
    indicators_by_id = {item["id"]: item for item in data.catalog()["indicators"]}  # read-only
    on_render = bool(os.getenv("RENDER"))

    def client_id(request):
        # On Render every request arrives from its proxy; Cloudflare in front sets True-Client-IP.
        # Elsewhere that header is client-controlled, so only the socket address counts.
        if on_render and request.headers.get("true-client-ip"):
            return request.headers["true-client-ip"]
        return request.client.host if request.client else "local"

    def failure(request, code, message, status, retryable=False):
        return JSONResponse(status_code=status, content={"error": {
            "code": code, "message": message, "retryable": retryable,
            "request_id": getattr(request.state, "request_id", uuid.uuid4().hex),
        }})

    @app.middleware("http")
    async def request_boundary(request: Request, call_next):
        request.state.request_id = uuid.uuid4().hex
        if request.url.path.startswith("/api/"):
            category = "ask" if request.url.path in ("/api/v1/ask", "/api/v1/ask/stream") else "data"
            identity = (client_id(request), category)
            window = rate_windows.setdefault(identity, deque())
            rate_windows.move_to_end(identity)
            while len(rate_windows) > 1000:
                rate_windows.popitem(last=False)
            now = time.monotonic()
            while window and now - window[0] >= 60:
                window.popleft()
            if len(window) >= (5 if category == "ask" else 120):
                response = failure(request, "RATE_LIMIT", "Please wait before trying again", 429, True)
                response.headers["Retry-After"] = "60"
                return response
            window.append(now)
        if request.method == "POST":
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 32768:
                    return failure(request, "REQUEST_TOO_LARGE", "Request body exceeds 32 KiB", 413)
            request._body = bytes(body)
        response = await call_next(request)
        if request.url.path.startswith("/assets/") and response.status_code in (200, 304):
            # Vite puts a content hash in every asset name, so a changed file always has a new address.
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.middleware("http")
    async def observe(request: Request, call_next):
        # Declared last, so it wraps request_boundary and also sees the requests that one refuses.
        started, status = time.monotonic(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            telemetry.record_request(request, status, time.monotonic() - started)

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return failure(request, exc.code, exc.message, exc.status, getattr(exc, "retryable", False))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        details = "; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in exc.errors())
        return failure(request, "INVALID_REQUEST", details, 422)

    @app.exception_handler(Exception)
    async def internal_error(request, exc):
        telemetry.log("unexpected_error", level=logging.ERROR, exc_info=exc, request_id=request.state.request_id)
        return failure(request, "INTERNAL_ERROR", "The request could not be completed", 500)

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        available = data.ready()
        return JSONResponse(status_code=200 if available else 503,
                            content={"status": "ready" if available else "unavailable",
                                     "snapshot_version": data.snapshot_version})

    async def answered(key, indicators, build):
        """Reuse a finished JSON answer until any live series behind it is fetched again. Snapshot answers are not kept."""
        fetched = [data.live_since(item) for item in indicators]
        kept = answers.get(key)
        if kept and None not in fetched and kept[0] == fetched:
            answers.move_to_end(key)
            return Response(kept[1], media_type="application/json")
        response = JSONResponse(await build())
        # Only keep it if no series was fetched again while it was being built.
        if None not in fetched and fetched == [data.live_since(item) for item in indicators]:
            answers[key] = (fetched, response.body)
            if len(answers) > 256:  # every country's overview plus every map
                answers.popitem(last=False)
        return response

    async def prepare():
        """Fetch live data at start-up, then build what the first visitor sees: the default country and every globe map."""
        await data.warm()
        await overview("FRA")
        for indicator in indicators_by_id.values():
            if indicator["source"] == "world_bank":
                await asyncio.sleep(0)  # building a map holds the server; let waiting requests in between
                await world(indicator["id"])

    @app.get("/api/v1/catalog")
    async def catalog():
        async def build():
            return data.catalog()

        return await answered("catalog", [], build)

    async def selected(selection, refresh=False):
        return await data.series(**selection.model_dump(), refresh=refresh)

    @app.get("/api/v1/overview")
    async def overview(country: Annotated[str, Query(pattern="^[A-Z]{3}$")] = "FRA", refresh: bool = False):
        indicators = [item for item in indicators_by_id.values() if item["source"] == "world_bank"]

        async def card(indicator):
            result = await selected(Selection(indicator_id=indicator["id"], countries=[country]), refresh)
            observations = [row for row in result["observations"] if row["value"] is not None and not row.get("quality_flag")]
            latest = observations[-1] if observations else None
            previous = observations[-2] if len(observations) > 1 else None
            change = None
            change_unit = "percentage points" if "percent" in indicator["unit"].lower() else "percent"
            if latest and previous and int(latest["period"]) - int(previous["period"]) == 1:
                if change_unit == "percentage points":
                    change = latest["value"] - previous["value"]
                elif previous["value"] != 0:
                    change = 100 * (latest["value"] / previous["value"] - 1)
            return {"indicator": indicator, "value": latest["value"] if latest else None,
                    "period": latest["period"] if latest else None,
                    "previous_value": previous["value"] if previous else None,
                    "previous_period": previous["period"] if previous else None,
                    "change": change, "change_unit": change_unit,
                    "lineage": result["lineage"][0],
                    "sparkline": [{"period": row["period"], "value": row["value"]} for row in observations[-12:]],
                    "warnings": result["warnings"]}

        async def build():
            cards = await asyncio.gather(*(card(item) for item in indicators))
            return {"country": country, "cards": cards, "warnings": list(dict.fromkeys(
                warning for item in cards for warning in item["warnings"]))}

        return await answered(("overview", country), indicators, build)

    @app.get("/api/v1/world/{indicator_id}")
    async def world(indicator_id: str, refresh: bool = False):
        """Each country's latest observation, for the Overview map and ranking."""
        indicator = indicators_by_id.get(indicator_id)
        if indicator is None:
            raise DomainError("unknown_indicator", "Unknown indicator id.", 404)

        async def build():
            result = await selected(Selection(indicator_id=indicator_id, countries=indicator["countries"]), refresh)
            latest = {}
            for row in result["observations"]:
                kept = latest.get(row["country"])
                if row["value"] is not None and not row.get("quality_flag") and (not kept or row["period"] >= kept["period"]):
                    latest[row["country"]] = {"country": row["country"], "period": row["period"], "value": row["value"]}
            return {"indicator": indicator, "values": list(latest.values()), "lineage": result["lineage"][0],
                    "warnings": result["warnings"]}

        return await answered(("world", indicator_id), [indicator], build)

    @app.get("/api/v1/releases")
    async def releases_feed():
        return await feed.latest()

    @app.get("/api/v1/series/{indicator_id}")
    async def series(indicator_id: str, countries: str = "FRA", start: str | None = None,
                     end: str | None = None, transform: str = "level", base_period: str | None = None,
                     refresh: bool = False):
        return await selected(query_selection(indicator_id, countries, start, end, transform, base_period), refresh)

    @app.post("/api/v1/foundry/check")
    async def foundry_check(recipe: FoundryRecipe, format: Literal["csv", "parquet"] = "csv"):
        report, rows = await foundry.assemble(data, recipe.model_dump())
        return {**report, "file": foundry.file_size(report, rows, format)}

    @app.post("/api/v1/foundry/build")
    async def foundry_build(recipe: FoundryRecipe, format: Literal["csv", "parquet"] = "csv"):
        report, rows = await foundry.assemble(data, recipe.model_dump())
        if report["verdict"] == "blocked":
            failed = " ".join(item["detail"] for item in report["checks"] if item["status"] == "fail")
            raise DomainError("DATASET_BLOCKED", f"The feasibility check blocks this dataset. {failed}", 422)
        name = f"macrolens-dataset-{recipe.start_year}-{recipe.end_year}.{format}"
        headers = {"Content-Disposition": f'attachment; filename="{name}"',
                   "X-Dataset-Rows": str(len(rows))}
        if format == "csv":
            return Response(foundry.to_csv(report["columns"], rows), media_type="text/csv; charset=utf-8",
                            headers=headers)
        return Response(foundry.to_parquet(report["columns"], rows, report),
                        media_type="application/vnd.apache.parquet", headers=headers)

    @app.get("/api/v1/runtime/capabilities")
    def capabilities():
        from packages.agent.service import capabilities as agent_capabilities

        agent = agent_capabilities()
        mode = agent["agent_mode"]
        return {**agent, "ai_enabled": mode in ("fixture", "live"), "agent_mode": mode,
                "snapshot_version": data.snapshot_version, "providers": ["world_bank", "oecd"]}

    @app.post("/api/v1/ask")
    async def ask(payload: AskRequest, request: Request):
        from packages.agent.service import answer

        identity = client_id(request)
        if identity in active_asks:
            return failure(request, "ASK_IN_PROGRESS", "Wait for your current analysis to finish", 429, True)
        active_asks.add(identity)
        try:
            await selected(payload.context)
            return await answer(payload.message.strip(), payload.context.model_dump(),
                                [turn.model_dump() for turn in payload.conversation], payload.context_revision, data,
                                app_state=payload.app_state.model_dump(exclude_none=True) if payload.app_state else None,
                                releases=feed)
        finally:
            active_asks.discard(identity)

    @app.post("/api/v1/ask/stream")
    async def ask_stream(payload: AskRequest, request: Request):
        from packages.agent.service import stream_answer

        identity = client_id(request)
        if identity in active_asks:
            return failure(request, "ASK_IN_PROGRESS", "Wait for your current analysis to finish", 429, True)
        active_asks.add(identity)
        try:
            await selected(payload.context)
        except BaseException:
            active_asks.discard(identity)
            raise

        async def events():
            try:
                iterator = stream_answer(
                    payload.message, payload.context.model_dump(),
                    [turn.model_dump() for turn in payload.conversation], payload.context_revision, data,
                    app_state=payload.app_state.model_dump(exclude_none=True) if payload.app_state else None,
                    releases=feed,
                )
                async with aclosing(iterator):
                    async for event in iterator:
                        yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False, allow_nan=False)}\n\n"
            finally:
                active_asks.discard(identity)

        return _ReleasingStream(events(), release=lambda: active_asks.discard(identity), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
        })

    static = Path(os.getenv("STATIC_DIR", str(ROOT / "apps" / "web" / "dist")))
    if (static / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/favicon.svg", include_in_schema=False)
    def favicon():
        favicon_path = static / "favicon.svg"
        if favicon_path.is_file():
            return FileResponse(favicon_path, media_type="image/svg+xml")
        return JSONResponse({"detail": "Favicon not found"}, status_code=404)

    @app.get("/{path:path}")
    def spa(path: str, request: Request):
        if path.startswith(("api/", "health/")):
            return failure(request, "NOT_FOUND", "Unknown API endpoint", 404)
        if path not in ("", "explore", "compare", "foundry", "about"):
            return failure(request, "NOT_FOUND", "Unknown page", 404)
        if (static / "index.html").is_file():
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})
        return JSONResponse({"name": "MacroLens", "message": "Build apps/web to serve the dashboard",
                             "api": "/docs"}, status_code=503)

    return app


app = create_app(warm=True)
