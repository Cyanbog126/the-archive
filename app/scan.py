"""Finds the films in the folders somebody already has. It only looks: no file is opened for writing, moved, renamed or deleted.

One film is one code. Its files may be parts (CD1, CD2) or copies (another size, with subtitles in the picture): the copy the
browser can play is taken unless the user chose another one, the others stay listed.
"""
import os
import re
import stat
import time
from collections import defaultdict
from collections.abc import Callable, Container, Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from pathlib import Path, PurePath

from . import nfo, pictures, subtitles
from .diskpaths import disk_path
from .measure import measure as measure_file
from .names import BURNED_WORDS, LTX, RESTORED, Name, named, noted, read, read_path, tidy

VIDEOS = frozenset(".mp4 .m4v .mkv .avi .wmv .mov .ts .m2ts .mpg .mpeg .webm .flv .rmvb .rm .vob .iso .asf .f4v .3gp .divx".split())
PLAYABLE = frozenset((".mp4", ".m4v"))  # by every browser, also on a phone
SKIP_FOLDERS = frozenset(("$recycle.bin", "system volume information", "@eadir", "#recycle", "@recycle", "#snapshot", "@recently-snapshot", "lost+found", "extrafanart", "behind the scenes", "node_modules"))
TRAILER = re.compile(r"(?:^|[-_. ])(?:sample|trailer|preview)(?:$|[-_. ])|預告|予告|サンプル", re.I)
PART_FOLDER = re.compile(r"(?:cd|part|disc|disk)[\s_-]*([1-9])", re.I)
NUMBER = re.compile(r"(?<!\bv)\d+")  # v2 is another version, not a part
GENERIC_PICTURES = ("fanart", "backdrop", "cover", "poster", "folder", "thumb", "movie")
PICTURE_ENDS = ("-fanart", "-backdrop", "-cover", "", "-poster", "-thumb")  # the whole jacket is mostly called fanart
SIZES = ("4K", "8K")  # these marks speak of the picture, all others say that it is uncut
NOT_MINE = "-"  # stands for the code of a file the user does not want to see here
LEAST_BYTES = 20 << 20         # smaller than any film
LEAST_STRAY_BYTES = 100 << 20  # without a code: not every advertisement that came along


@dataclass(frozen=True)
class File:
    path: str
    bytes: int
    added: str
    tidy: str = ""  # its name without the ending, if that said only what counts (names.tidy); rename.py offers it


@dataclass(frozen=True)
class Copy:
    """The whole film once, in one file or in parts."""
    files: tuple[File, ...]            # the parts in order
    subs: tuple[str, ...] = ()         # Chinese subtitles, one per part, "" where there are none
    ja_subs: tuple[str, ...] = ()
    burned: bool = False
    uncut: bool = False
    made: str = ""                     # LTX or restored: a program has filled in the mosaic, and the name says so
    width: int = 0                     # from here on only known when there is something to compare, and not of every kind of file (measure.py)
    height: int = 0
    seconds: float = 0
    codec: str = ""
    parts: tuple[int, ...] = ()  # original numbers when one is missing

    @property
    def bytes(self) -> int:
        return sum(f.bytes for f in self.files)

    @property
    def plays(self) -> bool:
        """In a browser."""
        return PurePath(self.files[0].path).suffix.lower() in PLAYABLE

    @property
    def chinese(self) -> bool:
        return self.burned or any(self.subs)


@dataclass(frozen=True)
class Film:
    code: str
    copies: tuple[Copy, ...]           # the one that plays comes first
    nfo: str = ""
    pictures: tuple[str, ...] = ()     # beside it, the most likely jacket first

    @property
    def files(self) -> tuple[File, ...]:
        return self.copies[0].files

    @property
    def others(self) -> tuple[File, ...]:
        """The files of the copies that do not play."""
        return tuple(f for copy in self.copies[1:] for f in copy.files)

    @property
    def subs(self) -> tuple[str, ...]:
        return self.copies[0].subs

    @property
    def ja_subs(self) -> tuple[str, ...]:
        return self.copies[0].ja_subs

    @property
    def burned(self) -> bool:
        return self.copies[0].burned

    @property
    def bytes(self) -> int:
        return self.copies[0].bytes

    @property
    def added(self) -> str:
        """When the first of its files came: the film keeps its place on the shelf whichever copy plays."""
        return min(f.added for copy in self.copies for f in copy.files)


