"""Files with a size and nothing in them, for films nobody has to have."""
import os
from typing import BinaryIO

if os.name == "nt":
    import ctypes
    import msvcrt

MAY_HAVE_HOLES = 0x900C4  # FSCTL_SET_SPARSE


def hole(file: BinaryIO, size: int) -> None:
    """Makes the file this long without writing it. Windows has to hear first that a file may have holes; without that it writes every zero, and the films of the tests would fill the disk."""
    if os.name != "nt":
        file.truncate(size)
        return
    windows, answer = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.c_ulong()
    if not windows.DeviceIoControl(ctypes.c_void_p(msvcrt.get_osfhandle(file.fileno())), MAY_HAVE_HOLES, None, 0, None, 0, ctypes.byref(answer), None):
        raise ctypes.WinError(ctypes.get_last_error())
    file.seek(size - 1)
    file.write(b"\0")
