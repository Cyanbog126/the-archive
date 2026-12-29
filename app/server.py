"""What a page of ours may ask for wherever it is open: the library, films in pieces, pictures, subtitles, what was watched, links to hand over. Nothing here changes a setting or
says where a film lies: a phone gets all of it (phones.py), and what only the computer itself may do stands in desk.py."""
import gzip
import json
import os
import re
import sqlite3
import sys
from collections.abc import Callable, Container
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from urllib.parse import parse_qs

from . import links, media, pictures, subtitles
from .config import no_right, no_right_to_keep, server
from .diskpaths import disk_path
from .downloads import Downloads
from .library import Library, Page
from .scan import Film
from .stream import KINDS, Broken, Streams
from .watch import Watch, valid

MOST_BODY = 1 << 20
MOST_WORDS = 8192  # letters of anything but a pasted page
PICTURE_SECONDS = 30 * 86400  # a picture that changes gets another address (library._picture_url)
CODE = r"([A-Z0-9][A-Z0-9-]{1,40})"
PICTURE = re.compile(rf"/picture/{CODE}/(cover|thumb)")
VIDEO = re.compile(rf"/video/{CODE}/(\d{{1,2}})\.mp4")
STREAM = re.compile(rf"/stream/{CODE}/(\d{{1,2}})/([0-9a-f]{{8}})/(list\.m3u8|front\.mp4|(\d{{1,5}})\.m4s)")  # stream.py
COMIC = re.compile(r"/comic/([a-z0-9-]{1,40}\.webp)")  # the drawings of 外出模式 (web/comic.js)
DRAWINGS = Path(__file__).resolve().parent / "comic"
SUBTITLE = re.compile(rf"/(subs|jasubs)/{CODE}/(\d{{1,2}})\.vtt")
BROWSER_PLAYS = {".mp4": "video/mp4", ".m4v": "video/mp4"}
GONE = "找不到檔案，硬碟是不是沒接上？"
HTML = "text/html; charset=utf-8"
ALONE = {"Content-Security-Policy": "frame-ancestors 'none'"}  # no other page can lay ours under its own buttons


class Refused(Exception):
    """The request makes no sense: (status, words for the user)."""


