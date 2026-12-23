"""Logs, metrics and Ask traces.

Logs always go to stdout. Metrics and logs also go to Grafana when OTEL_EXPORTER_OTLP_ENDPOINT is set,
and Ask traces go to Langfuse when LANGFUSE_SECRET_KEY is set. The app pushes, so a sleeping free
server is never woken by a collector.
"""

import json
import logging
import os
import re
import sys
import time
import traceback
from pathlib import Path

import httpx
from opentelemetry import metrics
from opentelemetry.trace import set_span_in_context

logger = logging.getLogger("macrolens")
# FastAPI itself measures requests (http.server.request.duration). Its error logs and spans stay off:
# they carry exception messages, which can quote a visitor. Render probes /health every few seconds.
FASTAPI = {"tracing": False, "logs": False, "exclude": lambda scope: scope.get("path", "").startswith("/health/")}

def _memory(_options):
    # Also the heartbeat: it is sent every minute, so its absence means the server is down or asleep.
    try:
        pages = int(Path("/proc/self/statm").read_text().split()[1])
    except OSError:
        return []
    return [metrics.Observation(pages * os.sysconf("SC_PAGE_SIZE"))]


metrics.get_meter("macrolens").create_observable_gauge("process.memory.usage", [_memory], unit="By", description="Resident memory")


def _cpu_time(_options):
    return [metrics.Observation(time.process_time())]


def _cpu_limit(_options, path="/sys/fs/cgroup/cpu.max"):
    # The share of a core the host allows: "50000 100000" is half a core, "max 100000" is no limit.
    try:
        quota, period = Path(path).read_text().split()
        return [metrics.Observation(int(quota) / int(period))]
    except (OSError, ValueError):
        return []


metrics.get_meter("macrolens").create_observable_counter("process.cpu.time", [_cpu_time], unit="s", description="CPU time used")
metrics.get_meter("macrolens").create_observable_gauge("process.cpu.limit", [_cpu_limit], description="CPU cores allowed")


def _credits(_options):
    # Runs on the exporter's own thread, so a slow OpenRouter never delays a visitor.
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return []
    try:
        data = httpx.get("https://openrouter.ai/api/v1/credits", headers={"Authorization": f"Bearer {key}"}, timeout=5).raise_for_status().json()["data"]
        return [metrics.Observation(data["total_credits"] - data["total_usage"])]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return []


metrics.get_meter("macrolens").create_observable_gauge("openrouter.credits.remaining", [_credits], description="US dollars left on the OpenRouter account")

_providers = []
_tracer = None


class _Json(logging.Formatter):
    def format(self, record):
        line = {"level": record.levelname.lower(), "event": record.getMessage(), **getattr(record, "fields", {})}
        if record.exc_info:
            # Type and location only: an exception message can quote the visitor's question or the model's text.
            kind, _, trace = record.exc_info
            line["error"], line["stack"] = kind.__name__, "".join(traceback.format_tb(trace))
        return json.dumps(line, ensure_ascii=False, default=str)


class _Export(logging.Handler):
    def __init__(self, provider):
        super().__init__()
        self._logger = provider.get_logger("macrolens")

    def emit(self, record):
        from opentelemetry.logs import SeverityNumber

        try:
            self._logger.emit(timestamp=int(record.created * 1e9), severity_text=record.levelname,
                              severity_number=SeverityNumber(max(1, record.levelno // 10 * 4 + 1)),
                              body=self.format(record))
        except Exception:  # noqa: BLE001 - logging must never break a request
            self.handleError(record)


def setup():
    """Called once by the served app; tests and scripts stay silent and local."""
    global _tracer
    if logger.handlers:
        return
    handlers = [logging.StreamHandler(sys.stdout)]
    logging.getLogger("uvicorn.access").disabled = True  # replaced by our line, which leaves out visitor IPs and query strings
    environment = os.getenv("APP_ENV") or "local"
    from opentelemetry.sdk.resources import Resource

    resource = Resource.create({"service.name": f"macrolens-{environment}",
                                "service.version": (os.getenv("RENDER_GIT_COMMIT") or "local")[:7],
                                "service.instance.id": os.getenv("RENDER_INSTANCE_ID") or "local"})
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.sdk.logs import LoggerProvider
        from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

        meters = MeterProvider([PeriodicExportingMetricReader(OTLPMetricExporter())], resource=resource)
        metrics.set_meter_provider(meters)
        logs = LoggerProvider(resource=resource)
        logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
        handlers.append(_Export(logs))
        _providers.extend([meters, logs])
    if os.getenv("LANGFUSE_SECRET_KEY"):
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        host = (os.getenv("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com").rstrip("/")
        # Its own provider, not the global one: only Ask traces may reach Langfuse.
        traces = TracerProvider(resource=resource)
        traces.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
            endpoint=f"{host}/api/public/otel/v1/traces",
            headers={"Authorization": f"Bearer {os.environ['LANGFUSE_SECRET_KEY']}",
                     "langfuse-project-id": os.getenv("LANGFUSE_PROJECT_ID", ""),
                     "x-langfuse-ingestion-version": "4"})))
        _tracer = traces.get_tracer("macrolens.ask")
        _providers.append(traces)
    for handler in handlers:
        handler.setFormatter(_Json())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def shutdown():
    """Send what is still buffered before the server stops."""
    for provider in _providers:
        provider.shutdown()


