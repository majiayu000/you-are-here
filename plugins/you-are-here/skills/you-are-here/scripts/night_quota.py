"""How much of a subscription is left, read through the agent's own CLI.

Two rules shape this file. A budget that cannot be read is never guessed, so the night does not start.
And the provider has to say that nothing paid can take over when the plan runs out: "unknown" counts as no.

- Codex:  `codex app-server`, method `account/rateLimits/read`. Uses no tokens.
- Claude: the `rate_limit_event` that `claude -p --output-format stream-json` prints. Getting one takes a
  one-word reply from the smallest model.
"""
import json
import os
import re
import subprocess
import threading

SHORT_MAX_MINUTES = 24 * 60  # a window up to a day is "short" (the 5-hour one); longer ones are weekly
# Keys here would switch a CLI from the plan to a metered API; the rest have no business in an unattended run.
SECRET_ENV = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|ACCESS_KEY|CREDENTIAL|SSH_AUTH_SOCK|_BASE_URL$|"
                        r"^CLAUDE_CODE_USE_", re.I)
KEEP_ENV = {"CLAUDE_CODE_OAUTH_TOKEN"}  # a plan login made with `claude setup-token`


class Budget:
    """windows: [{"name", "kind": "short"|"week", "left": 0-100, "resets_at": epoch or None}]
    paid: can paid usage take over? True, False, or None when the provider did not say.
    blocked: the provider already refuses more work on the plan."""

    def __init__(self, windows=(), paid=None, blocked=False, error=None):
        self.windows, self.paid, self.blocked, self.error = list(windows), paid, blocked, error

    def left(self, kind):
        found = [w["left"] for w in self.windows if w["kind"] == kind]
        return min(found) if found else None

    def as_dict(self):
        return {"windows": self.windows, "paid": self.paid, "blocked": self.blocked, "error": self.error}


def clean_env(env=None):
    env = dict(os.environ if env is None else env)
    out = {k: v for k, v in env.items() if k in KEEP_ENV or not SECRET_ENV.search(k)}
    out["YAH_BG"] = "1"  # the plugin's own hooks stay quiet inside a night run
    return out


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def codex_budget_from(result):
    """Budget from the result of account/rateLimits/read (codex 0.180 schema)."""
    limits = result.get("rateLimits") if isinstance(result, dict) else None
    if not isinstance(limits, dict):
        return Budget(error="codex returned no rate limits")
    windows = []
    for slot in ("primary", "secondary"):  # slots, not meanings: a plan can have its weekly window in either
        w = limits.get(slot)
        if not isinstance(w, dict) or not number(w.get("usedPercent")):
            continue
        minutes = w.get("windowDurationMins")
        kind = "short" if number(minutes) and minutes <= SHORT_MAX_MINUTES else "week"
        windows.append({"name": "5h" if minutes == 300 else "week" if minutes == 10080 else f"{minutes or '?'} min",
                        "kind": kind, "left": max(0, 100 - w["usedPercent"]), "resets_at": w.get("resetsAt")})
    credits = limits.get("credits")
    paid = None
    if isinstance(credits, dict):
        paid = bool(credits.get("hasCredits") or credits.get("unlimited"))
    if "usage_based" in str(limits.get("planType")) or limits.get("planType") == "hc_consumption":
        paid = True  # these plans bill by use from the first token
    return Budget(windows, paid, result.get("ordinaryUsageAllowed") is False or bool(limits.get("rateLimitReachedType")),
                  None if windows else "codex returned no usage window")


def claude_budget_from(info):
    """Budget from the rate_limit_info of a rate_limit_event."""
    if not isinstance(info, dict):
        return Budget(error="claude reported no rate limit")
    windows = []
    unified = info.get("unifiedWindows")
    for name, w in (unified.items() if isinstance(unified, dict) else ()):
        if isinstance(w, dict) and number(w.get("utilization")):
            windows.append({"name": "5h" if name == "five_hour" else "week" if name == "seven_day" else name,
                            "kind": "short" if name == "five_hour" else "week",
                            "left": max(0, round(100 - 100 * w["utilization"], 1)), "resets_at": w.get("resetsAt")})
    status = info.get("overageStatus")
    paid = True if info.get("isUsingOverage") or status in ("allowed", "allowed_warning") else (
        False if status == "rejected" else None)
    return Budget(windows, paid, info.get("status") == "rejected",
                  None if windows else "claude reported no plan window (is this an API-key login?)")


