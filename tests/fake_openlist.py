"""Stands in for OpenList 4: the same addresses, the same way of answering (always HTTP 200, the truth is in "code"). It downloads nothing."""
import json
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote, urlsplit

from app.server import Server

KEY = "openlist-0123456789abcdef"
VISITOR = "a-key-without-the-right-to-download"


class FakeOpenList:
    def __init__(self) -> None:
        self.tools = ["PikPak", "SimpleHttp", "qBittorrent"]
        self.dirs = {"/": ["雲端", "影片"], "/影片": ["新片", "Alte Filme"], "/影片/新片": [], "/雲端": []}
        self.tasks: dict[str, list[dict]] = {"offline_download": [], "offline_download_transfer": []}
        self.asked: list[tuple[str, str, object]] = []  # path, key, body
        self.refuse = ""  # what it says to the next link
        self.server = Server(("127.0.0.1", 0), type("Bound", (_Answers,), {"there": self}))
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def task(self, kind: str, name: str, state: int, progress: float = 0, error: str = "", minute: int = 0, size: int = 5 << 30) -> dict:
        row = {"id": f"{kind}-{len(self.tasks[kind])}", "name": name, "creator": "admin", "creator_role": 2, "state": state, "status": "", "progress": progress,
               "start_time": f"2026-01-02T03:{minute:02}:05+08:00", "end_time": None, "total_bytes": size, "error": error}
        self.tasks[kind].append(row)
        return row

    def links(self) -> list[str]:
        return [url for path, _, body in self.asked if path == "/api/fs/add_offline_download" for url in body["urls"]]


class _Answers(BaseHTTPRequestHandler):
    there: FakeOpenList

    def log_message(self, *_: object) -> None:
        pass

    def _say(self, code: int, message: str = "success", data: object = None) -> None:
        body = json.dumps({"code": code, "message": message, "data": data}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._answer({})

    def do_POST(self) -> None:
        self._answer(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def _answer(self, body: dict) -> None:
        path, key, there = unquote(urlsplit(self.path).path), self.headers.get("Authorization", ""), self.there
        there.asked.append((path, key, body))
        if path == "/api/public/offline_download_tools":
            return self._say(200, data=there.tools)
        if key not in (KEY, VISITOR):
            return self._say(401, "Guest user is disabled, login please" if not key else "token is malformed: token contains an invalid number of segments")
        if path == "/api/me":
            return self._say(200, data={"id": 1, "username": "admin", "role": 2 if key == KEY else 0, "permission": 0xFFFF if key == KEY else 0b11})
        if path == "/api/fs/dirs":
            names = there.dirs.get(body["path"])
            return self._say(500, "failed get objs: failed get dir: object not found") if names is None else self._say(200, data=[{"name": n, "modified": "2026-01-02T03:04:05Z"} for n in names] or None)
        if path == "/api/fs/add_offline_download":
            return self._add(body)
        kind, _, when = path.removeprefix("/api/task/").partition("/")
        if kind in there.tasks:
            return self._say(200, data=[t for t in there.tasks[kind] if (t["state"] in (2, 4, 7)) == (when == "done")])
        self._say(404, "not found")

    def _add(self, body: dict) -> None:
        there = self.there
        if there.refuse:
            said, there.refuse = there.refuse, ""
            return self._say(500, said)
        if body["tool"] not in there.tools:
            return self._say(500, f"failed get offline download tool: tool {body['tool']} not found")
        if body["tool"] in ("PikPak", "qBittorrent") and "Thunder" not in there.tools and any(url.startswith("ed2k://") for url in body["urls"]):  # with Thunder it takes that one instead
            return self._say(500, f"ed2k protocol is not supported by {body['tool']}. Please configure and use Thunder/ThunderX/ThunderBrowser for ed2k links")
        self._say(200, data={"tasks": [there.task("offline_download", f"download {url} to ({body['path']})", 0) for url in body["urls"]]})
