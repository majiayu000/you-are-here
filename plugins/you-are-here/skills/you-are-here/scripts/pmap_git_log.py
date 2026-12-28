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
        # Keep all unique attribution paths, but only the first 30 display
        # paths. Split bounded chunks rather than a whole-commit
        # substring and list, even for very large commits.
        files, files_total = [], 0
        offset = pos + 1
        while offset < end:
            # Split bounded chunks with a complete-path boundary; a single
            # exceptionally long path may extend the chunk.
            boundary = end
            if end - offset > 65536:
                boundary = log.find("\0", offset + 65536, end)
                if boundary < 0:
                    boundary = end
            chunk = log[offset:boundary].split("\0")
            if boundary == end and not chunk[-1]:
                chunk.pop()
            if not files_total and chunk and chunk[0].startswith("\n"):
                chunk[0] = chunk[0][1:]
            paths.update(chunk)
            files.extend(chunk[:max(0, 30 - files_total)])
            files_total += len(chunk)
            offset = boundary + 1
        commits.append(dict(sha=sha, date=date, refs=decor, subject=subject,
                            files=files, files_total=files_total))
        start = end + 1
    return commits, paths
