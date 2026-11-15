import pytest


@pytest.fixture(autouse=True)
def _groq_provider_for_tests(monkeypatch, request):
    """Tests written against the Groq request shape keep it; the provider-selection test clears this itself."""
    monkeypatch.setenv("AGENT_PROVIDER", "groq")
