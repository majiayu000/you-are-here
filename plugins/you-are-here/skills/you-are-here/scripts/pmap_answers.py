"""Normalization and matching of stored project decision answers."""


def answer_entries(data):
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("answer")]


def answer_for(q, answers):
    """The latest answer to a decision, matched by id or by question text."""
    hit = None
    for x in answers:
        if (q.get("id") and x.get("id") == q.get("id")) or (x.get("question") or "").strip() == (q.get("question") or "").strip():
            hit = x
    return hit
