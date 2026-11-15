from scripts.evaluate_agent import contains_number, editorial_failures, evaluate, select_cases


def test_unicode_negative_numbers_preserve_their_sign():
    assert contains_number("GDP fell to ‑7.44%", -7.44)
    assert not contains_number("GDP fell to ‑7.44%", 7.44)


async def test_semantic_source_check_accepts_equivalent_unicode_word_spacing():
    result = {"fallback": False, "answer_markdown": "World\u202fBank publishes annual GDP growth at market prices in constant local currency. [E1]",
              "tool_trace": [], "diagnostics": {"max_request_bytes": 1000},
              "evidence": [{"evidence_id": "E1", "data": {"kind": "catalog"}}]}
    assert await evaluate({"kind": "source"}, result, None) == []


def test_editorial_review_catches_known_false_positive_acceptances():
    assert editorial_failures("Unemployment remains above pre-pandemic levels. [E1]", [])
    assert editorial_failures("GDP returned to its pre-pandemic level. [E1]", [])
    assert editorial_failures("Inflation was 0.94% [E1] 0.94% in 2025.", [])
    assert not editorial_failures("A growth rebound does not establish GDP returned to its pre-pandemic level.", [])


def test_followup_evaluation_keeps_all_transitive_prerequisites():
    cases = {"first": {}, "second": {"history_from": "first"}, "third": {"history_from": "second"}}
    assert select_cases(cases, {"third"}) == {"first", "second", "third"}


def test_view_cases_check_the_validated_action():
    from scripts.evaluate_agent import view_failures
    case = {"expect_action": {"variables_include": ["unemployment"], "countries": ["FRA", "DEU"], "chart": "bar", "start_year": 2010}}
    good = {"app_actions": [{"action": {"page": "explore", "explore": {"variables": ["unemployment"], "countries": ["FRA", "DEU"], "chart_types": {"unemployment": "bar"}, "years": [2010, None]}}, "omitted": []}]}
    assert view_failures(case, good) == []
    assert view_failures(case, {"app_actions": []}) == ["no app action for a view request"]
    wrong = {"app_actions": [{"action": {"explore": {"variables": ["unemployment"], "countries": ["FRA"], "chart_types": {}}}, "omitted": []}]}
    assert set(view_failures(case, wrong)) == {"view countries differ from the request", "requested chart type not applied", "requested start year not applied"}
    partial = {"expect_action": {"countries_include": ["FRA"], "omitted_mentions": "Tunisia"}}
    assert view_failures(partial, {"app_actions": [{"action": {"explore": {"countries": ["FRA", "TUN"]}}, "omitted": ["HICP has no data for Tunisia."]}]}) == []


def test_summary_reports_pass_rate_and_wrong_comparisons():
    from scripts.evaluate_agent import summarize
    records = [{"id": "a", "status": "PASS", "reasons": []}, {"id": "a", "status": "FAIL", "reasons": ["wrong comparison shown: /x/"], "fallback": False},
               {"id": "b", "status": "PASS", "reasons": [], "fallback": True}]
    summary = summarize(records)
    assert summary["pass_rate"] == 0.667 and summary["per_case"]["a"] == {"passed": 1, "runs": 2}
    assert summary["wrong_comparisons_shown"] == 1 and summary["fallbacks"] == 1