def log(event, *, level=logging.INFO, exc_info=None, **fields):
    logger.log(level, event, exc_info=exc_info, extra={"fields": fields})


def record_request(request, status, seconds):
    path = request.url.path
    if path.startswith("/health/") and status < 400:
        return  # Render probes every few seconds
    log("request", level=logging.WARNING if status >= 500 else logging.INFO, path=path[:200], method=request.method, status=status,
        duration_ms=round(seconds * 1000), request_id=getattr(request.state, "request_id", None))


def record_answer(result, *, model, question, seconds, tool_io=()):
    """One finished Ask answer. Never raises: a telemetry fault must not cost the visitor their answer."""
    try:
        _record_answer(result, model, question, seconds, tool_io)
    except Exception:  # noqa: BLE001
        log("telemetry_failed", level=logging.ERROR, exc_info=True)


def _reason(message):
    """The fixed start of a rejection message: what follows a colon, quote or line break can repeat the visitor's or the model's text."""
    return re.split(r"[:'\"\n]", message)[0].strip()[:120]


def _record_answer(result, model, question, seconds, tool_io):
    diagnostics = result["diagnostics"]
    usage = diagnostics["usage"] or {}
    turns = [step for step in diagnostics["timings"] if step["step"] == "model"]
    cost = sum(turn.get("usage", {}).get("cost", 0) for turn in turns)
    outcome = "fallback" if result["fallback"] else "answered"
    # Grafana totals these lines: at this traffic a counter would lose the first answer after each restart.
    log("ask_answer", level=logging.WARNING if result["fallback"] else logging.INFO, answer_id=result["request_id"], model=model,
        outcome=outcome, failure=diagnostics["failure"], seconds=round(seconds, 2), model_requests=len(turns),
        tools=[tool["name"] for tool in result["tool_trace"]], tokens=usage.get("total_tokens"), cost_usd=round(cost, 6),
        first_text_seconds=diagnostics["first_text_seconds"], queue_seconds=round(sum(turn["queue_seconds"] for turn in turns), 3),
        rejected_drafts=len(diagnostics["rejections"]), rejected="; ".join(map(_reason, diagnostics["rejections"])))
    if _tracer:
        _trace_answer(result, model, question, seconds, outcome, tool_io)


def _trace_answer(result, model, question, seconds, outcome, tool_io):
    diagnostics = result["diagnostics"]
    # Questions, answers and what tools were asked are personal text: stored only where this is switched on.
    capture = os.getenv("LANGFUSE_CAPTURE_TEXT", "").lower() == "true"
    rejections = diagnostics["rejections"] if capture else [_reason(item) for item in diagnostics["rejections"]]
    tools = iter(tool_io)
    end = time.time_ns()
    start = end - int(seconds * 1e9)
    environment = {"langfuse.environment": os.getenv("APP_ENV") or "local"}
    root = _tracer.start_span("ask", start_time=start, attributes={
        **environment, "langfuse.observation.type": "agent",
        "langfuse.observation.metadata.answer_id": result["request_id"],
        "langfuse.observation.metadata.outcome": outcome,
        "langfuse.observation.metadata.indicator_id": str(result["resolved_context"].get("indicator_id")),
        "langfuse.observation.metadata.first_text_seconds": str(diagnostics["first_text_seconds"]),
        "langfuse.observation.metadata.rejections": json.dumps(rejections, ensure_ascii=False)})
    if result["fallback"]:
        root.set_attributes({"langfuse.observation.level": "ERROR", "langfuse.observation.status_message": str(diagnostics["failure"])})
    if capture:
        root.set_attributes({"langfuse.observation.input": question, "langfuse.observation.output": result["answer_markdown"]})
    parent = set_span_in_context(root)
    for step in diagnostics["timings"]:
        begin = start + int(step["at"] * 1e9)
        attributes = {**environment, "langfuse.observation.type": "tool"}
        if step["step"] == "model":
            used = step.get("usage", {})
            attributes.update({
                "langfuse.observation.type": "generation", "langfuse.observation.model.name": model,
                "langfuse.observation.usage_details": json.dumps({"input": used.get("prompt_tokens", 0), "output": used.get("completion_tokens", 0)}),
                "langfuse.observation.metadata.queue_seconds": str(step["queue_seconds"]),
                "langfuse.observation.metadata.http_status": str(step["status"])})
            if "cost" in used:
                attributes["langfuse.observation.cost_details"] = json.dumps({"total": used["cost"]})
            if step["status"] != 200:
                attributes["langfuse.observation.level"] = "WARNING"
        else:
            asked, returned = next(tools, (None, None))
            if isinstance(returned, dict) and "error" in returned:
                attributes["langfuse.observation.level"] = "WARNING"
            if capture:
                attributes["langfuse.observation.input"] = json.dumps(asked, ensure_ascii=False, default=str)
                attributes["langfuse.observation.output"] = json.dumps(returned, ensure_ascii=False, default=str)
        span = _tracer.start_span(step.get("name") or "model", context=parent, start_time=begin, attributes=attributes)
        span.end(begin + int((step["seconds"] or 0) * 1e9))
    root.end(end)
