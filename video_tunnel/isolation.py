"""Restrict filesystem access by the upstream client to one encode (Linux Landlock)."""
import ctypes
import os

libc = ctypes.CDLL(None, use_errno=True)
def checked(result):
    if result < 0:
        raise OSError(ctypes.get_errno(), "Landlock unavailable")
    return result

def restrict(read_paths, output):
    # Linux arm64 and x86_64 share these syscall numbers. Require truncate mediation.
    abi = checked(libc.syscall(444, 0, 0, 1))
    if abi < 3:
        raise OSError("Landlock ABI 3 required")
    read, write, execute, truncate = 4, 2, 1, 1 << 14
    handled = (1 << 15) - 1
    fd = checked(libc.syscall(444, ctypes.byref(ctypes.c_uint64(handled)), 8, 0))
    class Rule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("rights", ctypes.c_uint64), ("parent", ctypes.c_int32)]
    try:
        for path, rights in [*read_paths, (output, read | write | truncate)]:
            if not os.path.exists(path):
                continue
            with_fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            try:
                checked(libc.syscall(445, fd, 1, ctypes.byref(Rule(rights, with_fd)), 0))
            finally:
                os.close(with_fd)
        checked(libc.prctl(38, 1, 0, 0, 0))
        checked(libc.syscall(446, fd, 0))
    finally:
        os.close(fd)
