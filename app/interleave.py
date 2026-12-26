"""Some films have their sound far away from their picture in the file, all of one behind all of the other. A browser then has to fetch two distant places
at once: it begins late and stutters. `weave` works out the same film with both side by side, piece by piece, and the index in front. Only the index is made
anew, picture and sound stay the bytes of the file; media.py sends them in the new order. The file itself is never touched.
"""
import struct
import sys
from array import array
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import accumulate, chain, repeat
from typing import BinaryIO, NamedTuple

FAR_BYTES = 10 << 20    # picture and sound of the same moment farther apart than this: two places to read
PIECE_SECONDS = 1.0     # of picture, then of sound, and so on: long enough that a disk does not jump about all the time
MOST_SAMPLES = 5 << 20  # ten times what a long film has; more is a broken index or sound without any packing
HOLDS_BOXES = frozenset((b"moov", b"trak", b"mdia", b"minf", b"stbl"))
MOVED = frozenset((b"stco", b"co64"))
STAYS_AS_IT_IS = frozenset((b"mvex", b"saio"))  # in pieces already, or with places in the file we do not correct


class Piece(NamedTuple):
    seconds: float
    place: int
    length: int
    samples: int
    look: int  # which description of the stream it goes by


@dataclass(frozen=True)
class Woven:
    """The film as it is sent: `front`, then piece by piece what lies at `places` of the file."""
    size: int
    front: bytes
    starts: array  # of each piece in the film as it is sent
    places: array  # of the same piece in the file

    def read(self, f: BinaryIO, at: int, length: int) -> bytes:
        out = bytearray(self.front[at:at + length])
        while len(out) < length and at + len(out) < self.size:
            now = at + len(out)
            i = bisect_right(self.starts, now) - 1
            end = self.starts[i + 1] if i + 1 < len(self.starts) else self.size
            wanted = min(length - len(out), end - now)
            f.seek(self.places[i] + now - self.starts[i])
            piece = f.read(wanted)
            out += piece
            if len(piece) < wanted:  # the file has become shorter
                break
        return bytes(out)


# --- the boxes of an mp4 ---
def _boxes(data: bytes, start: int, end: int) -> Iterator[tuple[bytes, int, int, int]]:
    """(kind, where it begins, where its contents begin, where it ends)"""
    at = start
    while at + 8 <= end:
        length, kind = struct.unpack_from(">I4s", data, at)
        head = 8
        if length == 1:
            length, head = struct.unpack_from(">Q", data, at + 8)[0], 16
        elif length == 0:
            length = end - at
        if length < head or at + length > end:
            raise ValueError("a box reaches over the end")
        yield kind, at, at + head, at + length
        at += length


def _inside(data: bytes, start: int, end: int, *path: bytes) -> dict[bytes, tuple[int, int]]:
    """What the box at the end of this path holds: kind -> (begin, end) of its contents."""
    for wanted in path:
        start, end = {kind: (body, stop) for kind, _, body, stop in _boxes(data, start, end)}[wanted]
    return {kind: (body, stop) for kind, _, body, stop in _boxes(data, start, end)}


