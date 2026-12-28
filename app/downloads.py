"""The window for links: which OpenList they go to, what was handed over, and how far it is. When something has arrived, the library looks through its folders."""
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path, PurePosixPath

from . import credentials, links, names
from .config import says
from .diskpaths import disk_path
from .files import load_own, save_json
from .library import Library
from .openlist import ED2K_TOOLS, UNDER_WAY, OpenList, Task, Trouble, tidy_address
from .scan import VIDEOS

MOST_SENT = 5000
MOST_ROWS = 60
FRESH_SECONDS = 2     # several pages may ask at once
WATCH_SECONDS = 60
CLOCKS_APART = 3600  # OpenList may run on another machine
QUIET_LOOKS = 3       # so often nothing under way: between a download and its move there is a gap
DOWNLOAD = re.compile(r"download (.+) to \((.*)\)", re.S)  # how OpenList calls its tasks
MOVE = re.compile(r"(?:transfer|upload) \[.*?\]\((.*)\) to \[(.*?)\]\((.*)\)", re.S)


@dataclass(frozen=True)
class Setup:
    address: str = ""
    key: str = ""
    tool: str = ""
    folder: str = ""  # a path in OpenList

    @property
    def ready(self) -> bool:
        return all((self.address, self.key, self.tool, self.folder))


@dataclass(frozen=True)
class Row:
    """A task of OpenList that has to do with this program: one of our downloads, or a file on its way into the folder."""
    id: str
    code: str
    name: str
    moves: bool
    state: str
    part: int
    error: str
    what: str          # the key of the link, or the end of the path the file will have
    film: bool = True  # a picture or text that came along gets no line in the window


