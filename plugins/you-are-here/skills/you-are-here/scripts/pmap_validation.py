"""Validate project-map data before rendering or indexing."""
import datetime as dt
import re
from functools import lru_cache


PART_STATUS = ("done", "in_progress", "not_started", "stuck")
MS_STATUS = ("done", "current", "future")
OWNERS = ("user", "agent")
EDGE_KIND = ("evidence", "inferred")


def parse_deadline(text, generated_at):
    """Return an ISO timestamp, or None when the deadline is not a time we can count."""
    if not text:
        return None
    s = str(text).strip()
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).isoformat(timespec="seconds")
    except ValueError:
        pass
    base = None
    if generated_at:
        try:
            base = dt.datetime.fromisoformat(str(generated_at).replace("Z", "+00:00"))
        except ValueError:
            base = None
    if base is None:
        base = dt.datetime.now().astimezone()
    m = re.fullmatch(r"(\d{2})-(\d{2})\s+(\d{2}):(\d{2})", s)
    if m:
        mo, d, hh, mm = (int(x) for x in m.groups())
        try:
            return base.replace(month=mo, day=d, hour=hh, minute=mm, second=0, microsecond=0).isoformat(timespec="seconds")
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{2}):(\d{2})", s)
    if m:
        hh, mm = (int(x) for x in m.groups())
        try:
            return base.replace(hour=hh, minute=mm, second=0, microsecond=0).isoformat(timespec="seconds")
        except ValueError:
            return None
    return None


