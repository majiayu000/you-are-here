"""Git-only freshness checks for rendered project maps."""
import datetime as dt
import os

SEVERE_COMMITS = 20  # this far behind, the map's content no longer describes the project
SEVERE_HOURS = 72

# Strip refs/tags/ exactly: refname:short changes when a branch shares a tag name.
TAG_NAME_FORMAT = "--format=%(refname:strip=2)"
TAG_DATE_FORMAT = TAG_NAME_FORMAT + "\x03%(creatordate:iso-strict)"


def ref_records(out):
    """Git emits LF records; Unicode spaces and separators are valid ref bytes."""
    return (out[:-1] if out.endswith("\n") else out).split("\n") if out else []


def tag_changes(previous, current):
    """Compare successful name snapshots; an unavailable list is not empty."""
    if not isinstance(previous, list) or current is None:
        return [], []
    before, after = set(previous), set(current)
    return sorted(after - before), sorted(before - after)


def read_tag_names(repo, git):
    ok, out = git(repo, "for-each-ref", TAG_NAME_FORMAT, "refs/tags", strip=False)
    return sorted(ref_records(out)) if ok else None


def collect_tag_snapshot(repo, tag_names, warnings):
    """Collect names for facts without conflating an unavailable list with empty."""
    tags = tag_names(repo)
    if tags is None:
        warnings.append("git tag list unavailable")
    return tags


def tag_delta(previous, current):
    added, removed = tag_changes(previous, current)
    return {"new_tags": added, "removed_tags": removed}


def tag_baseline(baseline, current):
    """Promote only a successful snapshot, otherwise retain the last known names."""
    previous = baseline.get("tags")
    names = previous if current is None else current
    return {"tags": names} if isinstance(names, list) else {}


def format_tag_delta(delta):
    added, removed = delta["new_tags"], delta["removed_tags"]
    return ((f"; new tags: {', '.join(added)}" if added else "")
            + (f"; removed tags: {', '.join(removed)}" if removed else ""))


def check_staleness(repo, d, commits_at, hours, files_at, *,
                    load_json, new_commit_range, git, ref_shas, tag_names, worktree):
    """Cheap staleness check (git only, no network, no model): status none | fresh | stale.
    A stale map is also `severe` when it is far enough behind that its content should not be quoted."""
    state = load_json(os.path.join(d, "state.json"), {}) or {}
    since = state.get("last_render")
    facts = load_json(os.path.join(d, "facts.json"), {}) or {}
    res = {"repo": repo, "map": os.path.join(d, "index.html"), "last_render": since, "scope": "git",
           "github_collected_at": (facts.get("github") or {}).get("collected_at")}
    if not since or not os.path.exists(os.path.join(d, "map.json")):
        res.update(status="none", reason="no map yet")
        return res
    baseline = load_json(os.path.join(d, "baseline.json"), {}) or {}
    current_refs = ref_shas(repo)
    rng = new_commit_range(repo, current_refs, baseline, state, [])
    commits = 0
    if rng and rng[0] != "-n":  # "-n": no baseline at all, nothing to compare against
        ok, out = git(repo, "rev-list", "--count", *rng)
        commits = int(out) if ok and out.strip().isdigit() else 0
    # A clean rewind or checkout to an already-covered commit has no new
    # reachable commits, but the rendered map still describes another ref state.
    covered_refs_changed = (not commits and isinstance(baseline.get("refs"), dict)
                            and current_refs != baseline["refs"])
    removed_tags = []
    if isinstance(baseline.get("tags"), list):
        new_tags, removed_tags = tag_changes(baseline["tags"], tag_names(repo))
    else:  # map rendered by an older version: fall back to tag dates
        new_tags = []
        ok, out = git(repo, "for-each-ref", TAG_DATE_FORMAT, "refs/tags", strip=False)
        t0 = dt.datetime.fromisoformat(since)
        for line in (ref_records(out) if ok else []):
            name, _, date = line.partition("\x03")
            try:
                if dt.datetime.fromisoformat(date.replace("Z", "+00:00")) > t0:
                    new_tags.append(name)
            except ValueError:
                pass
    files = 0
    if baseline.get("worktree_fp") is not None:
        _, fp = worktree(repo)
        old = baseline["worktree_fp"]
        files = sum(1 for p in fp.keys() | old.keys() if fp.get(p) != old.get(p))
    age_h = (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(since)).total_seconds() / 3600
    stale = (commits >= commits_at or covered_refs_changed or bool(new_tags or removed_tags) or files >= files_at
             or ((commits or files) and age_h >= hours))
    severe = bool(stale and (commits >= SEVERE_COMMITS or ((commits or files) and age_h >= SEVERE_HOURS)))
    res.update(status="stale" if stale else "fresh", severe=severe, commits_since=commits, new_tags=new_tags,
               removed_tags=removed_tags, worktree_changed=files, age_hours=round(age_h, 1))
    why = [f"{commits} new commits"] if commits else []
    why += ["covered refs changed"] if covered_refs_changed else []
    why += [f"{files} files edited"] if files else []
    why += [f"new tag {', '.join(new_tags)}"] if new_tags else []
    why += [f"removed tag {', '.join(removed_tags)}"] if removed_tags else []
    if why:
        res["reason"] = "; ".join(why)
    return res
