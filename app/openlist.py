"""Hands links to OpenList (https://github.com/OpenListTeam/OpenList), a program of its own that downloads them with the service its user has set up there.
Only its web interface is used. The key goes to the address the user typed and nowhere else."""
import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit

SECONDS = 20
MOST_ANSWER = 8 << 20
OK, NO_KEY, NO_RIGHT = 200, 401, 403  # what it says in its answers, which all come as HTTP 200
ADMIN, MAY_DOWNLOAD = 2, 1 << 2  # the role of the owner, and the right in the list of any other account
STATES = ("wait", "run", "done", "stopped", "stopped", "again", "failed", "failed", "again", "again")
UNKNOWN = -1.0
DESCRIPTION_BYTES = 20 << 20  # a magnet first loads the description of its torrent, which is smaller than any film
UNDER_WAY = frozenset(("wait", "run", "again"))
MOST_TASKS = 500  # it keeps the finished ones until its user clears them
FILES_ONLY = frozenset(("SimpleHttp",))  # always there, and takes no links of the kinds in links.py
ED2K_TOOLS = frozenset(("115 Cloud", "115 Open", "Thunder", "ThunderX", "ThunderBrowser"))  # 4.2.10 refuses ed2k for every other tool, PikPak too, which could take it. With Thunder set up it changes over by itself
NO_ED2K = "ed2k protocol is not supported"  # how it says so
AFTERWARDS = "delete_on_upload_succeed"  # its own temporary copy, once the film has arrived
KEY = re.compile(r"[\x21-\x7e]{8,2000}")


class Trouble(ValueError):
    """In words for the user."""


@dataclass(frozen=True)
class Task:
    id: str
    moves: bool  # it brings a finished download to its folder; else it is the download itself
    name: str
    state: str   # wait, run, again (failed, will be tried once more), done, failed, stopped
    part: float  # percent, UNKNOWN while nobody can tell
    error: str
    began: str
    size: int = 0  # bytes, 0 when it does not say


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: object) -> None:
        return None


_open = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Stay()).open  # it stands at home: no proxy


def tidy_address(typed: str) -> str:
    """http://127.0.0.1:5244 out of whatever was typed or copied from the browser. Trouble when it is no address."""
    typed = typed.strip()
    try:
        parts = urlsplit(typed if "://" in typed else f"http://{typed}")
        host, port = parts.hostname, parts.port
    except ValueError:
        host, port = None, None
    if not host or parts.scheme not in ("http", "https") or parts.username or not re.fullmatch(r"[\w.:-]+", host):
        raise Trouble("這不像 OpenList 的網址，例子：http://127.0.0.1:5244")
    host = "127.0.0.1" if host == "localhost" else f"[{host}]" if ":" in host else host  # Windows looks for localhost in the wrong place first
    return f"{parts.scheme}://{host}{f':{port}' if port else ''}{parts.path.partition('/@')[0].rstrip('/')}"


@dataclass(frozen=True)
class OpenList:
    address: str
    key: str

    def _ask(self, path: str, wish: dict | None = None) -> Any:
        """Trouble when it cannot be reached or says no."""
        if not KEY.fullmatch(self.key):
            raise Trouble("這不像 OpenList 的令牌，請重新複製")
        request = urllib.request.Request(self.address + path, None if wish is None else json.dumps(wish).encode(), {"Content-Type": "application/json"})
        request.add_unredirected_header("Authorization", self.key)
        try:
            with _open(request, timeout=SECONDS) as answer:
                body = answer.read(MOST_ANSWER)
        except urllib.error.HTTPError as error:
            raise Trouble(f"{self.address} 有回應，但不像 OpenList（{error.code}）") from error
        except (OSError, http.client.HTTPException) as error:
            raise Trouble(f"連不上 {self.address}，OpenList 是不是沒開？") from error
        try:
            said = json.loads(body)
            code, message, data = said["code"], str(said.get("message") or "").replace(self.key, "…"), said.get("data")
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise Trouble(f"{self.address} 有回應，但不像 OpenList") from error
        if code == OK:
            return data
        raise Trouble({NO_KEY: "OpenList 不認得這個令牌，請重新複製", NO_RIGHT: f"OpenList 說沒有權限：{message[:200]}"}.get(code, f"OpenList 說：{message[:300]}"))

    def check(self) -> None:
        """Trouble when this key cannot hand links over."""
        me = self._ask("/api/me")
        role, rights = (me.get("role"), me.get("permission")) if isinstance(me, dict) else (None, None)
        if isinstance(role, int) and isinstance(rights, int) and role != ADMIN and not rights & MAY_DOWNLOAD:
            raise Trouble("這個令牌的帳號在 OpenList 裡沒有離線下載的權限")

    def tools(self, folder: str = "") -> list[str]:
        """What it can download with, for this folder."""
        return [t for t in self._ask(f"/api/public/offline_download_tools?path={quote(folder or '/')}") or [] if isinstance(t, str) and t not in FILES_ONLY]

    def folders(self, at: str) -> list[str]:
        return [f["name"] for f in self._ask("/api/fs/dirs", {"path": at or "/"}) or [] if isinstance(f, dict) and isinstance(f.get("name"), str)]

    def add(self, link: str, folder: str, tool: str) -> None:
        try:
            self._ask("/api/fs/add_offline_download", {"urls": [link], "path": folder, "tool": tool, "delete_policy": AFTERWARDS})
        except Trouble as trouble:
            if NO_ED2K not in str(trouble):
                raise
            raise Trouble(f"OpenList 目前不能用 {tool} 載 ed2k，請改貼磁力連結，或改用 115、迅雷") from trouble

    def tasks(self) -> list[Task]:
        """The downloads and the moves that follow them, those under way first, then the latest. It answers in any order."""
        found = [_task({**row, "error": str(row.get("error") or "").replace(self.key, "…")}, kind.endswith("transfer")) for when in ("undone", "done") for kind in ("offline_download", "offline_download_transfer")
                 for row in self._ask(f"/api/task/{kind}/{when}") or [] if isinstance(row, dict)]
        found.sort(key=lambda t: (t.state in UNDER_WAY, t.began, t.id), reverse=True)
        return found[:MOST_TASKS]


def _task(row: dict, moves: bool) -> Task:
    number, part = row.get("state"), row.get("progress")
    state = STATES[number] if isinstance(number, int) and 0 <= number < len(STATES) else "run"
    part = min(100.0, max(0.0, float(part))) if isinstance(part, (int, float)) else 0.0
    if state == "run" and part == 100 and (row.get("total_bytes") or 0) < DESCRIPTION_BYTES:  # all of the description, or nothing of nothing
        part = UNKNOWN
    return Task(str(row.get("id") or ""), moves, str(row.get("name") or ""), state, part, str(row.get("error") or "")[:300], str(row.get("start_time") or ""), row["total_bytes"] if isinstance(row.get("total_bytes"), int) else 0)