Act = Callable[[dict], dict]  # what a POST does: its wish -> the answer


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "shelf", ""  # nobody in the network need know which Python this is
    timeout = 60
    keeps_pictures = False  # whether the browser may keep those that lie beside the films: a phone does not, it goes about with its owner
    library: Library
    watch: Watch
    downloads: Downloads
    streams: Streams

    # --- what is not the same for the computer and a phone ---
    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except ConnectionError:  # the browser closed an idle connection
            self.close_connection = True

    def hosts(self) -> tuple[str, ...]:
        """The names this server goes by."""
        raise NotImplementedError

    def forbidden(self) -> bytes:
        """What somebody reads who may not even ask."""
        return b"forbidden"

    def shown(self) -> Page:
        raise NotImplementedError

    def status(self) -> dict:
        raise NotImplementedError

    def acts(self) -> dict[str, Act]:
        return {"/api/play": self._play, "/api/watch": self._watch, "/api/links/read": self._read_links, "/api/links/send": self._send_link,
                "/api/works": self._works, "/api/work": self._work}

    # --- answers ---
    def _send(self, status: int, body: bytes, kind: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in {"Content-Type": kind, "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", **(extra or {}), "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, value: object, status: int = 200, extra: dict[str, str] | None = None) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", extra)

    def _answer(self, act: Callable[[], None]) -> None:
        try:
            act()
        except Refused as refused:
            self._json({"error": refused.args[1]}, refused.args[0])
        except (ConnectionError, TimeoutError):  # the player closed the connection (seek, pause, close): normal
            self.close_connection = True
        except OSError as error:
            print(f"[server] {error!r}", file=sys.stderr, flush=True)
            self._json({"error": self.trouble(error)}, 503)

    def trouble(self, error: OSError) -> str:
        """Words for the user. Only on a NAS is it known what a missing right means: a film he may not read, or our own folder."""
        if not (server() and isinstance(error, PermissionError)):
            return GONE
        path = os.fspath(error.filename) if isinstance(error.filename, str | os.PathLike) else ""
        return self.no_right(path)

    def no_right(self, path: str) -> str:
        return no_right_to_keep() if Path(path).is_relative_to(self.library.data) else no_right("這個檔案")

    # --- who may ask ---
    def _allowed(self) -> bool:
        """Only our own page. A name that somebody points at this computer has another Host; other pages are told apart by Sec-Fetch-Site and Origin."""
        origin, site = self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site", "none")
        return self.headers.get("Host") in self.hosts() and (origin is None or origin == f"http://{self.headers.get('Host')}") \
            and (site in ("same-origin", "none") or self.path == "/" and self.headers.get("Sec-Fetch-Mode") == "navigate")

    def do_GET(self) -> None:  # noqa: N802
        if not self._allowed():
            return self._send(403, self.forbidden(), "text/plain; charset=utf-8")
        self._answer(self._get)

    def _get(self) -> None:
        path = self.path.partition("?")[0]
        if path == "/":
            return self._page()
        if path == "/api/status":
            return self._json({**self.status(), "links": self.downloads.ready, "mkv": self.streams.ready})
        if path == "/api/watch":
            return self._json(self.watch.all())
        if path == "/api/links":
            return self._json(self.downloads.state())
        if m := PICTURE.fullmatch(path):
            return self._picture(m[1], m[2])
        if m := COMIC.fullmatch(path):
            return self._drawing(DRAWINGS / m[1])
        if m := VIDEO.fullmatch(path):
            return self._video(self._part(m[1], int(m[2])))
        if m := STREAM.fullmatch(path):
            return self._stream(self._part(m[1], int(m[2]), KINDS), m[3], m[4], m[5])
        if m := SUBTITLE.fullmatch(path):
            return self._subtitle(self._film(m[2]), m[1], int(m[3]))
        raise Refused(404, "找不到")

    def _page(self, extra: dict[str, str] | None = None) -> None:
        page, zipped = self.shown(), "gzip" in self.headers.get("Accept-Encoding", "")
        self._send(200, page.zipped if zipped else page.body, HTML, {**ALONE, **({"Content-Encoding": "gzip"} if zipped else {}), **(extra or {})})

    def _film(self, code: str) -> Film:
        film = self.library.films.get(code)
        if not film:
            raise Refused(404, "片庫裡沒有這一部")
        return film

    def _part(self, code: str, n: int, kinds: Container[str] = BROWSER_PLAYS) -> Path:
        files = self._film(code).files
        if not 1 <= n <= len(files) or Path(files[n - 1].path).suffix.lower() not in kinds:
            raise Refused(404, "沒有這一段")
        return Path(files[n - 1].path)

    def _picture(self, code: str, kind: str) -> None:
        path = self.library.picture(code, kind)
        if not path:
            raise Refused(404, "沒有圖片")
        self._send(200, disk_path(path).read_bytes(), pictures.KINDS[path.suffix.lower()],
                   {"Cache-Control": f"private, max-age={PICTURE_SECONDS}" if self.keeps_pictures else "no-store"})

    def _drawing(self, path: Path) -> None:
        if not path.is_file():
            raise Refused(404, "沒有圖片")
        self._send(200, path.read_bytes(), "image/webp", {"Cache-Control": "private, max-age=604800"})

    def _subtitle(self, film: Film, which: str, n: int) -> None:
        files = film.subs if which == "subs" else film.ja_subs
        if not 1 <= n <= len(files) or not files[n - 1]:
            raise Refused(404, "沒有字幕")
        try:
            body = subtitles.to_vtt(Path(files[n - 1])).encode()
        except ValueError as error:
            raise Refused(413, str(error)) from error
        self._send(200, body, "text/vtt; charset=utf-8")

    def _video(self, path: Path) -> None:
        self.streaming = path
        film = media.look(path)
        size = film.size  # not always that of the file
        try:
            wanted = media.byte_range(self.headers.get("Range"), size)
        except ValueError:
            return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
        first, last = wanted or (0, size - 1)
        self.send_response(206 if wanted else 200)
        for name, value in {"Content-Type": BROWSER_PLAYS[path.suffix.lower()], "Accept-Ranges": "bytes", "Cache-Control": "no-store", "Content-Length": str(last - first + 1),
                            **({"Content-Range": f"bytes {first}-{last}/{size}"} if wanted else {})}.items():
            self.send_header(name, value)
        self.end_headers()
        try:
            media.send(film, first, last, self.write_film)
        except OSError:  # the headers are out: a closed player or a disk that went away can only end the stream
            self.close_connection = True

    def _stream(self, path: Path, viewer: str, what: str, n: str | None) -> None:
        try:
            reel = self.streams.reel(viewer, path)
            if what == "list.m3u8":
                values = parse_qs(self.path.partition("?")[2], keep_blank_values=True).get("start", ["0"])
                if len(values) != 1 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", values[0]) or not 0 <= (start := float(values[0])) < reel.film.seconds:
                    raise Refused(400, "播放時間不對")
                rows, zipped = reel.playlist(start).encode(), "gzip" in self.headers.get("Accept-Encoding", "")  # two hours are 170 KB, and it is asked for twice
                return self._send(200, gzip.compress(rows) if zipped else rows, "application/vnd.apple.mpegurl", {"Content-Encoding": "gzip"} if zipped else None)
            if n and int(n) >= len(reel.starts):
                raise Refused(404, "沒有這一段")
            self._send(200, reel.piece(int(n)) if n else reel.front(), "video/mp4")
        except ValueError as error:
            raise Refused(415, str(error)) from error
        except Broken as error:
            raise Refused(503, f"FFmpeg 沒有送出影片（{error}）") from error

    def write_film(self, piece: bytes) -> None:
        self.wfile.write(piece)

    # --- changes ---
    def do_POST(self) -> None:  # noqa: N802
        if not self._allowed() or self.headers.get("X-Shelf") != "1":  # another page cannot add this header without asking first
            self.close_connection = True
            return self._send(403, b"forbidden", "text/plain")
        self._answer(self._post)

    def _wish(self, most: int = MOST_BODY) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= most:
                self.close_connection = True
                raise ValueError(length)
            wish = json.loads(self.rfile.read(length))
        except (ValueError, RecursionError) as error:
            raise Refused(400, "內容不對") from error
        if not isinstance(wish, dict):
            raise Refused(400, "內容不對")
        return wish

    def _post(self) -> None:
        wish, act = self._wish(), self.acts().get(self.path)
        if not act:
            raise Refused(404, "找不到")
        try:
            self._json(act(wish))
        except ValueError as error:
            raise Refused(400, str(error)) from error
        except sqlite3.Error as error:
            raise Refused(503, "讀不到 r18.dev 的整包資料") from error

    def _play(self, wish: dict) -> dict:
        film = self._film(text_of(wish, "code"))
        parts = []
        for i, (file, zh, ja) in enumerate(zip(film.files, film.subs, film.ja_subs, strict=True), 1):
            part = {"n": i, "bytes": file.bytes, "zh": bool(zh), "ja": bool(ja)}
            stream = Path(file.path).suffix.lower() in KINDS
            try:
                if i == 1:  # a disk that sleeps wakes up now
                    with open(disk_path(file.path), "rb") as f:
                        f.read(1)
                if stream:
                    film_index, _ = self.streams.look(Path(file.path))
                    part.update(stream=True, seconds=film_index.seconds)
            except (ValueError, OSError) as error:
                if not stream or len(film.files) == 1:
                    raise
                part["error"] = self.trouble(error) if isinstance(error, OSError) else str(error)
            parts.append(part)
        return {"parts": parts}

    def _watch(self, wish: dict) -> dict:
        film = self._film(text_of(wish, "code"))
        if not valid(wish):
            raise Refused(400, "內容不對")
        entry = self.watch.apply(film.code, wish)
        if entry is None:
            raise Refused(400, "too many marks")
        return {"ok": True, "entry": entry}

    def _works(self, wish: dict) -> dict:
        """What the actress with this "id" (of the weekly file) or "name" made that is not in the library."""
        who = wish.get("id")
        return {"works": self.library.lacking(who if type(who) is int and 0 <= who < 1 << 53 else None, text_of(wish, "name"))}

    def _work(self, wish: dict) -> dict:
        return self.library.elsewhere(text_of(wish, "code"), text_of(wish, "number"))

    def _read_links(self, wish: dict) -> dict:
        return self.downloads.read(text_of(wish, "text", links.MOST_TEXT))

    def _send_link(self, wish: dict) -> dict:
        warning = self.downloads.hand_over(text_of(wish, "link"), text_of(wish, "name"), text_of(wish, "code"))
        return {"ok": True, "warning": warning} if warning else {"ok": True}

    def log_message(self, form: str, *args: object) -> None:
        """Quiet: a log of every picture and film would be a diary."""


def text_of(wish: dict, key: str, most: int = MOST_WORDS) -> str:
    value = wish.get(key, "")
    if not isinstance(value, str) or len(value) > most or "\0" in value:
        raise Refused(400, "內容不對")
    return value


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let a second copy take the same port
    allow_reuse_port = False

    def server_bind(self) -> None:
        """Without the question for the name of this computer that http.server asks: where the network is bad, it waits half a minute for the answer."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def listen(address: str, port: int, handler: type[Handler], **things: object) -> Server:
    """A server that answers with this handler; things: what the handler works with. port 0: any free one."""
    return Server((address, port), type("Bound", (handler,), things))
