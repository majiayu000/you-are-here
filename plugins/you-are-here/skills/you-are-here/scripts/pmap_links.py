"""Safe HTML rendering and compact reference labels for project map text."""
import html
import re


URL_RE = re.compile(r"https?://[^\s<>\"'`]+[^\s<>\"'`.,;:!?)\]）。，；]")


def short_url(url, slug=None):
    """A readable label for a long URL: owner/repo#12, a file path, run 123, or host/path."""
    m = re.match(r"https?://[^/]+/([^/]+/[^/#?]+)/(pull|issues)/(\d+)", url)
    if m:
        return f"#{m.group(3)}" if m.group(1) == slug else f"{m.group(1).split('/')[1]}#{m.group(3)}"
    m = re.match(r"https?://[^/]+/[^/]+/[^/]+/(?:blob|tree)/[^/]+/([^#?]+)", url)
    if m:
        return m.group(1)
    m = re.match(r"https?://[^/]+/[^/]+/[^/]+/actions/runs/(\d+)", url)
    if m:
        return f"run {m.group(1)}"
    m = re.match(r"https?://[^/]+/[^/]+/[^/]+/commit/([0-9a-f]{7})", url)
    if m:
        return m.group(1)
    bare = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    return bare if len(bare) <= 48 else bare[:45] + "…"


class R:
    """Escaping + reference linking for user-visible text."""

    def __init__(self, web, shas):
        self.web, self.shas = web, shas

    def __call__(self, s):
        # HTML cannot represent literal NUL; reserve it for internal link placeholders.
        raw = "" if s is None else str(s).replace("\x00", "\ufffd")
        links = []

        def keep(m):  # long URLs become short labels; the full URL stays in the link
            links.append(m.group(0))
            return f"\x00{len(links) - 1}\x00"
        raw = URL_RE.sub(keep, raw)
        t = html.escape(raw)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        if self.web:
            base = html.escape(self.web, quote=True)
            t = re.sub(r"(?<![\w/&;])#(\d{1,6})\b",
                       lambda m: f'<a href="{base}/issues/{m.group(1)}" target="_blank" rel="noopener">#{m.group(1)}</a>', t)
            t = re.sub(r"\b([0-9a-f]{7,12})\b",
                       lambda m: f'<a href="{base}/commit/{m.group(1)}" target="_blank" rel="noopener"><code>{m.group(1)}</code></a>'
                       if m.group(1)[:7] in self.shas else m.group(0), t)
        slug = "/".join(self.web.rstrip("/").split("/")[-2:]) if self.web else None
        return re.sub(r"\x00(\d+)\x00", lambda m: (f'<a href="{html.escape(links[int(m.group(1))], quote=True)}" '
                                                    f'target="_blank" rel="noopener" title="{html.escape(links[int(m.group(1))], quote=True)}">'
                                                    f'{html.escape(short_url(links[int(m.group(1))], slug))}</a>'), t)