def _box(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", len(body) + 8, kind) + body


def _numbers(data: bytes, start: int, count: int, code: str = "I") -> array:
    out = array(code)
    raw = data[start:start + count * out.itemsize]
    if len(raw) != count * out.itemsize:
        raise ValueError("a table is cut off")
    out.frombytes(raw)
    if sys.byteorder == "little":
        out.byteswap()
    return out


def _table(rows: int, numbers: array) -> bytes:
    """The contents of a box: version and flags, how many rows, the rows."""
    if sys.byteorder == "little":
        numbers = array(numbers.typecode, numbers)
        numbers.byteswap()
    return struct.pack(">II", 0, rows) + numbers.tobytes()


# --- one stream ---
@dataclass(frozen=True)
class _Track:
    kind: bytes
    pieces: tuple[Piece, ...]


def _track(moov: bytes, start: int, end: int) -> _Track:
    media, tables = _inside(moov, start, end, b"mdia"), _inside(moov, start, end, b"mdia", b"minf", b"stbl")
    head = media[b"mdhd"][0]
    scale = struct.unpack_from(">I", moov, head + (20 if moov[head] == 1 else 12))[0]
    if not scale or STAYS_AS_IT_IS & set(tables):
        raise ValueError("no clock, or places nobody corrects")

    def rows(kind: bytes, width: int = 1, code: str = "I") -> array:
        at = tables[kind][0]
        return _numbers(moov, at + 8, struct.unpack_from(">I", moov, at + 4)[0] * width, code)
    same, count = struct.unpack_from(">II", moov, tables[b"stsz"][0] + 4)
    steps = rows(b"stts", 2)
    if count > MOST_SAMPLES or sum(steps[::2]) != count:
        raise ValueError("more samples than a film has, or not as many times")
    times = array("Q", accumulate(chain.from_iterable(map(repeat, steps[1::2], steps[::2])), initial=0))
    ends = array("Q", accumulate(repeat(same, count) if same else _numbers(moov, tables[b"stsz"][0] + 12, count), initial=0))
    places = rows(b"co64", code="Q") if b"co64" in tables else rows(b"stco")
    return _Track(bytes(moov[media[b"hdlr"][0] + 8:media[b"hdlr"][0] + 12]), tuple(_pieces(_runs(places, rows(b"stsc", 3), ends, count), times, ends, scale)))


def _runs(places: array, stsc: array, ends: array, count: int) -> Iterator[tuple[int, int, int, int]]:
    """(place, first sample, sample after the last, description) of what lies in the file without a gap."""
    kinds, kind, sample, run = list(zip(stsc[::3], stsc[1::3], stsc[2::3], strict=True)), -1, 0, None
    for n, place in enumerate(places, 1):
        while kind + 1 < len(kinds) and kinds[kind + 1][0] <= n:
            kind += 1
        if kind < 0:
            raise ValueError("chunks without samples")
        first, sample, look = sample, sample + kinds[kind][1], kinds[kind][2]
        if sample > count:
            raise ValueError("chunks with more samples than there are")
        if run and run[3] == look and run[0] + ends[first] - ends[run[1]] == place:
            run = run[0], run[1], sample, look
        else:
            if run:
                yield run
            run = place, first, sample, look
    if sample != count:
        raise ValueError("samples without a place")
    if run:
        yield run


def _pieces(runs: Iterable[tuple[int, int, int, int]], times: array, ends: array, scale: int) -> Iterator[Piece]:
    most = int(PIECE_SECONDS * scale)
    for place, first, last, look in runs:
        at = first
        while at < last:
            to = min(last, max(at + 1, bisect_left(times, times[at] + most, at, last)))
            yield Piece(times[at] / scale, place + ends[at] - ends[first], ends[to] - ends[at], to - at, look)
            at = to


# --- the film ---
def _apart(tracks: list[_Track]) -> int:
    """The most bytes between picture and sound of the same moment. 0 when one of them is missing."""
    picture = max((t.pieces for t in tracks if t.kind == b"vide"), key=len, default=())  # not the one that is only a cover
    sound = next((t.pieces for t in tracks if t.kind == b"soun" and t.pieces), ())
    if not picture or not sound:
        return 0
    begins, over = [p.seconds for p in sound], sound[-1].seconds + PIECE_SECONDS
    return max((abs(sound[max(0, bisect_right(begins, p.seconds) - 1)].place - p.place) for p in picture if p.seconds <= over), default=0)


def _index(moov: bytes, places: list[array], tracks: list[_Track]) -> bytes:
    """The index with other places for the pieces. It has the same length whatever the places are."""
    tables = []
    for track, there in zip(tracks, places, strict=True):
        runs, last = array("I"), None
        for n, piece in enumerate(track.pieces, 1):
            if last != (piece.samples, piece.look):
                last = piece.samples, piece.look
                runs.extend((n, *last))
        tables.append((_table(len(runs) // 3, runs), _table(len(there), there)))

    def again(start: int, end: int, own: tuple[bytes, bytes] | None) -> bytes:
        out = []
        for kind, at, body, stop in _boxes(moov, start, end):
            if kind == b"trak":
                own = tables.pop(0)
            if kind in HOLDS_BOXES:
                out.append(_box(kind, again(body, stop, own)))
            elif own and kind == b"stsc":
                out.append(_box(kind, own[0]))
            elif own and kind in MOVED:
                out.append(_box(b"co64", own[1]))
            else:
                out.append(moov[at:stop])
        return b"".join(out)
    return again(0, len(moov), None)


def _weave(kind: bytes, moov: bytes, size: int) -> Woven | None:
    (_, _, body, end), = _boxes(moov, 0, len(moov))
    inside = list(_boxes(moov, body, end))
    if STAYS_AS_IT_IS & {b[0] for b in inside}:
        return None
    tracks = [_track(moov, start, stop) for name, _, start, stop in inside if name == b"trak"]
    if _apart(tracks) < FAR_BYTES:
        return None
    if any(p.place + p.length > size for t in tracks for p in t.pieces):
        return None  # not whole: the player says so itself
    order = sorted((p.seconds, t, n) for t, track in enumerate(tracks) for n, p in enumerate(track.pieces))
    there = [array("Q", bytes(8 * len(t.pieces))) for t in tracks]
    begin = len(kind) + len(_index(moov, there, tracks)) + 16
    starts, places, at = array("Q"), array("Q"), begin
    for _, t, n in order:
        piece = tracks[t].pieces[n]
        there[t][n] = at
        if piece.length:
            starts.append(at)
            places.append(piece.place)
        at += piece.length
    front = kind + _index(moov, there, tracks) + struct.pack(">I4sQ", 1, b"mdat", at - begin + 16)
    return Woven(at, front, starts, places)


def weave(kind: bytes, moov: bytes, size: int) -> Woven | None:
    """kind and moov: the boxes ftyp and moov of a file with so many bytes. None when it is sent as it is: picture and sound lie close together, one of
    them is missing, or we do not understand the file well enough to touch its index."""
    try:
        return _weave(kind, moov, size)
    except (ValueError, KeyError, IndexError, struct.error, OverflowError) as error:
        print(f"[interleave] a film is sent as it is, its index is unusual: {error!r}", file=sys.stderr, flush=True)
        return None
