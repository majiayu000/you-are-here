"""Offset-aware chronology for pending-answer lines in a project summary."""
from session_stats import timestamp_instant


def pending_answers(answers, last_render):
    rendered = timestamp_instant(last_render, require_offset=True)
    if rendered is None:
        return []
    lines = []
    for answer in answers:
        at = timestamp_instant(answer.get("at"), require_offset=True)
        if at is not None and at >= rendered:
            lines.append(f"User answered (not yet on the map): {answer.get('question')} -> {answer.get('answer')}")
    return lines
