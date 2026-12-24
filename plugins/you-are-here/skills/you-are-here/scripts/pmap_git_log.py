"""Decode git log --name-only -z with a NUL-prefixed, fixed-width header."""


def parse_commits(log):
    commits, paths = [], set()
    fields = log.split("\0")
    i = 0
    while i + 4 < len(fields):
        # An empty token marks a new commit; paths themselves cannot be empty.
        sha, date, decor, subject = fields[i + 1:i + 5]
        i += 5
        files = []
        while i < len(fields) and fields[i]:
            path = fields[i]
            if not files and path.startswith("\n"):
                # Git adds exactly one LF between the pretty header and
                # the first name. Preserve subsequent literal path LFs.
                path = path[1:]
            files.append(path)
            i += 1
        paths.update(files)
        commits.append(dict(sha=sha, date=date, refs=decor, subject=subject,
                            files=files[:30], files_total=len(files)))
    return commits, paths
