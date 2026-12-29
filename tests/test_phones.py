"""The way in for phones: who gets past the first page, and what they may do then."""
import json
import socket
import threading
import time

import pytest

from app import phones
from app.desk import Desk
from app.library import Library
from app.phones import Door, near
from app.server import Handler
from app.watch import Watch
from test_library import finished
from test_server import OURS, asker, site  # noqa: F401  the fixture

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) AppleWebKit/605.1.15"
OTHER = "192.168.1.77"  # where another phone would ask from
DESK_ONLY = ["/api/scan", "/api/settings", "/api/folders", "/api/folders/ask", "/api/code", "/api/open", "/api/weekly", "/api/phones", "/api/openlist", "/api/openlist/folders", "/api/rename", "/api/copy", "/api/film", "/api/edit", "/api/alias", "/api/retry", "/api/support", "/api/update", "/api/component"]


def connect(site):
    """-> what a phone asks with, and the key of the code on the screen"""
    status, said = site.post("/api/phones", {"act": "connect"})
    assert status == 200 and said["on"] and said["waiting"] and len(said["links"]) == 1
    return asker(site.door.server.server_port), site.door._key


def scan(ask, key: str) -> dict:
    """A phone scans the code. -> the headers it asks with from now on"""
    status, body, headers = ask("POST", "/api/pair", {"key": key}, {**OURS, "User-Agent": IPHONE})
    assert status == 200, body
    cookie = headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    return {**OURS, "Cookie": cookie.partition(";")[0]}


@pytest.fixture
def phone(site):  # noqa: F811
    ask, key = connect(site)
    ours = scan(ask, key)
    ask.mine = ours
    ask.get = lambda path, **more: ask("GET", path, None, {**ours, **more})
    ask.act = lambda path, body: (lambda r: (r[0], json.loads(r[1])))(ask("POST", path, body, ours))
    return ask


def test_shut_until_the_user_opens_it(site):  # noqa: F811
    assert json.loads(site("GET", "/api/phones")[1]) == {"on": False, "error": "", "waiting": False, "links": [], "number": "", "away": False, "phones": []}
    assert site.door.server is None and not (site.library.data / "phones.json").exists()


def test_the_phones_follow_the_choice_about_outing_mode(site, phone, monkeypatch):  # noqa: F811
    looked = []
    monkeypatch.setattr(site.library, "start", lambda **_: looked.append(1))
    now = lambda: [json.loads(r[1])["outing"] for r in (site("GET", "/api/status"), phone.get("/api/status"))]  # noqa: E731
    page = site.library.page.version
    assert now() == [False, False] and site.post("/api/settings", {"outing": True})[0] == 200 and now() == [True, True]
    assert site.post("/api/settings", {"on": ["nfo"]})[0] == 200 and now() == [True, True] and looked == [1]  # this one makes it look again, the choice did not
    assert site.post("/api/settings", {"outing": "yes"})[0] == 400 and phone.act("/api/settings", {"outing": False})[0] == 404 and now() == [True, True]
    assert site.library.page.version == page and json.loads((site.library.data / "settings.json").read_text(encoding="utf-8"))["outing"] is True


