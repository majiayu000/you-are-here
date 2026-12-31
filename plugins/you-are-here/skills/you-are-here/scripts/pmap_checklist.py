"""Read Markdown and Taskmaster plan progress."""
import heapq
import re


CHECKBOX = re.compile(r"^\s*(?:[-*+]|[0-9]{1,9}[.)])\s+\[([ xX])\]\s+(.*\S)")
TASK_HEADING = re.compile(r"^#{2,4}\s+((?:[A-Z][\w-]*-)?T\d+\b.*|Task\s+\d+.*|\d+[.)]\s+.*)$")


def checklist(path):
    """(done, total, open items). Without checkboxes, task headings count and done is None (tracked elsewhere)."""
    done, total, heading_count, open_items, headings = 0, 0, 0, [], []
    fence = None
    comment = False
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                if fence is None:
                    # A Markdown HTML comment block can hide tasks and fence markers.
                    # Its closing line belongs to the block, just like its opening line.
                    if comment:
                        if "-->" in line:
                            comment = False
                        continue
                    if re.match(r"^ {0,3}<!--", line):
                        comment = "-->" not in line
                        continue
                marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
                if marker:
                    mark, suffix = marker.groups()
                    if fence is None:
                        # CommonMark disallows backticks in backtick fence info strings.
                        if mark[0] == "~" or "`" not in suffix:
                            fence = mark
                    elif mark[0] == fence[0] and len(mark) >= len(fence) and not suffix.strip():
                        fence = None
                    continue
                if fence is not None:
                    continue
                mm = CHECKBOX.match(line)
                if not mm:
                    hh = TASK_HEADING.match(line.rstrip())
                    if hh:
                        heading_count += 1
                        if len(headings) < 8:
                            headings.append(hh.group(1)[:100])
                    continue
                total += 1
                if mm.group(1) in "xX":
                    done += 1
                elif len(open_items) < 8:
                    start, end = mm.span(2)
                    open_items.append(line[start:min(start + 100, end)])
    except OSError:
        return None
    if not total and heading_count:
        return None, heading_count, headings
    return done, total, open_items



def taskmaster_progress(data):
    """Count every Taskmaster task, retaining only the displayed open items."""
    if isinstance(data, dict) and "tasks" not in data:  # tagged format: {"master": {"tasks": [...]}}
        data = next((v for v in data.values() if isinstance(v, dict) and isinstance(v.get("tasks"), list)), {})
    tasks = (data or {}).get("tasks") if isinstance(data, dict) else None
    if not isinstance(tasks, list):
        return None
    done, total, open_items = 0, 0, []
    for task in tasks:
        if not isinstance(task, dict):
            continue
        total += 1
        status = task.get("status")
        normalized = str(status).lower()
        if normalized in ("done", "completed"):
            done += 1
        elif normalized != "cancelled" and len(open_items) < 8:
            open_items.append(f"#{task.get('id')} {str(task.get('title'))[:90]} ({status})")
    return done, total, open_items


def newest_plans(entries):
    """Keep only the newest 30 plans, preserving discovery order for equal mtimes."""
    plans = [plan for _, plan in heapq.nlargest(30, entries, key=lambda entry: entry[0])]
    for plan in plans:
        if plan["done"] is None:
            plan["note"] = "no checkboxes: tasks listed as headings, completion tracked elsewhere"
    return plans
