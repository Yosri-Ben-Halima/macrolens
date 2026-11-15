"""Suggested next steps under an answer.

Decided in the Ask agent map ("How suggested next steps are produced"):
- The model proposes; the server keeps only valid steps and fills gaps by rule. At most three.
- Kinds: a follow-up question, a view change (runs at once when clicked), or opening sources.
- None after a fallback (the app shows Retry), a refusal, or a message that only changed the view.
"""

import re

from packages.agent import actions as app_actions

MAX_STEPS = 3
_REFUSAL = re.compile(r"\.env|api[_ ]?key|secret|\bshell\b|read.*file|run.*python|ignore (?:all|previous)", re.I)


def _question(label):
    label = " ".join(str(label or "").split())[:120]
    return label if len(label) >= 8 else None


def build(proposed, run, message, fallback):
    """Return validated next steps: [{kind, label, ...}]."""
    if fallback or _REFUSAL.search(message or ""):
        return []
    series = [item for item in run.evidence if item.get("purpose") == "requested_analysis"]
    if run.actions and not series:
        return []
    steps, seen = [], set()

    def add(step):
        key = (step["kind"], step["label"].casefold())
        if key not in seen and len(steps) < MAX_STEPS:
            seen.add(key)
            steps.append(step)

    def view_step(label, request):
        parsed = app_actions.parse(request, run.catalog, run.app_state)
        if not parsed:
            return None
        action, omitted, changes = app_actions.plan(parsed, run.catalog, run.app_state, request)
        if not action or omitted or action.get("undo"):
            return None
        return {"kind": "view", "label": label[:80], "action": action, "changes": changes}

    for item in proposed if isinstance(proposed, list) else []:
        if not isinstance(item, dict):
            continue
        kind, label = item.get("kind"), str(item.get("label") or "").strip()
        if not label:
            continue
        if kind == "question" and (question := _question(label)):
            add({"kind": "question", "label": question})
        elif kind == "view" and (step := view_step(label, str(item.get("request") or label))):
            add(step)
        elif kind == "sources" and series:
            add({"kind": "sources", "label": label[:80], "evidence_id": series[-1]["evidence_id"]})

    # Rule fill: what the agent can always offer about the analysis on screen.
    if series:
        context = run.context or {}
        countries = context.get("countries") or []
        indicator = next((item for item in run.catalog["indicators"] if item["id"] == context.get("indicator_id")), None)
        if indicator and len(countries) == 1:
            other = "DEU" if countries[0] != "DEU" else "FRA"
            label = next((item["label"] for item in run.catalog["countries"] if item["code"] == other), other)
            if other in indicator["countries"] and (step := view_step(f"Compare with {label}", f"show {indicator['label']} for {' and '.join([next((c['label'] for c in run.catalog['countries'] if c['code'] == countries[0]), countries[0]), label])}")):
                add(step)
        if not getattr(run, "explanation", False):
            add({"kind": "question", "label": "What explains these changes?"})
        add({"kind": "sources", "label": "Open sources for this chart", "evidence_id": series[-1]["evidence_id"]})
    return steps