def test_a_phone_sees_plays_and_marks(site, phone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(site.door.streams.component, "program", lambda: "")
    status, body, headers = phone.get("/")
    assert status == 200 and b"ABC-123" in body and phone.mine["Cookie"] in headers["Set-Cookie"]
    status, body, headers = phone.get("/video/ABC-123/1.mp4", Range="bytes=0-99")
    assert (status, len(body)) == (206, 100)
    assert phone.get("/subs/ABC-123/1.vtt")[1].startswith(b"WEBVTT") and phone.get("/picture/ABC-123/cover")[0] == phone.get("/comic/scene-1.webp")[0] == 200
    assert phone.get("/picture/ABC-123/cover")[2]["Cache-Control"] == "no-store"
    assert phone.act("/api/play", {"code": "ABC-123"})[1]["parts"][0]["zh"]
    assert phone.act("/api/watch", {"code": "ABC-123", "action": "part-progress", "pos": 5, "dur": 10, "part": 1, "parts": 2})[0] == 200
    assert json.loads(site("GET", "/api/watch")[1])["ABC-123"]["pos"] == 5  # the computer goes on from there
    assert json.loads(phone.get("/api/status")[1]) == {"state": "idle", "version": site.library.phone_page().version, "films": 2, "outing": False, "links": False, "mkv": False}


def test_it_is_not_told_where_the_films_lie(site, phone):  # noqa: F811
    site.disk.film("something nobody can name.mp4", 700)
    site.library.start()
    finished(site.library)
    where = site.disk.root.parent.name  # not the whole path: in the page there are two of every backslash
    assert where in site("GET", "/")[1].decode() and "something nobody can name" in site("GET", "/")[1].decode()
    shown = phone.get("/")[1].decode()
    assert where not in shown and "something nobody can name" not in shown and "ABC-123" in shown


@pytest.mark.parametrize("path", DESK_ONLY)
def test_it_can_change_nothing(site, phone, path):  # noqa: F811
    before = (site.library.settings, site.door.phones)
    assert phone.act(path, {"act": "shut", "folders": [], "at": "", "code": "ABC-123"})[0] == 404
    assert (site.library.settings, site.door.phones) == before and phone.get("/api/phones")[0] == 404


def test_every_act_of_the_computer_is_in_that_list(site):  # noqa: F811
    desk = object.__new__(type("Bound", (Desk,), {"library": site.library}))
    base = object.__new__(Handler)
    assert set(desk.acts()) - set(base.acts()) == set(DESK_ONLY)


@pytest.mark.parametrize("cookie", [{}, {"Cookie": "shelf-phone=guess"}, {"Cookie": "shelf-phone="}, {"Cookie": "other=1; x"}])
def test_a_stranger_sees_only_the_first_page(site, cookie):  # noqa: F811
    ask, key = connect(site)
    status, body, headers = ask("GET", "/", headers=cookie)
    assert status == 200 and "還沒連上" in body.decode() and "Set-Cookie" not in headers
    assert b"ABC-123" not in body and key.encode() not in body and site.disk.root.parent.name.encode() not in body
    for path in ("/api/status", "/api/watch", "/video/ABC-123/1.mp4", "/stream/ABC-123/1/0123abcd/list.m3u8", "/picture/ABC-123/cover", "/subs/ABC-123/1.vtt", "/api/phones", "/api/links", "/api/openlist", "/comic/scene-1.webp"):
        assert ask("GET", path, headers=cookie)[0] == 403, path
    assert ask("POST", "/api/watch", {"code": "ABC-123", "action": "rating", "value": 5}, {**OURS, **cookie})[0] == 403
    assert not json.loads(site("GET", "/api/watch")[1])


def test_a_number_to_type(site):  # noqa: F811
    ask, key = connect(site)
    number = json.loads(site("GET", "/api/phones")[1])["number"]
    assert len(number) == 6 and number.isdigit()
    assert ask("GET", "/api/watch", headers=scan(ask, number))[0] == 200
    assert not site.door.enter(key, IPHONE, OTHER) and not site.door.enter(number, IPHONE, OTHER)  # one phone, whichever way it came


def test_who_guesses_gets_five_tries(site):  # noqa: F811
    ask, key = connect(site)
    for _ in range(phones.TRIES):
        assert site.door.status()["waiting"] and ask("POST", "/api/pair", {"key": "no number"}, OURS)[0] == 403
    assert ask("POST", "/api/pair", {"key": key}, OURS)[0] == 403 and not site.door.phones
    assert not json.loads(site("GET", "/api/phones")[1])["waiting"]


def test_a_code_is_good_for_one_phone_and_ten_minutes(site, monkeypatch):  # noqa: F811
    ask, key = connect(site)
    for wrong in ("", key[:-1], key + "x", "片"):
        assert ask("POST", "/api/pair", {"key": wrong}, OURS)[0] == 403
    scan(ask, key)
    assert not site.door.enter(key, IPHONE, OTHER) and not json.loads(site("GET", "/api/phones")[1])["waiting"]
    _, key = connect(site)
    monkeypatch.setattr(time, "monotonic", lambda now=time.monotonic(): now + phones.KEY_SECONDS + 1)
    assert ask("POST", "/api/pair", {"key": key}, OURS)[0] == 403 and [p.name for p in site.door.phones] == ["iPhone"]
    assert not json.loads(site("GET", "/api/phones")[1])["waiting"]


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Host": "localhost:80"}, {"Origin": "http://evil.example"}, {"Sec-Fetch-Site": "cross-site"}])
def test_only_by_its_number_and_from_its_own_page(site, phone, headers):  # noqa: F811
    assert phone.get("/api/watch", **headers)[0] == 403
    assert phone("POST", "/api/watch", {"code": "ABC-123", "action": "rating", "value": 5}, {**phone.mine, **headers})[0] == 403


def test_a_change_needs_our_header(site, phone):  # noqa: F811
    assert phone("POST", "/api/watch", {"code": "ABC-123", "action": "rating", "value": 5}, {"Cookie": phone.mine["Cookie"]})[0] == 403


def test_a_phone_that_is_removed_is_out_at_once(site, phone):  # noqa: F811
    size = 30 << 20
    with socket.create_connection(("127.0.0.1", phone.port), timeout=5) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 14)
        s.sendall(f"GET /video/ABC-123/2.mp4 HTTP/1.1\r\nHost: 127.0.0.1:{phone.port}\r\nCookie: {phone.mine['Cookie']}\r\n\r\n".encode())
        got = len(s.recv(1 << 14))  # the film runs
        assert site.post("/api/phones", {"act": "forget", "id": site.door.phones[0].id})[1]["phones"] == []
        while piece := s.recv(1 << 16):
            got += len(piece)
    assert got < size and phone.get("/api/watch")[0] == 403 and "還沒連上" in phone.get("/")[1].decode()


