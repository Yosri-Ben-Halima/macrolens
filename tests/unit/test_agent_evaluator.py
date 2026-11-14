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
