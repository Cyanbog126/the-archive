"""How far each film was watched, its stars and the moments somebody marked: data/watch.json."""
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path

from .files import load_own, save_json

MOST_MARKS = 200
MOST_PARTS = 99
MOST_SECONDS = 86400
WATCHED_SHARE = 0.9
NOTE = re.compile(r"[^\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]{0,100}")
MARK_ID = re.compile(r"[0-9a-f]{6,16}")


def _seconds(value: object) -> bool:
    return type(value) in (int, float) and 0 <= value <= MOST_SECONDS  # neither NaN nor infinity passes


def _part(value: object) -> bool:
    return type(value) is int and 1 <= value <= MOST_PARTS


def valid(wish: dict) -> bool:
    action, value = wish.get("action"), wish.get("value")
    if action == "progress":
        return wish.get("parts") == 1 and _seconds(wish.get("pos")) and _seconds(wish.get("dur"))
    if action == "part-progress":
        return _part(wish.get("part")) and _part(wish.get("parts")) and wish["part"] <= wish["parts"] and _seconds(wish.get("pos")) and _seconds(wish.get("dur"))
    if action == "watched":
        return isinstance(value, bool)
    if action == "rating":
        return type(value) is int and 0 <= value <= 5
    if action in ("mark", "part-mark"):
        note = wish.get("note", "")
        return _part(wish.get("part", 1 if action == "mark" else None)) and _seconds(wish.get("t")) and wish.get("kind") in ("highlight", "issue") \
            and isinstance(note, str) and NOTE.fullmatch(note) is not None
    if action == "unmark":
        return isinstance(wish.get("id"), str) and MARK_ID.fullmatch(wish["id"]) is not None
    return False


class Watch:
    def __init__(self, path: Path) -> None:
        self.path, self.lock = path, threading.Lock()

    def all(self) -> dict:
        return load_own(self.path)

    def apply(self, code: str, wish: dict) -> dict | None:
        """Writes one valid change -> the entry of the film; None when it has too many marks."""
        with self.lock:
            kept = self.all()
            now = datetime.now().astimezone().isoformat(timespec="seconds")
            entry = kept.setdefault(code, {"pos": 0, "dur": 0, "updated": now, "watched": False, "rating": 0, "marks": []})
            action = wish["action"]
            if action in ("progress", "part-progress"):
                entry.update(pos=wish["pos"], dur=wish["dur"], updated=now)
                if action == "part-progress":
                    entry["part"] = wish["part"]
                else:
                    entry.pop("part", None)
                last = action == "progress" or wish["part"] == wish["parts"]
                entry["watched"] = entry["watched"] or bool(last and wish["dur"] and wish["pos"] >= WATCHED_SHARE * wish["dur"])
            elif action in ("watched", "rating"):
                entry[action] = wish["value"]
            elif action == "unmark":  # safe to repeat after an answer that got lost
                entry["marks"] = [m for m in entry["marks"] if m["id"] != wish["id"]]
            elif len(entry["marks"]) >= MOST_MARKS:
                return None
            else:
                entry["marks"].append({"id": secrets.token_hex(6), "t": wish["t"], "kind": wish["kind"], "at": now, **{k: wish[k] for k in ("part", "note") if k in wish}})
            save_json(self.path, kept)
            return entry
