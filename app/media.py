"""Sends a film to the browser in the pieces it asks for."""
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .diskpaths import disk_path
from .interleave import Woven, weave

RANGE = re.compile(r"bytes=(\d*)-(\d*)")
CHUNK = 1 << 20
# Safari and iPhones refuse HEVC tagged hev1 and H.264 tagged avc3, but play the same streams tagged hvc1 and avc1. The bytes are
# relabelled on their way; the file itself is never touched.
RELABEL = {b"hev1": b"hvc1", b"avc3": b"avc1"}
MOST_INDEX_BYTES = 64 << 20
MOST_KNOWN = 8  # a woven film keeps its index in memory, up to 15 MB
Patches = tuple[tuple[int, bytes], ...]


@dataclass(frozen=True)
class Shown:
    """A film as the browser gets it. The file is the same, only on its way some bytes are others, or in another order."""
    path: Path
    size: int
    changes: Patches = ()
    woven: Woven | None = None


_known: dict[tuple[str, int, int], Shown] = {}
_lock = threading.Lock()


def byte_range(header: str | None, size: int) -> tuple[int, int] | None:
    """(first, last) of a 'Range: bytes=' header; None = the whole file, also for forms we do not know. ValueError = outside the file."""
    m = RANGE.fullmatch((header or "").strip())
    if not m or m[1] == m[2] == "":
        return None
    if m[1] == "":
        if int(m[2]) == 0 or size == 0:
            raise ValueError("empty range")
        return max(0, size - int(m[2])), size - 1
    first = int(m[1])
    last = min(int(m[2]), size - 1) if m[2] else size - 1
    if first >= size or last < first:
        raise ValueError("range outside the file")
    return first, last


def _boxes(f: BinaryIO, size: int) -> dict[bytes, tuple[int, bytes]]:
    """ftyp and moov, the boxes that say what is in the file: kind -> (place, bytes). It goes from one box header to the next."""
    at, out = 0, {}
    while at + 8 <= size and b"moov" not in out:
        f.seek(at)
        head = f.read(16)
        length, kind, least = int.from_bytes(head[:4], "big"), head[4:8], 8
        if length == 1:
            length, least = int.from_bytes(head[8:16], "big"), 16
        elif length == 0:
            length = size - at
        if length < least or kind in (b"ftyp", b"moov") and length > MOST_INDEX_BYTES:
            break
        if kind in (b"ftyp", b"moov"):
            f.seek(at)
            out[kind] = at, f.read(length)
        at += length
    return out


def _patches(place: int, box: bytes) -> Patches:
    """Where the index names a stream hev1 or avc3, and what should stand there. place: of this box in what is sent."""
    out = []
    at = box.find(b"stsd")
    while at != -1:  # 'stsd', version and flags (4), number of entries (4), size of the first entry (4), its kind (4)
        kind = box[at + 16:at + 20]
        if kind in RELABEL:
            out.append((place + at + 16, RELABEL[kind]))
        at = box.find(b"stsd", at + 4)
    return tuple(out)


def look(path: Path) -> Shown:
    """How to send this file. It is read once and remembered until it changes."""
    source = disk_path(path)
    st = source.stat()
    key = (str(path), st.st_size, int(st.st_mtime))
    with _lock:
        if key in _known:
            return _known[key]
    with source.open("rb") as f:
        boxes = _boxes(f, st.st_size)
    place, moov = boxes.get(b"moov", (0, b""))
    woven = weave(boxes.get(b"ftyp", (0, b""))[1], moov, st.st_size) if moov else None
    shown = Shown(path, woven.size, _patches(0, woven.front), woven) if woven else Shown(path, st.st_size, _patches(place, moov))
    with _lock:
        if len(_known) >= MOST_KNOWN:
            _known.pop(next(iter(_known)))
        _known[key] = shown
    return shown


def relabelled(piece: bytes, place: int, changes: Patches) -> bytes:
    """The piece that begins at `place` of the file with the changes that fall into it, also when one reaches over its edge."""
    hits = [(at, new) for at, new in changes if at < place + len(piece) and at + len(new) > place]
    if not hits:
        return piece
    out = bytearray(piece)
    for at, new in hits:
        for i, byte in enumerate(new):
            if 0 <= at + i - place < len(out):
                out[at + i - place] = byte
    return bytes(out)


def send(film: Shown, first: int, last: int, write: Callable[[bytes], object]) -> None:
    with disk_path(film.path).open("rb") as f:
        at = first
        while at <= last:
            length = min(CHUNK, last - at + 1)
            if film.woven:
                piece = film.woven.read(f, at, length)
            else:
                f.seek(at)
                piece = f.read(length)
            if not piece:
                return
            write(relabelled(piece, at, film.changes))
            at += len(piece)
