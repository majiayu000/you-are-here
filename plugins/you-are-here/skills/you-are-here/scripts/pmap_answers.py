"""Normalization and matching of stored project decision answers."""


def answer_entries(data):
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("answer")]


def answer_for(q, answers):
    """The latest answer to a decision, matched by id or by question text."""
    decision_id = q.get("id")
    question = q.get("question")
    question_key = question.strip() if isinstance(question, str) else ""
    hit = None
    for x in answers:
        stored_question = x.get("question")
        if (decision_id and x.get("id") == decision_id) or (
            question_key and isinstance(stored_question, str) and stored_question.strip() == question_key
        ):
            hit = x
    return hit


def decision_keys(decisions):
    """Generate noncolliding positional keys for id-less decisions."""
    used = {d.get("id") for d in decisions if isinstance(d, dict) and isinstance(d.get("id"), str)}
    for i, decision in enumerate(decisions):
        key = decision.get("id") if isinstance(decision, dict) else None
        if key:
            yield key
            continue
        key = f"d{i}"
        suffix = 1
        while key in used:
            key = f"d{i}-{suffix}"
            suffix += 1
        used.add(key)
        yield key


def decision_for_answer(decisions, decision_id, question):
    """Prefer a stable decision id to positional aliases, then text fallback."""
    exact = positional = textual = None
    for i, (decision, key) in enumerate(zip(decisions, decision_keys(decisions))):
        if not isinstance(decision, dict):
            continue
        if decision_id and decision.get("id") == decision_id:
            exact = decision
        if decision_id and (key == decision_id or f"d{i}" == decision_id):
            positional = decision
        stored_question = decision.get("question")
        if question and isinstance(stored_question, str) and stored_question.strip() == question.strip():
            textual = decision
    return exact or positional or textual
