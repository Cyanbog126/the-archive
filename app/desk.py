"""The page on the computer itself: the only one that may change settings, say what a file is, rename films, open folders and let phones in. It answers at
http://127.0.0.1:<port>/ alone."""
from pathlib import Path

from . import folders, update
from .diskpaths import disk_path
from .downloads import Downloads
from .library import Library, Page
from .phones import Door
from .rename import Renames
from .server import GONE, Act, Handler, Refused, Server, listen, text_of
from .watch import Watch


class Desk(Handler):
    door: Door
    renames: Renames
    keeps_pictures = True  # films in a NAS: a window of spines is some hundred files, and each time they came anew

    def hosts(self) -> tuple[str, ...]:
        return tuple(f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost"))

    def shown(self) -> Page:
        return self.library.page

    def status(self) -> dict:
        return self.library.status()

    def seen_as(self) -> str:
        """The address this computer was called by, where that says more than the computer itself knows (remote.py)."""
        return ""

    def _get(self) -> None:
        if self.path == "/api/phones":
            return self._json(self.door.status(self.seen_as()))
        if self.path == "/api/component":
            return self._json(self.streams.component.state())
        if self.path == "/api/openlist":
            return self._json(self.downloads.settings())
        if self.path == "/api/rename":
            return self._json(self.renames.state())
        super()._get()

    def acts(self) -> dict[str, Act]:
        return {**super().acts(), "/api/scan": self._scan, "/api/settings": self.library.change, "/api/folders": self._folders, "/api/folders/ask": lambda wish: folders.choose(), "/api/code": self._code, "/api/open": self._open,
                "/api/weekly": self._weekly, "/api/phones": self._phones, "/api/openlist": self._openlist, "/api/openlist/folders": self._openlist_folders,
                "/api/rename": self._rename, "/api/copy": self._copy, "/api/film": self._mean, "/api/edit": self._edit, "/api/alias": self._alias,
                "/api/component": self._component, "/api/update": self._update, "/api/retry": self._retry, "/api/support": lambda wish: {"text": self.library.support()}}

    def _component(self, wish: dict) -> dict:
        """What phones need for MKV: {"act": "fetch"} or "remove"."""
        act = text_of(wish, "act")
        if act == "fetch":
            self.streams.component.fetch()
        elif act == "remove":
            self.streams.stop()
            self.streams.component.remove()
        else:
            raise Refused(400, "內容不對")
        return self.streams.component.state()

    def _update(self, wish: dict) -> dict:
        try:
            return update.request(text_of(wish, "act"), text_of(wish, "version"))
        except ValueError:
            self.library.last_problem = "更新未完成"
            raise

    def _retry(self, wish: dict) -> dict:
        self.library.retry(text_of(wish, "code"))
        return {"ok": True}

    def _scan(self, wish: dict) -> dict:
        self.library.start()
        return {"ok": True}

    def _weekly(self, wish: dict) -> dict:
        self.library.fetch_weekly()
        return {"ok": True}

    def _folders(self, wish: dict) -> dict:
        return folders.inside(text_of(wish, "at"))

    def _code(self, wish: dict) -> dict:
        said = text_of(wish, "code")
        warnings = []
        code = self.library.name_files(said, path=text_of(wish, "path"), film=text_of(wish, "film"), warnings=warnings)
        if said and not code:
            raise ValueError(f"「{said}」看起來不是番號")
        self.library.start()
        return {"code": code, "warning": warnings[0]} if warnings else {"code": code}

    def _edit(self, wish: dict) -> dict:
        code = text_of(wish, "code")
        if wish.keys() == {"code"}:
            return self.library.editing(code)
        if wish.keys() - {"code", "changes", "number"}:
            raise ValueError("修改資料的欄位有誤")
        number = text_of(wish, "number") if "number" in wish else None
        return {"busy": self.library.edit(code, wish.get("changes"), number)}

    def _alias(self, wish: dict) -> dict:
        """{"act": "join" | "part" | "lead", "who": {"name", "id"?}, "other": {"name", "id"?}}"""
        return {"busy": self.library.alias(text_of(wish, "act"), wish.get("who"), wish.get("other"))}

    def _open(self, wish: dict) -> dict:
        film, which = self._film(text_of(wish, "code")), text_of(wish, "copy")
        path = next((Path(c.files[0].path) for c in film.copies if which in ("", c.files[0].path)), None)
        if not path:
            raise ValueError("找不到這個版本，請重新掃描")
        if not disk_path(path).exists():
            raise Refused(404, GONE)
        folders.show(path, play=wish.get("file") is True)
        return {"ok": True}

    def _copy(self, wish: dict) -> dict:
        """The copy that begins with the file "copy" plays from now on."""
        row = self.library.choose(text_of(wish, "code"), text_of(wish, "copy"))
        return {"row": row, "version": self.library.page.version}

    def _mean(self, wish: dict) -> dict:
        """The film with this "number" is meant by the code, "" when the program shall decide."""
        return {"busy": self.library.mean(text_of(wish, "code"), text_of(wish, "number"))}

    def _rename(self, wish: dict) -> dict:
        """{"act": "do", "ids": [...]} gives the ticked films of the list their new names, {"act": "undo", "id": ...} takes the last time back."""
        act, ids = text_of(wish, "act"), wish.get("ids")
        self.streams.stop()  # Windows renames no file that is being read; a phone goes on by itself
        if act == "undo":
            self.renames.undo(text_of(wish, "id"))
        elif act == "do" and isinstance(ids, list) and all(isinstance(i, str) for i in ids):
            self.renames.start(ids)
        else:
            raise Refused(400, "內容不對")
        return {"ok": True}

    def _phones(self, wish: dict) -> dict:
        """{"act": "connect"} opens the door and makes a new code, "shut" closes it, "forget" turns the phone with this "id" away."""
        act = {"connect": self.door.connect, "cancel": self.door.cancel, "shut": self.door.shut, "forget": lambda: self.door.forget(text_of(wish, "id"))}.get(text_of(wish, "act"))
        if not act:
            raise Refused(400, "內容不對")
        act()
        return self.door.status(self.seen_as())

    def _openlist(self, wish: dict) -> dict:
        """{"act": "connect"} with "address" and "key", "choose" with "tool" or "folder", "forget"."""
        said = {key: text_of(wish, key) for key in ("address", "key", "tool", "folder") if key in wish}
        act = {"connect": lambda: self.downloads.connect(said.get("address", ""), said.get("key", "")),
               "choose": lambda: self.downloads.choose(said.get("tool"), said.get("folder")), "forget": self.downloads.forget}.get(text_of(wish, "act"))
        if not act:
            raise Refused(400, "內容不對")
        act()
        return self.downloads.settings()

    def _openlist_folders(self, wish: dict) -> dict:
        return self.downloads.folders(text_of(wish, "at"))


def serve(library: Library, watch: Watch, downloads: Downloads, door: Door, port: int) -> Server:
    """port 0: any free one."""
    return listen("127.0.0.1", port, Desk, library=library, watch=watch, downloads=downloads, streams=door and door.streams, door=door, renames=Renames(library))
