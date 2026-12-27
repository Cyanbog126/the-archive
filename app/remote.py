"""The page of the owner when the program runs on a NAS or another computer without a screen (config.server()): the same as desk.py, but it answers in the network, so whoever
wants it has to know the password. The password is set where the program is started (SHELF_PASSWORD) and never written down here."""
import hashlib
import hmac
import secrets
import threading
import time
from pathlib import Path

from . import page, phones
from .desk import Desk
from .files import load_own, save_json
from .phones import COOKIE_SECONDS, TRIES, InNetwork, by_number, cookie_in
from .rename import Renames
from .server import ALONE, HTML, Act, Refused, Server, listen, text_of

COOKIE = "shelf-owner"
LEAST_LETTERS = 8
WAIT_SECONDS = 60       # after so many wrong passwords nobody gets another try for a while
MOST_BROWSERS = 20
ROUNDS = 200_000
BY_NUMBER = "請用 IP 位址打開這個網頁，例如 http://192.168.1.50:8770"
FIRST_LOG_IN = "請先登入"


def _slow(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ROUNDS).hex()


def _quick(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Gate:
    """Who has said the password. A browser that did keeps a cookie; another password in the settings of the container sends all of them away."""

    def __init__(self, data: Path, password: str) -> None:
        if len(password) < LEAST_LETTERS:
            raise ValueError(f"還沒設定密碼，或是太短。請在 Docker 的設定檔（compose.yaml）把 SHELF_PASSWORD 改成至少 {LEAST_LETTERS} 個字，再重新啟動。")
        self.path, self._password = data / "owner.json", password
        self._lock, self._wrong, self._closed = threading.Lock(), 0, 0.0
        kept = load_own(self.path)
        salt, proof, browsers = (kept.get(key) for key in ("salt", "proof", "browsers"))
        same = isinstance(salt, str) and isinstance(proof, str) and hmac.compare_digest(_slow(password, salt).encode(), proof.encode())
        self._browsers = tuple(b for b in browsers if isinstance(b, str)) if same and isinstance(browsers, list) else ()
        self._salt = salt if same else secrets.token_hex(16)
        self._proof = proof if same else _slow(password, self._salt)
        if not same:
            self._save()

    def _save(self) -> None:
        save_json(self.path, {"salt": self._salt, "proof": self._proof, "browsers": list(self._browsers)})

    def enter(self, password: str) -> str:
        """-> what the cookie of this browser shall hold."""
        with self._lock:
            if time.monotonic() < self._closed:
                raise Refused(429, "輸入錯太多次了，請等 1 分鐘再試")
            if not hmac.compare_digest(password.encode("utf-8", "surrogatepass"), self._password.encode("utf-8", "surrogatepass")):
                self._wrong += 1
                if self._wrong >= TRIES:
                    self._wrong, self._closed = 0, time.monotonic() + WAIT_SECONDS
                raise Refused(403, "密碼不對")
            self._wrong = 0
            token = secrets.token_urlsafe(32)
            self._browsers = (*self._browsers, _quick(token))[-MOST_BROWSERS:]
            self._save()
            return token

    def knows(self, token: str) -> bool:
        return bool(token) and _quick(token) in self._browsers

    def leave(self, token: str) -> None:
        with self._lock:
            self._browsers = tuple(b for b in self._browsers if b != _quick(token))
            self._save()


class Remote(InNetwork, Desk):
    gate: Gate

    def hosts(self) -> tuple[str, ...]:
        return by_number(self.headers.get("Host", ""), self.client_address[0])

    def forbidden(self) -> bytes:
        return BY_NUMBER.encode()

    def seen_as(self) -> str:
        """The address the owner used just now is one that works, which a container cannot find out by itself."""
        return self.headers.get("Host", "").partition(":")[0]

    def acts(self) -> dict[str, Act]:
        return {path: act for path, act in super().acts().items() if path != "/api/open"}  # there is no screen to open anything on

    def _known(self) -> bool:
        return self.gate.knows(cookie_in(self.headers, COOKIE))

    def _get(self) -> None:
        if self._known():
            return super()._get()
        if self.path.partition("?")[0] != "/":
            raise Refused(403, FIRST_LOG_IN)
        self._send(200, page.login().encode(), HTML, ALONE)

    def _page(self, extra: dict[str, str] | None = None) -> None:
        super()._page({**(extra or {}), "Set-Cookie": _cookie(cookie_in(self.headers, COOKIE), COOKIE_SECONDS)})  # so that it never runs out for a browser in use

    def write_film(self, piece: bytes) -> None:
        if not self._known():  # logged out while the film ran
            raise ConnectionAbortedError
        super().write_film(piece)

    def _post(self) -> None:
        if self.path == "/api/login":
            token = self.gate.enter(text_of(self._wish(), "password"))
            return self._json({"ok": True}, extra={"Set-Cookie": _cookie(token, COOKIE_SECONDS)})
        if not self._known():
            self.close_connection = True  # its words stay unread
            raise Refused(403, FIRST_LOG_IN)
        if self.path == "/api/logout":
            self._wish()
            self.gate.leave(cookie_in(self.headers, COOKIE))
            return self._json({"ok": True}, extra={"Set-Cookie": _cookie("", 0)})
        super()._post()

    def _update(self, wish: dict) -> dict:
        """It can say that there is a new version. Docker fetches it, not this program."""
        if text_of(wish, "act") != "check":
            raise Refused(400, "請在 Docker 換成新版")
        return super()._update(wish)


def _cookie(token: str, seconds: int) -> str:
    return f"{COOKIE}={token}; Path=/; Max-Age={seconds}; HttpOnly; SameSite=Lax"


def serve(library, watch, downloads, door, port: int, gate: Gate) -> Server:
    """port 0: any free one."""
    return listen(phones.ADDRESS, port, Remote, library=library, watch=watch, downloads=downloads, streams=door.streams, door=door, renames=Renames(library), gate=gate)
