"""Pictures that already lie beside a film: which one is the whole jacket (back, spine and front), which one only the front."""
from pathlib import Path
from typing import BinaryIO

from .diskpaths import disk_path

KINDS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
JACKET = (1.46, 1.52)  # width / height of a whole jacket (800 x 538). The page cuts the spine out of its middle
LEAST_WIDTH = 300      # smaller ones are placeholders


def _jpeg(f: BinaryIO) -> tuple[int, int] | None:
    f.seek(2)
    while True:
        byte = f.read(1)
        while byte and byte != b"\xff":
            byte = f.read(1)
        while byte == b"\xff":
            byte = f.read(1)
        if not byte or byte == b"\xda":  # the picture itself begins: no size before it
            return None
        if byte == b"\x01" or b"\xd0" <= byte <= b"\xd9":
            continue
        length = int.from_bytes(f.read(2), "big")
        if length < 2:
            return None
        if b"\xc0" <= byte <= b"\xcf" and byte not in (b"\xc4", b"\xc8", b"\xcc"):
            head = f.read(5)
            return (int.from_bytes(head[3:5], "big"), int.from_bytes(head[1:3], "big")) if len(head) == 5 else None
        f.seek(length - 2, 1)


def _webp(head: bytes) -> tuple[int, int] | None:
    kind = head[12:16]
    if kind == b"VP8X":
        return int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1
    if kind == b"VP8 ":
        return int.from_bytes(head[26:28], "little") & 0x3FFF, int.from_bytes(head[28:30], "little") & 0x3FFF
    if kind == b"VP8L":
        bits = int.from_bytes(head[21:25], "little")
        return (bits & 0x3FFF) + 1, (bits >> 14 & 0x3FFF) + 1
    return None


def size(path: Path) -> tuple[int, int] | None:
    """(width, height) out of the first bytes of the file; None when it is no picture we know."""
    try:
        with disk_path(path).open("rb") as f:
            head = f.read(32)
            if head[:2] == b"\xff\xd8":
                return _jpeg(f)
            if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
                return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP" and len(head) >= 30:
                return _webp(head)
    except OSError:
        pass
    return None


def choose(sizes: list[tuple[str, tuple[int, int] | None]]) -> dict[str, str]:
    """{"cover": the whole jacket, "thumb": the front} out of (path, size) in the order of preference; what there is none of is left out."""
    known = [(path, wh) for path, wh in sizes if wh and wh[0] >= LEAST_WIDTH and wh[1]]
    cover = next((path for path, (w, h) in known if JACKET[0] < w / h < JACKET[1]), "")
    front = next((path for path, (w, h) in known if w < h), "") or next((path for path, _ in known if path != cover), "")
    return {key: path for key, path in (("cover", cover), ("thumb", front or cover)) if path}
