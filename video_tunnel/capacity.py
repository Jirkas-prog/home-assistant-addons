"""Process-owned encoder reservations shared by all managed Immich installations."""
import errno
import hashlib
import os
from contextlib import contextmanager

MAX_SLOTS = 8
if os.name == "nt":
    import msvcrt
else:
    import fcntl


def lock_byte(fd, offset, release=False):
    try:
        if os.name == "nt":
            os.lseek(fd, offset, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK if release else msvcrt.LK_NBLCK, 1)
        else:
            mode = fcntl.LOCK_UN if release else fcntl.LOCK_EX | fcntl.LOCK_NB
            fcntl.lockf(fd, mode, 1, offset)
        return True
    except OSError as err:
        if not release and err.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            return False
        raise


@contextmanager
def reserve(path, device, limit):
    """Reserve only if the total already held (including slots above a lowered limit) permits it."""
    base = int.from_bytes(hashlib.sha256(device.encode()).digest()[:5], "big") * (MAX_SLOTS + 1)
    with path.open("r+b", buffering=0) as lock:
        fd = lock.fileno()
        held = None
        if limit and lock_byte(fd, base):
            try:
                busy = 0
                for slot in range(base + 1, base + MAX_SLOTS + 1):
                    if not lock_byte(fd, slot):
                        busy += 1
                    elif held is None:
                        held = slot
                    else:
                        lock_byte(fd, slot, release=True)
                if busy >= limit and held is not None:
                    lock_byte(fd, held, release=True)
                    held = None
            finally:
                lock_byte(fd, base, release=True)
        yield held is not None
