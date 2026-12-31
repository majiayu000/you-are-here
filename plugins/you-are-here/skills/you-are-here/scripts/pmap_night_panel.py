"""The "last night" panel on the map, drawn from night.json (written by night.py)."""
import datetime as dt
import html
import os
import re

from pmap_storage import load_json, write_text

BEGIN, END = "<!--yah-night-->", "<!--/yah-night-->"
TEXT = {
    "zh": {"title": "昨夜", "done": "做完", "partial": "做了一部分", "blocked": "卡住", "unfinished": "没做完",
           "failed": "出错", "not_started": "没开始", "running": "还在跑，或中途断了", "stopped": "停下原因",
           "claims": "以下是 AI 自己的说法，代码还没人看过，也没有合并。", "checks": "检查", "ask": "等你定",
           "files": "个文件", "look": "看改动", "left": "额度", "unmeasured": "未获取结束时的额度"},
    "en": {"title": "Last night", "done": "done", "partial": "partly done", "blocked": "blocked",
           "unfinished": "unfinished", "failed": "failed", "not_started": "not started",
           "running": "still running, or cut off", "stopped": "Stopped because",
           "claims": "This is the agent's own account. Nobody has reviewed the code and nothing is merged.",
           "checks": "Checks", "ask": "For you to decide", "files": "files", "look": "See the changes",
           "left": "Plan", "unmeasured": "ending balance unavailable"},
}
# night.py writes its reasons in English; the ones without numbers have a Chinese wording here.
REASON_ZH = {
    "every item had its turn": "点名的都轮到了", "stopped by hand": "你手动停的", "the time you set": "到了你定的时间",
    "two items in a row failed": "连续两件出错", "time was up": "时间到了", "--max-minutes was up": "单件时间用完了",
    "the agent ended without a report": "AI 没交代结果就结束了",
    "the agent exited with an error; see the log": "AI 命令报错退出，看日志",
    "your --setup command failed; see the log": "你的 --setup 命令失败了，看日志",
    "paused when it reached the part of the plan kept for you": "用到给你留的额度，停在这里",
}
SHOW_DAYS = 3  # an older night is history, not news
DOT = {"done": "done", "partial": "in_progress", "unfinished": "in_progress", "blocked": "stuck", "failed": "stuck"}


def esc(value):
    return html.escape(str(value), quote=True)


def reason(text, lang):
    return esc(REASON_ZH.get(text, text) if lang == "zh" else text)


def budget_text(budget, L):
    before = {w["name"]: w["left"] for w in (budget.get("before") or {}).get("windows") or []}
    after = {w["name"]: w["left"] for w in (budget.get("after") or {}).get("windows") or []}
    if before and not after:
        return L["unmeasured"]
    return " · ".join(f"{name} {before[name]:g}% → {after[name]:g}%" for name in before if name in after)


def job_row(job, L, lang):
    size = f' · {job["files"]} {L["files"]} +{job["added"]} −{job["removed"]}' if job.get("files") else ""
    rows = [f'<p class="nt"><i class="dot dot-{DOT.get(job.get("status"), "not_started")}"></i>{esc(job.get("title"))} '
            f'<span class="tag">{esc(L.get(job.get("status"), job.get("status")))}{size}</span></p>']
    if job.get("summary"):
        rows.append(f'<p>{esc(job["summary"])}</p>')
    if job.get("note"):
        rows.append(f'<p class="muted">{reason(job["note"], lang)}</p>')
    if job.get("checks"):
        rows.append(f'<p class="muted">{L["checks"]}: {esc(job["checks"])}</p>')
    if job.get("questions"):
        rows.append(f'<p><b>{L["ask"]}</b></p><ul class="plain">'
                    + "".join(f"<li>{esc(q)}</li>" for q in job["questions"]) + "</ul>")
    if job.get("branch") and job.get("files"):
        rows.append(f'<p>{L["look"]}: <code>git diff {esc(job["base"][:12])} {esc(job["branch"])}</code></p>')
    return f'<li>{"".join(rows)}</li>'


def night_section(d, lang):
    """The panel between its markers. Without a night run only the markers, so a later run can fill them in."""
    night = load_json(os.path.join(d, "night.json")) if d else None
    if not isinstance(night, dict) or not night.get("jobs"):
        return BEGIN + END
    try:
        age = dt.datetime.now().astimezone() - dt.datetime.fromisoformat(str(night.get("started")))
    except (TypeError, ValueError):
        return BEGIN + END
    if age > dt.timedelta(days=SHOW_DAYS):
        return BEGIN + END
    L = TEXT.get(lang, TEXT["zh"])
    day = esc(str(night.get("started") or "")[:16].replace("T", " "))
    why = f'{L["stopped"]}: {reason(night["stopped"], lang)}' if night.get("ended") else L["running"]
    plan = budget_text(night.get("budget") or {}, L)
    plan = f'<p class="muted">{esc(night.get("agent"))} {L["left"]}: {esc(plan)}</p>' if plan else ""
    return (f'{BEGIN}<section class="panel night-panel" data-lang="{lang}"><h2 class="eyebrow">{L["title"]} · {day}</h2>'
            f'<p class="muted">{L["claims"]}</p><ul class="night-jobs">{"".join(job_row(j, L, lang) for j in night["jobs"])}</ul>'
            f'<p class="muted">{why}</p>{plan}</section>{END}')


def refresh_page(d):
    """Put the newest night into the page without re-rendering: a render would mark the user's newer answers as
    already on the map. Returns False when the page is missing or predates the panel."""
    path = os.path.join(d, "index.html")
    try:
        with open(path, encoding="utf-8") as f:
            page = f.read()
    except OSError:
        return False
    begin = page.find(BEGIN)
    end = page.find(END, begin + len(BEGIN)) if begin >= 0 else -1
    if end < 0:
        return False
    lang = "en" if re.search(r'<html lang="en"', page) else "zh"
    # Slice the surviving regions once, without retaining a second copy of
    # the entire suffix from splitting at the opening marker.
    write_text(path, "".join((page[:begin], night_section(d, lang), page[end + len(END):])))
    return True