def codex_command(exe):
    return [exe, "app-server"]


def claude_command(exe):
    return [exe, "-p", "Reply with the word ok.", "--model", "haiku", "--tools", "", "--output-format", "stream-json",
            "--verbose", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence"]


def read_codex(exe, cwd, timeout=30):
    messages = [{"id": 0, "method": "initialize", "params": {"clientInfo": {
        "name": "you-are-here", "title": "you-are-here", "version": "1"}}},
        {"method": "initialized"}, {"id": 1, "method": "account/rateLimits/read"}]
    try:
        p = subprocess.Popen(codex_command(exe), cwd=cwd, env=clean_env(), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as e:
        return Budget(error=f"could not start codex: {e}")
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    try:
        p.stdin.write("".join(json.dumps(m) + "\n" for m in messages).encode())
        p.stdin.flush()
        for raw in p.stdout:
            message = parse(raw)
            if message.get("id") != 1:
                continue
            if message.get("error"):
                return Budget(error=f"codex: {(message['error'] or {}).get('message') or 'rate limits not available'}")
            return codex_budget_from(message.get("result") or {})
    except OSError:
        pass
    finally:
        timer.cancel()
        p.kill()
        p.stdout.close()
        try:
            p.stdin.close()
        except OSError:
            pass
        p.wait()
    return Budget(error="codex did not answer the usage question")


def read_claude(exe, cwd, timeout=120):
    try:
        p = subprocess.run(claude_command(exe), cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return Budget(error=f"could not ask claude: {e}")
    info = None
    for raw in p.stdout.splitlines():
        info = rate_limit_info(parse(raw)) or info
    if info is None:
        return Budget(error="claude reported no rate limit (not logged in to a plan?)")
    return claude_budget_from(info)


def parse(raw):
    try:
        message = json.loads(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
    except ValueError:
        return {}
    return message if isinstance(message, dict) else {}


def rate_limit_info(message):
    return message.get("rate_limit_info") if message.get("type") == "rate_limit_event" else None


READERS = {"codex": read_codex, "claude": read_claude}
PAID_HELP = {
    "claude": "turn off usage credits in Claude's Settings > Usage",
    "codex": "Codex spends credits by itself once the plan runs out, so it only runs when the account has none",
}


def verdict(agent, budget, keep, keep_week, now):
    """("go", why, None) | ("wait", why, epoch) | ("stop", why, None). Anything not known to be safe is a stop."""
    if budget.error:
        return "stop", budget.error, None
    if budget.paid is None:
        return "stop", f"{agent} did not say whether paid usage is off, so the night will not risk it", None
    if budget.paid:
        return "stop", f"paid usage could take over: {PAID_HELP[agent]}", None
    week, short = budget.left("week"), budget.left("short")
    if week is None and short is None:
        return "stop", "no usage window to read", None
    if week is not None and week <= keep_week:
        return "stop", f"{week:g}% of the week is left and {keep_week:g}% is kept for you", None
    if short is not None and short <= keep or budget.blocked:
        resets = [w["resets_at"] for w in budget.windows if w["kind"] == "short" and number(w.get("resets_at"))]
        why = (f"{short:g}% of the short window is left and {keep:g}% is kept for you" if short is not None
               else f"{agent} says the limit is reached")
        if resets and max(resets) > now:
            return "wait", why, max(resets)
        return "stop", why, None
    return "go", describe(budget), None


def describe(budget):
    return ", ".join(f"{w['name']} {w['left']:g}% left" for w in budget.windows) or (budget.error or "unknown")
