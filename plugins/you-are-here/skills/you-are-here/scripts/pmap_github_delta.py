"""Compare successful, bounded GitHub open-list snapshots (no I/O)."""

GITHUB_LIMITS = {"issues": 30, "prs": 20}


def github_delta(old, new):
    """Compare only GitHub collections that succeeded in both snapshots."""
    comparable = {k for k in ("prs", "issues", "default_branch_runs")
                  if old.get(k) is not None and new.get(k) is not None}
    if not comparable:
        return "unknown (no comparable GitHub collections)"

    def truncated(snapshot, key):
        # Older maps did not record clipping; at the old cap, absence is inconclusive.
        return snapshot.get(key + "_truncated", len(snapshot[key]) >= GITHUB_LIMITS[key])

    out = {}
    if "prs" in comparable:
        op = {p["number"]: p for p in old["prs"]}
        np_ = {p["number"]: p for p in new["prs"]}
        added = "prs_newly_listed" if truncated(old, "prs") else "prs_opened"
        # Even a complete open list cannot distinguish closure from a transfer or lost visibility.
        out[added] = [f"#{n} {np_[n]['title']}" for n in sorted(np_.keys() - op.keys())]
        out["prs_no_longer_listed"] = [f"#{n} {op[n]['title']}" for n in sorted(op.keys() - np_.keys())]
        changed = []
        for n in sorted(np_.keys() & op.keys()):
            a, b = op[n], np_[n]
            bits = [f"{k}: {a.get(k)} -> {b.get(k)}" for k in ("checks", "review", "merge_state", "draft") if a.get(k) != b.get(k)]
            if bits:
                changed.append(f"#{n}: " + "; ".join(bits))
        out["prs_changed"] = changed
    if "issues" in comparable:
        oi = {i["number"] for i in old["issues"]}
        ni = {i["number"]: i for i in new["issues"]}
        added = "issues_newly_listed" if truncated(old, "issues") else "issues_opened"
        out[added] = [f"#{n} {ni[n]['title']}" for n in sorted(ni.keys() - oi)]
        out["issues_no_longer_listed"] = [f"#{n}" for n in sorted(oi - ni.keys())]
    if "default_branch_runs" in comparable:
        seen = {r["id"]: r for r in old["default_branch_runs"]}
        out["new_ci_runs"] = [f"{r['workflow']} {r['sha']}: {r['conclusion'] or r['status']}"
                              for r in new["default_branch_runs"] if r["id"] not in seen]
        changed = []
        for run in new["default_branch_runs"]:
            previous = seen.get(run["id"])
            if previous is None:
                continue
            before = previous.get("conclusion") or previous.get("status")
            after = run.get("conclusion") or run.get("status")
            # Older baselines may retain only the ID; unknown is not a transition.
            if before and after and before != after:
                changed.append(f"{run['workflow']} {run['sha']}: {before} -> {after}")
        out["changed_ci_runs"] = changed
    return {k: v for k, v in out.items() if v} or "no changes"
