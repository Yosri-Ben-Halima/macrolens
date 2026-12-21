import json

import httpx

from packages.agent import news
from packages.agent import service as agent
from tests.unit.test_agent_service import CONTEXT, Data, call, response

FEED = {"items": [
    {"source": "ECB", "kind": "Press release", "title": "Monetary policy decisions", "url": "https://www.ecb.europa.eu/p.html",
     "published_at": "2026-12-17T13:15:00+00:00", "summary": "The Governing Council kept rates unchanged."},
    {"source": "Fed", "kind": "Speech", "title": "Powell: Economic outlook", "url": "https://www.federalreserve.gov/s.htm",
     "published_at": "2026-12-16T15:00:00+00:00"}],
    "sources": {"ECB": "ok", "Fed": "ok", "BoE": "unavailable", "World Bank": "ok"}, "retrieved_at": "2026-12-17T14:00:00+00:00"}


class Feed:
    def __init__(self, feed=FEED):
        self.feed, self.calls = feed, 0

    async def latest(self):
        self.calls += 1
        return self.feed


def test_news_requests_are_detected():
    assert all(news.requested(text) for text in ("Summarize the news", "What are the latest releases?", "What did the ECB say recently?"))
    assert not news.requested("Summarize France's GDP growth")


def test_source_filter_and_fact_statements():
    made, shown = news.facts(FEED, "Fed", "E1", 3)
    assert list(made) == ["F3"] and shown[0]["id"] == "F3" and "summary" not in shown[0]
    assert made["F3"]["statement"] == "Fed speech, 2026-12-16: “Powell: Economic outlook”"
    assert made["F3"]["publication_url"] == "https://www.federalreserve.gov/s.htm"


async def test_news_summary_cites_releases(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-secret")
    replies = [response([call("latest_releases", {})]),
               response([call("compose_answer", {"sections": [
                   {"text": "Central banks focused on December 2026 policy: {{F1}}. The Fed discussed the outlook in {{F2}}.", "evidence_ids": ["E1"]}]},
                                 call_id="call_2")])]
    bodies, feed = [], Feed()

    def transport(request):
        bodies.append(json.loads(request.content))
        return replies[min(len(bodies) - 1, len(replies) - 1)]

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        result = await agent.answer("Summarize the latest news", CONTEXT, [], 7, Data(), client=client, releases=feed)
    assert not result["fallback"] and not result["diagnostics"]["rejections"], result["diagnostics"]
    assert "latest_releases" in {tool["function"]["name"] for tool in bodies[0]["tools"]}
    assert feed.calls == 1
    assert "policy: “Monetary policy decisions” (ECB, 2026-12-17)" in result["answer_markdown"]
    tool_reply = json.loads(bodies[1]["messages"][-1]["content"])
    assert "BoE" in tool_reply["note"] and tool_reply["releases"][0]["summary"].startswith("The Governing Council")


async def test_news_tool_hidden_and_refused_for_other_questions():
    assert "latest_releases" not in {tool["function"]["name"] for tool in agent._schemas()}
    run = agent._Run(Data(), CONTEXT, "Summarize growth", releases=Feed())
    assert await run.execute("latest_releases", {}) == {"error": "The user did not ask about news or releases."}
