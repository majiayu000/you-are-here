"""Git-only freshness checks for rendered project maps."""
import datetime as dt
import os

SEVERE_COMMITS = 20  # this far behind, the map's content no longer describes the project
SEVERE_HOURS = 72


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
    if "tags" in baseline:
        new_tags = sorted(set(tag_names(repo)) - set(baseline["tags"]))
    else:  # map rendered by an older version: fall back to tag dates
        new_tags = []
        ok, out = git(repo, "for-each-ref", "--format=%(refname:short)\x03%(creatordate:iso-strict)", "refs/tags")
        t0 = dt.datetime.fromisoformat(since)
        for line in (out.splitlines() if ok and out else []):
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
    stale = (commits >= commits_at or covered_refs_changed or bool(new_tags) or files >= files_at
             or ((commits or files) and age_h >= hours))
    severe = bool(stale and (commits >= SEVERE_COMMITS or ((commits or files) and age_h >= SEVERE_HOURS)))
    res.update(status="stale" if stale else "fresh", severe=severe, commits_since=commits, new_tags=new_tags,
               worktree_changed=files, age_hours=round(age_h, 1))
    why = [f"{commits} new commits"] if commits else []
    why += ["covered refs changed"] if covered_refs_changed else []
    why += [f"{files} files edited"] if files else []
    why += [f"new tag {', '.join(new_tags)}"] if new_tags else []
    if why:
        res["reason"] = "; ".join(why)
    return res
