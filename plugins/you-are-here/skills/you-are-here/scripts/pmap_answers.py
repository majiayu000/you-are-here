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
