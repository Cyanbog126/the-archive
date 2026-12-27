"""A second way in, for phones in the same network. It is shut until the user opens it, and then only a phone that scanned the code on the settings page gets
past the first page. It may look, play, mark and hand links over; settings, names of folders and everything in desk.py stay with the computer."""
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from email.message import Message

from . import config, page, qr
from .downloads import Downloads
from .files import load_own, save_json
from .library import Library, Page
from .server import ALONE, HTML, Handler, Refused, Server, listen, text_of
from .stream import Streams
from .watch import Watch

ADDRESS = "0.0.0.0"  # noqa: S104  every network of this computer. The tests stay on 127.0.0.1
KEY_SECONDS = 600
DIGITS, TRIES = 6, 5  # a number to type where nothing can be scanned, and how many wrong ones make it worthless
SHUT_SECONDS = .2  # how long shutting the door may take
COOKIE, COOKIE_SECONDS = "shelf-phone", 400 * 24 * 3600  # browsers keep none for longer
MOST_PHONES = 20
MOST_COOKIES = 5  # of one name
MOST_PAIRING = 1 << 10  # bytes
AGAIN_SECONDS = 120
KINDS = ("iPhone", "iPad", "Android", "Windows", "Mac")
SHARED = ipaddress.ip_network("100.64.0.0/10")  # used inside a provider or a VPN such as Tailscale, never on the internet
FAR = ("192.0.2.1", "192.168.254.254", "10.254.254.254", "172.31.254.254", "100.100.100.100")  # one on the internet, one of each kind of private network, Tailscale
TLS = b"\x16"
STRANGER = "這支手機還沒連上，或是連線被移除了。請在電腦的「設定 → 手機」叫出 QR code，再掃一次。"


@dataclass(frozen=True)
class Phone:
    id: str
    name: str
    since: str
    secret: str  # the hash of what its cookie holds


def near(address: str) -> bool:
    """Whether this address belongs to a private network, so that nobody on the internet can have it."""
    ip = ipaddress.ip_address(address)
    return ip.is_private or ip in SHARED


def by_number(host: str, client: str) -> tuple[str, ...]:
    """On a NAS: any address of a private network it was called by, whatever stands between. Docker and Tailscale open a connection of their own to us, so the address of our end of it
    is not the one the browser knows. A name is refused as everywhere: whoever points one at this computer gets nothing."""
    said = re.fullmatch(r"([\d.]+)(?::\d{1,5})?", host, re.A)
    try:
        return (host,) if said and near(client) and near(said[1]) else ()
    except ValueError:
        return ()


def cookie_in(headers: Message, name: str, good: Callable[[str], bool]) -> str:
    """What our cookie holds. Other programs at the same address may have set cookies of their own, even with this name: the one that is good counts."""
    return next((token for token in re.findall(rf"(?:^|;) ?{name}=([\w-]+)", headers.get("Cookie", ""))[:MOST_COOKIES] if good(token)), "")


def reaches_out(address: str) -> bool:
    """Whether phones get to this address from anywhere, through Tailscale."""
    return ipaddress.ip_address(address) in SHARED


def addresses() -> list[str]:
    """What this computer is called in its networks, the likeliest first."""
    found = [_way_to(far) for far in FAR]
    if os.name == "nt":  # it knows them all without asking the network
        try:
            found += socket.gethostbyname_ex(socket.gethostname())[2]
        except OSError:
            pass  # the others will do
    return [a for a in dict.fromkeys(found) if a and near(a) and not a.startswith(("127.", "169.254."))]


