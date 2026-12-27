"""The page of the owner on a NAS: nobody gets past the first page without the password, and it can be opened by any private address, never by a name."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app import folders, remote, update
from app.desk import Desk
from app.downloads import Downloads
from app.library import Library
from app.phones import Door, by_number
from app.remote import Gate
from app.server import Handler
from app.watch import Watch
from test_library import finished
from test_phones import IPHONE
from test_server import OURS, asker, site as _site, started  # noqa: F401

PASSWORD = "一二三四五六七八"
NAS = "192.168.1.50:8770"  # as the browser calls it; our end of the connection has another address, as behind Docker


@pytest.fixture
def nas(disk, data, monkeypatch):
    monkeypatch.setenv("SHELF_SERVER", "1")
    disk.film("ABC-123.mp4", 30)
    disk.film("DUNE-007.mkv", 30)
    data.mkdir()
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    finished(library)
    watch, downloads = Watch(data / "watch.json"), Downloads(library)
    door, gate = Door(library, watch, downloads, 0), Gate(data, PASSWORD)
    server = remote.serve(library, watch, downloads, door, 0, gate)
    ask = asker(started(server))
    ask.library, ask.door, ask.gate, ask.data = library, door, gate, data
    ask.head = {**OURS, "Host": NAS}
    ask.log_in = lambda password=PASSWORD: ask("POST", "/api/login", {"password": password}, ask.head)
    yield ask
    door.shut()
    server.shutdown()
    server.server_close()


@pytest.fixture
def owner(nas):
    status, body, headers = nas.log_in()
    cookie = headers["Set-Cookie"]
    assert status == 200 and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    nas.mine = {**nas.head, "Cookie": cookie.partition(";")[0]}
    nas.get = lambda path, **more: nas("GET", path, None, {**nas.mine, **more})
    nas.act = lambda path, body: (lambda r: (r[0], json.loads(r[1])))(nas("POST", path, body, nas.mine))
    return nas


@pytest.mark.parametrize("cookie", [{}, {"Cookie": "shelf-owner=guess"}, {"Cookie": "shelf-owner="}, {"Cookie": "shelf-phone=guess"}])
def test_a_stranger_sees_only_the_first_page(nas, cookie):
    status, body, headers = nas("GET", "/", None, {**nas.head, **cookie})
    assert status == 200 and "輸入管理密碼" in body.decode() and "Set-Cookie" not in headers and b"ABC-123" not in body and PASSWORD not in body.decode()
    for path in ("/api/status", "/api/watch", "/api/phones", "/api/openlist", "/api/rename", "/api/component", "/api/links", "/video/ABC-123/1.mp4", "/stream/DUNE-007/1/0123abcd/list.m3u8",
                 "/picture/ABC-123/cover", "/subs/ABC-123/1.vtt", "/comic/scene-1.webp", "/?x", "/nothing"):
        status, body, _ = nas("GET", path, None, {**nas.head, **cookie})
        assert b"ABC-123" not in body and (status == 403 or path == "/?x"), path


def test_no_act_works_without_the_password(nas):
    before = nas.library.settings
    acts = {*object.__new__(type("Bound", (Desk,), {"library": nas.library})).acts(), *object.__new__(Handler).acts(), "/api/logout"}
    assert len(acts) > 20
    for path in acts:
        assert nas("POST", path, {"act": "connect", "folders": [], "code": "ABC-123", "at": ""}, nas.head)[0] == 403, path
    assert nas.library.settings == before and nas.door.server is None


def test_the_owner_may_do_what_he_may_at_the_computer(owner):
    status, body, headers = owner.get("/")
    assert status == 200 and b"ABC-123" in body and '"server":true' in body.decode() and owner.mine["Cookie"] in headers["Set-Cookie"]
    assert json.loads(owner.get("/api/status")[1])["films"] == 2
    assert owner.act("/api/settings", {"folders": []}) [1]["folders"] == []
    assert owner.act("/api/open", {"code": "ABC-123"})[0] == 404  # there is no screen
    assert owner.act("/api/folders", {"at": ""})[1]["folders"] == [{"name": str(folders.MEDIA), "path": str(folders.MEDIA)}]


def test_wrong_passwords(nas, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(remote.time, "monotonic", lambda: now[0])
    for wrong in ("", PASSWORD[:-1], PASSWORD + "x", "\ud800", "x" * 5000):
        assert nas.log_in(wrong)[0] == 403
    assert nas.log_in()[0] == 429  # also with the right one, or a guesser would learn it
    now[0] += remote.WAIT_SECONDS + 1
    assert nas.log_in()[0] == 200


def test_a_right_one_forgives_the_wrong_ones(nas):
    for _ in range(3):
        assert [nas.log_in("no")[0] for _ in range(remote.TRIES - 1)] == [403] * (remote.TRIES - 1)
        assert nas.log_in()[0] == 200


def test_log_out(owner):
    assert owner.act("/api/logout", {}) == (200, {"ok": True})
    assert owner.get("/api/status")[0] == 403 and "輸入管理密碼" in owner.get("/")[1].decode()


def test_it_stays_logged_in_until_the_password_changes(data):
    data.mkdir()
    token = Gate(data, PASSWORD).enter(PASSWORD)
    assert Gate(data, PASSWORD).knows(token)
    assert PASSWORD not in (data / "owner.json").read_text("utf-8") and token not in (data / "owner.json").read_text("utf-8")
    assert not Gate(data, "another one 9").knows(token)
    assert not Gate(data, PASSWORD).knows(token)  # and it does not come back with the old password


@pytest.mark.parametrize("kept", ["", "[]", '{"salt": 1, "proof": null, "browsers": 3}', '{"browsers": ["x"]}', "{"])
def test_a_spoiled_file_lets_nobody_in(data, kept):
    data.mkdir()
    (data / "owner.json").write_text(kept, encoding="utf-8")
    gate = Gate(data, PASSWORD)
    assert not gate.knows("x") and not gate.knows("") and gate.knows(gate.enter(PASSWORD))


@pytest.mark.parametrize("short", ["", "1234567"])
def test_no_password_no_program(data, short):
    data.mkdir()
    with pytest.raises(ValueError, match="SHELF_PASSWORD"):
        Gate(data, short)


@pytest.mark.parametrize("host,client,good", [
    ("192.168.1.50:8770", "192.168.1.9", True), ("100.99.1.2:8770", "127.0.0.1", True), ("10.0.0.5:9770", "172.17.0.1", True), ("192.168.1.50", "192.168.1.9", True),
    ("films.example:8770", "192.168.1.9", False), ("8.8.8.8:8770", "192.168.1.9", False), ("192.168.1.50:8770", "8.8.8.8", False), ("", "192.168.1.9", False), ("[::1]:8770", "192.168.1.9", False)])
def test_by_a_private_number_only(host, client, good):
    assert by_number(host, client) == ((host,) if good else ())


def test_a_name_and_another_page_are_refused(nas):
    status, body, _ = nas("GET", "/", None, {"Host": "nas.example:8770"})
    assert status == 403 and "IP 位址" in body.decode()
    assert nas("POST", "/api/login", {"password": PASSWORD}, {**nas.head, "Origin": "http://evil.example"})[0] == 403
    assert nas("POST", "/api/login", {"password": PASSWORD}, {**nas.head, "Sec-Fetch-Site": "cross-site"})[0] == 403
    assert nas("POST", "/api/login", {"password": PASSWORD}, {"Host": NAS})[0] == 403  # without our header


def test_a_phone_gets_in_behind_docker(owner):
    said = owner.act("/api/phones", {"act": "connect"})[1]
    port = owner.door.server.server_port
    assert said["links"][0]["address"] == f"192.168.1.50:{port}"  # the one the owner uses, first
    phone = asker(port)
    head = {**OURS, "Host": f"192.168.1.50:{port}", "User-Agent": IPHONE}
    status, _, headers = phone("POST", "/api/pair", {"key": owner.door._key}, head)
    assert status == 200
    mine = {**head, "Cookie": headers["Set-Cookie"].partition(";")[0]}
    assert b"ABC-123" in phone("GET", "/", None, mine)[1] and phone("GET", "/api/phones", None, mine)[0] == 404
    assert phone("GET", "/", None, {**mine, "Host": f"nas.example:{port}"})[0] == 403
    assert owner("GET", "/api/status", None, {**owner.head, "Cookie": mine["Cookie"]})[0] == 403  # a phone is not the owner


def test_on_a_computer_with_a_screen_nothing_is_different(_site):  # noqa: F811
    assert _site("GET", "/", None, {"Host": NAS})[0] == 403 and b'"server":true' not in _site("GET", "/")[1]
    assert _site("POST", "/api/login", {"password": PASSWORD}, OURS)[0] == 404


def test_it_only_says_that_there_is_a_new_version(owner, monkeypatch):
    monkeypatch.setattr(update, "request", lambda act, version="": {"act": act})
    assert owner.act("/api/update", {"act": "check"})[0] == 200 and owner.act("/api/update", {"act": "download", "version": "x"})[0] == 400


def test_the_image_has_what_the_program_calls():
    root = Path(__file__).parent.parent
    docker, compose = (root / "Dockerfile").read_text("utf-8"), (root / "compose.yaml").read_text("utf-8")
    assert "install -y --no-install-recommends curl" in docker and "SHELF_SERVER=1" in docker and "SQLITE_TMPDIR=/data" in docker
    assert 'SHELF_PASSWORD: ""' in compose and "network_mode: host" in compose and ":ro " in compose  # as it is it does not start: nobody runs it with a password everybody knows


@pytest.mark.skipif(os.name == "nt", reason="only ever started like this in a container")
def test_docker_stops_it_at_once(tmp_path):
    env = {**os.environ, "SHELF_SERVER": "1", "SHELF_PASSWORD": PASSWORD, "SHELF_DATA": str(tmp_path)}
    start = "from app import phones; phones.ADDRESS = '127.0.0.1'; import sys; from app.__main__ import main; sys.exit(main())"
    program = subprocess.Popen([sys.executable, "-B", "-c", start, "--port", "0"], cwd=Path(__file__).parent.parent, env=env, stdout=subprocess.PIPE, text=True)
    assert "輸入設定檔裡的密碼" in program.stdout.readline()
    begun = time.monotonic()
    program.send_signal(signal.SIGTERM)
    assert program.wait(5) == 0 and time.monotonic() - begun < 3
    without = subprocess.run([sys.executable, "-B", "-m", "app"], cwd=Path(__file__).parent.parent, env={**env, "SHELF_PASSWORD": ""}, capture_output=True, text=True, timeout=20)
    assert without.returncode == 2 and "SHELF_PASSWORD" in without.stderr