def shelf_order(film: Film) -> tuple[str, str]:
    return film.added, film.code


def rank(copy: Copy) -> tuple[bool, int]:
    """The highest one plays when nobody chose."""
    return copy.plays, copy.bytes


@dataclass(frozen=True)
class Stray:
    """A film file whose name does not say what it is, or not for sure."""
    file: File
    guess: str = ""
    conflict: str = ""


@dataclass
class Report:
    films: list[Film] = field(default_factory=list)
    strays: list[Stray] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)
    denied: list[str] = field(default_factory=list)  # those of them that it has no right to read; the others are away or broken
    locked: int = 0  # files of the films and strays that are there but may not be opened
    seconds: float = 0.0


def by_film(names: Iterable[str], films: Container[str]) -> dict[str, list[str]]:
    """Which files go by the name of which film: ABC-123.srt and ABC-123-poster.jpg go by ABC-123, ABC-1234.srt does not. Of several names that fit the
    longest counts, "" holds the rest. films (their names without the ending) and the keys are in small letters."""
    out: dict[str, list[str]] = defaultdict(list)
    for name in names:
        low = name.lower()
        out[next((low[:n] for n in range(len(low), 0, -1) if low[:n] in films and not low[n:n + 1].isalnum()), "")].append(name)
    return out


def _low_stem(name: str) -> str:
    return os.path.splitext(name)[0].lower()


@dataclass
class _Folder:
    path: Path
    inside: PurePath  # from the folder the user gave
    videos: list[File] = field(default_factory=list)
    names: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))  # nfo | sub | picture -> file names

    @cached_property
    def subs(self) -> dict[str, list[str]]:
        """Subtitles by the name of their film."""
        return by_film(sorted(self.names["sub"], key=lambda n: (not n.lower().endswith(".srt"), n)), {_low_stem(PurePath(v.path).name) for v in self.videos})

    @cached_property
    def loose_subs(self) -> dict[tuple[str, int], list[str]]:
        """The others by the code and part in their own names."""
        out: dict[tuple[str, int], list[str]] = defaultdict(list)
        for name in self.subs.get("", ()):
            if says := read(PurePath(name).stem):
                out[says.code, says.part or 1].append(name)
        return out

    @cached_property
    def nfos(self) -> dict[str, str]:
        return {_low_stem(n): n for n in self.names["nfo"]}

    @cached_property
    def pictures(self) -> dict[str, str]:
        return {_low_stem(n): n for n in reversed(self.names["picture"])}


def _added(st: os.stat_result) -> str:
    """The day the file came to this disk. Its own date is often that of the release."""
    born = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else st.st_mtime)
    try:
        return date.fromtimestamp(born).isoformat()
    except (OverflowError, ValueError, OSError):
        return ""


def _folders(root: Path, report: Report, seen: Callable[[int], None]) -> Iterator[_Folder]:
    def unread(path: Path, error: OSError) -> None:
        report.unreadable.append(str(path))
        if isinstance(error, PermissionError):
            report.denied.append(str(path))

    waiting, count = [(root, PurePath())], 0
    while waiting:
        path, inside = waiting.pop()
        here = _Folder(path, inside)
        try:
            with os.scandir(disk_path(path)) as entries:
                for entry in sorted(entries, key=lambda e: e.name.lower()):
                    low, (stem, end) = entry.name.lower(), os.path.splitext(entry.name)
                    if entry.name.startswith((".", "~")):
                        continue
                    try:
                        if entry.is_symlink() or (os.name == "nt" and entry.stat(follow_symlinks=False).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT):
                            continue  # never descend into a junction or follow a linked media file
                        if entry.is_dir(follow_symlinks=False):
                            if low not in SKIP_FOLDERS:
                                waiting.append((path / entry.name, inside / entry.name))
                        elif end.lower() in VIDEOS:
                            st = entry.stat()
                            count += 1
                            if st.st_size >= LEAST_BYTES and not TRAILER.search(stem):
                                here.videos.append(File(str(path / entry.name), st.st_size, _added(st)))
                        elif end.lower() in subtitles.KINDS:
                            here.names["sub"].append(entry.name)
                        elif end.lower() == ".nfo":
                            here.names["nfo"].append(entry.name)
                        elif end.lower() in pictures.KINDS:
                            here.names["picture"].append(entry.name)
                    except OSError as error:
                        unread(path / entry.name, error)
        except OSError as error:
            unread(path, error)
            continue
        if here.videos:
            yield here
        seen(count)


