"""Bounded display sample of paths that are not attached to a part."""
from itertools import chain


def unmapped_files(facts, parts):
    """Files the next incremental pass cannot attach to a part."""
    delta = (facts or {}).get("delta") or {}
    groups = (delta[key] for key in ("unmapped_files", "worktree_changed")
              if isinstance(delta.get(key), list))
    raw = chain.from_iterable(groups)
    prefixes = [x.rstrip("*").rstrip("/") for p in parts for x in (p.get("paths") or []) if x]
    out = []
    for f in raw:
        f = str(f).split(" -> ")[-1].strip().strip('"')
        if not f or f in out:
            continue
        if any(f == x or f.startswith(x + "/") for x in prefixes):
            continue
        out.append(f)
        if len(out) == 40:
            break
    return out
