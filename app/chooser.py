"""python -m app.chooser: the window of Windows for choosing a folder. It writes the path, or nothing when he closed it; any other end means there was no window.

A process of its own: such a window loads what other programs have added to the Explorer, and a fault in there must not take the page along. Only Windows is asked; elsewhere the page shows
its own list. Nothing is changed in any folder."""
import ctypes
import sys
from ctypes import POINTER, byref, c_int, c_long, c_uint, c_void_p, c_wchar_p

TITLE = "選放影片的資料夾"
CLASS, DIALOG = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}", "{D57C7288-D4AD-4768-BE02-9D969532D960}"  # FileOpenDialog, IFileOpenDialog
RELEASE, SHOW, SET_OPTIONS, GET_OPTIONS, SET_TITLE, GET_RESULT = 2, 3, 9, 10, 17, 20  # places in the table of IFileOpenDialog
GET_NAME = 5                                                                          # in the one of IShellItem
FOLDERS, ON_DISK, MUST_EXIST = 0x20, 0x40, 0x800
AS_PATH = 0x80058000
CLOSED = 0x800704C7 - (1 << 32)  # he pressed cancel


def _call(thing: c_void_p, place: int, *args, types: tuple = ()) -> int:
    """The function at this place of the object's table. -> its HRESULT"""
    table = ctypes.cast(thing, POINTER(POINTER(c_void_p))).contents
    return ctypes.WINFUNCTYPE(c_long, c_void_p, *types)(table[place])(thing, *args)


def _good(result: int) -> None:
    if result < 0:
        raise OSError(f"HRESULT {result & 0xFFFFFFFF:#x}")


def _in_front():
    """An invisible window that lies over all others: what belongs to it does too. Without it the window would open behind the browser."""
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    user.CreateWindowExW.restype = user.GetForegroundWindow.restype = c_void_p
    user.CreateWindowExW.argtypes = (c_uint, c_wchar_p, c_wchar_p, c_uint, c_int, c_int, c_int, c_int, c_void_p, c_void_p, c_void_p, c_void_p)
    user.GetWindowThreadProcessId.argtypes, user.SetForegroundWindow.argtypes = (c_void_p, c_void_p), (c_void_p,)
    topmost, tool, popup, visible = 0x8, 0x80, 0x80000000, 0x10000000
    middle = [user.GetSystemMetrics(i) // 2 for i in (0, 1)]
    mine = user.CreateWindowExW(topmost | tool, "STATIC", TITLE, popup | visible, *middle, 0, 0, None, None, None, None)
    here, there = kernel.GetCurrentThreadId(), user.GetWindowThreadProcessId(user.GetForegroundWindow(), None)
    joined = there and there != here and user.AttachThreadInput(here, there, True)  # only the program in front may give the keyboard away
    user.SetForegroundWindow(mine)
    if joined:
        user.AttachThreadInput(here, there, False)
    return mine


def choose() -> str:
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)  # sharp letters on a screen that is enlarged
    except (OSError, AttributeError):
        pass
    ole = ctypes.OleDLL("ole32")  # raises OSError by itself
    ole.CoInitializeEx(None, 0x2)
    ids = [(ctypes.c_byte * 16)() for _ in range(2)]
    for text, room in zip((CLASS, DIALOG), ids):
        ole.CLSIDFromString(c_wchar_p(text), byref(room))
    dialog, item, name, options = c_void_p(), c_void_p(), c_void_p(), c_uint()
    ole.CoCreateInstance(byref(ids[0]), None, 1, byref(ids[1]), byref(dialog))
    _good(_call(dialog, GET_OPTIONS, byref(options), types=(c_void_p,)))
    _good(_call(dialog, SET_OPTIONS, options.value | FOLDERS | ON_DISK | MUST_EXIST, types=(c_uint,)))
    _good(_call(dialog, SET_TITLE, TITLE, types=(c_wchar_p,)))
    said = _call(dialog, SHOW, _in_front(), types=(c_void_p,))
    if said == CLOSED:
        return ""
    _good(said)
    _good(_call(dialog, GET_RESULT, byref(item), types=(c_void_p,)))
    _good(_call(item, GET_NAME, AS_PATH, byref(name), types=(c_uint, c_void_p)))
    path = ctypes.wstring_at(name.value)
    _call(item, RELEASE)
    _call(dialog, RELEASE)
    return path


if __name__ == "__main__":
    sys.stdout.buffer.write(choose().encode("utf-8", "surrogatepass"))
