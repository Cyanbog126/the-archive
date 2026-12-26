"""Extended Windows names only at filesystem calls. Keep ordinary paths in the library and undo log."""
import ntpath
import os
from pathlib import Path
from typing import TypeVar

_Name = TypeVar("_Name", str, Path)
_PREFIX = "\\\\?\\"


def windows_path(name: str) -> str:
    """Leave short names, device paths and paths relative to a working directory alone."""
    # Allow room for directory searches, and count UTF-16 units even for non-BMP names.
    if len(name) < 124 or len(name.encode("utf-16-le", "surrogatepass")) < 248 * 2:
        return name
    path = name.replace("/", "\\")
    if path.startswith((_PREFIX, "\\\\.\\")):
        return name
    # Extended paths bypass Win32 normalization. Resolve . and .. lexically, never follow links.
    path = ntpath.normpath(path)
    drive, tail = ntpath.splitdrive(path)
    if drive.startswith("\\\\"):
        server, _, share = drive[2:].partition("\\")
        if server and share:
            return _PREFIX + "UNC\\" + path[2:]
    if len(drive) == 2 and drive[1] == ":" and tail.startswith("\\"):
        return _PREFIX + path
    return name


def disk_path(path: _Name) -> _Name:
    if os.name != "nt":
        return path
    name = os.fspath(path)
    native = windows_path(name)
    if native == name:
        return path
    return Path(native) if isinstance(path, Path) else native
