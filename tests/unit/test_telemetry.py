import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from apps.api.app.main import create_app
from packages import telemetry

QUESTION, ANSWER = "How is my secret plan doing?", "Growth was 2%."
RESULT = {
    "request_id": "abc", "fallback": False, "answer_markdown": ANSWER, "resolved_context": {"indicator_id": "gdp_growth"},
    "tool_trace": [{"name": "analyze_series", "ok": True}],
    "diagnostics": {"failure": None, "first_text_seconds": 1.2,
                    "rejections": ["Unknown fact marker.", "Input should be valid: 'my secret plan'"], "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                    "timings": [
                        {"step": "model", "at": 0.5, "seconds": 2.0, "status": 200, "queue_seconds": 0.4,
                         "usage": {"prompt_tokens": 100, "completion_tokens": 20, "cost": 0.01}},
                        {"step": "tool", "name": "analyze_series", "at": 2.5, "seconds": 0.25}]},
}


@pytest.fixture
def lines():
    """The app's log lines, formatted as they are sent."""
    seen = []

    class Collect(logging.Handler):
        def emit(self, record):
            seen.append(self.format(record))

    handler = Collect()
    handler.setFormatter(telemetry._Json())
    level = telemetry.logger.level
    telemetry.logger.addHandler(handler)
    telemetry.logger.setLevel(logging.INFO)
    yield seen
    telemetry.logger.removeHandler(handler)
    telemetry.logger.setLevel(level)


@pytest.fixture
def spans(monkeypatch):
    exporter, provider = InMemorySpanExporter(), TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "_tracer", provider.get_tracer("test"))
    return exporter


@pytest.mark.parametrize("capture", [False, True])
def test_answer_trace_keeps_text_only_when_switched_on(monkeypatch, spans, lines, capture):
    monkeypatch.setenv("LANGFUSE_CAPTURE_TEXT", "true" if capture else "")
    telemetry.record_answer(RESULT, model="m", question=QUESTION, seconds=3,
                            tool_io=[({"indicator_id": "asked"}, {"error": "returned"})])
    model, tool, root = spans.get_finished_spans()
    assert [span.name for span in (model, tool, root)] == ["model", "analyze_series", "ask"]
    assert model.parent.span_id == tool.parent.span_id == root.context.span_id
    assert model.start_time - root.start_time == 500_000_000 and model.end_time - model.start_time == 2_000_000_000
    assert json.loads(model.attributes["langfuse.observation.usage_details"]) == {"input": 100, "output": 20}
    assert json.loads(model.attributes["langfuse.observation.cost_details"]) == {"total": 0.01}
    assert (root.attributes.get("langfuse.observation.input") == QUESTION) is capture
    assert (ANSWER in str(dict(root.attributes))) is capture
    assert QUESTION not in "".join(lines) and ANSWER not in "".join(lines)
    line = json.loads(lines[0])
    assert (line["cost_usd"], line["first_text_seconds"], line["queue_seconds"]) == (0.01, 1.2, 0.4)
    # A rejection can quote the visitor: only its fixed start leaves the server unless text is switched on.
    assert (line["rejected_drafts"], line["rejected"]) == (2, "Unknown fact marker.; Input should be valid")
    assert ("secret plan" in root.attributes["langfuse.observation.metadata.rejections"]) is capture
    assert ("asked" in str(dict(tool.attributes)), "returned" in str(dict(tool.attributes))) == (capture, capture)
    assert tool.attributes["langfuse.observation.level"] == "WARNING"


@pytest.mark.parametrize("status, body, expected", [
    (200, {"data": {"total_credits": 19, "total_usage": 11.5}}, [7.5]), (401, {"error": "no"}, []), (200, {"data": None}, [])])
def test_credits_are_reported_or_left_out(monkeypatch, status, body, expected):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(httpx, "get", lambda url, **_: httpx.Response(status, json=body, request=httpx.Request("GET", url)))
    assert [item.value for item in telemetry._credits(None)] == expected
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert telemetry._credits(None) == []


@pytest.mark.parametrize("text, expected", [("50000 100000\n", [0.5]), ("max 100000\n", []), (None, [])])
def test_cpu_limit_is_read_or_left_out(tmp_path, text, expected):
    path = tmp_path / "cpu.max"
    if text:
        path.write_text(text)
    assert [item.value for item in telemetry._cpu_limit(None, path)] == expected


def test_a_telemetry_fault_never_reaches_the_visitor(lines):
    telemetry.record_answer({}, model="m", question=QUESTION, seconds=1)
    assert json.loads(lines[0])["event"] == "telemetry_failed"


def test_error_logs_leave_out_the_exception_message(lines):
    try:
        raise ValueError(QUESTION)
    except ValueError:
        telemetry.log("failed", exc_info=True)
    assert json.loads(lines[0])["error"] == "ValueError" and QUESTION not in lines[0]


def test_requests_are_logged_including_refused_ones(lines):
    with TestClient(create_app()) as client:
        client.get("/health/ready")
        client.get("/api/v1/catalog?secret=1")
        client.get("/random/visitor/path")
        for _ in range(6):
            client.post("/api/v1/ask", json={})
    seen = [json.loads(line) for line in lines]
    assert [(line["path"], line["status"]) for line in seen[:2]] == [("/api/v1/catalog", 200), ("/random/visitor/path", 404)]
    assert seen[-1]["status"] == 429 and seen[-1]["request_id"]
    assert "secret" not in "".join(lines)
