"""Atomic project-map storage and per-output-directory locking."""
import contextlib
import json
import os
import sys
import tempfile
import time


def load_json(path, default=None, *, encoding="utf-8"):
    try:
        with open(path, encoding=encoding) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_text(path, text):
    """Atomic write through a unique temp file, safe against concurrent writers."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-", suffix=os.path.basename(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(tmp, 0o666 & ~umask)  # mkstemp makes 0600; give the map normal file permissions
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def dump_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


@contextlib.contextmanager
def locked(d, stale=900):
    """One collect/render at a time per output dir. A lock older than `stale` seconds is taken over."""
    lock = os.path.join(d, ".lock")
    busy_until = time.time() + 2
    tries = 2
    while tries:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except PermissionError:
            # Windows refuses to open a file whose deletion is still pending: another run just released the lock.
            if os.name != "nt" or time.time() >= busy_until:
                raise
            time.sleep(0.05)
        except FileExistsError:
            tries -= 1
            try:
                age = time.time() - os.path.getmtime(lock)
            except OSError:
                continue
            if age < stale:
                sys.exit(f"pmap: another run is using {d} (lock {int(age)}s old); try again shortly")
            os.remove(lock)
    else:
        sys.exit(f"pmap: could not take the lock in {d}")
    try:
        yield
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass
