"""Gives the files of films tidy names: ABC-123.mp4 in place of whatever they came with. The one part of this program that changes something in the
folders of the user, and this is all it does: another name in the same folder, for the films that were ticked in the list, never in the place of
another file. What it is about to do is written down first (data/renames.json), so that it can be taken back.
"""
import errno
import hashlib
import json
import os
import re
import stat
import sys
import time
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import astuple, dataclass, replace
from datetime import datetime
from pathlib import Path, PurePath

from . import names, pictures, subtitles
from .config import no_right_to_change, server
from .diskpaths import disk_path
from .files import load_own, save_json
from .library import Library
from .newname import move as move_file
from .scan import PART_FOLDER, TRAILER, VIDEOS, File, Film, by_film

STILL_SECONDS = 120   # written to so lately, a film may not be whole yet
MOST_BATCHES = 20     # so often it can be taken back
BUSY_WAITS = (0, .2, 1)  # Windows looks into films to draw small pictures of them, and nobody can rename one meanwhile
FAILS_IN_A_ROW = 5       # and nothing worked: that is no film being looked at but a folder nobody may write to, and waiting is of no use
UNFINISHED = (".aria2", ".part", ".partial", ".crdownload", ".opdownload", ".fdownload", ".downloading", ".!qb", ".!ut", ".bc!", ".ub!", ".td", ".xltd", ".idm", ".tmp")
FOLLOWS = {*subtitles.KINDS, *pictures.KINDS, *UNFINISHED, ".nfo", ".idx", ".sub", ".sup", ".smi", ".sami", ".sbv", ".ttml", ".lrc", ".mks",  # what goes along with a film of that name
           ".mka", ".ac3", ".eac3", ".dts", ".aac", ".flac", ".m4a", ".mp3", ".gif", ".bmp", ".tbn", ".avif", ".jfif", ".bif"}
VR_WORDS = frozenset("180 360 vr180 180vr vr360 360vr 180x180 360x180 3dh 3dv lr rl tb ou sbs hsbs fsbs mkx200 mkx220 vrca220 rf52 fisheye fisheye190".split())
DISC_FOLDERS = frozenset(("video_ts", "bdmv"))
DISC_FILE = re.compile(r"video_ts|vts_\d\d_\d", re.I)


@dataclass(frozen=True)
class Move:
    folder: str
    old: str
    new: str
    stamp: tuple[int, ...] = ()

    @property
    def paths(self) -> tuple[str, str]:
        return os.path.join(self.folder, self.old), os.path.join(self.folder, self.new)

    def back(self) -> "Move":
        return Move(self.folder, self.new, self.old, tuple(self.stamp))


@dataclass(frozen=True)
class Row:
    """What is to be done for one film: all of it or nothing."""
    code: str
    films: tuple[Move, ...]
    beside: tuple[Move, ...] = ()  # subtitles, pictures and whatever else goes by the name of the film
    why: str = ""                  # why it cannot be done

    @property
    def moves(self) -> tuple[Move, ...]:
        """The film last: when the program is closed half-way, the list still shows it the next time, and the rest is done then."""
        return *self.beside, *self.films

    @property
    def id(self) -> str:
        """Changes with anything that would be done, so only what the user has seen is done."""
        return hashlib.sha256(json.dumps([self.code, *map(astuple, self.moves)]).encode()).hexdigest()[:16]


class Refused(Exception):
    """This film cannot be renamed: words for the user."""


def _stem(name: str) -> str:
    return os.path.splitext(name)[0]


def _is_film(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in VIDEOS and not TRAILER.search(_stem(name))


def _stamp(path: str) -> tuple[int, ...]:
    """What tells a file from another one that took its name. Not its number on the disk: some disks give a file a new one with a new name."""
    st = os.lstat(disk_path(path))
    if not stat.S_ISREG(st.st_mode):
        raise OSError("這不是一般的檔案")
    return st.st_size, st.st_mtime_ns


def _companion(name: str) -> bool:
    """Whether a file named like a film belongs to it. Notes and the like of the user keep their names."""
    suffix = os.path.splitext(name)[1].lower()
    return suffix in FOLLOWS or suffix in VIDEOS and bool(TRAILER.search(_stem(name)))


def _plain(path: str) -> bool:
    path = disk_path(path)
    return os.path.isfile(path) and not os.path.islink(path)


def _same(move: Move) -> bool:
    """Whether the file is still the one the notes speak of. Notes of older versions do not say, so nobody can tell."""
    try:
        return _stamp(move.paths[0]) == move.stamp
    except OSError:
        return False


class _Folder:
    """What lies in a folder just now."""

    def __init__(self, path: str) -> None:
        with os.scandir(disk_path(path)) as entries:
            here = {e.name: e.is_file() for e in entries}
        self.names, self.low = set(here), {name.lower() for name in here}
        self.films: dict[str, list[str]] = defaultdict(list)  # name without the ending, in small letters -> files
        for name in filter(_is_film, here):
            self.films[_stem(name).lower()].append(name)
        self.beside = by_film((name for name, is_file in here.items() if is_file and _companion(name)), self.films)


def _beside(films: list[Move], here: _Folder) -> list[Move]:
    """The files that follow these films. When films share a name and do not get the same new one, nobody can tell whose they are, and they stay."""
    new, out = {m.old: m.new for m in films}, []
    for stem in dict.fromkeys(_stem(m.old) for m in films):
        goals = {_stem(new.get(name, name)) for name in here.films[stem.lower()]}
        for name in here.beside.get(stem.lower(), ()) if len(goals) == 1 else ():
            follows = f"{min(goals)}{name[len(stem):]}"
            if name[:len(stem)].lower() == stem.lower() and follows != name:
                out.append(Move(films[0].folder, name, follows))
    return out


def _read_by_others(code: str, film: Move) -> None:
    """Refused when another program reads something in this name."""
    said = Counter(names.words(names.clean(_stem(film.old))).split()) - Counter(code.lower().split("-"))  # also what stands before the code: 180_LR_ABC-123
    if VR_WORDS & {*said, *names.named(code, PurePath(film.old)).tail.split()}:
        raise Refused("VR 播放器要看檔名裡的 180、LR 這些字，所以不改")
    if DISC_FILE.fullmatch(_stem(film.old)) or DISC_FOLDERS & set(PurePath(film.folder.lower()).parts):
        raise Refused("這是 DVD 或藍光光碟的內容，改了檔名會播不了")


def _check(films: list[Move], beside: list[Move], here: _Folder, sizes: dict[str, int]) -> None:
    """Refused when something in the folder speaks against it."""
    for m in films:
        if m.old not in here.names:
            raise Refused("找不到檔案，請重新掃描")
        if half := next((name for name in here.beside.get(_stem(m.old).lower(), ()) if name.lower().endswith(UNFINISHED)), ""):
            raise Refused(f"還沒下載完（旁邊有 {half}）")
        st = os.stat(disk_path(m.paths[0]))
        if abs(time.time() - st.st_mtime) < STILL_SECONDS:
            raise Refused("剛剛還在寫入，過幾分鐘再試")
        if st.st_size != sizes[m.old]:
            raise Refused("檔案和上次掃描時不一樣了，請重新掃描")
    goals = [m.new.lower() for m in (*films, *beside)]
    for m in (*films, *beside):
        if goals.count(m.new.lower()) > 1:
            raise Refused(f"有兩個檔案都會變成 {m.new}")
        if m.new in here.names or m.new.lower() in here.low and m.new.lower() != m.old.lower():  # Linux tells ABC-123.srt from abc-123.srt
            raise Refused(f"資料夾裡已經有 {m.new}")


def _told_apart(film: Film) -> bool:
    """Whether the scan would still know the copies from each other: a whole film beside the parts of another copy must not become one of them."""
    def version(file: File) -> tuple:
        path = PurePath(file.path)
        place = path.parent.parent if PART_FOLDER.fullmatch(path.parent.name) else path.parent
        return place, path.suffix.lower(), names.named(film.code, PurePath(file.tidy or path.stem)).tail
    marks = [{version(f) for f in copy.files} for copy in film.copies]
    return sum(map(len, marks)) == len(set().union(*marks))


def plan(films: Iterable[Film]) -> list[Row]:
    """What would be done, by code. It only looks."""
    folders: dict[str, _Folder] = {}

    def look(folder: str) -> _Folder:
        if folder not in folders:
            folders[folder] = _Folder(folder)
        return folders[folder]

    return sorted((row for film in films if (row := _row(film, look))), key=lambda row: row.code)


def _row(film: Film, look: Callable[[str], _Folder]) -> Row | None:
    in_folder: dict[str, dict[Move, int]] = defaultdict(dict)
    for file in (*film.files, *film.others):
        path = Path(file.path)
        if file.tidy and file.tidy != path.stem:
            in_folder[str(path.parent)][Move(str(path.parent), path.name, file.tidy + path.suffix)] = file.bytes
    if not in_folder:
        return None
    films, beside, why = [m for moves in in_folder.values() for m in moves], [], ""
    try:
        for m in films:
            _read_by_others(film.code, m)
        for folder, moves in in_folder.items():
            follow = _beside(list(moves), look(folder))
            _check(list(moves), follow, look(folder), {m.old: size for m, size in moves.items()})
            beside += follow
        films = [replace(m, stamp=_stamp(m.paths[0])) for m in films]
        beside = [replace(m, stamp=_stamp(m.paths[0])) for m in beside]
        if not _told_apart(film):
            raise Refused("同一個資料夾裡有兩個版本，改名後會分不出來")
    except Refused as refused:
        why = str(refused)
    except OSError:
        why = "讀不到這個資料夾"
    return Row(film.code, tuple(films), () if why else tuple(beside), why)


def _doubt(row: Row, unknown: set[str], unchecked: bool) -> str:
    """Why somebody should look at this film first: the wrong code may have been read."""
    more = sorted({r.code for m in row.films for r in names.readings(_stem(m.old)) if r.sure and r.code not in row.code})
    if more:
        return f"檔名裡還有 {'、'.join(more)}"
    if row.code in unknown:
        return "尚未核對番號" if unchecked else "查不到資料"
    return ""


# --- doing it ---
def _rename(move: Move, waits: tuple[float, ...]) -> None:
    """Never in the place of another file (newname.py)."""
    old, new = map(disk_path, move.paths)
    for wait in waits:
        time.sleep(wait)
        try:
            if _stamp(old) != move.stamp:
                raise OSError("檔案剛剛有變動")
            if old.lower() == new.lower() and os.path.lexists(new) and os.path.samestat(os.lstat(old), os.lstat(new)):
                return os.rename(old, new)  # abc.mp4 -> ABC.mp4 on a disk that takes both for one name
            return move_file(old, new)
        except PermissionError:
            if wait == waits[-1]:
                raise


def _says(error: OSError, move: Move) -> str:
    if isinstance(error, FileExistsError):
        return f"資料夾裡已經有 {move.new}"
    if error.errno == errno.EROFS:
        return "影片資料夾是唯讀的。要改名，先把 Docker 設定檔裡影片那一行最後的 :ro 拿掉" if server() else "這個硬碟是唯讀的"
    if isinstance(error, PermissionError):
        if server():  # Linux renames a film that is being played, too
            return no_right_to_change(f" {move.old} ")
        return f"{move.old} 正在使用中（是不是在播放或做種？），或是沒有權限改"
    return f"找不到 {move.old}" if isinstance(error, FileNotFoundError) else f"{move.old} 改不了：{error.strerror or error}"


def all_or_nothing(moves: Iterable[Move], waits: tuple[float, ...]) -> tuple[list[Move], str]:
    """-> (what is done, ""), or why not and what could not even be taken back, which is nothing as a rule."""
    done: list[Move] = []
    for move in moves:
        try:
            _rename(move, waits)
            done.append(move)
        except OSError as error:
            why = _says(error, move)
            while done:
                try:
                    _rename(done[-1].back(), BUSY_WAITS)
                except OSError as again:
                    print(f"[rename] cannot take back: {again!r}", file=sys.stderr, flush=True)
                    break
                done.pop()
            return done, why
    return done, ""


class Renames:
    """The list for the page, and what was done so far: the latest can be taken back, then the one before it."""

    def __init__(self, library: Library) -> None:
        self.library, self.path = library, library.data / "renames.json"
        self.batches: list[dict] = load_own(self.path).get("batches") or []  # [{"at", "whole", "films": [{"code", "moves": [[folder, old, new, stamp]]}]}]
        self.last: dict = {}  # how the last time went

    def _keep(self, batches: list[dict]) -> None:
        kept = batches[-MOST_BATCHES:]
        save_json(self.path, {"batches": kept}, small=True, now=True)
        self.batches = kept

    def state(self) -> dict:
        """For the page. The list is made anew each time, as the folders are now."""
        busy = self.library.status()["state"] != "idle"
        rows, said, unknown = [] if busy else plan(self.library.films.values()), self.library.said(), self.library.unknown()
        unchecked = not self.library.known() and not any(s in self.library.answers for s in self.library.settings.on)
        undo = {"id": _id(self.batches[-1]), "at": self.batches[-1]["at"], "films": len(self.batches[-1]["films"]), "whole": self.batches[-1]["whole"]} if self.batches else None
        return {"busy": busy, "last": self.last, "undo": undo, "rows": [
            {"id": r.id, "code": r.code, "why": r.why, "films": [list(astuple(m)[:3]) for m in r.films], "beside": [[m.old, m.new] for m in r.beside],
             "doubt": "" if r.code in said else _doubt(r, unknown, unchecked)} for r in rows]}

    def start(self, ids: Iterable[str]) -> None:
        """Renames the films with these ids of the list, in the background. ValueError while the library is busy."""
        wanted = set(ids)
        if not wanted:
            raise ValueError("沒有勾任何一部")
        self.library.alone("rename", lambda: self._do(wanted))

    def undo(self, which: str | None = None) -> None:
        """which: the "id" of the state his button was drawn with. On a page that was left open it may stand for names that are not the latest any more."""
        if not self.batches:
            raise ValueError("沒有可以復原的")
        if which is not None and which != _id(self.batches[-1]):
            raise ValueError("這一頁打開以後又改過檔名，所以先沒有復原。請看過現在的紀錄再按一次")
        self.library.alone("rename", self._undo)

    def _do(self, wanted: set[str]) -> None:
        rows = [r for r in plan(self.library.films.values()) if r.id in wanted and not r.why]
        self.last = {"act": "do", "films": 0, "failed": [], "changed": len(wanted) - len(rows)}
        if not rows:
            return
        before, batch = self.batches, {"at": f"{datetime.now():%Y-%m-%d %H:%M}", "whole": False, "films": [_note(r.code, r.moves) for r in rows]}
        self._keep([*before, batch])
        done = self._each([(r.code, r.moves) for r in rows])
        self._keep([*before, {**batch, "whole": True, "films": done}] if done else before)

    def _undo(self) -> None:
        *before, batch = self.batches
        self.last, todo, gone = {"act": "undo", "films": 0, "failed": [], "changed": 0}, [], []
        for film in reversed(batch["films"]):
            moves = [Move(*m).back() for m in reversed(film["moves"])]
            if not all(os.path.isdir(disk_path(m.folder)) for m in moves):
                self.last["failed"].append({"code": film["code"], "why": "找不到資料夾，硬碟是不是沒接上？"})
                continue
            present = [m for m in moves if os.path.lexists(disk_path(m.paths[0]))]  # the others were never done, or somebody took the file away
            if other := next((m for m in present if _is_film(m.old) and not _same(m)), None):
                gone.append({"code": film["code"], "why": f"{other.old} 可能已經不是改名時的那個檔案，所以沒有動。原來叫 {other.new}"})
                continue
            # What lies beside a film may have been written anew since (an NFO, a subtitle). It still goes by the name of the film, so it goes back with it.
            todo.append((film["code"], [m if _is_film(m.old) else replace(m, stamp=_stamp(m.paths[0])) for m in present if _is_film(m.old) or _plain(m.paths[0])]))
        self._keep([*before, {**batch, "whole": False}])  # until all of it is done
        self._each(todo)
        failed = {film["code"] for film in self.last["failed"]}  # they stay in the notes: he can try again
        self.last["failed"] += gone  # these do not: trying again would never help, and they would stand before everything older
        left = [film for film in batch["films"] if film["code"] in failed]
        self._keep([*before, {**batch, "films": left}] if left else before)

    def _each(self, todo: list[tuple[str, Iterable[Move]]]) -> list[dict]:
        """-> what was done, in the form of the notes"""
        done = []
        self.library.job.update(done=0, total=len(todo))
        for code, moves in todo:
            if self.library.closing:  # Docker stops the program: between two films, not in the middle of one
                self.last["failed"].append({"code": code, "why": "程式停了，這部還沒動"})
                continue
            now, why = all_or_nothing(moves, BUSY_WAITS if self.last["films"] or len(self.last["failed"]) < FAILS_IN_A_ROW else BUSY_WAITS[:1])
            if why:
                self.last["failed"].append({"code": code, "why": why})
            if now:
                self.library.renamed(code, dict(m.paths for m in now))
                done.append(_note(code, now))
                self.last["films"] += not why
            self.library.job["done"] += 1
        return done


def _id(batch: dict) -> str:
    return f"{zlib.crc32(json.dumps(batch, sort_keys=True).encode()):08x}"


def _note(code: str, moves: Iterable[Move]) -> dict:
    return {"code": code, "moves": [list(astuple(m)) for m in moves]}