def test_shutting_the_door(site, phone):  # noqa: F811
    port = site.door.server.server_port
    assert site.post("/api/phones", {"act": "shut"})[1]["on"] is False
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=1)
    assert len(site.door.phones) == 1  # they need no new code when he opens it again
    assert Door(site.library, site.watch, site.downloads, 0).wanted is False


def test_open_again_after_a_restart(site, phone):  # noqa: F811
    again = Door(Library(site.library.data), Watch(site.library.data / "watch.json"), site.downloads, 0)
    assert again.wanted
    again.open()
    try:
        assert asker(again.server.server_port)("GET", "/api/watch", headers=phone.mine)[0] == 200
    finally:
        again.shut()
    kept = (site.library.data / "phones.json").read_text(encoding="utf-8")
    assert phone.mine["Cookie"].partition("=")[2] not in kept  # who reads the file cannot come in with it


def test_a_list_of_phones_nobody_can_read(site, data):  # noqa: F811
    (data / "phones.json").write_text('{"on": true, "phones": [{"who": 1}]}', encoding="utf-8")
    door = Door(site.library, site.watch, site.downloads, 0)
    assert door.wanted and door.phones == ()


def test_a_port_that_is_taken(site):  # noqa: F811
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        site.door.port = other.getsockname()[1]
        said = site.post("/api/phones", {"act": "connect"})[1]
    assert not said["on"] and "被別的程式用了" in said["error"] and not said["waiting"]


def test_https_is_answered_by_hanging_up(site):  # noqa: F811
    ask, _ = connect(site)
    with socket.create_connection(("127.0.0.1", ask.port), timeout=5) as s:
        s.sendall(b"\x16\x03\x01\x02\x00\x01\x00\x01\xfc\x03\x03")
        began = time.monotonic()
        assert s.recv(100) == b"" and time.monotonic() - began < 1


@pytest.mark.parametrize("address, ours", [("192.168.1.5", True), ("10.0.0.5", True), ("172.20.1.1", True), ("100.101.102.103", True), ("127.0.0.1", True), ("8.8.8.8", False), ("172.40.1.1", False)])
def test_nobody_on_the_internet(address, ours):
    assert near(address) is ours


