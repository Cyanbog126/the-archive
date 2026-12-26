"""How large the picture of a film is, how long it runs and how it is packed, read out of its index: MP4 and MKV. Of other kinds nothing is known.
It goes from one head to the next and never reads picture or sound, so a film of any size takes a few small reads."""
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from .diskpaths import disk_path

MP4, MKV = frozenset((".mp4", ".m4v", ".mov")), frozenset((".mkv", ".webm"))
CODECS = {b"avc1": "H.264", b"avc3": "H.264", b"hvc1": "H.265", b"hev1": "H.265", b"dvh1": "H.265", b"dvhe": "H.265", b"av01": "AV1", b"vp09": "VP9", b"mp4v": "MPEG-4",
          b"V_MPEG4/ISO/AVC": "H.264", b"V_MPEGH/ISO/HEVC": "H.265", b"V_AV1": "AV1", b"V_VP9": "VP9", b"V_MPEG4/ISO/ASP": "MPEG-4"}
STILLS = frozenset((b"jpeg", b"mjpa", b"png ", b"V_MJPEG"))  # a cover somebody put into the film
MOST_ROWS = 10_000    # boxes in one place; a broken file could go on for ever
MOST_SECONDS = 86400


def measure(path: Path) -> dict | None:
    """{"width", "height", "seconds", "codec"}, 0 or "" for what the file does not say; None when it cannot be read at all."""
    kind = path.suffix.lower()
    read = _mp4 if kind in MP4 else _mkv if kind in MKV else None
    if not read:
        return None
    try:
        path = disk_path(path)
        with path.open("rb") as f:
            width, height, seconds, codec = read(f, path.stat().st_size)
    except (OSError, ValueError, KeyError, IndexError, struct.error, OverflowError, ZeroDivisionError):
        return None
    seconds = round(seconds, 1) if 0 < seconds < MOST_SECONDS else 0  # neither NaN nor infinity passes
    return {"width": width, "height": height, "seconds": seconds, "codec": CODECS.get(codec, "")} if width and height or seconds else None


def _at(f: BinaryIO, place: int, length: int) -> bytes:
    f.seek(place)
    return f.read(length)


# --- MP4 ---
def _boxes(f: BinaryIO, at: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """(kind, where its contents begin, where it ends)"""
    for _ in range(MOST_ROWS):
        if at + 8 > end:
            return
        head = _at(f, at, 16)
        length, kind, own = int.from_bytes(head[:4], "big"), head[4:8], 8
        if length == 1:
            length, own = int.from_bytes(head[8:16], "big"), 16
        elif length == 0:
            length = end - at
        if length < own:
            return
        yield kind, at + own, min(at + length, end)
        at += length


def _inside(f: BinaryIO, at: int, end: int, *path: bytes) -> tuple[int, int]:
    """The contents of the box at the end of this path, an empty place when there is none."""
    for wanted in path:
        at, end = next(((body, stop) for kind, body, stop in _boxes(f, at, end) if kind == wanted), (end, end))
    return at, end


def _mp4(f: BinaryIO, size: int) -> tuple[int, int, float, bytes]:
    seconds, films = 0.0, []
    moov = next(((at, end) for kind, at, end in _boxes(f, 0, size) if kind == b"moov"), None)
    if not moov:
        raise ValueError("no index")
    for kind, at, end in _boxes(f, *moov):
        if kind == b"mvhd":
            head = _at(f, at, 32)
            scale, length = struct.unpack_from(">IQ", head, 20) if head[0] == 1 else struct.unpack_from(">II", head, 12)
            seconds = length / scale if scale else 0.0
        elif kind == b"trak":
            media = {name: (body, stop) for name, body, stop in _boxes(f, *_inside(f, at, end, b"mdia"))}
            if b"hdlr" not in media or _at(f, media[b"hdlr"][0] + 8, 4) != b"vide":
                continue
            place, _ = _inside(f, *media[b"minf"], b"stbl", b"stsd")
            entry = _at(f, place + 8, 36)  # behind version, flags and the number of entries: size, kind, ... width, height
            if entry[4:8] not in STILLS:
                films.append((*struct.unpack_from(">HH", entry, 32), entry[4:8]))
    width, height, codec = films[0] if films else (0, 0, b"")
    return width, height, seconds, codec


# --- MKV ---
SEGMENT, INFO, TRACKS, CLUSTER, TRACK = 0x18538067, 0x1549A966, 0x1654AE6B, 0x1F43B675, 0xAE
SCALE, DURATION, CODEC, VIDEO, WIDTH, HEIGHT = 0x2AD7B1, 0x4489, 0x86, 0xE0, 0xB0, 0xBA


def _rows(f: BinaryIO, at: int, end: int) -> Iterator[tuple[int, int, int]]:
    """(id, where its contents begin, where it ends)"""
    for _ in range(MOST_ROWS):
        if at + 2 > end:
            return
        head = _at(f, at, 12)
        first = 9 - head[0].bit_length()  # how many bytes the id has: the zeros in front say so
        if first > 4:
            return
        more = 9 - head[first].bit_length()
        if more > 8:
            return
        length = int.from_bytes(head[first:first + more], "big") & ((1 << 7 * more) - 1)
        body = at + first + more
        stop = end if length == (1 << 7 * more) - 1 else min(body + length, end)  # all ones: nobody knew how long it would get
        yield int.from_bytes(head[:first], "big"), body, stop
        at = stop


def _values(f: BinaryIO, at: int, end: int) -> dict[int, bytes]:
    return {key: _at(f, body, min(stop - body, 64)) for key, body, stop in _rows(f, at, end)}


def _mkv(f: BinaryIO, size: int) -> tuple[int, int, float, bytes]:
    segment = next(((body, stop) for key, body, stop in _rows(f, 0, size) if key == SEGMENT), (size, size))
    seconds, films, seen = 0.0, [], set()
    for key, at, end in _rows(f, *segment):
        if key == CLUSTER or {INFO, TRACKS} <= seen:
            break
        seen.add(key)
        if key == INFO:
            said = _values(f, at, end)
            long = said.get(DURATION, b"")
            scale = int.from_bytes(said[SCALE], "big") if SCALE in said else 1_000_000
            seconds = struct.unpack(">d" if len(long) == 8 else ">f", long)[0] * scale / 1e9 if len(long) in (4, 8) else 0.0
        elif key == TRACKS:
            for name, body, stop in _rows(f, at, end):
                rows = {k: (b, s) for k, b, s in _rows(f, body, stop)} if name == TRACK else {}
                if VIDEO not in rows:
                    continue
                codec, picture = _at(f, rows[CODEC][0], min(rows[CODEC][1] - rows[CODEC][0], 64)), _values(f, *rows[VIDEO])
                if codec not in STILLS:
                    films.append((int.from_bytes(picture.get(WIDTH, b""), "big"), int.from_bytes(picture.get(HEIGHT, b""), "big"), codec))
    width, height, codec = films[0] if films else (0, 0, b"")
    return width, height, seconds, codec