@dataclass(frozen=True)
class _Found:
    file: File
    name: Name
    folder: _Folder
    nfo: str = ""
    mismatch: bool = False
    ambiguous: bool = False


def _nfo_beside(folder: _Folder, *stems: str) -> str:
    """The one with the first of these names, else one for the whole folder."""
    alone = folder.nfos.get("movie") or (folder.names["nfo"][0] if len(folder.names["nfo"]) == 1 and len(folder.videos) == 1 else "")
    name = next((folder.nfos[s.lower()] for s in stems if s.lower() in folder.nfos), alone)
    return str(folder.path / name) if name else ""


def _settle_letters(found: list[_Found]) -> list[_Found]:
    """ABC-123-A and ABC-123-B are two parts; a C says that the subtitles are in the picture, unless it stands beside an A and a B just like it."""
    if not {"A", "B"} <= {f.name.letter for f in found}:
        return found
    rests = {f.file.path: re.sub(rf"\b{f.name.letter}\b", "", f.name.tail, count=1, flags=re.I).replace("  ", " ").strip() for f in found if f.name.letter}
    beside: dict[str, set[str]] = defaultdict(set)  # what stands in the name besides the letter -> the letters
    for f in found:
        if f.name.letter:
            beside[rests[f.file.path]].add(f.name.letter)

    def settled(f: _Found) -> _Found:
        letter, rest = f.name.letter, rests.get(f.file.path, "")
        if not letter or letter == "C" and not {"A", "B"} <= beside[rest]:
            return f
        burned = f.name.burned and (letter != "C" or bool(BURNED_WORDS.search(PurePath(f.file.path).stem) or re.search(r"\bu?c\b", rest)))
        return replace(f, name=replace(f.name, part=ord(letter) - ord("A") + 1, burned=burned, tail=rest))
    return [settled(f) for f in found]


def _settle_numbers(found: list[_Found]) -> list[_Found]:
    """Names that differ in one number only, and it counts from 1, are parts: "ABC-123 title 1" and "ABC-123 title 2", abc00123hhb1 and abc00123hhb2."""
    alike: dict[tuple[str, str, str], list[tuple[int, _Found]]] = defaultdict(list)
    for f in found:
        for m in NUMBER.finditer(f.name.tail) if not f.name.part else ():
            alike[PurePath(f.file.path).suffix.lower(), f.name.tail[:m.start()], f.name.tail[m.end():]].append((int(m[0]), f))
    parts = {f.file.path: replace(f, name=replace(f.name, part=n, tail=f"{before}{after}".strip())) for (_, before, after), files in alike.items()
             if len(files) > 1 and sorted(n for n, _ in files) == list(range(1, len(files) + 1)) for n, f in files}
    return [parts.get(f.file.path, f) for f in found]


def _alike(code: str) -> tuple[str, str]:
    """300MIUM-852 and MIUM-852, SERO-0011 and SERO-011: one film, written in two ways."""
    label, _, number = code.rpartition("-")
    return label.lstrip("0123456789"), number.lstrip("0")


def _explicit_part(f: _Found) -> bool:
    stem = PurePath(f.file.path).stem
    return bool(PART_FOLDER.fullmatch(f.folder.path.name) or re.search(r"(?:cd|part|disc|disk|pt)[_ .-]*[0-9A-H]", stem, re.I))


