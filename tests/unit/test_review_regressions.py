from types import SimpleNamespace

from packages.agent.facts import _number, build_facts
from packages.agent.narrative import render, schema, without_named_terms
from packages.data.catalog import catalog


def test_tiny_values_keep_significant_digits():
    assert _number(0.003) == "0.003"
    assert _number(-0.003) == "-0.003"
    assert _number(0) == "0"
    assert _number(1234.5) == "1,234.5"


def test_hyphenated_names_are_not_measurements():
    assert "19" not in without_named_terms("The COVID-19 shock in 2020")
    assert "20" not in without_named_terms("G-20 leaders met")
    kept = without_named_terms("Rates fell -5 between 2008-2009 and 3.5%")
    assert "-5" in kept and "2008-2009" in kept and "3.5%" in kept


def test_catalog_copies_are_independent():
    first = catalog()
    first["indicators"][0]["label"] = "mutated"
    first["countries"].clear()
    second = catalog()
    assert second["indicators"][0]["label"] != "mutated"
    assert second["countries"]


def _run(message):
    return SimpleNamespace(
        message=message, facts={}, selections={}, rendered_claims=set(), canonicalized_sentences=0,
        evidence=[{"evidence_id": "E1", "data": {"indicators": []}}],
        expand=lambda text, allow_years=(): text,
    )


def test_years_from_the_question_are_not_measurements():
    section = {"text": "Monthly GDP growth for 2024 is not available; only annual data exist.", "fact_ids": [], "evidence_ids": ["E1"]}
    assert "2024" in render(section, _run("Show me monthly GDP growth for 2024."))


def test_unasked_years_still_need_facts():
    section = {"text": "Growth peaked in 2017.", "fact_ids": [], "evidence_ids": ["E1"]}
    try:
        render(section, _run("Show me monthly GDP growth for 2024."))
    except ValueError:
        return
    raise AssertionError("an unverified year was accepted")


def test_spelled_out_measurements_need_facts():
    section = {"text": "France grew by about one and a half percent in 2024.", "fact_ids": [], "evidence_ids": ["E1"]}
    try:
        render(section, _run("How did France grow in 2024?"))
    except ValueError:
        return
    raise AssertionError("a spelled-out measurement was accepted")


def test_ordinary_words_are_not_quantities():
    section = {"text": "One reading is that the 2024 slowdown was broad-based.", "fact_ids": [], "evidence_ids": ["E1"]}
    assert "broad-based" in render(section, _run("Why did France slow in 2024?"))


def test_section_limits_are_declared_to_the_model():
    items = schema({"F1": {}}, [{"evidence_id": "E1"}])["function"]["parameters"]["properties"]["sections"]["items"]["properties"]
    assert "fact_ids" not in items and items["claims"]["maxItems"] == 6
    assert items["evidence_ids"]["maxItems"] == 6


def _series(rows):
    return {"indicator": {"unit": "percent", "label": "GDP growth"}, "transform": "level", "countries": ["FRA"],
            "observations": [{"country": "FRA", "period": p, "value": v} for p, v in rows]}


def test_single_observation_reports_only_its_value():
    facts = build_facts(_series([("1979", 3.7)]), {"FRA": "France"})
    assert [f["text"] for f in facts] == ["France: observed value was 3.7% in 1979."]


def test_minimum_at_range_end_does_not_claim_missing_next_year():
    facts = build_facts(_series([("2022", 2.0), ("2023", 1.0)]), {"FRA": "France"})
    assert not any("no observed value" in f["text"] for f in facts)


def test_indicator_search_matches_words_not_substrings():
    from packages.agent.service import _find_indicators
    ids = [item["id"] for item in _find_indicators(catalog()["indicators"], "monthly hicp inflation")]
    assert ids[0] == "hicp_annual_rate"
    assert len(_find_indicators(catalog()["indicators"], "zzz unknown")) == len(catalog()["indicators"])


def test_resolved_range_years_are_not_measurements():
    run = _run("Why did that happen?")
    run.context = {"start_period": "2019", "end_period": "2024"}
    section = {"text": "Reports do not explain the 2019 to 2024 path.", "fact_ids": [], "evidence_ids": ["E1"]}
    assert "2019" in render(section, run)


def test_provider_selection(monkeypatch):
    from packages.agent.service import provider
    for name in ("AGENT_PROVIDER", "AGENT_MODEL", "GROQ_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert provider() == ("openrouter", "https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", "nvidia/nemotron-3-ultra-550b-a55b")
    monkeypatch.setenv("AGENT_PROVIDER", "groq")
    assert provider() == ("groq", "https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "openai/gpt-oss-120b")
    monkeypatch.setenv("AGENT_PROVIDER", "openrouter")
    monkeypatch.setenv("AGENT_MODEL", "some/model")
    assert provider()[1:] == ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", "some/model")
    monkeypatch.setenv("AGENT_PROVIDER", "nope")
    try:
        provider()
    except ValueError:
        return
    raise AssertionError("unknown provider accepted")


def test_sections_and_next_steps_sent_as_json_text_are_unwrapped():
    import json

    from packages.agent.narrative import proposed_next_steps, validate_complete

    sections = [{"text": "Growth was {{F1}}.", "evidence_ids": ["E1"]}]
    steps = [{"kind": "question", "label": "Why?", "request": "Why did it change?"}]
    raw = json.dumps({"sections": json.dumps(sections), "next_steps": json.dumps(steps)})
    assert validate_complete(raw) == sections
    assert proposed_next_steps(raw) == steps
    try:
        validate_complete(json.dumps({"sections": "not a list"}))
    except ValueError as error:
        assert "Invalid structured answer" in str(error)
    else:
        raise AssertionError("a string that is not a list must still be rejected")


def test_next_steps_folded_into_the_sections_text_are_restored():
    import json

    from packages.agent.narrative import proposed_next_steps, validate_complete

    sections = [{"text": "Growth was {{F1}}.", "evidence_ids": ["E1"]}]
    steps = [{"kind": "question", "label": "Why?", "request": "Why did it change?"}]
    # The shape one provider sent: the sections string runs on into next_steps.
    text = json.dumps(sections) + ', "next_steps": ' + json.dumps(steps)
    raw = json.dumps({"sections": text})
    assert validate_complete(raw) == sections
    assert proposed_next_steps(raw) == steps


def test_claims_sent_beside_the_sections_are_restored_to_their_section():
    import json

    from packages.agent.narrative import validate_complete

    sections = [{"text": "Growth was steady.", "evidence_ids": ["E1"]},
                {"text": "It was {{F2}} against {{F1}}.", "evidence_ids": ["E1"]}]
    claims = [{"relation": "about_same", "left": "F2", "right": ["F1"]}]
    # The shape Claude Sonnet 5.5 sent without a forced tool choice.
    restored = validate_complete(json.dumps({"sections": sections, "claims": json.dumps(claims)}))
    assert "claims" not in restored[0] and restored[1]["claims"] == claims
    inside = [{"text": "It was {{F2}}.", "evidence_ids": ["E1"], "claims": json.dumps(claims)}]
    assert validate_complete(json.dumps({"sections": inside}))[0]["claims"] == claims
