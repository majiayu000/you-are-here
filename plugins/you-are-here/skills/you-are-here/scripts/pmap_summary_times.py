"""Offset-aware chronology for pending answers in a project map."""
from session_stats import timestamp_instant


def recent_answers(answers, last_render):
    rendered = timestamp_instant(last_render, require_offset=True)
    if rendered is None:
        return []
    records = []
    for answer in answers:
        at = timestamp_instant(answer.get("at"), require_offset=True)
        if at is not None and at >= rendered:
            records.append(answer)
    return records


def pending_answers(answers, last_render):
    return [f"User answered (not yet on the map): {answer.get('question')} -> {answer.get('answer')}"
            for answer in recent_answers(answers, last_render)]
