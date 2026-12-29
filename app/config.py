"""What the user has chosen, and where this program keeps its own files."""
import os
from dataclasses import dataclass, replace
from pathlib import Path

from .diskpaths import disk_path
from .files import load_own, save_json

VERSION = "2026.12.29-1"  # the day it was made, as the settings page shows it
NAME = "The ArchiVe"  # shown at the top of the page
PORT = 8770
ROOT = Path(__file__).resolve().parent.parent


def server() -> bool:
    """Whether it runs on a NAS or another computer without a screen, in Docker: its page is opened from other computers, after a password (remote.py)."""
    return os.environ.get("SHELF_SERVER") == "1"


def says(text: str) -> str:
    """Words that send somebody to the computer. On a NAS that is the page behind the password, wherever he opens it."""
    return text.replace("電腦", "管理頁") if server() else text


def account() -> int:
    """The number of the account it runs as. Windows has none; only the tests ask there."""
    return os.getuid() if hasattr(os, "getuid") else 0


def no_right(what: str) -> str:
    """The commonest thing that goes wrong on a NAS: the account in the settings of the container may not read the films."""
    return f"沒有權限讀{what}。請在 NAS 上讓編號 {account()} 的帳號（Docker 設定檔裡的 user）可以讀取影片資料夾和裡面的檔案"


def no_right_to_change(what: str) -> str:
    return f"沒有權限改{what}。請在 NAS 上讓編號 {account()} 的帳號（Docker 設定檔裡的 user）可以修改影片資料夾和裡面的檔案"


def no_right_to_keep() -> str:
    return f"存不進去：編號 {account()} 的帳號（Docker 設定檔裡的 user）沒有權限寫入 data 資料夾"


def data_folder() -> Path:
    """Everything this program writes. SHELF_DATA puts it somewhere else."""
    return Path(os.environ.get("SHELF_DATA") or ROOT / "data")


@dataclass(frozen=True)
class Settings:
    folders: tuple[str, ...] = ()
    sources: tuple[str, ...] = ()  # ids in the order they are believed
    on: tuple[str, ...] = ()       # those that are asked
    outing: bool = False           # 外出模式 goes on by itself when a page is left, on the phones too


def _folders(names: tuple[str, ...] | None) -> tuple[str, ...] | None:
    """Each once, written in one way: Windows does not tell D:\\Films\\ from d:\\films."""
    if names is None:
        return None
    once: dict[str, str] = {}
    for name in names:
        once.setdefault(os.path.normcase(os.path.normpath(name)), str(Path(name)))
    return tuple(once.values())


def _names(value: object) -> tuple[str, ...] | None:
    return tuple(dict.fromkeys(value)) if isinstance(value, list) and all(isinstance(v, str) for v in value) else None


def _one(now: Settings, wish: dict) -> dict:
    """The page asks for one thing at a time, {"folder_add": path}, {"folder_remove": path}, {"switch": {source: on}} or {"move": [source, 1 or -1]}, and never
    sends a list: a page that was left open would bring back what was taken away since. -> wish with the lists as they are to be"""
    add, remove, switch, move = (wish.get(key) for key in ("folder_add", "folder_remove", "switch", "move"))
    out = dict(wish)
    if add is not None or remove is not None:
        if not all(isinstance(path, str | None) for path in (add, remove)):
            raise ValueError("設定的內容不對")
        out["folders"] = [f for f in now.folders if f != remove] + ([add] if add else [])
    if switch is not None:
        if not isinstance(switch, dict) or not all(isinstance(on, bool) for on in switch.values()):
            raise ValueError("設定的內容不對")
        out["on"] = [s for s in now.on if s not in switch] + [s for s, on in switch.items() if on]
    if move is not None:
        if not isinstance(move, list) or len(move) != 2 or move[0] not in now.sources or move[1] not in (1, -1):
            raise ValueError("設定的內容不對")
        order = list(now.sources)
        at = order.index(move[0])
        order.insert(max(0, at + move[1]), order.pop(at))
        out["sources"] = order
    if switch and not set(switch) <= set(now.sources):
        raise ValueError("設定的內容不對")
    return out


def changed(now: Settings, wish: dict, known: tuple[str, ...]) -> Settings:
    """now with what the page asks for. ValueError with words for the user when that makes no sense."""
    wish = _one(now, wish)
    folders, sources, on = (_names(wish.get(key)) if key in wish else getattr(now, key) for key in ("folders", "sources", "on"))
    outing = wish.get("outing", now.outing)
    if None in (folders, sources, on) or not {*sources, *on} <= set(known) or not isinstance(outing, bool):
        raise ValueError("設定的內容不對")
    folders = _folders(folders)
    for folder in folders:
        if folder not in now.folders and not (os.path.isabs(folder) and os.path.isdir(disk_path(folder))):
            raise ValueError(f"找不到這個資料夾：{folder}")
    return Settings(folders, sources, on, outing)


def load(path: Path, known: tuple[str, ...], default_on: tuple[str, ...]) -> Settings:
    """known: every source there is. One the file has never heard of comes last, on if it is on for a newcomer."""
    kept = load_own(path)
    folders, sources, on = (_names(kept.get(key)) or () for key in ("folders", "sources", "on"))
    new = tuple(s for s in known if s not in sources)
    return Settings(_folders(folders), tuple(s for s in sources if s in known) + new, tuple(s for s in on if s in known) + tuple(s for s in new if s in default_on), kept.get("outing") is True)


def save(path: Path, settings: Settings) -> None:
    save_json(path, {"folders": list(settings.folders), "sources": list(settings.sources), "on": list(settings.on), "outing": settings.outing})


def with_order(settings: Settings) -> Settings:
    """`on` in the order of `sources`."""
    return replace(settings, on=tuple(s for s in settings.sources if s in settings.on))