class Downloads:
    def __init__(self, library: Library) -> None:
        self.library = library
        self.setup_path, self.sent_path = library.data / "openlist.json", library.data / "links.json"
        kept = load_own(self.setup_path)
        self.key_error = ""
        try:
            if credentials.WINDOWS and isinstance(kept.get("key"), str) and kept["key"] and "protected" not in kept:
                save_json(self.setup_path, credentials.stored(kept), private=True)
            kept = credentials.opened(kept)
        except (OSError, ValueError):
            kept = {**kept, "key": ""}
            self.key_error = "無法讀取或保護舊令牌，請重新連接 OpenList。若舊檔曾共用，請先更換令牌。"
        self.setup = Setup(**{k: v for k, v in kept.items() if k in Setup.__dataclass_fields__ and isinstance(v, str)})
        rows = load_own(self.sent_path).get("sent")
        self.sent: dict[str, dict] = {r["key"]: r for r in rows or () if isinstance(r, dict) and isinstance(r.get("key"), str)}
        self._lock, self._looking = threading.Lock(), threading.Lock()
        self._looked: tuple[float, list[Row]] = (0.0, [])
        self._done: set[tuple[bool, str]] = set()
        self._going: dict[str, Row] = {}
        self._partly: dict[str, int] = {}  # the ends of the paths of films that are not whole -> how large they will be, 0 while they are still on their way
        self._watcher: threading.Thread | None = None
        library.arriving = self._arriving

    @property
    def ready(self) -> bool:
        return self.setup.ready

    def _there(self) -> OpenList:
        return OpenList(self.setup.address, self.setup.key)

    # --- the settings, which only the computer sees ---
    def settings(self) -> dict:
        """Without the key: nobody needs to read it again."""
        now, tools, error = self.setup, [], self.key_error
        if now.key:
            try:
                tools = self._there().tools(now.folder)
            except Trouble as trouble:
                error = str(trouble)
        return {"address": now.address, "connected": bool(now.key), "tool": now.tool, "folder": now.folder, "tools": tools, "error": error, "ready": now.ready}

    def _keep(self, setup: Setup) -> None:
        with self._looking:
            save_json(self.setup_path, credentials.stored(asdict(setup)), private=True)
            if setup != self.setup:
                self._going, self._partly, self._looked, self._done = {}, {}, (0.0, []), set()
            self.setup, self.key_error = setup, ""

    def connect(self, address: str, key: str) -> None:
        """Trouble, and nothing changes, when it does not work."""
        there = OpenList(tidy_address(address), key.strip())
        there.check()
        tools, same = there.tools(), there.address == self.setup.address
        tool = self.setup.tool if same and self.setup.tool in tools else tools[0] if len(tools) == 1 else ""
        self._keep(Setup(there.address, there.key, tool, self.setup.folder if same else ""))

    def choose(self, tool: str | None = None, folder: str | None = None) -> None:
        if folder is not None:
            self._there().folders(folder)  # Trouble when there is none
            self._keep(replace(self.setup, folder=folder))
        if tool is not None:
            if tool not in self._there().tools(self.setup.folder):
                raise Trouble("OpenList 現在沒有這個下載工具")
            self._keep(replace(self.setup, tool=tool))

    def folders(self, at: str) -> dict:
        """In the form of folders.inside."""
        here = "/" + at.strip("/") if at.strip("/") else ""
        found = sorted(self._there().folders(here), key=str.lower)
        return {"at": here, "up": "" if here.count("/") < 2 else here.rpartition("/")[0], "folders": [{"name": n, "path": f"{here}/{n}"} for n in found]}

    def forget(self) -> None:
        self._keep(Setup())

    # --- the window ---
    def read(self, text: str) -> dict:
        """The links in the text, with what we know about each. Of a long list those that are new come first; "more": how many of these are left out."""
        rows, every = [], links.found(text, self.library.known(), links.MOST_READ)

        def known(link: links.Link) -> bool:  # there is a reason not to send it, so it may not stand in the way of the others
            code = link.code or self.sent.get(link.key, {}).get("code", "")
            return link.key in self.sent or code in self.library.films or bool(self._doubt(link.link))
        if len(every) > links.MOST_LINKS:
            every.sort(key=known)
        for link in every[:links.MOST_LINKS]:
            before = self.sent.get(link.key, {})  # a bare number says nothing, but last time it may have had a name
            link = replace(link, name=link.name or before.get("name", ""), code=link.code or before.get("code", ""))
            rows.append({**asdict(link), "have": link.code in self.library.films, "sent": before.get("at", ""), "doubt": self._doubt(link.link)})
        return {"links": rows, "more": sum(not known(link) for link in every[links.MOST_LINKS:])}

    def _doubt(self, link: str) -> str:
        """Why OpenList will probably not take it, "" when nothing is known against it. He may send it all the same."""
        tool = self.setup.tool
        return f"OpenList 不讓 {tool} 載 ed2k：會拒收，或改用你在它那裡設定過的迅雷。有磁力連結就改貼磁力連結" if link.startswith("ed2k:") and tool and tool not in ED2K_TOOLS else ""

    def hand_over(self, text: str, name: str = "", code: str = "") -> str:
        """One link; name and code are what stood beside it. Trouble when OpenList does not take it."""
        if not self.ready:
            raise Trouble(says("還沒接上 OpenList，請先到電腦的「設定」弄好"))
        found = links.found(text, self.library.known())
        if len(found) != 1:
            raise Trouble("這不是一條完整的連結")
        link = found[0]
        setup = self.setup
        OpenList(setup.address, setup.key).add(link.link, setup.folder, setup.tool)
        warning = ""
        kept = {"key": link.key, "name": link.name or links.tidy(name), "code": link.code or names.typed(code), "at": f"{datetime.now():%Y-%m-%d}"}
        with self._lock:
            rows = [r for r in self.sent.values() if r["key"] != link.key] + [kept]
            self.sent = {r["key"]: r for r in rows[-MOST_SENT:]}
            try:
                save_json(self.sent_path, {"sent": list(self.sent.values())})
            except OSError:
                warning = "已送出，但紀錄寫入失敗，請勿重送。"
        self._looked = (0.0, [])
        try:
            self.watch()
        except RuntimeError:
            warning += "已送出，請到 OpenList 確認進度。"
        return warning

    def state(self) -> dict:
        if not self.ready:
            return {"on": False, "rows": [], "error": ""}
        try:
            rows, error = [asdict(r) for r in _one_line_each(self._look())], ""
            if self._going:
                self.watch()  # it may have given up while OpenList was closed
        except Trouble as trouble:
            rows, error = [], str(trouble)
        return {"on": True, "tool": self.setup.tool, "folder": self.setup.folder, "rows": rows[:MOST_ROWS], "error": error}

    # --- what OpenList is doing ---
    def _row(self, task: Task) -> Row | None:
        """None for a task that is none of our business."""
        about = {"id": task.id, "moves": task.moves, "state": task.state, "part": round(task.part), "error": task.error if task.state in ("failed", "again") else ""}
        if not task.moves:
            said, sent = DOWNLOAD.fullmatch(task.name), self.sent
            ours = next((sent[link.key] for link in links.found(said[1]) if link.key in sent), None) if said else None
            return Row(code=ours.get("code") or "", name=ours.get("name") or ours["key"], what=ours["key"], **about) if ours else None
        said = MOVE.fullmatch(task.name)
        if not said or not _within(self.setup.folder, said[2], said[3]):
            return None
        path = PurePosixPath(said[1].replace("\\", "/"))  # what comes from a program on Windows has a path of Windows
        film = path.suffix.lower() in VIDEOS
        name = names.read_path(path, self.library.known()) if film else None
        return Row(code=name.code if name and name.sure else "", name=path.name, film=film, what=str(PurePosixPath("/", said[3].strip("/"), path.name)), **about)

    def _look(self) -> list[Row]:
        """Asks OpenList. When something has arrived since the last time, the library looks too."""
        with self._looking:
            if not self.ready:
                return []
            when, rows = self._looked
            if when and time.monotonic() - when < FRESH_SECONDS:
                return rows
            pairs = [(row, (task.size, _seconds(task.began))) for task in self._there().tasks() if (row := self._row(task))]
            rows, moves = [row for row, _ in pairs], {}
            done = {(r.moves, r.id) for r in rows if r.state == "done"}
            for row, size in pairs:  # what runs comes first, then the latest; what ends between the two questions stands in both answers
                if row.moves and not (row.state in UNDER_WAY and (True, row.id) in done):
                    moves.setdefault(row.what, (row.state, size))
            arrived = bool(done - self._done)
            self._done = done
            self._going = {r.id: r for r in rows if r.state in UNDER_WAY and (r.moves, r.id) not in done}
            self._partly = {what: (0, 0.0) if state in UNDER_WAY else half for what, (state, half) in moves.items() if state in UNDER_WAY or state in ("failed", "stopped") and half[0]}
            self._looked = (time.monotonic(), rows)
        if arrived:
            self.library.start()
        return rows

    def _arriving(self) -> Callable[[str, int], bool]:
        """Asks anew, as a move may just have begun. -> whether this file (path with /, bytes) is only partly there: it is on its way, or its move failed and it is
        smaller than it should be. A failed move stays in the list of OpenList for ever, and only the end of the path is known: a film of the same name that was
        there before the move began, in whatever folder, is not what it left behind."""
        if self.ready:
            self._looked = (0.0, [])
            try:
                self._look()
            except Trouble:
                pass  # what was known last still holds
        partly = dict(self._partly)
        ends = tuple(partly)
        return lambda path, size: path.endswith(ends) and any(path.endswith(end) and (not whole or size < whole and _written(path) > began - CLOCKS_APART) for end, (whole, began) in partly.items())

    def watch(self) -> None:
        """Goes on looking when nobody has the page open, until everything has arrived."""
        with self._lock:
            if not self.ready or self._watcher and self._watcher.is_alive():
                return
            self._watcher = threading.Thread(target=self._keep_looking, name="links", daemon=True)
            self._watcher.start()

    def _keep_looking(self) -> None:
        quiet, told = 0, ""
        while quiet < QUIET_LOOKS and self.ready:
            time.sleep(WATCH_SECONDS)
            try:
                self._look()
                quiet = 0 if self._going else quiet + 1
            except Trouble as trouble:  # it was closed: the page says so when somebody looks
                if str(trouble) != told:
                    print(f"[links] {trouble}", file=sys.stderr, flush=True)
                quiet, told = quiet + 1, str(trouble)


def _seconds(when: str) -> float:
    """What OpenList says about a time, 0 when it says nothing: then every file is younger."""
    try:
        return datetime.fromisoformat(when).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def _written(path: str) -> float:
    try:
        return os.stat(disk_path(str(Path(path)))).st_mtime
    except OSError:
        return float("inf")  # nobody knows: as if it were new


def _one_line_each(rows: list[Row]) -> list[Row]:
    """An older try of the same thing is left out, and a download that is done as soon as its film moves."""
    latest: dict[str, Row] = {}
    for row in rows:  # what runs comes first, then the latest
        latest.setdefault(row.what, row)
    moving = {r.code for r in latest.values() if r.moves and r.film and r.code}
    return [r for r in latest.values() if r.film and (r.moves or r.state != "done" or r.code not in moving)]


def _within(folder: str, mount: str, path: str) -> bool:
    whole = PurePosixPath("/", mount.strip("/"), path.strip("/"))
    return whole.is_relative_to(PurePosixPath("/", folder.strip("/")))
