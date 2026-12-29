"""Answers worth keeping: what a small file beside a film says, and what a source said about a code."""
import os
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .diskpaths import disk_path
from .files import load_json, save_json

ASK_AGAIN_DAYS = 7  # a source that did not know a film may know it later
KINDS = ("nfo", "language", "picture", "video")  # what FileFacts is asked for


class FileFacts:
    """What was read out of a file, for as long as its size and date stay the same: thousands of small files on a slow disk are read only once."""

    def __init__(self, path: Path) -> None:
        self.path, self.kept, self.used, self.news = path, load_json(path, {}, dict), {}, False
        self.away: Callable[[str], bool] = lambda path: False  # whether a file lies on a disk that is not there just now: what was read out of it still holds

    def get(self, kind: str, path: str, read: Callable[[str], Any]) -> Any:
        try:
            st = os.stat(disk_path(path))
        except OSError:
            return old[2] if isinstance(old := self.kept.get(f"{kind}:{path}"), list) and len(old) == 3 and self.away(path) else None
        key, stamp = f"{kind}:{path}", [st.st_size, st.st_mtime_ns]
        old = self.used.get(key) or self.kept.get(key)
        # An NFO cached before series were read needs one fresh read when the disk is back.
        current = isinstance(old, list) and len(old) == 3 and old[:2] == stamp
        if not current or (kind == "nfo" and isinstance(old[2], dict) and "code" in old[2] and "series" not in old[2]):
            found = read(path)
            if not found and not os.access(disk_path(path), os.R_OK):
                return found  # when it gets the right to read it, neither size nor date will tell
            old, self.news = [*stamp, found], True
        self.used[key] = old
        return old[2]

    def stamp(self, kind: str, path: str) -> str:
        """Size and date the file had when it was read, without another look at the disk; "" when it never was."""
        old = self.used.get(f"{kind}:{path}") or self.kept.get(f"{kind}:{path}")
        return f"{old[0]}:{old[1]}" if isinstance(old, list) and len(old) == 3 else ""

    def renamed(self, old: str, new: str) -> None:
        """A file that only has another name need not be read again."""
        for kind in KINDS:
            if fact := self.kept.pop(f"{kind}:{old}", None):
                self.kept[f"{kind}:{new}"], self.news = fact, True

    def save(self) -> None:
        """Files that are gone are forgotten, but not those of a disk that is only away."""
        self.used = {**{key: fact for key, fact in self.kept.items() if key not in self.used and self.away(key.partition(":")[2])}, **self.used}
        if self.news or self.used.keys() != self.kept.keys():
            save_json(self.path, self.used, small=True)
        self.kept, self.used, self.news = self.used, {}, False


class Answers:
    """What one source said: {code: {"day": when, "details": {...} or None when it does not know the film}}."""

    def __init__(self, path: Path) -> None:
        self.path, self.kept, self.unsaved = path, load_json(path, {}, dict), 0

    def get(self, code: str) -> dict | None:
        """The details, or None."""
        return (self.kept.get(code) or {}).get("details")

    def due(self, code: str) -> bool:
        old = self.kept.get(code)
        return not old or not old.get("details") and old.get("day", "") < (date.today() - timedelta(days=ASK_AGAIN_DAYS)).isoformat()

    def put(self, code: str, details: dict | None) -> None:
        self.kept[code] = {"day": date.today().isoformat(), "details": details}
        self.unsaved += 1

    def save(self, every: int = 1) -> None:
        if self.unsaved >= every:
            save_json(self.path, self.kept, small=True)
            self.unsaved = 0
