"""Puts everything together: looks through the folders, asks the sources, builds the page. One job at a time, in a thread of its own."""
import gzip
import hashlib
import json
import os
import platform
import sys
import threading
import time
import traceback
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path, PurePath

from . import aliases, config, edits, namesakes, nfo, page, pictures, subtitles, titles, works
from .cache import Answers, FileFacts
from .diskpaths import disk_path
from .files import load_json, load_own, save_json
from .measure import measure
from .names import typed
from .scan import NOT_MINE, Copy, File, Film, Report, Stray, rank, scan, shelf_order
from .sources import ALL, BY_ID, r18, web, weekly

IDS = tuple(s.id for s in ALL)
SAVE_EVERY = 20       # answers of a web site
SILENT_LIMIT = 3      # so many questions without an answer, and the site is left alone until the next scan
MOST_UNREADABLE = 200


@dataclass(frozen=True)
class Page:
    version: str
    body: bytes
    zipped: bytes


@dataclass(frozen=True)
class Result:
    """What the last look through the folders brought."""
    films: tuple[Film, ...] = ()
    strays: tuple[Stray, ...] = ()
    skipped: tuple[str, ...] = ()
    unreadable: tuple[str, ...] = ()
    when: str = ""
    locked: int = 0
    denied: tuple[str, ...] = ()


def _result(kept: dict) -> Result:
    files = lambda rows: tuple(File(**f) for f in rows)  # noqa: E731
    try:
        copies = lambda rows: tuple(Copy(**{**c, "files": files(c["files"]), "parts": tuple(c.get("parts", ())), "subs": tuple(c["subs"]), "ja_subs": tuple(c["ja_subs"])}) for c in rows)  # noqa: E731
        return Result(tuple(Film(**{**f, "copies": copies(f["copies"]), "pictures": tuple(f["pictures"])}) for f in kept.get("films", ())),
                      tuple(Stray(File(**s["file"]), s["guess"], s.get("conflict", "")) for s in kept.get("strays", ())), tuple(kept.get("skipped", ())), tuple(kept.get("unreadable", ())), kept.get("when", ""), kept.get("locked", 0), tuple(kept.get("denied", ())))
    except (KeyError, TypeError) as error:  # written by another version: the next scan brings it all again
        print(f"[library] the last list cannot be read: {error!r}", file=sys.stderr, flush=True)
        return Result()


