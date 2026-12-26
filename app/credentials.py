"""Keep the OpenList token under the current Windows account. Never fall back to a clear token on write."""
import base64
import os

WINDOWS = os.name == "nt"


def _dpapi(value: bytes, protect: bool) -> bytes:
    import ctypes as c
    from ctypes import wintypes as w

    class Blob(c.Structure):
        _fields_ = [("size", w.DWORD), ("data", c.c_void_p)]

    api = c.WinDLL("crypt32", use_last_error=True)
    call = api.CryptProtectData if protect else api.CryptUnprotectData
    call.argtypes = (c.POINTER(Blob), c.c_void_p, c.POINTER(Blob), c.c_void_p, c.c_void_p, w.DWORD, c.POINTER(Blob))
    call.restype = w.BOOL
    free = c.WinDLL("kernel32").LocalFree
    free.argtypes, free.restype = (c.c_void_p,), c.c_void_p
    buf = c.create_string_buffer(value)
    source, dest = Blob(len(value), c.cast(buf, c.c_void_p)), Blob()
    if not call(c.byref(source), None, None, None, None, 1, c.byref(dest)):  # CRYPTPROTECT_UI_FORBIDDEN
        raise c.WinError(c.get_last_error())
    try:
        return c.string_at(dest.data, dest.size)
    finally:
        free(dest.data)


def stored(settings: dict) -> dict:
    if WINDOWS and settings.get("key"):
        encrypted = _dpapi(settings["key"].encode(), True)
        return {**settings, "key": "", "protected": base64.b64encode(encrypted).decode("ascii")}
    return settings


def opened(settings: dict) -> dict:
    if "protected" not in settings:
        return settings
    if not WINDOWS or not isinstance(settings["protected"], str):
        raise ValueError("Windows account required")
    token = _dpapi(base64.b64decode(settings["protected"], validate=True), False)
    return {**settings, "key": token.decode()}
