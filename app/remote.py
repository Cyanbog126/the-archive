"""The page of the owner when the program runs on a NAS or another computer without a screen (config.server()): the same as desk.py, but it answers in the network, so whoever
wants it has to know the password. The password is set where the program is started (SHELF_PASSWORD) and never written down here.

A browser that logged in holds two things. The cookie opens the page. But browsers send a cookie to every program at the same address, whatever its port, and a NAS has many: so
everything under /api/, what the page does and what it reads, also takes a key that the page keeps in its localStorage, which belongs to this port alone."""
import hashlib
import hmac
import secrets
import sys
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
WAIT_SECONDS, LONGEST_WAIT = 60, 900  # after so many wrong passwords there is no other try for a while from that address, each time for longer
MOST_ADDRESSES = 1000
TURN_SECONDS = .2        # one wrong password after the other, however many addresses they come from
IDLE_SECONDS = 30 * 24 * 3600  # a browser that has not opened the page for so long has to log in again
DAY = 24 * 3600
MOST_LOG_IN = 16 << 10  # bytes
KEY = "X-Shelf-Key"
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
            raise ValueError(f"還沒設定密碼，或是太短。請在 Docker 的設定檔（compose.yaml）把 SHELF_PASSWORD 改成至少 {LEAST_LETTERS} 個字，再重新建立這個專案。")
        self.path, self._password = data / "owner.json", password
        self._lock, self._turn = threading.Lock(), threading.Lock()
        self._wrong: dict[str, tuple[int, float]] = {}  # address -> how many wrong ones, and until when it has to wait
        kept = load_own(self.path)
        salt, proof, browsers = (kept.get(key) for key in ("salt", "proof", "browsers"))
        same = isinstance(salt, str) and isinstance(proof, str) and hmac.compare_digest(_slow(password, salt).encode(), proof.encode())
        self._browsers = tuple(b for b in browsers if _is_browser(b)) if same and isinstance(browsers, list) else ()  # {"cookie", "key": what they hash to, "seen"}
        self._salt = salt if same else secrets.token_hex(16)
        self._proof = proof if same else _slow(password, self._salt)
        if not same:
            self._keep(self._browsers)

    def _keep(self, browsers: tuple[dict, ...]) -> None:
        save_json(self.path, {"salt": self._salt, "proof": self._proof, "browsers": list(browsers)}, private=True)
        self._browsers = browsers  # not before it is written: a full disk changes nothing

    def wait(self, address: str) -> None:
        """Refused as long as this address has to wait, also with the right password: a guesser would learn it otherwise."""
        left = self._wrong.get(address, (0, 0.0))[1] - time.monotonic()
        if left > 0:
            raise Refused(429, f"輸入錯太多次了，請等 {-int(-left // 60)} 分鐘再試")

    def enter(self, password: str, address: str) -> tuple[str, str]:
        """-> what the cookie of this browser shall hold, and the key for its page."""
        with self._turn:
            try:
                return self._enter(password, address)
            except Refused:
                time.sleep(TURN_SECONDS)
                raise

    def _enter(self, password: str, address: str) -> tuple[str, str]:
        with self._lock:
            self.wait(address)
            if not hmac.compare_digest(password.encode("utf-8", "surrogatepass"), self._password.encode("utf-8", "surrogatepass")):
                self._note_wrong(address)
                raise Refused(403, "密碼不對")
            self._wrong.pop(address, None)
            token, key, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), time.time()
            self._keep((*(b for b in self._browsers if _fresh(b, now)), {"cookie": _quick(token), "key": _quick(key), "seen": int(now)})[-MOST_BROWSERS:])
            return token, key

    def _note_wrong(self, address: str) -> None:
        count, closed = self._wrong.pop(address, (0, 0.0))[0] + 1, 0.0
        if count % TRIES == 0:
            seconds = min(WAIT_SECONDS * 2 ** min(count // TRIES - 1, 10), LONGEST_WAIT)
            closed = time.monotonic() + seconds
            print(f"[login] {address} 輸入錯 {count} 次密碼，{seconds // 60} 分鐘內不能再試", file=sys.stderr, flush=True)
        self._wrong[address] = count, closed
        if len(self._wrong) > MOST_ADDRESSES:
            del self._wrong[next(iter(self._wrong))]  # the one that has been quiet for the longest time

    def _browser(self, token: str) -> dict | None:
        wanted, now = _quick(token), time.time()
        return next((b for b in self._browsers if b["cookie"] == wanted and _fresh(b, now)), None) if token else None

    def knows(self, token: str) -> bool:
        return self._browser(token) is not None

    def opens(self, token: str, key: str) -> bool:
        """Whether the page of this browser asks, and not somebody who only got hold of its cookie."""
        browser = self._browser(token)
        return browser is not None and hmac.compare_digest(browser["key"], _quick(key))

    def seen(self, token: str) -> None:
        """It is in use. Written down once a day; when that does not work, the page opens all the same."""
        with self._lock:
            browser, now = self._browser(token), int(time.time())
            if browser and abs(now - browser["seen"]) >= DAY:
                browsers = tuple({**b, "seen": now} if b is browser else b for b in self._browsers)
                try:
                    self._keep(browsers)
                except OSError as error:
                    print(f"[login] {self.path} 寫不進去：{error}", file=sys.stderr, flush=True)
                    self._browsers = browsers

    def leave(self, token: str) -> None:
        with self._lock:
            self._keep(tuple(b for b in self._browsers if b["cookie"] != _quick(token)))


def _is_browser(row: object) -> bool:
    return isinstance(row, dict) and row.keys() == {"cookie", "key", "seen"} and isinstance(row["cookie"], str) and isinstance(row["key"], str) and type(row["seen"]) is int


def _fresh(browser: dict, now: float) -> bool:
    return now - browser["seen"] < IDLE_SECONDS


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

    def _token(self) -> str:
        return cookie_in(self.headers, COOKIE, self.gate.knows)

    def _known(self) -> bool:
        return self.gate.knows(self._token())

    def _get(self) -> None:
        path, known = self.path.partition("?")[0], self._known()
        if path == "/login" or path == "/" and not known:  # /login: the page has lost its key
            return self._send(200, page.login().encode(), HTML, ALONE)
        if not known or path.startswith("/api/") and not self._opened():
            raise Refused(401, FIRST_LOG_IN)
        super()._get()

    def _opened(self) -> bool:
        """Only this counts as being in use: whoever has nothing but the cookie cannot make it last."""
        token = self._token()
        if not self.gate.opens(token, self.headers.get(KEY, "")):
            return False
        self.gate.seen(token)
        return True

    def _page(self, extra: dict[str, str] | None = None) -> None:
        super()._page({**(extra or {}), "Set-Cookie": _cookie(self._token(), COOKIE_SECONDS)})  # so that it never runs out for a browser in use; the gate knows when it was idle for too long

    def write_film(self, piece: bytes) -> None:
        if not self._known():  # logged out while the film ran
            raise ConnectionAbortedError
        super().write_film(piece)

    def _post(self) -> None:
        if self.path == "/api/login":
            self.close_connection = True  # nobody without the password keeps a connection
            address = self.client_address[0]
            self.gate.wait(address)
            token, key = self.gate.enter(text_of(self._wish(MOST_LOG_IN), "password"), address)
            return self._json({"ok": True, "key": key}, extra={"Set-Cookie": _cookie(token, COOKIE_SECONDS)})
        if not self._opened():
            self.close_connection = True  # its words stay unread
            raise Refused(401, FIRST_LOG_IN)
        if self.path == "/api/logout":
            self._wish()
            self.gate.leave(self._token())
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
