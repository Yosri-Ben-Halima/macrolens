import pytest


@pytest.fixture(autouse=True)
def _groq_provider_for_tests(monkeypatch, request):
    """Tests written against the Groq request shape keep it; the provider-selection test clears this itself."""
    monkeypatch.setenv("AGENT_PROVIDER", "groq")


@pytest.fixture(autouse=True)
def _forget_forced_tool_refusals():
    """A model's refusal of a forced tool choice is remembered per process; each test starts clean."""
    from packages.agent import service
    service._NO_FORCED_TOOL.clear()
    yield
    service._NO_FORCED_TOOL.clear()
