"""Process-owned encoder reservations shared by all managed Immich installations."""
import errno
import hashlib
import os
import stat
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


@contextmanager
def elect_solo(path, device):
    """Reserve one seat for the selected fallback device in this installation.

    True admits this device to normal capacity checks, False means wait and
    None means another device is running (try that device in the same list).
    A stale fingerprint is ignored whenever no process holds a seat.
    """
    owner = hashlib.sha256(device.encode()).digest()
    gate = len(owner)
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, 0o600), "r+b", buffering=0) as lock:
        fd = lock.fileno()
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size not in (0, gate):
            raise OSError("Unexpected solo encoder reservation file")
        held = None
        admitted = False
        if lock_byte(fd, gate):
            try:
                running = False
                for seat in range(gate + 1, gate + MAX_SLOTS + 1):
                    if not lock_byte(fd, seat):
                        running = True
                    elif held is None:
                        held = seat
                    else:
                        lock_byte(fd, seat, release=True)
                lock.seek(0)
                current = lock.read(gate)
                if running and current != owner:
                    admitted = None
                elif held is not None:
                    if current != owner:
                        lock.seek(0)
                        if lock.write(owner) != gate:
                            raise OSError("Incomplete encoder election")
                    admitted = True
                if not admitted and held is not None:
                    lock_byte(fd, held, release=True)
            finally:
                lock_byte(fd, gate, release=True)
        # The OS releases the seat on close, including after a worker crash.
        yield admitted