def validate(m):
    errs = []

    def is_str(v):
        return isinstance(v, str) and v.strip() != ""

    def need(obj, key, where, typ=str):
        v = obj.get(key)
        if not isinstance(v, typ) or (typ is str and not v.strip()):
            errs.append(f"{where}.{key}: required {typ.__name__}")

    def opt(obj, key, where, typ):
        v = obj.get(key)
        if v is not None and not isinstance(v, typ):
            errs.append(f"{where}.{key}: must be {typ.__name__ if not isinstance(typ, tuple) else '/'.join(t.__name__ for t in typ)}")
            return False
        return True

    def str_list(obj, key, where):
        v = obj.get(key)
        if v is not None and not (isinstance(v, list) and all(is_str(x) for x in v)):
            errs.append(f"{where}.{key}: must be a list of non-empty strings")

    def dicts(obj, key, where):
        """A list of objects at obj[key] (missing/null -> []); reports type errors."""
        v = obj.get(key)
        if v is None:
            return []
        if not isinstance(v, list):
            errs.append(f"{where}{key}: must be a list")
            return []
        # Keep shape errors ahead of all field errors, but do not retain a
        # second list containing one index/object tuple per valid row.
        for i, x in enumerate(v):
            if not isinstance(x, dict):
                errs.append(f"{where}{key}[{i}]: must be an object")
        return ((i, x) for i, x in enumerate(v) if isinstance(x, dict))

    if not isinstance(m, dict):
        return ["map.json must be an object"]
    need(m, "project", "", dict)
    if isinstance(m.get("project"), dict):
        need(m["project"], "name", "project")
        opt(m["project"], "summary", "project", str)
    if opt(m, "style", "", dict) and isinstance(m.get("style"), dict):
        for key in ("theme", "accent", "lang"):
            opt(m["style"], key, "style", str)
    for key in ("generated_at", "lang"):
        opt(m, key, "", str)
    str_list(m, "uncertain", "")
    str_list(m, "sources", "")

    ids = set()
    has_part = False
    for i, p in dicts(m, "parts", ""):
        has_part = True
        w = f"parts[{i}]"
        need(p, "id", w)
        need(p, "name", w)
        for k in ("summary", "waiting_on", "open"):
            opt(p, k, w, str)
        if p.get("status") not in PART_STATUS:
            errs.append(f"{w}.status: one of {PART_STATUS}")
        if p.get("status") == "stuck" and not is_str(p.get("waiting_on")):
            errs.append(f"{w}.waiting_on: required when status is stuck")
        str_list(p, "evidence", w)
        str_list(p, "paths", w)
        opt(p, "inferred", w, bool)
        if not p.get("evidence") and p.get("inferred") is not True:
            errs.append(f"{w}: give evidence[] or mark inferred: true")
        pr = p.get("progress")
        if pr is not None and not (isinstance(pr, dict) and type(pr.get("done")) is int
                                   and type(pr.get("total")) is int and pr["total"] > 0
                                   and 0 <= pr["done"] <= pr["total"] and isinstance(pr.get("label", ""), str)):
            errs.append(f"{w}.progress: {{done:int 0..total, total:int>0, label?:str}}")
        if isinstance(p.get("id"), str) and p["id"] in ids:
            errs.append(f"{w}.id: duplicate {p['id']}")
        if isinstance(p.get("id"), str):
            ids.add(p["id"])
    if not has_part:
        errs.append("parts: at least one part")

    cur = 0
    ms = dicts(m, "milestones", "")
    for i, s in ms:
        w = f"milestones[{i}]"
        need(s, "name", w)
        for k in ("date", "note"):
            opt(s, k, w, str)
        opt(s, "proposed", w, bool)
        if s.get("status") not in MS_STATUS:
            errs.append(f"{w}.status: one of {MS_STATUS}")
        cur += s.get("status") == "current"
    if cur > 1:
        errs.append("milestones: at most one may be status current")
    remaining_ids = set()
    for i, r in dicts(m, "remaining", ""):
        need(r, "id", f"remaining[{i}]")
        rid = r.get("id")
        if isinstance(rid, str):
            if rid in remaining_ids:
                errs.append(f"remaining[{i}].id: duplicate {rid}")
            remaining_ids.add(rid)
        need(r, "label", f"remaining[{i}]")
        opt(r, "note", f"remaining[{i}]", str)
        if r.get("status") not in PART_STATUS:
            errs.append(f"remaining[{i}].status: one of {PART_STATUS}")
        if r.get("part") is not None and not (isinstance(r.get("part"), str) and r["part"] in ids):
            errs.append(f"remaining[{i}].part: unknown part id")

    opt(m, "headline", "", str)
    if isinstance(m.get("next_step"), dict):
        ns = m["next_step"]
        need(ns, "title", "next_step")
        for k in ("why", "action", "unblocks"):
            opt(ns, k, "next_step", str)
        if ns.get("owner") is not None and ns.get("owner") not in OWNERS:
            errs.append(f"next_step.owner: one of {OWNERS}")
    else:
        errs.append("next_step: required {title, why}")
    dec_opts = {}
    for i, q in dicts(m, "decisions", ""):
        w = f"decisions[{i}]"
        need(q, "question", w)
        need(q, "default", w)
        opt(q, "deadline", w, str)
        deadline = q.get("deadline")
        if isinstance(deadline, str) and deadline and parse_deadline(deadline, m.get("generated_at")) is None:
            errs.append(f"{w}.deadline: use an ISO timestamp, MM-DD HH:MM, or HH:MM")
        opt(q, "proposed", w, bool)
        opt(q, "reversible", w, bool)
        opts = q.get("options")
        if opts is not None:
            if not isinstance(opts, list) or not opts or not all(is_str(x) for x in opts):
                errs.append(f"{w}.options: non-empty list of strings")
                opts = None
            elif q.get("default") not in opts:
                errs.append(f"{w}.default: must be one of options")
        # a default that goes ahead on its own is only allowed for reversible, local choices
        if q.get("deadline") and q.get("reversible") is not True:
            errs.append(f"{w}.deadline: only for reversible choices; set reversible: true, or drop the "
                        f"deadline so it waits for the user (push, publish, merge, delete, spend...)")
        if q.get("id") is not None:
            if not is_str(q.get("id")):
                errs.append(f"{w}.id: must be a non-empty string")
            elif q["id"] in dec_opts:
                errs.append(f"{w}.id: duplicate {q['id']}")
            else:
                dec_opts[q["id"]] = opts or []

    if opt(m, "chain", "", dict):
        ch = m.get("chain") or {}
        opt(ch, "title", "chain", str)
        nids = set()
        for i, n in dicts(ch, "nodes", "chain."):
            w = f"chain.nodes[{i}]"
            need(n, "id", w)
            need(n, "label", w)
            opt(n, "sub", w, str)
            opt(n, "bottleneck", w, bool)
            if n.get("status") is not None and n.get("status") not in PART_STATUS:
                errs.append(f"{w}.status: one of {PART_STATUS}")
            if n.get("part") is not None and not (isinstance(n.get("part"), str) and n["part"] in ids):
                errs.append(f"{w}.part: unknown part id")
            iff = n.get("if")
            if iff is not None:
                if not (isinstance(iff, dict) and is_str(iff.get("decision"))
                        and type(iff.get("option")) is int):
                    errs.append(f"{w}.if: {{decision, option: int}}")
                elif iff["decision"] not in dec_opts:
                    errs.append(f"{w}.if.decision: unknown decision id")
                elif not dec_opts[iff["decision"]]:
                    errs.append(f"{w}.if.decision: that decision needs options")
                elif not 0 <= iff["option"] < len(dec_opts[iff["decision"]]):
                    errs.append(f"{w}.if.option: out of range")
            if isinstance(n.get("id"), str):
                if n["id"] in nids:
                    errs.append(f"{w}.id: duplicate {n['id']}")
                nids.add(n["id"])
        for i, e in dicts(ch, "edges", "chain."):
            w = f"chain.edges[{i}]"
            if not all(isinstance(e.get(k), str) and e[k] in nids for k in ("from", "to")):
                errs.append(f"{w}: from/to must be node ids")
            if e.get("kind") not in EDGE_KIND:
                errs.append(f"{w}.kind: one of {EDGE_KIND}")
            opt(e, "why", w, str)
            if e.get("kind") == "evidence" and not is_str(e.get("why")):
                errs.append(f"{w}.why: required for evidence edges")

    for i, p in dicts(m, "panels", ""):
        w = f"panels[{i}]"
        need(p, "title", w)
        opt(p, "hint", w, str)
        kind = p.get("kind")
        if kind not in ("table", "list", "text"):
            errs.append(f"{w}.kind: table|list|text")
        elif kind == "table":
            if not (isinstance(p.get("columns", []), list) and isinstance(p.get("rows", []), list)
                    and all(isinstance(r, list) for r in p.get("rows", []))):
                errs.append(f"{w}: table needs columns[] and rows[[...]]")
        elif kind == "list" and not isinstance(p.get("items", []), list):
            errs.append(f"{w}.items: must be a list")
        elif kind == "text":
            opt(p, "text", w, str)
    return errs


