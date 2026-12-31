"""Storage, normalization and matching of project decision answers."""
import os

from pmap_storage import dump_json, load_json, locked


def answer_entries(data):
    if not isinstance(data, list):
        return []
    return [x for x in data if isinstance(x, dict) and x.get("answer")]


def load_answers(d):
    return answer_entries(load_json(os.path.join(d, "answers.json"), []))


def append_answer(d, entry):
    with locked(d):
        answers = load_json(os.path.join(d, "answers.json"), []) or []
        answers.append(entry)
        dump_json(os.path.join(d, "answers.json"), answers)


def answer_for(q, answers, decisions):
    """Match by stable id, requiring a decision key when question text repeats."""
    decision_id = q.get("id")
    question = q.get("question")
    question_key = question.strip() if isinstance(question, str) else ""
    duplicate = any(d is not q and isinstance(d, dict) and isinstance(d.get("question"), str)
                    and d["question"].strip() == question_key for d in decisions)
    positional_id = None
    if duplicate and not decision_id:
        positional_id = next((key for d, key in zip(decisions, decision_keys(decisions)) if d is q), None)
    hit = None
    for x in answers:
        stored_question = x.get("question")
        if (decision_id and x.get("id") == decision_id) or (
            question_key and isinstance(stored_question, str) and stored_question.strip() == question_key
            and (not duplicate or (positional_id and x.get("id") == positional_id))
        ):
            hit = x
    return hit


def answer_lookup(answers, decisions):
    """Index the saved answers once for a full map, retaining last-match semantics."""
    if not decisions:
        return lambda q: answer_for(q, answers, decisions)
    first, duplicates, positional = {}, set(), {}
    for q, key in zip(decisions, decision_keys(decisions)):
        if not isinstance(q, dict):
            continue
        positional.setdefault(id(q), key)
        question = q.get("question")
        if isinstance(question, str):
            question = question.strip()
            if first.setdefault(question, id(q)) != id(q):
                duplicates.add(question)

    # Pair lookups are only reached via a positional alias in this map.
    # Histories can contain many old IDs that cannot match any such alias.
    positional_ids = {key for key in positional.values() if isinstance(key, str)}
    by_id, by_text, by_pair = {}, {}, {}
    missing = (-1, None)
    for index, answer in enumerate(answers):
        aid = answer.get("id")
        text = answer.get("question")
        hit = (index, answer)
        if isinstance(aid, str):
            by_id[aid] = hit
        if isinstance(text, str):
            text = text.strip()
            by_text[text] = hit
            if isinstance(aid, str) and aid in positional_ids:
                by_pair[aid, text] = hit

    def lookup(q):
        aid = q.get("id")
        # The summary can also consume unvalidated legacy decisions.
        if aid and not isinstance(aid, str):
            return answer_for(q, answers, decisions)
        question = q.get("question")
        question = question.strip() if isinstance(question, str) else ""
        hit = by_id.get(aid, missing) if aid else missing
        if question:
            if question not in duplicates:
                candidate = by_text.get(question, missing)
            elif not aid:
                candidate = by_pair.get((positional.get(id(q)), question), missing)
            else:
                candidate = missing
            if candidate[0] > hit[0]:
                hit = candidate
        return hit[1]

    return lookup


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
    exact = positional = None
    textual = []
    for i, (decision, key) in enumerate(zip(decisions, decision_keys(decisions))):
        if not isinstance(decision, dict):
            continue
        if decision_id and decision.get("id") == decision_id:
            exact = decision
        if decision_id and (key == decision_id or f"d{i}" == decision_id):
            positional = decision
        stored_question = decision.get("question")
        if question and isinstance(stored_question, str) and stored_question.strip() == question.strip():
            textual.append(decision)
    if exact or positional:
        return exact or positional
    if len(textual) > 1:
        raise SystemExit("pmap: multiple decisions with that question; pass --id to identify one")
    return textual[0] if textual else None
