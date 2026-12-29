"""The page of the owner on a NAS: nobody gets past the first page without the password, and it can be opened by any private address, never by a name."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app import folders, page, phones, remote, update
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
READ = ("/api/status", "/api/watch", "/api/links", "/api/phones", "/api/component", "/api/openlist", "/api/rename")
NAS = "192.168.1.50:8770"  # as the browser calls it; our end of the connection has another address, as behind Docker


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(remote, "TURN_SECONDS", 0)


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
    nas.stolen = {**nas.head, "Cookie": cookie.partition(";")[0]}  # what another program at the same address gets to see
    nas.mine = {**nas.stolen, remote.KEY: json.loads(body)["key"]}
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
        assert b"ABC-123" not in body and (status == 401 or path == "/?x"), path


def test_no_act_works_without_the_password(nas):
    before = nas.library.settings
    acts = {*object.__new__(type("Bound", (Desk,), {"library": nas.library})).acts(), *object.__new__(Handler).acts(), "/api/logout"}
    assert len(acts) > 20
    for path in acts:
        assert nas("POST", path, {"act": "connect", "folders": [], "code": "ABC-123", "at": ""}, nas.head)[0] == 401, path
    assert nas.library.settings == before and nas.door.server is None


def test_the_owner_may_do_what_he_may_at_the_computer(owner):
    status, body, headers = owner.get("/")
    assert status == 200 and b"ABC-123" in body and '"server":true' in body.decode() and owner.mine["Cookie"] in headers["Set-Cookie"]
    assert json.loads(owner.get("/api/status")[1])["films"] == 2
    assert owner.act("/api/settings", {"folders": []}) [1]["folders"] == []
    assert owner.act("/api/open", {"code": "ABC-123"})[0] == 404  # there is no screen
    assert owner.act("/api/folders", {"at": ""})[1]["folders"] == [{"name": str(folders.MEDIA), "path": str(folders.MEDIA)}]


def test_the_choice_about_outing_mode_holds_for_every_browser_and_phone(owner):
    now = lambda: json.loads(owner.get("/api/status")[1])["outing"]  # noqa: E731
    assert now() is False and "離開時自動切換" in owner.get("/")[1].decode()
    assert owner("POST", "/api/settings", {"outing": True}, owner.stolen)[0] == 401 and now() is False
    assert owner.act("/api/settings", {"outing": True})[0] == 200 and now() is True
    status, body, _ = owner.log_in()  # another browser
    assert json.loads(owner("GET", "/api/status", None, {**owner.mine, remote.KEY: json.loads(body)["key"], "Cookie": _["Set-Cookie"].partition(";")[0]})[1])["outing"] is True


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


def test_each_address_waits_for_itself_and_longer_every_time(data, monkeypatch, capsys):
    data.mkdir()
    now, gate = [1000.0], Gate(data, PASSWORD)
    monkeypatch.setattr(remote.time, "monotonic", lambda: now[0])

    def said(password, address):
        try:
            return bool(gate.enter(password, address))
        except remote.Refused as refused:
            return refused.args
    for seconds in (60, 120, 240, 480, 900, 900):
        assert [said("no", "192.168.1.66")[0] for _ in range(remote.TRIES)] == [403] * remote.TRIES
        assert said(PASSWORD, "192.168.1.66") == (429, f"輸入錯太多次了，請等 {seconds // 60} 分鐘再試")
        now[0] += seconds - 1
        assert said(PASSWORD, "192.168.1.66")[0] == 429
        assert said(PASSWORD, "192.168.1.9") is True  # the owner is not kept out by somebody else
        now[0] += 2
    assert "192.168.1.66 輸入錯 30 次" in capsys.readouterr().err
    assert said(PASSWORD, "192.168.1.66") is True and said("no", "192.168.1.66")[0] == 403  # all is forgiven
    for i in range(remote.MOST_ADDRESSES + 50):
        said("no", f"address {i}")
    assert len(gate._wrong) == remote.MOST_ADDRESSES


def test_the_cookie_alone_changes_nothing(owner):
    """Browsers show it to every other program at the same address."""
    before = owner.library.settings
    acts = [*object.__new__(type("Bound", (Desk,), {"library": owner.library})).acts(), "/api/logout"]
    for key in ({}, {remote.KEY: ""}, {remote.KEY: "guess"}):
        for path in acts:
            assert owner("POST", path, {"act": "connect", "folders": [], "code": "ABC-123", "at": ""}, {**owner.stolen, **key})[0] == 401, path
        for path in READ:  # the code for a new phone, the names of the files, what was watched
            assert owner("GET", path, None, {**owner.stolen, **key})[0] == 401, path
    assert owner.library.settings == before and owner.door.server is None and owner.get("/api/phones")[0] == 200
    assert "輸入管理密碼" in owner("GET", "/login", None, owner.stolen)[1].decode()  # where the page goes when it has no key


def test_two_browsers_do_not_share_a_key(nas):
    one, two = [(lambda r: (r[2]["Set-Cookie"].partition(";")[0], json.loads(r[1])["key"]))(nas.log_in()) for _ in range(2)]
    ask = lambda cookie, key: nas("GET", "/api/phones", None, {**nas.head, "Cookie": cookie, remote.KEY: key})[0]  # noqa: E731
    assert [ask(*one), ask(*two), ask(one[0], two[1])] == [200, 200, 401]


def test_a_cookie_of_another_program_is_not_in_the_way(owner):
    ours = owner.stolen["Cookie"]
    for cookie in (f"shelf-owner=x; {ours}", f"{ours}; shelf-owner=x", f"other=1; {ours}"):
        assert owner("GET", "/api/status", None, {**owner.mine, "Cookie": cookie})[0] == 200


def test_a_browser_that_is_not_used_has_to_log_in_again(data, monkeypatch):
    data.mkdir()
    now, gate = [1_800_000_000.0], Gate(data, PASSWORD)
    monkeypatch.setattr(remote.time, "time", lambda: now[0])
    used, idle = gate.enter(PASSWORD, "")[0], gate.enter(PASSWORD, "")[0]
    for _ in range(3):
        now[0] += remote.IDLE_SECONDS / 2 - 60
        gate.seen(used)
    assert gate.knows(used) and not gate.knows(idle)
    again = Gate(data, PASSWORD)
    assert again.knows(used) and not again.knows(idle)
    gate.enter(PASSWORD, "")
    assert len(json.loads((data / "owner.json").read_text("utf-8"))["browsers"]) == 2


def test_a_full_disk_logs_nobody_out(data, monkeypatch):
    data.mkdir()
    gate = Gate(data, PASSWORD)
    first = gate.enter(PASSWORD, "")[0]

    def full(*a, **k):
        raise OSError(28, "no space")
    monkeypatch.setattr(remote, "save_json", full)
    for _ in range(remote.MOST_BROWSERS):
        with pytest.raises(OSError):
            gate.enter(PASSWORD, "")
    assert gate.knows(first)
    monkeypatch.setattr(remote.time, "time", lambda now=time.time(): now + 2 * remote.DAY)
    gate.seen(first)  # nor does it keep the page from opening
    assert gate.knows(first)


def test_the_cookie_alone_does_not_make_itself_last(owner, monkeypatch):
    now, first = [time.time()], owner.gate._browsers[0]["seen"]
    monkeypatch.setattr(remote.time, "time", lambda: now[0])
    now[0] += 20 * remote.DAY
    assert owner("GET", "/", None, owner.stolen)[0] == 200 and owner("GET", "/api/status", None, owner.stolen)[0] == 401 and owner.gate._browsers[0]["seen"] == first
    assert owner.get("/api/status")[0] == 200 and owner.gate._browsers[0]["seen"] > first  # the page itself asks at once
    now[0] += 20 * remote.DAY
    assert b"ABC-123" in owner("GET", "/", None, owner.stolen)[1]
    now[0] += 20 * remote.DAY
    assert "輸入管理密碼" in owner("GET", "/", None, owner.stolen)[1].decode()


def test_guesses_wait_for_each_other(data, monkeypatch):
    """However many addresses they come from."""
    data.mkdir()
    gate, free = Gate(data, PASSWORD), []
    monkeypatch.setattr(remote, "TURN_SECONDS", .123)
    monkeypatch.setattr(remote.time, "sleep", lambda seconds: free.append(gate._turn.locked()) if seconds == .123 else None)
    with pytest.raises(remote.Refused):
        gate.enter("no", "192.168.1.66")
    assert free == [True] and gate.enter(PASSWORD, "192.168.1.9") and len(free) == 1


def test_a_stranger_cannot_make_it_read_much(nas):
    assert nas("POST", "/api/login", {"password": "x" * remote.MOST_LOG_IN}, nas.head)[0] == 400


def test_folders_only_where_the_container_has_them(owner, monkeypatch, disk):
    for at in ("/", "/etc", "/volume1", f"{folders.MEDIA}/../etc"):
        status, said = owner.act("/api/folders", {"at": at})
        assert status == 400 and "Docker" in said["error"], at
    monkeypatch.setattr(folders, "MEDIA", disk.root)
    for name in ("#recycle", "@Recycle", "@eaDir", "films"):
        (disk.root / name).mkdir()
    assert owner.act("/api/folders", {"at": str(disk.root)})[1] == {"at": str(disk.root), "up": "", "folders": [{"name": "films", "path": str(disk.root / "films")}]}
    assert owner.act("/api/folders", {"at": str(disk.root / "films")})[1]["up"] == str(disk.root)
    assert owner.act("/api/folders", {"at": str(disk.root / "films" / "..")})[1]["up"] == ""
    assert "找不到" in owner.act("/api/folders", {"at": str(disk.root / "gone")})[1]["error"]
    if os.name != "nt":
        (disk.root / "way out").symlink_to(disk.root.parent)
        assert "Docker" in owner.act("/api/folders", {"at": str(disk.root / "way out")})[1]["error"]


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_no_right_to_read_the_films(owner, monkeypatch, disk):
    """It says so, and which account needs the right."""
    monkeypatch.setattr(folders, "MEDIA", disk.root)
    film = disk.root / "ABC-123.mp4"
    film.chmod(0)
    status, body, _ = owner.get("/video/ABC-123/1.mp4")
    film.chmod(0o644)
    assert status == 503 and f"編號 {os.getuid()} 的帳號" in json.loads(body)["error"]
    (disk.root / "in" / "it").mkdir(parents=True)
    for shut, at in ((disk.root, disk.root), (disk.root / "in", disk.root / "in" / "it")):
        shut.chmod(0)
        status, said = owner.act("/api/folders", {"at": str(at)})
        shut.chmod(0o755)
        assert status == 400 and "沒有權限讀" in said["error"] and f"編號 {os.getuid()} 的帳號" in said["error"]


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_no_right_to_keep_what_he_does_is_something_else(owner):
    owner.data.chmod(0o500)
    status, said = owner.act("/api/watch", {"code": "ABC-123", "action": "rating", "value": 4})
    owner.data.chmod(0o755)
    assert status == 503 and "寫入 data" in said["error"] and "影片" not in said["error"]


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_a_phone_does_not_learn_the_account(owner, disk):
    owner.act("/api/phones", {"act": "connect"})
    port = owner.door.server.server_port
    head = {**OURS, "Host": f"192.168.1.50:{port}", "User-Agent": IPHONE}
    head["Cookie"] = asker(port)("POST", "/api/pair", {"key": owner.door._key}, head)[2]["Set-Cookie"].partition(";")[0]
    film = disk.root / "ABC-123.mp4"
    film.chmod(0)
    status, body, _ = asker(port)("GET", "/video/ABC-123/1.mp4", None, head)
    film.chmod(0o644)
    assert status == 503 and "沒有權限" in json.loads(body)["error"] and "帳號" not in json.loads(body)["error"]


def test_the_browser_keeps_the_pictures_only_of_who_is_logged_in(owner, disk):
    disk.picture("ABC-123.jpg")
    owner.library.start()
    finished(owner.library)
    status, picture, headers = owner.get("/picture/ABC-123/cover")
    assert status == 200 and headers["Cache-Control"].startswith("private, max-age=")
    for who in (owner.head, {**owner.head, "Cookie": "shelf-owner=guess"}):
        status, body, headers = owner("GET", "/picture/ABC-123/cover", None, who)
        assert status == 401 and body != picture and headers["Cache-Control"] == "no-store"
    owner.act("/api/logout", {})
    status, body, headers = owner.get("/picture/ABC-123/cover")
    assert status == 401 and body != picture and headers["Cache-Control"] == "no-store"


def test_log_out(owner):
    assert owner.act("/api/logout", {}) == (200, {"ok": True})
    assert owner.get("/api/status")[0] == 401 and "輸入管理密碼" in owner.get("/")[1].decode()


def test_it_stays_logged_in_until_the_password_changes(data):
    data.mkdir()
    token, key = Gate(data, PASSWORD).enter(PASSWORD, "")
    assert Gate(data, PASSWORD).knows(token) and Gate(data, PASSWORD).opens(token, key)
    assert not any(secret in (data / "owner.json").read_text("utf-8") for secret in (PASSWORD, token, key))
    assert os.name == "nt" or (data / "owner.json").stat().st_mode & 0o77 == 0  # other accounts of the NAS do not get to try passwords on it
    assert not Gate(data, "another one 9").knows(token)
    assert not Gate(data, PASSWORD).knows(token)  # and it does not come back with the old password


@pytest.mark.parametrize("kept", ["", "[]", '{"salt": 1, "proof": null, "browsers": 3}', '{"browsers": ["x"]}', '{"browsers": [{"cookie": "x"}]}', "{"])
def test_a_spoiled_file_lets_nobody_in(data, kept):
    data.mkdir()
    (data / "owner.json").write_text(kept, encoding="utf-8")
    gate = Gate(data, PASSWORD)
    assert not gate.knows("x") and not gate.knows("") and gate.knows(gate.enter(PASSWORD, "")[0])


@pytest.mark.parametrize("short", ["", "1234567"])
def test_no_password_no_program(data, short):
    data.mkdir()
    with pytest.raises(ValueError, match="SHELF_PASSWORD"):
        Gate(data, short)


@pytest.mark.parametrize("host,client,good", [
    ("192.168.1.50:8770", "192.168.1.9", True), ("100.99.1.2:8770", "127.0.0.1", True), ("10.0.0.5:9770", "172.17.0.1", True), ("192.168.1.50", "192.168.1.9", True),
    ("films.example:8770", "192.168.1.9", False), ("8.8.8.8:8770", "192.168.1.9", False), ("192.168.1.50:8770", "8.8.8.8", False), ("", "192.168.1.9", False), ("[::1]:8770", "192.168.1.9", False),
    ("192.168.1.50:abc", "192.168.1.9", False), ("192.168.1.50:8770:1", "192.168.1.9", False), ("192.168.1", "192.168.1.9", False), ("１92.168.1.50:8770", "192.168.1.9", False)])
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
    assert owner("GET", "/api/status", None, {**owner.head, "Cookie": mine["Cookie"]})[0] == 401  # a phone is not the owner


def test_the_code_is_good_for_one_phone_that_shows_it_once_more(owner):
    """Behind Docker every phone may come from the same address."""
    said = owner.act("/api/phones", {"act": "connect"})[1]
    port, key = owner.door.server.server_port, owner.door._key
    pair = lambda: asker(port)("POST", "/api/pair", {"key": key}, {**OURS, "Host": f"192.168.1.50:{port}", "User-Agent": IPHONE})[0]  # noqa: E731
    assert said["waiting"] and [pair(), pair(), pair()] == [200, 200, 403]  # the scanner of the iPhone, Safari, somebody else
    owner.act("/api/phones", {"act": "connect"})
    key = owner.door._key
    assert pair() == 200
    key = "a guess"
    assert pair() == 403
    key = owner.door._key
    assert pair() == 200, "what somebody else sends does not come between the scanner and Safari"
    owner.act("/api/phones", {"act": "connect"})
    key = owner.door._number
    assert pair() == 200
    key = owner.door._key
    assert pair() == 403, "a number is typed in the browser that stays"
    owner.act("/api/phones", {"act": "connect"})
    key = owner.door._key
    assert pair() == 200
    owner.door._until -= phones.AGAIN_SECONDS
    assert pair() == 403


def test_the_words_for_a_phone(owner):
    owner.act("/api/phones", {"act": "connect"})
    port = owner.door.server.server_port
    status, body, _ = asker(port)("GET", "/", None, {"Host": f"192.168.1.50:{port}"})
    assert status == 200 and "在管理頁的「設定 → 手機」" in body.decode() and "連不到 NAS" in body.decode() and "電腦" not in body.decode()
    assert "管理頁" in json.loads(asker(port)("GET", "/api/status", None, {"Host": f"192.168.1.50:{port}"})[1])["error"]
    about = lambda **more: page.for_phone({"stats": {}, "library": [], "about": {"folders": ["/media/films"], **more}})["about"]  # noqa: E731
    assert about(server=True) == {"phone": True, "server": True} and about() == {"phone": True}


def test_no_code_for_an_address_that_leads_nowhere(owner):
    for host in ("127.0.0.1:8770", "0.0.0.0:8770", "169.254.1.1:8770"):
        links = json.loads(owner.get("/api/phones", Host=host)[1])["links"] or owner.door.status(host.partition(":")[0])["links"]
        assert not any(row["address"].startswith(host.partition(":")[0]) for row in links)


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
    (tmp_path / ".try").write_text("his", encoding="utf-8")
    env = {**os.environ, "SHELF_SERVER": "1", "SHELF_PASSWORD": PASSWORD, "SHELF_DATA": str(tmp_path)}
    start = "from app import phones; phones.ADDRESS = '127.0.0.1'; import sys; from app.__main__ import main; sys.exit(main())"
    program = subprocess.Popen([sys.executable, "-B", "-c", start, "--port", "0"], cwd=Path(__file__).parent.parent, env=env, stdout=subprocess.PIPE, text=True)
    assert "輸入設定檔裡的密碼" in program.stdout.readline()
    begun = time.monotonic()
    program.send_signal(signal.SIGTERM)
    assert program.wait(5) == 0 and time.monotonic() - begun < 3
    assert (tmp_path / ".try").read_text("utf-8") == "his" and not list(tmp_path.glob("tmp*"))
    owned = tmp_path / "owned"
    owned.mkdir()
    (owned / "owner.json").write_bytes((tmp_path / "owner.json").read_bytes())
    owned.chmod(0o500)  # data of another account: said at the start, not when he logs in
    other = subprocess.run([sys.executable, "-B", "-m", "app"], cwd=Path(__file__).parent.parent, env={**env, "SHELF_DATA": str(owned)}, capture_output=True, text=True, timeout=20) if os.getuid() else None
    owned.chmod(0o700)
    assert other is None or other.returncode == 2 and "不能寫入" in other.stderr
    without = subprocess.run([sys.executable, "-B", "-m", "app"], cwd=Path(__file__).parent.parent, env={**env, "SHELF_PASSWORD": ""}, capture_output=True, text=True, timeout=20)
    assert without.returncode == 2 and "SHELF_PASSWORD" in without.stderr
