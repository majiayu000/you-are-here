"""Bounded display sample of paths that are not attached to a part."""
from itertools import chain


def unmapped_files(facts, parts, path_matcher=None):
    """Files the next incremental pass cannot attach to a part."""
    delta = (facts or {}).get("delta") or {}
    groups = (delta[key] for key in ("unmapped_files", "worktree_changed")
              if isinstance(delta.get(key), list))
    raw = chain.from_iterable(groups)
    patterns = [x for p in parts for x in (p.get("paths") or []) if x]
    # Collected paths are literal Git names, not porcelain display strings.
    # Render using the same ownership matcher as incremental collection.
    if path_matcher is not None:
        owns = path_matcher(patterns)
    else:
        prefixes = [x.rstrip("*").rstrip("/") for x in patterns]
        owns = lambda f: any(f == x or f.startswith(x + "/") for x in prefixes)
    out = []
    for f in raw:
        f = str(f)
        if path_matcher is None:
            f = f.split(" -> ")[-1].strip().strip('"')
        if not f or f in out:
            continue
        if owns(f):
            continue
        out.append(f)
        if len(out) == 40:
            break
    return out
