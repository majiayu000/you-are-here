"""Read Markdown plan progress, ignoring fenced examples."""
import re


CHECKBOX = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(.*\S)")
TASK_HEADING = re.compile(r"^#{2,4}\s+((?:[A-Z][\w-]*-)?T\d+\b.*|Task\s+\d+.*|\d+[.)]\s+.*)$")


def checklist(path):
    """(done, total, open items). Without checkboxes, task headings count and done is None (tracked elsewhere)."""
    done, total, heading_count, open_items, headings = 0, 0, 0, [], []
    fence = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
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
                    open_items.append(mm.group(2)[:100])
    except OSError:
        return None
    if not total and heading_count:
        return None, heading_count, headings
    return done, total, open_items
