"""Giving a file another name without ever putting it in the place of another file, also of one that a download program makes in this very moment. Windows sees to that by itself.
Linux and macOS replace the other file without a word unless they are told not to, and Python has no way of telling them."""
import ctypes
import errno
import os

AT_FDCWD, NOREPLACE = -100, 1  # of Linux: renameat2(2)
EXCL = 4                       # of macOS: renamex_np(2)
UNKNOWN = (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP)  # this disk or system does not know the order


def move(old: str, new: str) -> None:
    """FileExistsError when somebody has that name."""
    if os.name == "nt":
        return os.rename(old, new)
    wrong = _ordered(os.fsencode(old), os.fsencode(new))
    if wrong in UNKNOWN:  # a second name and then taking away the first one would nearly do, but nearly is how a film gets lost
        raise OSError(errno.ENOTSUP, "這個硬碟的格式沒辦法保證不蓋掉別的檔案，所以沒有改")
    if wrong:
        raise OSError(wrong, os.strerror(wrong), old, None, new)


def _ordered(old: bytes, new: bytes) -> int:
    """-> 0, or what went wrong"""
    system = ctypes.CDLL(None, use_errno=True)
    if hasattr(system, "renameat2"):
        failed = system.renameat2(AT_FDCWD, old, AT_FDCWD, new, ctypes.c_uint(NOREPLACE))
    elif hasattr(system, "renamex_np"):
        failed = system.renamex_np(old, new, ctypes.c_uint(EXCL))
    else:
        return errno.ENOSYS
    return ctypes.get_errno() if failed else 0
