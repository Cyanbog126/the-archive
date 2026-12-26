"""Films a phone cannot open, but whose picture it can show: H.264 and H.265 in an MKV. FFmpeg (component.py) puts the picture as it is, and the sound as AAC, into
pieces of a few seconds, and the phone asks for one after the other (HLS). The pieces stay in memory until the phone has them; nothing is written, and the
file is only read.

Where a piece begins is known beforehand from the index of the file, so a phone may ask for any of them. Going on is one FFmpeg that keeps running and waits
when it is far enough ahead; a jump ends it and starts another at that place."""
import math
import subprocess
import threading
import time
from bisect import bisect_right
from pathlib import Path
from typing import BinaryIO

from .component import QUIET, Component
from .diskpaths import disk_path
from .measure import Index, index

KINDS = frozenset((".mkv",))
PLAYS = frozenset(("H.264", "H.265"))
PIECE_SECONDS = 4.0       # at least; it goes on to the next moment at which the picture can begin
SLACK = .008              # times in an MKV are rounded to a thousandth of a second
SEEK_EARLY = 3 / 23       # FFmpeg looks that much before the wanted moment when a picture may refer to later ones
AHEAD, MOST_HELD = 3, 64 << 20  # pieces made before they are asked for
IDLE_SECONDS = 30         # nobody asked: he paused or closed the film. The next question starts again
WAIT_SECONDS = 45         # a hard disk that sleeps needs its time
MOST_BOX = 1 << 30
MOST_REELS = 4
FLAGS = "frag_keyframe+empty_moov+default_base_moof+frag_discont+negative_cts_offsets"


class Broken(OSError):
    """FFmpeg did not deliver."""


class Overtaken(ConnectionAbortedError):
    """The same player has jumped to another place meanwhile and waits for this no longer."""


def pieces(keys: tuple[float, ...]) -> tuple[float, ...]:
    """When each piece begins."""
    out = [keys[0]]
    for key in keys:
        if key - out[-1] >= PIECE_SECONDS:
            out.append(key)
    return tuple(out)


def _boxes(data: bytes, at: int = 0, end: int | None = None):
    """(kind, where its contents begin, where it ends)"""
    end = len(data) if end is None else end
    while at + 8 <= end:
        length = int.from_bytes(data[at:at + 4], "big")
        if length < 8 or at + length > end:
            raise Broken("a box reaches over the end")
        yield data[at + 4:at + 8], at + 8, at + length
        at += length


def _find(data: bytes, *path: bytes, at: int = 0, end: int | None = None) -> tuple[int, int]:
    for wanted in path:
        at, end = next(((body, stop) for kind, body, stop in _boxes(data, at, end) if kind == wanted), (0, 0))
        if not end:
            raise Broken(f"no {wanted!r}")
    return at, end


def _clock(moov: bytes) -> int:
    """Ticks in a second of the picture, which is the first track."""
    at, _ = _find(moov, b"moov", b"trak", b"mdia", b"mdhd")
    return int.from_bytes(moov[at + (20 if moov[at] else 12):][:4], "big") or 1


def _moment(moof: bytes, clock: int) -> float | None:
    """When the picture in this fragment begins, None when it holds only sound."""
    at, end = _find(moof, b"moof")
    for kind, body, stop in _boxes(moof, at, end):
        if kind != b"traf":
            continue
        head, _ = _find(moof, b"tfhd", at=body, end=stop)
        if int.from_bytes(moof[head + 4:head + 8], "big") != 1:
            continue
        since, _ = _find(moof, b"tfdt", at=body, end=stop)
        run, _ = _find(moof, b"trun", at=body, end=stop)
        says = int.from_bytes(moof[run + 1:run + 4], "big")  # which fields there are: two for all pictures, then up to four for each, the last of them when it is shown
        first = run + 8 + 4 * bool(says & 1) + 4 * bool(says & 4)
        later = int.from_bytes(moof[first + 4 * (says >> 8 & 7).bit_count():][:4], "big", signed=True) if says & 0x800 else 0
        return (int.from_bytes(moof[since + 4:since + (12 if moof[since] else 8)], "big") + later) / clock
    return None