def _versions(found: list[_Found]) -> list[list[_Found]]:
    """The files of one code, each copy with its parts in order."""
    by_folder: dict[Path, list[_Found]] = defaultdict(list)
    for f in found:
        by_folder[f.folder.path].append(f)
    groups: dict[tuple, list[_Found]] = defaultdict(list)
    for here in by_folder.values():
        for f in _settle_numbers(_settle_letters(here)):
            place, part = f.folder.path, f.name.part
            if (m := PART_FOLDER.fullmatch(place.name)) and part in (0, int(m[1])):  # ABC-123/CD1/movie.mp4, ABC-123/CD1/ABC-123-CD1.mp4
                place, part = place.parent, int(m[1])
            groups[place, PurePath(f.file.path).suffix.lower(), f.name.tail].append(replace(f, name=replace(f.name, part=part)))
    versions = []
    for files in groups.values():
        numbers = [f.name.part for f in files]
        if 0 in numbers and 1 in numbers:
            if len(numbers) == 2:
                files = [replace(f, ambiguous=True) for f in files]
            versions.extend([f] for f in files if not f.name.part)
            files = [f for f in files if f.name.part]
            numbers = [f.name.part for f in files]
        if len(set(numbers)) == len(numbers):
            versions.append(sorted(files, key=lambda f: f.name.part))
        else:  # two copies under one name in one group: each stands for itself
            versions += [[f] for f in files]
    return versions


def _copy(version: list[_Found], code: str, language: Callable[[str], str], measured: Callable[[str], dict | None] | None) -> Copy:
    """measured: only when there are others to compare it with."""
    subs, copy = _subtitles(version, code, language), Copy(_with_tidy_names(version), burned=any(f.name.burned for f in version), uncut=any(m not in SIZES for f in version for m in f.name.marks),
                                                               made=next((m for f in version for m in f.name.marks if m in (LTX, RESTORED)), ""))
    numbers = tuple(f.name.part or 1 for f in version)
    gaps = len(version) > 1 and numbers != tuple(range(1, len(version) + 1))
    copy = replace(copy, subs=subs["zh"], ja_subs=subs["ja"], parts=numbers if gaps else ())
    if not measured:
        return copy
    looks = [measured(f.path) or {} for f in copy.files]
    long = [one.get("seconds", 0) for one in looks]
    return replace(copy, width=looks[0].get("width", 0), height=looks[0].get("height", 0), codec=looks[0].get("codec", ""), seconds=round(sum(long), 1) if all(long) else 0)


def _with_tidy_names(version: list[_Found]) -> tuple[File, ...]:
    """A file without a number beside others of its version is the first part. When there is a first part already, nobody can tell the order."""
    parts = [f.name.part or int(len(version) > 1) for f in version]
    return tuple(replace(f.file, tidy=tidy(replace(f.name, part=n), PurePath(f.file.path).stem) if not f.ambiguous and len(set(parts)) == len(parts) else "") for f, n in zip(version, parts, strict=True))


def _subtitles(version: list[_Found], code: str, language: Callable[[str], str]) -> dict[str, tuple[str, ...]]:
    """Per part the file with Chinese and the one with Japanese subtitles."""
    out: dict[str, list[str]] = {"zh": [], "ja": []}
    for f in version:
        here, best = f.folder, {}
        alone = here.names["sub"] if len(here.videos) == len(version) == len(here.names["sub"]) == 1 else []
        for name in dict.fromkeys([*here.subs.get(PurePath(f.file.path).stem.lower(), ()), *here.loose_subs.get((code, f.name.part or 1), ()), *alone]):
            path = str(here.path / name)
            best.setdefault(language(path), path)
        for key, paths in out.items():
            paths.append(best.get(key, ""))
    return {key: tuple(paths) for key, paths in out.items()}


def _pictures(version: list[_Found], codes_here: int) -> tuple[str, ...]:
    """Pictures named like the film; in a folder of its own also those with a general name."""
    folder, stem = version[0].folder, PurePath(version[0].file.path).stem.lower()
    stems = [stem, version[0].name.code.lower()]
    wanted = [s + end for end in PICTURE_ENDS for s in stems] + (list(GENERIC_PICTURES) if codes_here == 1 else [])
    return tuple(dict.fromkeys(str(folder.path / folder.pictures[w]) for w in wanted if w in folder.pictures))