def _way_to(far: str) -> str:
    """Our own address on the way there. Nothing is sent: a UDP socket that connects only asks the system which way it would take."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect((far, 9))
        except OSError:  # no network
            return ""
        return s.getsockname()[0]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _kept(rows: object) -> tuple[Phone, ...]:
    try:
        return tuple(Phone(**row) for row in rows or ())
    except TypeError:  # not written by this version: they have to scan again
        return ()


class Door:
    """Who may come in, and the server that listens for them while it is open."""

    def __init__(self, library: Library, watch: Watch, downloads: Downloads, port: int) -> None:
        self.library, self.watch, self.downloads, self.port = library, watch, downloads, port
        self.streams = Streams(library.data)
        self.path = library.data / "phones.json"
        kept = load_own(self.path)
        self.wanted, self.phones = kept.get("on") is True, _kept(kept.get("phones"))
        self.server: Server | None = None
        self.error = self._key = self._number = ""
        self._opened_for_pairing = False
        self._until, self._tries = 0.0, 0
        self._came = ("", "")  # address and cookie of the phone that used the code
        self._lock = threading.Lock()

    def _good(self) -> bool:
        return bool(self.server and self._key and self._tries > 0 and time.monotonic() < self._until)

    def _waits(self) -> bool:
        return self._good() and not any(self._came)

    def status(self, also: str = "") -> dict:
        """For the settings page. The code and the number are there as long as they are good. also: an address that is known to work."""
        with self._lock:
            server, key, number, waits = self.server, self._key, self._number, self._waits()
        ours = list(dict.fromkeys([*([also] if also and not also.startswith(("0.", "127.", "169.254.")) else []), *addresses()]))
        links = [{"address": f"{a}:{server.server_port}", "away": reaches_out(a), **qr.svg(f"http://{a}:{server.server_port}/#{key}")} for a in ours] if waits else []
        return {"on": bool(server), "error": self.error, "waiting": waits, "links": links, "number": number if waits else "", "away": any(map(reaches_out, ours)),
                "phones": [{"id": p.id, "name": p.name, "since": p.since} for p in self.phones]}

    def _save(self) -> None:
        save_json(self.path, {"on": self.wanted, "phones": [asdict(p) for p in self.phones]})

    # --- what the user does at the computer ---
    def open(self) -> None:
        with self._lock:
            if self.server:
                return
            try:
                self.server = listen(ADDRESS, self.port, PhoneHandler, library=self.library, watch=self.watch, downloads=self.downloads, streams=self.streams, door=self)
            except OSError as error:
                self.error = f"手機連線開不起來，連接埠 {self.port} 可能被別的程式用了（{error}）"
                return
            self.error = ""
            threading.Thread(target=self.server.serve_forever, args=(SHUT_SECONDS,), name="phones", daemon=True).start()

    def connect(self) -> None:
        """Opens the door, also after the next start of the program, and makes a code for one more phone."""
        self.open()
        with self._lock:
            if self.server:
                if not self._key or any(self._came):
                    self._opened_for_pairing = not self.wanted
                self.wanted, self._key, self._number = True, secrets.token_urlsafe(16), f"{secrets.randbelow(10 ** DIGITS):0{DIGITS}}"
                self._until, self._tries, self._came = time.monotonic() + KEY_SECONDS, TRIES, ("", "")
                self._save()

    def cancel(self) -> None:
        self.shut(invitation_only=True)

    def shut(self, *, invitation_only: bool = False) -> None:
        with self._lock:
            if invitation_only:
                if not self._key or any(self._came):
                    return
                self._key = self._number = ""
                if not self._opened_for_pairing:
                    return
            server, self.server, self.wanted, self._key, self.error = self.server, None, False, "", ""
            self._save()
        if server:
            server.shutdown()
            server.server_close()

    def forget(self, phone: str) -> None:
        with self._lock:
            self.phones = tuple(p for p in self.phones if p.id != phone)
            self._save()

    # --- what a phone does ---
    def enter(self, key: str, agent: str, address: str) -> str:
        """A phone shows the key it scanned, or the number. -> what its cookie shall hold, or "" when that is no good. Both are good for one phone together.
        That phone may show the key again, and stays one phone: the code scanner of the iPhone opens a browser of its own, and Safari knows nothing of its cookies."""
        with self._lock:
            if not self._good():
                return ""
            scanned, typed = [hmac.compare_digest(key.encode(), right.encode()) for right in (self._key, self._number)]
            if any(self._came):
                first, token = self._came
                if not (scanned and address == first and self.knows(token)):
                    return ""
                if config.server():
                    self._tries = 0
                return token
            if not (scanned or typed):
                self._tries -= 1
                return ""
            token = secrets.token_urlsafe(32)
            self._came = (address, token)
            name = next((kind for kind in KINDS if kind in agent), "手機")
            self.phones = (*self.phones, Phone(secrets.token_hex(4), name, f"{datetime.now():%Y-%m-%d}", _hash(token)))[-MOST_PHONES:]
            self._save()
            if config.server():  # behind Docker or Tailscale every phone may come from the same address, so it says little: once more, and soon
                self._until, self._tries = min(self._until, time.monotonic() + AGAIN_SECONDS), int(scanned)  # nobody types a number in the scanner
            return token

    def knows(self, token: str) -> bool:
        return bool(self.server and token) and _hash(token) in {p.secret for p in self.phones}


class InNetwork(Handler):
    """What every page has to mind that is not opened on the computer itself."""

    def handle_one_request(self) -> None:
        """Browsers try https first. Hanging up makes them go on with http at once, instead of waiting for each other."""
        try:
            first = self.rfile.peek(1)[:1]
        except (TimeoutError, ConnectionError):
            first = b""
        if first in (b"", TLS):
            self.close_connection = True
            return
        super().handle_one_request()


class PhoneHandler(InNetwork):
    door: Door

    def hosts(self) -> tuple[str, ...]:
        """The number it was called by, and no name: whoever points a name at this computer gets nothing."""
        if config.server():
            return by_number(self.headers.get("Host", ""), self.client_address[0])
        return (f"{self.connection.getsockname()[0]}:{self.server.server_port}",) if near(self.client_address[0]) else ()

    def shown(self) -> Page:
        return self.library.phone_page()

    def status(self) -> dict:
        return {"state": "idle", "version": self.shown().version, "films": len(self.library.films), "outing": self.library.settings.outing}

    def _token(self) -> str:
        return cookie_in(self.headers, COOKIE, self.door.knows)

    def _known(self) -> bool:
        return self.door.knows(self._token())

    def no_right(self, path: str) -> str:
        return "沒有權限讀這個檔案。到管理頁按「重新掃描」，會寫要怎麼處理"  # which account it is, is nothing for a phone

    def _get(self) -> None:
        if self._known():
            path = self.path.partition("?")[0]
            if path == "/api/watch":
                return self._json({code: row for code, row in self.watch.all().items() if code in self.library.films})
            if path == "/api/links":
                state = self.downloads.state()
                rows = [{key: row[key] for key in ("id", "code", "moves", "state", "part")} for row in state["rows"]]
                return self._json({"on": state["on"], "rows": rows, "error": config.says("請在電腦確認下載狀態") if state["error"] else ""})
            return super()._get()
        if self.path.partition("?")[0] != "/":
            raise Refused(403, config.says(STRANGER))
        self._send(200, page.pairing().encode(), HTML, ALONE)

    def _page(self, extra: dict[str, str] | None = None) -> None:
        super()._page({**(extra or {}), "Set-Cookie": _cookie(self._token())})  # so that it never runs out for a phone in use

    def write_film(self, piece: bytes) -> None:
        if not self._known() or not self.library.includes(str(self.streaming)):  # removed, or the door was shut, while the film ran
            raise ConnectionAbortedError
        super().write_film(piece)

    def _send_link(self, wish: dict) -> dict:
        try:
            return super()._send_link(wish)
        except ValueError as error:
            raise Refused(400, config.says("送出未確認，請先在電腦檢查 OpenList")) from error

    def _post(self) -> None:
        if self.path == "/api/pair":
            return self._pair()
        if not self._known():
            self.close_connection = True  # its words stay unread
            raise Refused(403, config.says(STRANGER))
        super()._post()

    def _pair(self) -> None:
        token = self.door.enter(text_of(self._wish(MOST_PAIRING), "key"), self.headers.get("User-Agent", ""), self.client_address[0])
        if not token:
            raise Refused(403, config.says("不對，或是已經用過、超過 10 分鐘了。請在電腦上換一個新的 QR code。"))
        self._json({"ok": True}, extra={"Set-Cookie": _cookie(token)})


def _cookie(token: str) -> str:
    return f"{COOKIE}={token}; Path=/; Max-Age={COOKIE_SECONDS}; HttpOnly; SameSite=Lax"