def _read(pipe: BinaryIO) -> tuple[bytes, bytes]:
    """(kind, the whole box); (b"", b"") at the end."""
    head = pipe.read(8)
    if len(head) < 8:
        return b"", b""
    length, least = int.from_bytes(head[:4], "big"), 8
    if length == 1:
        head += pipe.read(8)
        length, least = int.from_bytes(head[8:16], "big"), 16
    if not least <= length <= MOST_BOX:
        raise Broken("a box without an end")
    box = head + pipe.read(length - least)
    if len(box) < length:
        raise Broken("cut off")
    return head[4:8], box


class Reel:
    """One film on its way to one player."""

    def __init__(self, path: Path, film: Index, program: str) -> None:
        self.path, self.film, self.program = path, film, program
        self.starts = pieces(film.keys)
        self._change = threading.Condition()
        self._front = b""
        self._held: dict[int, bytes] = {}
        self._run: subprocess.Popen | None = None
        self._jumps = 0     # how often a question needed another start
        self._turn = 0      # goes up with every start and stop; a thread of an older turn has nothing to say any more
        self._making = 0    # the piece the running one is at
        self._wanted = 0
        self._asked = 0.0
        self._failed = ""

    def playlist(self) -> str:
        lengths = [b - a for a, b in zip(self.starts, (*self.starts[1:], max(self.film.seconds, self.starts[-1] + .1)), strict=True)]
        rows = [f"#EXTINF:{length:.3f},\n{n}.m4s" for n, length in enumerate(lengths)]
        return "\n".join(("#EXTM3U", "#EXT-X-VERSION:7", f"#EXT-X-TARGETDURATION:{math.ceil(max(lengths))}", "#EXT-X-MEDIA-SEQUENCE:0", "#EXT-X-PLAYLIST-TYPE:VOD",
                          "#EXT-X-INDEPENDENT-SEGMENTS", '#EXT-X-MAP:URI="front.mp4"', *rows, "#EXT-X-ENDLIST", ""))

    def front(self) -> bytes:
        """What comes before all pieces: how picture and sound are packed."""
        return self._wait(None)

    def piece(self, n: int) -> bytes:
        return self._wait(n)

    def _wait(self, n: int | None) -> bytes:
        until = time.monotonic() + WAIT_SECONDS
        with self._change:
            self._asked = time.monotonic()
            if n is not None:
                self._wanted = n
                for old in [k for k in self._held if k < n - 1]:
                    del self._held[old]
                self._change.notify_all()  # it may go on

            def have() -> bytes | None:
                return self._front or None if n is None else self._held.get(n)
            if have() is None and (not self._run or n is not None and not self._making <= n <= self._making + AHEAD):
                self._jumps += 1
                self._start(self._wanted)
            jumps = self._jumps
            while (found := have()) is None:
                if n is not None and self._jumps != jumps:
                    raise Overtaken
                if not self._run:
                    raise Broken(self._failed or "no such piece")
                if time.monotonic() > until:
                    self._end()
                    raise Broken("too slow")
                self._change.wait(1)
            return found

    # --- the running FFmpeg; all of it with self._change held, but for _make ---
    def _end(self) -> None:
        self._turn += 1
        run, self._run = self._run, None
        if run:
            run.kill()
        self._change.notify_all()

    def stop(self) -> None:
        with self._change:
            self._end()
            self._held.clear()

    def _start(self, n: int, early: float = SEEK_EARLY) -> None:
        self._end()
        self._held.clear()
        self._making, self._failed = n, ""
        sound = ("copy",) if self.film.sound.startswith("A_AAC") else ("aac", "-b:a", "192k", "-ac", "2")
        # FFmpeg marks the first bit of AAC with a time before 0 where the film begins; an index of an mp4 has no such times
        said = [self.program, "-nostdin", "-hide_banner", "-v", "error", "-noaccurate_seek", *(("-ss", f"{self.starts[n] + early + .001:.3f}") if n else ()), "-copyts", "-i", f"file:{disk_path(self.path)}",
                "-map", "0:V:0", "-c:v", "copy", *(("-tag:v", "hvc1") if self.film.codec == "H.265" else ()), *(("-map", "0:a:0", "-bsf:a", "noise=drop=lt(pts\\,0)", "-c:a", *sound) if self.film.sound else ()),
                "-map_metadata", "-1", "-map_chapters", "-1", "-movflags", FLAGS, "-f", "mp4", "pipe:1"]
        try:
            self._run = subprocess.Popen(said, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=QUIET)
        except OSError as error:  # a virus scanner has taken it away, for example
            raise Broken("打不開 FFmpeg") from error
        threading.Thread(target=self._make, args=(self._run, self._turn, n, early), name="stream", daemon=True).start()

    def _make(self, run: subprocess.Popen, turn: int, n: int, early: float) -> None:
        failed = ""
        try:
            with run.stdout as pipe:
                failed = self._sort(pipe, turn, n, early, run)
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired) as error:
            failed = str(error) or "broken"
        run.kill()
        run.wait()
        with self._change:
            if self._turn == turn:
                self._run, self._failed = None, failed
                self._change.notify_all()

    def _sort(self, pipe: BinaryIO, turn: int, n: int, early: float, run: subprocess.Popen) -> str:
        """Puts what comes into its pieces. -> what went wrong"""
        front, clock, now, parts = b"", 1, n, []
        first = True
        while True:
            kind, box = _read(pipe)
            if kind == b"moof":
                at = _moment(box, clock)
                _, data = _read(pipe)
                to = now if at is None else bisect_right(self.starts, at + SLACK) - 1
                if first and at is not None and to > n and early:  # it stepped over the wanted place, which has another close behind it
                    with self._change:
                        if self._turn == turn:
                            self._start(n, 0)
                    return ""
                if to < n or first and at is None:
                    continue  # it began earlier than asked
                first = False
                if to > now:
                    self._keep(turn, now, to, b"".join(parts))
                    now, parts = to, []
                    if not self._go_on(turn, now):
                        return ""
                parts += box, data
            elif kind in (b"ftyp", b"moov"):
                front += box
                if kind == b"moov":
                    clock = _clock(box)
                    with self._change:
                        if self._turn == turn:
                            self._front = self._front or front
                            self._change.notify_all()
            elif not kind:
                if first or run.wait(10):
                    return "nothing came" if first else f"it ended with {run.returncode}"
                self._keep(turn, now, len(self.starts), b"".join(parts))
                return ""

    def _keep(self, turn: int, now: int, to: int, piece: bytes) -> None:
        with self._change:
            if self._turn == turn:
                self._held.update({now: piece, **dict.fromkeys(range(now + 1, to), b"")})  # a key the index promised and the film does not have leaves one empty
                self._making = to
                self._change.notify_all()

    def _go_on(self, turn: int, now: int) -> bool:
        """Waits while it is far enough ahead. False when it is over: another one runs, or nobody asks any more."""
        with self._change:
            while self._turn == turn:
                ahead = now - self._wanted
                if ahead <= 1 or ahead <= AHEAD and sum(map(len, self._held.values())) < MOST_HELD:
                    return True
                left = self._asked + IDLE_SECONDS - time.monotonic()
                if left <= 0:
                    self._end()
                    self._held.clear()
                    break
                self._change.wait(left)
            return False