def scan(roots: list[str], *, known: Callable[[str], bool] | None = None, said: Callable[[str, int], str] | None = None,
         said_path: Callable[[str, int], str] | None = None,
         language: Callable[[str], str] | None = None, read_nfo: Callable[[str], dict | None] | None = None,
         runtime: Callable[[str], int] | None = None,
         measure: Callable[[str], dict | None] | None = None, seen: Callable[[int], None] = lambda n: None, arriving: Callable[[str, int], bool] = lambda path, size: False,
         may_open: Callable[[str], bool] = lambda path: True) -> Report:
    """known: whether a source has a film under a code. said: the code the user typed for a file (name, bytes), "" when none, NOT_MINE to leave it out.
    said_path: the same with a full path, also used for skipped files.
    language, read_nfo and measure may come from a cache. seen: told now and then how many film files there are so far.
    arriving: whether a file (path with /, bytes) is still being written; it waits for the next scan.
    may_open: whether the program has the right to read a file. One without it is still listed, and counted in `locked`."""
    began, report = time.monotonic(), Report()
    language = language or (lambda path: subtitles.language(Path(path)))
    read_nfo = read_nfo or (lambda path: nfo.read(Path(path)))
    measure = measure or (lambda path: measure_file(Path(path)))
    by_code: dict[str, list[_Found]] = defaultdict(list)
    codes_in: dict[Path, set[str]] = defaultdict(set)
    taken: set[str] = set()  # one folder may lie inside another one the user gave, in other letters: Windows does not tell D:\\Films from d:\\films
    notes: dict[str, dict] = {}

    def note(path: str) -> dict:
        if path and path not in notes:
            notes[path] = read_nfo(path) or {}
        return notes.get(path, {})

    for root in roots:
        for folder in _folders(Path(root), report, seen):
            for file in folder.videos:
                path = PurePath(file.path)
                if (same := os.path.normcase(os.path.abspath(file.path))) in taken or arriving(path.as_posix(), file.bytes):
                    continue
                taken.add(same)
                code = said_path(file.path, file.bytes) if said_path else said(path.name, file.bytes) if said else ""
                if code == NOT_MINE:
                    report.skipped.append(file.path if said_path else path.name)
                    continue
                name = named(code, path) if code else read_path(folder.inside / path.name, known)
                beside = _nfo_beside(folder, path.stem, name.code if name else path.stem)
                says = note(beside).get("code") or ""
                told = noted(says)
                if told and (not name or not name.sure):
                    name = named(told.code, path, last=False)
                if name and name.sure:
                    mismatch = bool(told and _alike(name.code) not in (_alike(told.code), _alike(read(says).code)))
                    if mismatch and not code:
                        report.strays.append(Stray(file, name.code, told.code))
                        codes_in[folder.path].add(file.path)
                        continue
                    by_code[name.code].append(_Found(file, name, folder, "" if mismatch else beside, mismatch))
                    codes_in[folder.path].add(name.code)
                elif file.bytes >= LEAST_STRAY_BYTES:
                    report.strays.append(Stray(file, name.code if name else ""))
                    codes_in[folder.path].add(file.path)
    for code, found in by_code.items():
        versions = []
        measured: dict[str, dict | None] = {}

        def once(path: str) -> dict | None:
            if path not in measured:
                measured[path] = measure(path)
            return measured[path]

        for group in _versions(found):
            # Bare numbers may be edition numbers. Keep explicit CD/Part sets together.
            if len(group) > 1 and not any(_explicit_part(f) for f in group):
                minutes = next((note(f.nfo)["runtime"] for f in group if note(f.nfo).get("runtime")), 0)
                if not minutes and runtime:
                    minutes = runtime(code)
                if minutes and all(0.9 <= ((once(f.file.path) or {}).get("seconds") or 0) / (60 * minutes) <= 1.1 for f in group):
                    versions.extend([replace(f, ambiguous=True)] for f in group)
                    continue
            versions.append(group)
        made = [(_copy(v, code, language, once if len(versions) > 1 else None), v) for v in versions]
        made.sort(key=lambda pair: rank(pair[0]), reverse=True)
        copies, versions = zip(*made, strict=True)
        report.films.append(Film(
            code=code, copies=copies,
            nfo=next(filter(None, (f.nfo for v in versions for f in v)), ""),
            pictures=tuple(dict.fromkeys(p for v in versions if not any(f.mismatch for f in v) for p in _pictures(v, len(codes_in[v[0].folder.path]))))))
    report.films.sort(key=shelf_order)
    shown = [*(f for film in report.films for copy in film.copies for f in copy.files), *(s.file for s in report.strays)]
    report.locked = sum(not may_open(file.path) for file in shown)
    report.seconds = time.monotonic() - began
    return report
