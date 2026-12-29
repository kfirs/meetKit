"""Local POSIX file coordination; locks live outside deletable meeting trees.

This is a single-host reference implementation, not a distributed lease.
The kernel releases a held job lease on process termination. A live hung job
does not lose its lease; stop that process before reclaiming its work.
"""
from contextlib import contextmanager
import fcntl, os, stat
from pathlib import Path

@contextmanager
def exclusive(root: Path, key: str, *, blocking=True):
    directory = root / ".locks"
    directory.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(directory / (key + ".lock"), os.O_CREAT | os.O_RDWR, 0o600)
    acquired = False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            acquired = True
        except BlockingIOError:
            if blocking:
                raise
        yield acquired
    finally:
        if acquired:
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)

def file_signature(path: Path):
    try:
        s = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(s.st_mode):
        return None
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]