def overlap_warnings(parts, clean_path, glob_base, glob_regex):
    """Lint path ownership in display order, compiling each needed glob once per map."""
    w = []
    compile_glob = lru_cache(maxsize=None)(glob_regex)
    # Retain part order and path order, but skip whole same-owner and already
    # reported groups instead of comparing each path in those groups again.
    groups = []
    for p in parts:
        paths = []
        for x in p.get("paths") or []:
            x = clean_path(x)
            paths.append((x, glob_base(x), any(c in x for c in "*?[")))
        if paths:
            groups.append((p["id"], paths))
    seen_pairs = set()
    for a, paths in groups:
        for x, bx, gx in paths:
            if not bx:
                continue
            for b, other_paths in groups:
                if a >= b or (a, b) in seen_pairs:
                    continue
                for y, by, gy in other_paths:
                    if not by:
                        continue
                    # literal paths: one contains the other. With a glob: the other's base lies inside its base
                    # and the glob could reach it. Two globs in the same base are reported, to be safe.
                    hit = (bx == by or by.startswith(bx + "/") and (not gx or compile_glob(x).match(by) or "**" in x)
                           or bx.startswith(by + "/") and (not gy or compile_glob(y).match(bx) or "**" in y))
                    if not gx and not gy:
                        hit = x == y or x.startswith(y + "/") or y.startswith(x + "/")
                    if hit:
                        seen_pairs.add((a, b))
                        w.append(f"parts {a} and {b}: paths overlap ({x} / {y}); give each file one owner")
                        break
    return w
