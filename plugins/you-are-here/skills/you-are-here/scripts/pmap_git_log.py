"""Decode git log --name-only -z with a NUL-prefixed, fixed-width header."""


def parse_commits(log):
    commits, paths = [], set()
    start = 0
    while start < len(log):
        # Four fixed-width fields follow the initial empty token. Search
        # after reading them so an empty decoration isn't a commit boundary.
        header = []
        pos = log.find("\0", start)
        for _ in range(4):
            if pos < 0:
                return commits, paths
            end = log.find("\0", pos + 1)
            if end < 0:
                if len(header) != 3:
                    return commits, paths
                header.append(log[pos + 1:])
                pos = len(log)
            else:
                header.append(log[pos + 1:end])
                pos = end
        sha, date, decor, subject = header
        # Empty paths can't occur, so consecutive NUL bytes after the
        # subject identify the next commit, including empty commits.
        end = log.find("\0\0", pos)
        if end < 0:
            end = len(log)
        files = log[pos + 1:end].split("\0") if end > pos else []
        if files and not files[-1]:
            files.pop()
        if files and files[0].startswith("\n"):
            files[0] = files[0][1:]
        paths.update(files)
        commits.append(dict(sha=sha, date=date, refs=decor, subject=subject,
                            files=files[:30], files_total=len(files)))
        start = end + 1
    return commits, paths