class Streams:
    def __init__(self, data: Path) -> None:
        self.component = Component(data)
        self._reels: dict[tuple[str, str], Reel] = {}
        self._lock = threading.Lock()

    @property
    def ready(self) -> bool:
        return bool(self.component.program())

    def look(self, path: Path) -> tuple[Index, str]:
        """What there is to know before it plays. ValueError with words for the user when it cannot."""
        program = self.component.program()
        if not program:
            raise ValueError("要在手機上播 MKV，先到電腦的「設定 → 手機」下載播放元件")
        film = index(path)
        if not film:
            raise ValueError("這個 MKV 沒有索引，或是不完整，手機播不了。可以到電腦上用播放器打開")
        if film.codec not in PLAYS or film.deep:
            raise ValueError(f"這個 MKV 的畫面格式（{'H.264 10 bit' if film.deep else film.codec or '不認得的格式'}）手機播不了。可以到電腦上用播放器打開")
        return film, program

    def reel(self, viewer: str, path: Path) -> Reel:
        """viewer: made up by the page for each time it plays something, so that two phones do not pull at the same one."""
        key = (viewer, str(path))
        with self._lock:
            if key in self._reels:
                return self._reels[key]
        film, program = self.look(path)  # may wait for the disk
        with self._lock:
            reel = self._reels.setdefault(key, Reel(path, film, program))
            old = [k for k in self._reels if k != key and k[0] == viewer]  # it plays another part now
            old += [k for k in self._reels if k != key and k not in old][:max(0, len(self._reels) - len(old) - MOST_REELS)]
            gone = [self._reels.pop(k) for k in old]
        for other in gone:
            other.stop()
        return reel

    def stop(self) -> None:
        with self._lock:
            gone, self._reels = list(self._reels.values()), {}
        for reel in gone:
            reel.stop()