def test_somebody_on_the_internet_gets_nothing(site, phone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(phones, "near", lambda address: False)
    assert phone.get("/")[0] == 403


def test_the_addresses_of_this_computer(monkeypatch):
    ways = {"192.0.2.1": "10.8.0.2", "192.168.254.254": "192.168.1.23", "10.254.254.254": "10.8.0.2", "172.31.254.254": ""}
    monkeypatch.undo()
    monkeypatch.setattr(phones, "_way_to", ways.get)
    monkeypatch.setattr(phones.os, "name", "posix")
    assert phones.addresses() == ["10.8.0.2", "192.168.1.23"]
    monkeypatch.setattr(phones, "_way_to", {**ways, "100.100.100.100": "100.101.102.103"}.get)
    assert phones.addresses() == ["10.8.0.2", "192.168.1.23", "100.101.102.103"]
    monkeypatch.setattr(phones, "_way_to", {"192.0.2.1": "127.0.0.1", "10.254.254.254": "8.8.4.4", "192.168.254.254": "169.254.3.4"}.get)
    assert phones.addresses() == []


def test_the_address_for_people_on_the_road(site, monkeypatch):  # noqa: F811
    monkeypatch.setattr(phones, "addresses", lambda: ["192.168.1.23"])
    connect(site)
    said = site.door.status()
    assert not said["away"] and [link["away"] for link in said["links"]] == [False]
    monkeypatch.setattr(phones, "addresses", lambda: ["192.168.1.23", "100.101.102.103"])
    said = site.door.status()
    assert said["away"] and [link["away"] for link in said["links"]] == [False, True]
    site.door.shut()
    assert site.door.status()["away"]  # the page ticks it before there is a code


def test_two_phones_at_once_with_one_code(site):  # noqa: F811
    _, key = connect(site)
    said = []
    crowd = [threading.Thread(target=lambda n=n: said.append(site.door.enter(key, IPHONE, f"192.168.1.{n}"))) for n in range(8)]
    [t.start() for t in crowd], [t.join() for t in crowd]
    assert len(list(filter(None, said))) == 1 and len(site.door.phones) == 1


def test_the_same_phone_in_another_browser(site, monkeypatch):  # noqa: F811
    """Scanned with the code scanner of the iPhone, then opened in Safari."""
    ask, key = connect(site)
    first = scan(ask, key)
    assert scan(ask, key) == first and [p.name for p in site.door.phones] == ["iPhone"]
    number = site.door._number
    assert ask("POST", "/api/pair", {"key": number}, OURS)[0] == 403  # six digits can be guessed, so they are good once
    monkeypatch.setattr(time, "monotonic", lambda now=time.monotonic(): now + phones.KEY_SECONDS + 1)
    assert ask("POST", "/api/pair", {"key": key}, OURS)[0] == 403


@pytest.mark.parametrize("act", ["forget", "shut", "connect"])
def test_the_code_of_a_phone_that_was_sent_away(site, act):  # noqa: F811
    ask, key = connect(site)
    scan(ask, key)
    if act == "shut":
        site.door.shut()
    if act != "forget":
        site.door.connect()
    else:
        site.door.forget(site.door.phones[0].id)
    assert not site.door.enter(key, IPHONE, "127.0.0.1")


def test_cancel_an_invitation(site):
    connect(site)
    status, reply = site.post("/api/phones", {"act": "cancel"})
    assert status == 200 and not reply["on"] and not site.door.wanted


def test_cancel_preserves_an_existing_phone(site, phone):
    connect(site)
    status, reply = site.post("/api/phones", {"act": "cancel"})
    assert status == 200 and not reply["waiting"] and phone.get("/api/watch")[0] == 200


def test_phone_only_sees_current_entries(site, phone, monkeypatch):
    monkeypatch.setattr(site.downloads, "state", lambda: {"on": True, "folder": "/private", "error": "/private", "rows": [
        {"id": "t", "part": 3, "state": "run", "name": "/private", "what": "/private", "error": "/private", "code": "", "moves": True}]})
    assert b"/private" not in phone.get("/api/links")[1]
    phone.act("/api/watch", {"code": "ABC-123", "action": "rating", "value": 5})
    site.library.change({"folders": []})
    assert b"ABC-123" not in phone.get("/api/watch")[1]
    assert phone.get("/video/ABC-123/1.mp4")[0] == 404
