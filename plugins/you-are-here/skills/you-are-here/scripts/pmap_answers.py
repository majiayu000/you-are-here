"""Normalization and matching of stored project decision answers."""


def answer_entries(data):
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("answer")]


def decision_key(decisions, index):
    """Use the explicit ID or an available positional key for presentation."""
    if decisions[index].get("id"):
        return decisions[index]["id"]
    occupied = {d["id"] for d in decisions if isinstance(d, dict) and isinstance(d.get("id"), str)}
    base = key = f"d{index}"
    suffix = 1
    while key in occupied:
        key = f"{base}-{suffix}"
        suffix += 1
    return key


def answer_for(q, answers, decisions=()):
    """The latest answer to a decision, matched by id or by question text."""
    decision_id = q.get("id")
    question = q.get("question")
    question_key = question.strip() if isinstance(question, str) else ""
    same_question = sum(1 for d in decisions if isinstance(d, dict)
                        and isinstance(d.get("question"), str)
                        and d["question"].strip() == question_key)
    positional_id = next((decision_key(decisions, i) for i, d in enumerate(decisions)
                          if d is q and not decision_id), None)
    hit = None
    for x in answers:
        stored_question = x.get("question")
        if (decision_id and x.get("id") == decision_id) or (
            question_key and (same_question <= 1 or (positional_id and x.get("id") == positional_id))
            and isinstance(stored_question, str) and stored_question.strip() == question_key
        ):
            hit = x
    return hit


def select_decision(decisions, decision_id, question):
    """Prefer explicit IDs, then positional IDs, then unambiguous text."""
    if decision_id:
        explicit = next((d for d in decisions if d.get("id") == decision_id), None)
        if explicit is not None:
            return explicit
        positional = next((d for i, d in enumerate(decisions)
                           if not d.get("id") and decision_key(decisions, i) == decision_id), None)
        if positional is not None:
            return positional
    if question:
        matches = [d for d in decisions if d.get("question", "").strip() == question.strip()]
        if len(matches) > 1:
            raise SystemExit("pmap: multiple decisions with that question; pass --id to identify one")
        if matches:
            return matches[0]
    return None
