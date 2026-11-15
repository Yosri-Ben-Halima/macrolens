import json

from fastapi.testclient import TestClient

from apps.api.app.main import create_app


def test_ask_stream_delivers_real_tool_events_deltas_and_final_evidence(monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "fixture")
    with TestClient(create_app()) as api:
        response = api.post("/api/v1/ask/stream", json={
            "message": "Compare population", "context_revision": 4,
            "context": {"indicator_id": "population", "countries": ["FRA", "DEU"], "transform": "level"},
        })
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["x-accel-buffering"] == "no"
        events = []
        for block in response.text.split("\n\n"):
            if not block.strip():
                continue
            lines = block.splitlines()
            events.append((lines[0].removeprefix("event: "), json.loads(lines[1].removeprefix("data: "))))
        kinds = [event[0] for event in events]
        assert kinds.index("tool_start") < kinds.index("tool_result") < kinds.index("answer_delta")
        result = next(data for kind, data in events if kind == "result")
        assert result["context_revision"] == 4
        assert result["evidence"] and result["fallback"]
        assert "".join(data["delta"] for kind, data in events if kind == "answer_delta") == result["answer_markdown"]


def test_stream_uses_the_same_validation_boundary():
    with TestClient(create_app()) as api:
        response = api.post("/api/v1/ask/stream", json={"message": " ", "context": {"indicator_id": "population", "countries": []}})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "INVALID_REQUEST"