class Library:
    def __init__(self, data: Path) -> None:
        self.data = data
        self.settings = config.load(data / "settings.json", IDS, tuple(s.id for s in ALL if s.on))
        self.asked = object()  # another one as soon as folders or sources change: what is being looked up then is of no use any more
        self.codes: dict[str, str] = load_own(data / "codes.json")  # "full path|bytes" -> what the user said it is
        self.chosen: dict[str, dict] = load_own(data / "copies.json")  # code -> {"path", "bytes"} of the first file of the copy that plays, when the user chose one
        self.meant: dict[str, str] = load_own(data / "namesakes.json")  # code -> FANZA's number of the film the user meant, where several have that code
        self.edits = load_own(data / "edits.json")
        self.aliases = load_own(data / "aliases.json")
        self._sources: dict = {}
        self.facts = FileFacts(data / "cache" / "files.json")
        self.answers = {s.id: Answers(data / "cache" / f"{s.id}.json") for s in ALL if s.online}
        self.result = _result(load_json(data / "library.json", {}, dict))
        self.films: dict[str, Film] = {}
        self.pictures: dict[str, dict[str, str]] = {}
        self._shown: dict = {}
        self.silent: set[tuple[str, str]] = set()
        self.last_problem = ""  # only fixed categories, never exception messages
        self._for_phone: tuple[dict, Page] | None = None
        self.lock = threading.RLock()  # for what follows
        self.job = {"state": "idle", "files": 0, "done": 0, "total": 0, "error": ""}
        self.again = self.scan_wanted = self.closing = False
        self.fetching = {"state": "", "done": 0, "total": 0, "said": ""}  # the weekly file of r18.dev; people can go on meanwhile
        self.arriving: Callable[[], Callable[[str, int], bool]] = lambda: lambda path, size: False  # which files are only partly there; downloads.py knows
        self.result = self._scoped(self.result, self.settings.folders)
        self._build({})

    def includes(self, path: str) -> bool:
        return _inside(path, self.settings.folders)

    @staticmethod
    def _scoped(result: Result, roots: tuple[str, ...]) -> Result:
        """Even an offline or cached copy must still belong to a selected root."""
        allowed = _below(roots)
        films = []
        for film in result.films:
            copies = tuple(c for c in film.copies if all(allowed(f.path) for f in c.files)
                           and all(allowed(p) for p in (*c.subs, *c.ja_subs) if p))
            if copies:
                films.append(replace(film, copies=copies, nfo=film.nfo if film.nfo and allowed(film.nfo) else "",
                                     pictures=tuple(p for p in film.pictures if allowed(p))))
        return Result(tuple(films), tuple(s for s in result.strays if allowed(s.file.path)),
                      tuple(p for p in result.skipped if allowed(p)), tuple(p for p in result.unreadable if allowed(p)), result.when, result.locked, tuple(p for p in result.denied if allowed(p)))

    # --- what the page asks for ---
    def status(self) -> dict:
        return {**self.job, "version": self.page.version, "films": len(self.films), "weekly": {**self.fetching, "day": r18.day()}, "outing": self.settings.outing}

    def choices(self) -> dict:
        """The part of the settings the page shows."""
        rows = [BY_ID[i] for i in self.settings.sources]
        return {"folders": list(self.settings.folders),
                "sources": [{"id": s.id, "name": s.name, "about": s.about.replace("電腦", " NAS ") if config.server() else s.about, "online": s.online, "on": s.id in self.settings.on} for s in rows], "weekly": r18.day(),
                "data": str(self.data.resolve()), "program": config.VERSION, **({"server": True, "account": config.account()} if config.server() else {})}

    def change(self, wish: dict) -> dict:
        with self.lock:
            before = self.settings
            settings = config.with_order(config.changed(before, wish, IDS))
            folders = settings.folders != before.folders
            nfo_changed = ("nfo" in settings.on) != ("nfo" in before.on)
            if self.job["state"] == "rename" and (folders or nfo_changed):
                raise ValueError("正在改名，請稍後再變更片庫")
            config.save(self.data / "settings.json", settings)
            looks = replace(settings, outing=before.outing) != before
            self.settings = before if settings == before else settings
            if looks:
                self.asked = object()
            left = self._scoped(self.result, settings.folders)
            if left != self.result:  # what lay in a folder he took away goes at once; the rest keeps its titles and covers while the scan runs
                self.result = replace(left, locked=0)  # nobody knows how many of them lay there; the scan that begins now counts again
                self.pictures.clear()
                details, codes = load_json(self.data / "cache" / "details.json", {}, dict), {f.code for f in left.films}
                save_json(self.data / "cache" / "details.json", {c: d for c, d in details.items() if c in codes}, small=True)
                self._build({})
                save_json(self.data / "library.json", asdict(self.result), small=True)
            if looks:
                self.start(folders=folders or nfo_changed)
        return self.choices()

    def name_files(self, code: str, *, path: str = "", film: str = "", warnings: list[str] | None = None) -> str:
        with self.lock:
            return self._name_files(code, path, film, warnings)

    def _name_files(self, code: str, path: str, film: str, warnings: list[str] | None) -> str:
        """The user says which film a file (or every file of a film) is; "" takes that back. -> the code as it was understood."""
        if code not in ("", NOT_MINE):
            if not (clean := typed(code)):
                raise ValueError(f"「{code}」看起來不是番號")
            code = clean
        if film in self.films:
            files = [*self.films[film].files, *self.films[film].others]
        else:
            files = [s.file for s in self.result.strays if s.file.path == path]
        keys = [_file_key(f.path, f.bytes) for f in files]
        if not keys and path in self.result.skipped:
            keys = [k for k, v in self.codes.items() if v == NOT_MINE and k.rpartition("|")[0] == path]
        if not keys:
            raise ValueError("找不到這個檔案，請重新掃描")
        like = {_like(k) for k in keys}  # what was said about the same files where they lay before: no longer true either
        kept = {k: v for k, v in self.codes.items() if k not in keys and not (_like(k) in like and not _there(k.rpartition("|")[0]))}
        codes = {**kept, **{k: code for k in keys if code}}
        save_json(self.data / "codes.json", codes)
        if film in self.films and film in self.edits and code not in ("", NOT_MINE, film):
            if code in self.edits or code in self.films or any(f.code == code for f in self.result.films):
                if warnings is not None:
                    warnings.append(f"新番號已有影片或修改紀錄，手動修改的資料留在 {film}。")
            else:
                try:
                    self._save_edits(edits.moved(self.edits, film, code, self._sources.get(film, {})))
                except OSError:
                    save_json(self.data / "codes.json", self.codes)
                    raise
        if film in self.films and film in self.chosen and code not in ("", NOT_MINE, film) and code not in self.chosen and code not in self.films:
            chosen = {code if c == film else c: wish for c, wish in self.chosen.items()}
            save_json(self.data / "copies.json", chosen)
            self.chosen = chosen
        self.codes = codes
        return code

    def choose(self, code: str, which: str) -> dict:
        """From now on this copy of the film plays. which: the path of its first file. -> its new line for the page. ValueError when it is not there."""
        film = self.films.get(code)
        copy = next((c for c in film.copies if c.files[0].path == which), None) if film else None
        if not copy:
            raise ValueError("找不到這個版本，請重新掃描")
        with self.lock:
            if self.films.get(code) is not film or not any(f.code == code for f in self.result.films):
                raise ValueError("片庫已變更，請重新選擇")
            chosen = {**self.chosen, code: {"path": which, "bytes": copy.files[0].bytes}}
            save_json(self.data / "copies.json", chosen)
            self.chosen = chosen
            busy = self.job["state"] != "idle"
            self.again = self.again or busy  # what is being built now may still have the other one
            self.films[code] = self._as_chosen(film)
            if not busy:
                self._refresh(film)
            same = next((r.get("same") for r in self._shown["library"] if r["code"] == code), None)
            return page.row(self.films[code], next(i for i, f in enumerate(self.result.films) if f.code == code), same)

    def mean(self, code: str, number: str) -> bool:
        """Of the films with this code it is the one with this number of FANZA; "" leaves it to the program again. -> whether the page has to wait for the job that
        runs. ValueError when there is no such film."""
        film = self.films.get(code)
        if not film or number and not any(e["number"] == number for e in r18.editions(code)):
            raise ValueError("找不到這部片，請重新掃描")
        with self.lock:
            if self.films.get(code) is not film:
                raise ValueError("片庫已變更，請重新選擇")
            meant = {**{k: v for k, v in self.meant.items() if k != code}, **({code: number} if number else {})}
            save_json(self.data / "namesakes.json", meant)
            self.meant = meant
            busy = self.job["state"] != "idle"
            self.again = self.again or busy  # what is being built now may still have the other one
            if not busy:
                self._refresh(film)
        return busy

    @property
    def _weekly(self) -> bool:
        """Whether the weekly file may be asked: not when the user turned that source off, though it still lies there."""
        return "r18" in self.settings.on

    def _save_edits(self, saved: dict) -> None:
        save_json(self.data / "edits.json", saved)
        self.edits = saved

    def _source(self, code: str) -> dict:
        if code not in self.films or not any(f.code == code for f in self.result.films):
            raise ValueError("找不到這部片，請重新掃描")
        source = self._sources.get(code, {})
        # Older caches did not keep the number of a film with no namesakes.
        if not edits.number(source) and "r18" in self.settings.on:
            editions = r18.editions(code)
            if editions and len(namesakes.apart(editions)) == 1:
                return {**source, "number": editions[0]["number"]}
        return source

    def editing(self, code: str) -> dict:
        """Only the computer may see which fields were changed and what the sources say."""
        with self.lock:
            source = self._source(code)
            _, patch = edits.entry(self.edits.get(code, {}), source)
            current = edits.apply(source, patch, r18.actresses({a["id"] for a in patch.get("cast", []) if "id" in a}) if self._weekly else {})
            return {"number": edits.number(source), "edited": list(patch), "source": edits.fields(source), "current": edits.fields(current)}

    def edit(self, code: str, changes: dict, number: str | None = None) -> bool:
        """Patch just the fields sent by the computer. Return whether a job is still building the page."""
        with self.lock:
            source = self._source(code)
            if number is not None and number != edits.number(source):
                raise ValueError("這個番號的影片已換過，請重新開啟修改資料")
            rows = self.edits.get(code, {})
            key, patch = edits.entry(rows, source)
            single = key and not source.get("same") and (not rows or rows.get(key, {}).get("_single") is True)
            patch.update(edits.checked(changes, lookup=self._weekly))
            rows = {**rows, key: {k: v for k, v in patch.items() if v is not None}}
            if not rows[key]:
                del rows[key]
            elif single:
                rows[key]["_single"] = True
            saved = {**self.edits, code: rows}
            if not rows:
                del saved[code]
            self._save_edits(saved)
            busy = self.job["state"] != "idle"
            self.again = self.again or busy
            if not busy:
                self._build({})
            return busy

    def alias(self, act: str, who: dict, other: dict) -> bool:
        """Several names of one woman: aliases.changed. Return whether a job is still building the page."""
        with self.lock:
            saved = aliases.changed(self.aliases, act, who, other, self._weekly)
            save_json(self.data / "aliases.json", saved)
            self.aliases = saved
            busy = self.job["state"] != "idle"
            self.again = self.again or busy
            if not busy:
                self._build({})
            return busy

    def _refresh(self, film: Film) -> None:
        details = load_json(self.data / "cache" / "details.json", {}, dict)
        save_json(self.data / "cache" / "details.json", {**details, film.code: self._merged(self._offline(film))}, small=True)
        self._build({})

    def _as_chosen(self, film: Film) -> Film:
        """With the copy in front that the user chose, also when its folder has moved. When it is gone, the others take their turn again."""
        wish = self.chosen.get(film.code) or {"path": "", "bytes": 0}

        def wanted(copy: Copy) -> int:
            first = copy.files[0]
            return 2 if first.path == wish["path"] else int(first.bytes == wish["bytes"] and Path(first.path).name == Path(wish["path"]).name)

        def order(copy: Copy) -> tuple:
            offline = self.result.unreadable and any(_inside(f.path, self.result.unreadable) for f in copy.files)
            return not offline, wanted(copy), rank(copy)
        return replace(film, copies=tuple(sorted(film.copies, key=order, reverse=True)))

    def fetch_weekly(self) -> None:
        """Fetches the newest file of r18.dev in the background, unless that is going on, and looks at everything again afterwards."""
        with self.lock:
            if self.fetching["state"]:
                return
            self.fetching = {"state": "ask", "done": 0, "total": 0, "said": ""}
        threading.Thread(target=self._fetch_weekly, name="weekly", daemon=True).start()

    def _fetch_weekly(self) -> None:
        def told(state: str, done: int, total: int) -> None:
            self.fetching = {"state": state, "done": done, "total": total, "said": ""}
        said = "下載沒有完成，請再試一次"
        try:
            new = weekly.update(told)
            said = "" if new else "已經是最新的一份"
            if new:
                self.start()
        except weekly.NotGood as problem:
            said = str(problem)
        except Exception:  # noqa: BLE001  the thread must not die without a word
            traceback.print_exc()
        finally:
            self.fetching = {"state": "", "done": 0, "total": 0, "said": said}

    # --- the job ---
    def alone(self, state: str, act: Callable[[], None]) -> None:
        """Does something to the files, in the background and while nothing else looks at them; then the folders are looked through. ValueError when it is not idle."""
        with self.lock:
            if self.job["state"] != "idle":
                raise ValueError("正在掃描，等它好了再按一次")
            self.scan_wanted = True
            self.job = {**self.job, "state": state, "files": 0, "done": 0, "total": 0, "error": ""}
        threading.Thread(target=self._run, args=(act,), name=state, daemon=True).start()

    def close(self, seconds: float) -> None:
        """The program ends. Films that are getting other names are not left half way."""
        self.closing, until = True, time.monotonic() + seconds
        while self.job["state"] == "rename" and time.monotonic() < until:
            time.sleep(.05)

    def renamed(self, code: str, names: dict[str, str]) -> None:
        """Files of a film have another name now, old path -> new path. It goes on playing, nothing is read again, and what the user said about a file
        holds for the new name as well; the old one keeps it too, as he may take it back."""
        for old, new in names.items():
            self.facts.renamed(old, new)
        said = {_file_key(names[path], size): told for key, told in self.codes.items() for path, _, size in [key.rpartition("|")] if path in names}
        if said:
            self.codes = {**self.codes, **said}
            save_json(self.data / "codes.json", self.codes)
        film = self.films.get(code)
        if not film or not any(f.path in names for f in (*film.files, *film.others)):  # it has another code since: he takes back an older name
            film = next((f for f in self.films.values() if any(one.path in names for one in (*f.files, *f.others))), None)
        if not film:
            return
        code = film.code
        paths = lambda rows: tuple(names.get(p, p) for p in rows)  # noqa: E731
        copies = (replace(c, files=tuple(replace(f, path=names.get(f.path, f.path)) for f in c.files), subs=paths(c.subs), ja_subs=paths(c.ja_subs)) for c in film.copies)
        self.films[code] = replace(film, copies=tuple(copies), nfo=names.get(film.nfo, film.nfo), pictures=paths(film.pictures))
        if (wish := self.chosen.get(code)) and wish["path"] in names:
            self.chosen = {**self.chosen, code: {**wish, "path": names[wish["path"]]}}
            save_json(self.data / "copies.json", self.chosen)
        self.pictures.pop(code, None)
        self.result = replace(self.result, films=tuple(self.films.values()))

    def start(self, folders: bool = True) -> None:
        """Looks through the folders and asks the sources again (folders=False: only the sources). While that goes on already, once more afterwards."""
        with self.lock:
            self.scan_wanted = self.scan_wanted or folders
            if self.job["state"] != "idle":
                self.again = True
                return
            self.job = {**self.job, "state": "scan" if folders else "look", "files": 0, "done": 0, "total": 0, "error": ""}
        threading.Thread(target=self._run, name="scan", daemon=True).start()

    def support(self) -> str:
        """Only allowlisted diagnostics. No log, paths, names, network addresses or device identifiers."""
        system = platform.system()
        if system == "Windows":
            system += f" {platform.win32_ver()[0]} (build {sys.getwindowsversion().build})"
        enabled = ", ".join(s.id for s in ALL if s.id in self.settings.on) or "無"
        problem = "工作中斷" if self.job["error"] else self.last_problem or "無"
        return (f"{config.NAME} {config.VERSION}\n系統 {system}\n片庫 {len(self.films)} 部\n"
                f"已開啟來源 {enabled}\n最近一次錯誤（本次執行） {problem}")

    def retry(self, code: str) -> None:
        with self.lock:
            if self.job["state"] != "idle":
                raise ValueError("正在掃描，等它好了再按一次")
            if code not in self.unknown():
                raise ValueError("請重新整理未查到的清單")
            self.job = {**self.job, "state": "look", "done": 0, "total": 1, "error": ""}
        threading.Thread(target=self._run, kwargs={"retry": code}, name="retry", daemon=True).start()

    def _run(self, first: Callable[[], None] | None = None, retry: str = "") -> None:
        doing, error = "改名" if first else "掃描", ""
        try:
            if first:
                first()
                doing = "掃描"
            while True:
                if self.closing:  # what comes now would only be broken off
                    self.job = {**self.job, "state": "idle"}
                    return
                with self.lock:
                    folders, self.scan_wanted, self.again = self.scan_wanted, False, False
                if folders:
                    self._scan()
                if retry and not folders and not self.again:
                    asked = self.asked
                    film = self.films.get(retry)
                    if film:
                        answers = {retry: self._offline(film)}
                        self._ask_sites(answers, force=True)
                        with self.lock:
                            if asked is self.asked:
                                self._refresh(film)
                else:
                    self._look()
                retry = ""
                with self.lock:
                    if not self.again:
                        self.job = {**self.job, "state": "idle"}
                        return
        except Exception as problem:  # noqa: BLE001  the thread must not die without a word
            traceback.print_exc()
            self.last_problem = f"{doing}中斷"
            error = f"{doing}中斷了：{problem}"
        self.job = {**self.job, "state": "idle", "error": error}

    def _scan(self) -> None:
        self.job = {**self.job, "state": "scan"}
        with self.lock:
            settings, asked, files = self.settings, self.asked, []

        def said(path: str, size: int) -> str:
            files.append((path, size))
            return self.codes.get(_file_key(path, size), "")
        report = scan(list(settings.folders), known=self.known(), said_path=said,
                      language=lambda path: self.facts.get("language", path, lambda p: subtitles.language(Path(p))) or "",
                      read_nfo=self._read_nfo if "nfo" in settings.on else lambda _: None,
                      runtime=lambda code: (r18.look_up(code) or {}).get("runtime", 0) if "r18" in settings.on else 0,
                      measure=lambda path: self.facts.get("video", path, lambda p: measure(Path(p))), seen=lambda n: self.job.update(files=n), arriving=self.arriving(),
                      may_open=(lambda path: os.access(path, os.R_OK)) if config.server() else lambda path: True)
        partly = self.arriving()  # a move that began meanwhile
        with self.lock:
            if asked is not self.asked:
                self.scan_wanted = self.again = True
                return
            if any(partly(PurePath(path).as_posix(), size) for path, size in files):
                self.scan_wanted = self.again = True
                return
            if self._moved(files, tuple(report.unreadable)):
                self.scan_wanted = self.again = True
            if report.unreadable:
                self.last_problem = "有檔案或資料夾讀不到"
                self._restore_offline(report, {path for path, _ in files})
            self.result = Result(tuple(report.films), tuple(report.strays), tuple(report.skipped), tuple(report.unreadable[:MOST_UNREADABLE]), f"{datetime.now():%Y-%m-%d %H:%M}", report.locked, tuple(report.denied[:MOST_UNREADABLE]))
            save_json(self.data / "library.json", asdict(self.result), small=True)

    def _restore_offline(self, report: Report, live: set[str]) -> None:
        # Keep only selected paths that could not be scanned, never deletions.
        selected = self._scoped(self.result, self.settings.folders)
        lost = _below(tuple(report.unreadable))

        def away(path: str) -> bool:
            return path not in live and lost(path)

        present = {f.code: f for f in report.films}
        for old in selected.films:
            current = present.get(old.code)
            fresh = list(current.copies) if current else []
            kept = []
            for copy in old.copies:
                missing = {f.path for f in copy.files if away(f.path)}
                if not missing:
                    continue
                if len(missing) < len(copy.files):
                    # A CD in another subfolder went offline. Only join it to the
                    # exact remaining files of this same edition.
                    rest = {(f.path, f.bytes) for f in copy.files if f.path not in missing}
                    match = next((c for c in fresh if {(f.path, f.bytes) for f in c.files} == rest), None)
                    if not match:
                        continue
                    fresh.remove(match)
                kept.append(copy)
            if kept:
                present[old.code] = replace(current or old, copies=tuple(fresh + kept))
        report.films = sorted(present.values(), key=shelf_order)
        report.strays.extend(s for s in selected.strays if away(s.file.path))
        report.skipped.extend(p for p in selected.skipped if away(p))

    def _moved(self, files: list[tuple[str, int]], unreadable: tuple[str, ...] = ()) -> bool:
        """Files the user had said something about lie elsewhere now: their folder moved, or the disk has another letter. What he said goes along when it can
        only be this one: the same name, the same size to the byte, the old place empty, and no second file like it. -> whether anything did."""
        away, lost = _below(unreadable), defaultdict(set)
        for key, code in self.codes.items():
            path = key.rpartition("|")[0]
            lost[_like(key)].add(code if not away(path) and not _there(path) else "")  # "": it still lies where it was
        new: dict[str, list[str]] = defaultdict(list)
        for path, size in files:
            if (like := _file_key(Path(path).name, size)) in lost:
                new[like].append(_file_key(path, size))
        said = {keys[0]: next(iter(lost[like])) for like, keys in new.items() if len(keys) == 1 and len(lost[like]) == 1 and "" not in lost[like] and keys[0] not in self.codes}
        if said:
            codes = {**self.codes, **said}  # the old place keeps it as well: the disk may come back under its old letter
            save_json(self.data / "codes.json", codes)
            self.codes = codes
        return bool(said)

    def known(self) -> Callable[[str], bool] | None:
        """Tells whether there is a film under a code; None when nothing on this computer could tell."""
        return self._known if "r18" in self.settings.on and r18.day() else None

    def _known(self, code: str) -> bool:
        return r18.knows(code) or any(a.get(code) for a in self.answers.values())

    def _read_nfo(self, path: str) -> dict | None:
        return self.facts.get("nfo", path, lambda p: nfo.read(Path(p)))

    def _look(self) -> None:
        """First what is on this computer, then the page, then the web sites for what is still missing, then the page again."""
        with self.lock:
            settings, asked, films, found = self.settings, self.asked, self.result.films, {}
        self.job = {**self.job, "state": "look", "total": len(films), "done": 0}
        away = self.result.unreadable + tuple(root for root in settings.folders if not os.path.isdir(disk_path(root)))
        self.facts.away = _below(away)
        for film in films:
            found[film.code] = self._offline(film)
            self.job["done"] += 1
        self.facts.save()
        self.job = {**self.job, "state": "build"}
        with self.lock:
            if asked is not self.asked:
                return
            self._build(found)
        if self._ask_sites(found):
            self.job = {**self.job, "state": "build"}
            with self.lock:
                if asked is self.asked:
                    self._build(found)

    def _offline(self, film: Film) -> dict[str, dict]:
        """source -> its details; what a web site said earlier counts as well."""
        out, same = {}, []
        if "nfo" in self.settings.on:
            beside = pictures.choose([(p, tuple(size) if (size := self.facts.get("picture", p, lambda p: pictures.size(Path(p)))) else None) for p in film.pictures])
            out["nfo"] = {**((self._read_nfo(film.nfo) if film.nfo else None) or {}), **{kind: _picture_url(film.code, kind, path, self.facts.stamp("picture", path)) for kind, path in beside.items()}}
            self.pictures[film.code] = beside
        if "r18" in self.settings.on:
            out["r18"] = r18.look_up(film.code) or {}
            same = namesakes.apart(r18.editions(film.code)) if out["r18"] else []
        for source, answers in self.answers.items():
            if source in self.settings.on:
                out[source] = answers.get(film.code) or {}
        if len(same) > 1:
            return self._of_one(film, same, out)
        if same:
            out["r18"] = {**out["r18"], "number": same[0][0]["number"]}
        return self._with_number(out)

    def _of_one(self, film: Film, films: list[list[dict]], found: dict[str, dict]) -> dict[str, dict]:
        """Several films have this code: only what is about the right one, with the list of them ("same") for the page."""
        lengths = [(self.facts.get("video", f.path, lambda p: measure(Path(p))) or {}).get("seconds", 0) for f in self._as_chosen(film).files]
        seconds = sum(lengths) if all(lengths) else 0
        beside = found.get("nfo", {})
        on, by = namesakes.pick(films, self.meant.get(film.code, ""), beside, seconds)
        right = {**found, "r18": r18.by_number(films[on][0]["number"]) or {}}
        if by == "user":  # what another source says of the wrong film would stand between
            same = on == namesakes.pick(films, "", beside, seconds)[0]  # he has only said yes: what fits none of them may stay
            fits = [source for source, d in found.items() if namesakes.tells_of(d, films[on]) or same and not any(namesakes.tells_of(d, f) for f in films)]
            right = {source: d if source == "r18" or source in fits else {} for source, d in right.items()}
            if not right["r18"].get("cover") and not right["r18"].get("thumb") and "nfo" in right:
                right["nfo"] = {**{kind: beside[kind] for kind in ("cover", "thumb") if kind in beside}, **right["nfo"]}
        return {**right, "same": {"editions": [e["number"] for e in films[on]], "on": on, "by": by, "seconds": seconds, "films": [namesakes.line(f) for f in films]}}

    @staticmethod
    def _with_number(found: dict[str, dict]) -> dict[str, dict]:
        """A site may give the number of a film that the weekly file does not find by its code."""
        number = next((d["number"] for d in found.values() if d.get("number")), "")
        return {**found, "r18": r18.by_number(number) or {}} if number and found.get("r18") == {} else found

    def _ask_sites(self, found: dict[str, dict[str, dict]], *, force: bool = False) -> bool:
        """Asks for films that still lack something. -> whether there is anything new."""
        todo = [(source, code) for source in self.settings.on if BY_ID[source].online for code in found
                if BY_ID[source].asked(code) and (force or self.answers[source].due(code))]
        silent: dict[str, int] = {}
        news = False
        self.job = {**self.job, "state": "look", "total": len(todo), "done": 0}
        for source, code in todo:
            self.job["done"] += 1
            if self.again or silent.get(source, 0) >= SILENT_LIMIT or found[code].get("same", {}).get("by") == "user" or _complete(self._merged(found[code])):
                continue
            try:
                details = BY_ID[source].look_up(code)
                silent[source] = 0
            except web.Silent:
                silent[source] = silent.get(source, 0) + 1
                self.silent.add((source, code))
                self.last_problem = f"{source} 沒有完整回應"
                news = True
                continue
            self.silent.discard((source, code))
            news = True
            self.answers[source].put(code, details)
            self.answers[source].save(SAVE_EVERY)
            if details:
                found[code] = self._with_number({**found[code], source: details})
        for answers in self.answers.values():
            answers.save()
        return news

    def _merged(self, answers: dict[str, dict]) -> dict:
        merged = titles.merge([(source, answers.get(source) or {}) for source in self.settings.on])
        if same := answers.get("same"):
            merged["same"] = same
        elif number := answers.get("r18", {}).get("number"):
            merged["number"] = number
        return merged

    def _why(self, code: str, weekly_day: str) -> dict:
        reasons = {}
        for site in ALL:
            key = site.id
            if not site.asked(code):
                continue
            if key not in self.settings.on:
                reasons[key] = "off"
            elif key == "r18" and not weekly_day:
                reasons[key] = "unavailable"
            elif (key, code) in self.silent:
                reasons[key] = "silent"
            elif site.online and code not in self.answers[key].kept:
                reasons[key] = "waiting"
            else:
                reasons[key] = "absent"
        return reasons

    def _build(self, found: dict[str, dict[str, dict]]) -> None:
        """found: code -> source -> details. Without any (the program has just begun) the details of the last time count."""
        details = {code: self._merged(answers) for code, answers in found.items()} or load_json(self.data / "cache" / "details.json", {}, dict)
        if found:
            save_json(self.data / "cache" / "details.json", details, small=True)
        films = [self._as_chosen(f) for f in self.result.films]
        self.films = {f.code: f for f in films}
        about = {**self.choices(), "scanned": self.result.when, "skipped": list(self.result.skipped), "unreadable": list(self.result.unreadable), **({"locked": self.result.locked} if self.result.locked else {}), **({"denied": len(self.result.denied)} if self.result.denied else {})}
        if self.result.unreadable:
            away = _below(self.result.unreadable)
            about["offline"] = sum(any(away(f.path) for f in film.files) for film in films)
        self._sources = details
        visible, bound = edits.overlay({code: details.get(code, {}) for code in self.films}, self.edits, self._weekly)
        if bound != self.edits:
            self._save_edits(bound)
        self._shown = page.data(films, visible, list(self.result.strays), about, aliases.groups(self.aliases, self._weekly))
        about["why"] = {code: self._why(code, about["weekly"]) for code in sorted(self.unknown())}
        self.page = _made(self._shown)

    def phone_page(self) -> Page:
        """Made when the first phone asks for it."""
        shown, last = self._shown, self._for_phone
        if not last or last[0] is not shown:
            last = self._for_phone = shown, _made(page.for_phone(shown))
        return last[1]

    def said(self) -> set[str]:
        """The films the user named himself."""
        return {film.code for film in self.films.values()
                if all(self.codes.get(_file_key(f.path, f.bytes)) == film.code for f in (*film.files, *film.others))} if self.codes else set()

    def unknown(self) -> set[str]:
        """Unverified codes also need review when no source is enabled."""
        return {t["code"] for t in (*self._shown["titles"], *self._shown["library_meta"].values()) if not t["found"]}

    def lacking(self, who: int | None, name: str) -> list[dict]:
        """What she made that is not here, as far as the weekly file knows. who: her number in it, when the page has one; of several women with one name nobody can tell which is meant."""
        if "r18" not in self.settings.on:
            return []
        films = {}
        for her in page.names_of({"name": name, **({"id": who} if who is not None else {})}, self._shown, aliases.groups(self.aliases, self._weekly)):
            known = [her["id"]] if "id" in her else r18.people(her["name"])
            if len(known) == 1:
                films.update((f["number"], f) for f in r18.films_with(known[0]))
        return works.lacking(list(films.values()), self.films) if films else []

    def elsewhere(self, code: str, number: str) -> dict:
        """All that is known about one of those."""
        details = r18.by_number(number)
        if not details:
            raise ValueError("找不到這部片的資料")
        return page.elsewhere(code, titles.merge([("r18", details)]), self._shown, aliases.groups(self.aliases, self._weekly))

    def picture(self, code: str, kind: str) -> Path | None:
        """A picture beside the film, as the page asks for it."""
        film = self.films.get(code)
        if not film or "nfo" not in self.settings.on:
            return None
        if code not in self.pictures or (cached := self.pictures.get(code, {}).get(kind)) and cached not in film.pictures:  # the program has just begun: the page of the last time names them
            self._offline(film)
        path = self.pictures.get(code, {}).get(kind)
        return Path(path) if path and path in film.pictures and self.includes(path) else None


