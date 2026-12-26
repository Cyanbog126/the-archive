"""Reading and writing this program's own files. Nothing here ever touches a film folder."""
import json
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

_lock = threading.Lock()  # Windows cannot replace a file while another thread reads it
WAITS = (0, .05, .2, .5, 1)  # nor while a virus scanner looks at it


def atomic_write(path: Path, text: str, private: bool = False, now: bool = False) -> None:
    """A reader sees the old file or the new one, never half of it. private: request mode 0600 on POSIX. Windows secrets must already be protected.
    now: it is on the disk when this returns, whatever happens to the computer afterwards."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with _lock:
        if private:
            tmp.touch(0o600)
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            f.write(text)
            if now:
                f.flush()
                os.fsync(f.fileno())
        for wait in WAITS:
            time.sleep(wait)
            try:
                return os.replace(tmp, path)
            except PermissionError:
                if wait == WAITS[-1]:
                    raise


def save_json(path: Path, value: Any, small: bool = False, private: bool = False, now: bool = False) -> None:
    """small: one line per file, for what nobody reads."""
    atomic_write(path, json.dumps(value, ensure_ascii=False, **({"separators": (",", ":")} if small else {"indent": 1})) + "\n", private, now)


def load_json(path: Path, default: Any, kind: type | None = None) -> Any:
    """What the file holds, or `default` when it is missing, damaged or of another kind."""
    try:
        value = _read(path)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as error:
        print(f"[files] cannot read {path.name}: {error}", file=sys.stderr, flush=True)
        return default
    return value if kind is None or isinstance(value, kind) else default


def load_own(path: Path) -> dict:
    """What the user made himself (settings, codes, what he watched). A damaged file is put aside before a new one is written; one that
    cannot be read just now raises OSError, or the next change would replace everything by itself."""
    try:
        value = _read(path)
        if isinstance(value, dict):
            return value
        problem = "not an object"
    except FileNotFoundError:
        return {}
    except ValueError as error:
        problem = str(error)
    aside = path.with_name(f"{path.stem}-damaged-{datetime.now():%Y%m%d-%H%M%S}{path.suffix}")
    with _lock:
        os.replace(path, aside)
    print(f"[files] {path.name} is damaged ({problem}), kept as {aside.name}", file=sys.stderr, flush=True)
    return {}


def _read(path: Path) -> Any:
    with _lock:
        text = path.read_text(encoding="utf-8")
    return json.loads(text)
