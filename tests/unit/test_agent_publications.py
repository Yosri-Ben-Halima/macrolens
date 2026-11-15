import httpx
import pytest

from packages.agent.publications import search_publications


def document(**changes):
    return {"display_title": "Tunisia economic monitor", "docdt": "2024-05-01T00:00:00Z",
            "url": "http://documents.worldbank.org/curated/en/12345",
            "abstracts": {"cdata!": "Inflation slowed as food price pressures eased."}, **changes}


async def test_search_is_country_and_date_bounded_and_preserves_citable_abstract():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json={"documents": {"1": document(), "facets": {}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await search_publications("inflation", "Tunisia", 2020, 2025, client=client)
    request = requests[0]
    assert request.url.host == "search.worldbank.org"
    assert request.url.params["count_exact"] == "Tunisia"
    assert request.url.params["strdate"] == "2020-01-01"
    assert request.url.params["enddate"] == "2025-12-31"
    assert request.url.params["rows"] == "3"
    assert "authorization" not in request.headers
    assert result["publications"][0]["published_at"] == "2024-05-01"
    assert result["publications"][0]["url"].startswith("https://documents.worldbank.org/")
    assert "food price" in result["publications"][0]["abstract"]
    assert result["retrieved_at"]


@pytest.mark.parametrize("change", [
    {"url": "http://localhost/private"}, {"url": "https://documents.worldbank.org.evil.test/x"},
    {"url": "https://documents.worldbank.org:invalid/x"},
    {"docdt": "1979-01-01"}, {"docdt": "not-a-date"},
    {"abstracts": {}}, {"abstracts": {"cdata!": "A school construction procurement plan."}},
])
async def test_irrelevant_undated_out_of_window_or_unsafe_results_are_not_evidence(change):
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(
            200, json={"documents": {"1": document(**change)}}))) as client:
        result = await search_publications("inflation", "Tunisia", 2020, 2025, client=client)
    assert result["publications"] == []
    assert result["limitation"]


async def test_response_size_and_redirects_are_bounded():
    for response in (httpx.Response(200, content=b"x" * 140_000),
                     httpx.Response(302, headers={"location": "http://localhost/private"})):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: response)) as client:
            with pytest.raises(ValueError):
                await search_publications("inflation", "Tunisia", 2020, 2025, client=client)
