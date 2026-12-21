"""Offset-aware chronology for pending-answer lines in a project summary."""
import datetime as dt


def _instant(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = dt.datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def pending_answers(answers, last_render):
    rendered = _instant(last_render)
    if rendered is None:
        return []
    lines = []
    for answer in answers:
        at = _instant(answer.get("at"))
        if at is not None and at >= rendered:
            lines.append(f"User answered (not yet on the map): {answer.get('question')} -> {answer.get('answer')}")
    return lines