def _made(shown: dict) -> Page:
    version = hashlib.sha256(json.dumps(shown, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    body = page.html({**shown, "about": {**shown["about"], "version": version}}).encode()
    return Page(version, body, gzip.compress(body, compresslevel=6, mtime=0))


def _below(roots: tuple[str, ...]) -> Callable[[str], bool]:
    """Tells of a path whether it is one of these or lies in one. For many questions about many roots: it only climbs from the path upwards."""
    known = {os.path.normcase(os.path.abspath(root)) for root in roots}

    def inside(path: str) -> bool:
        at = os.path.normcase(os.path.abspath(path)) if os.path.isabs(path) else ""
        while at and at not in known:
            up = os.path.dirname(at)
            at = up if up != at else ""
        return bool(at)
    return inside


def _inside(path: str, roots: tuple[str, ...]) -> bool:
    return _below(roots)(path)


def _file_key(name: str, size: int | str) -> str:
    """With the whole path, so that a choice applies to exactly one file."""
    return f"{name}|{size}"


def _like(key: str) -> str:
    """The key without the folder."""
    path, _, size = key.rpartition("|")
    return _file_key(Path(path).name, size)


def _there(path: str) -> bool:
    """Older versions kept only the name of a file, which lies nowhere."""
    return os.path.isabs(path) and os.path.lexists(disk_path(path))


def _picture_url(code: str, kind: str, path: str, stamp: str) -> str:
    """With a mark that changes when the picture is another one, or the same file with other content (stamp), as browsers keep pictures."""
    return f"/picture/{code}/{kind}?{hashlib.sha256(f'{path}|{stamp}'.encode()).hexdigest()[:8]}"


def _complete(details: dict) -> bool:
    return all(details.get(key) for key in ("title", "genres")) and bool(details.get("cover") or details.get("thumb")) or bool(details.get("own_tags"))
