"""From a pasted link to a film in the library, with an OpenList that only pretends."""
import json
import os
import threading
import time

import pytest

from app import downloads
from app.downloads import Downloads
from app.openlist import OpenList, Trouble, tidy_address
from app.server import Server
from fake_openlist import KEY, VISITOR, FakeOpenList
from test_library import finished
from test_phones import connect, scan
from test_server import OURS, site  # noqa: F401  the fixture

A, B = "0123456789abcdef0123456789abcdef01234567", "ab" * 20
LINK = f"magnet:?xt=urn:btih:{A}&dn=CORAL-012.mp4"


@pytest.fixture
def there(monkeypatch):
    monkeypatch.setattr(downloads, "FRESH_SECONDS", 0)
    monkeypatch.setattr(downloads, "WATCH_SECONDS", .01)
    fake = FakeOpenList()
    yield fake
    fake.close()


@pytest.fixture
def ready(site, there):  # noqa: F811
    """Everything set up: PikPak, into /影片"""
    assert site.post("/api/openlist", {"act": "connect", "address": there.address, "key": KEY})[0] == 200
    site.post("/api/openlist", {"act": "choose", "folder": "/影片"})
    assert site.post("/api/openlist", {"act": "choose", "tool": "PikPak"})[1]["ready"]
    return site


@pytest.mark.parametrize("typed, address", [("127.0.0.1:5244", "http://127.0.0.1:5244"), (" http://localhost:5244/@manage/settings/other ", "http://127.0.0.1:5244"), ("https://nas.example/list/", "https://nas.example/list"),
                                            ("http://192.168.1.9:5244/", "http://192.168.1.9:5244"), ("http://[::1]:5244", "http://[::1]:5244")])
def test_an_address_as_people_type_it(typed, address):
    assert tidy_address(typed) == address


@pytest.mark.parametrize("typed", ["", "ftp://x", "http://", "http://user:pass@x", "http://a b", "file:///etc/passwd", "http://x:99999", "http://x\r\nHost: y"])
def test_no_address(typed):
    with pytest.raises(Trouble):
        tidy_address(typed)


def test_setting_it_up(site, there):  # noqa: F811
    nothing = {"address": "", "connected": False, "tool": "", "folder": "", "tools": [], "error": "", "ready": False}
    assert json.loads(site("GET", "/api/openlist")[1]) == nothing and json.loads(site("GET", "/api/status")[1])["links"] is False
    status, said = site.post("/api/openlist", {"act": "connect", "address": there.address, "key": f" {KEY}\n"})
    assert status == 200 and said["connected"] and said["tools"] == ["PikPak", "qBittorrent"] and not said["ready"] and KEY not in json.dumps(said)
    assert site.post("/api/openlist/folders", {"at": ""})[1] == {"at": "", "up": "", "folders": [{"name": "影片", "path": "/影片"}, {"name": "雲端", "path": "/雲端"}]}
    assert site.post("/api/openlist/folders", {"at": "/影片"})[1] == {"at": "/影片", "up": "", "folders": [{"name": "Alte Filme", "path": "/影片/Alte Filme"}, {"name": "新片", "path": "/影片/新片"}]}
    assert site.post("/api/openlist/folders", {"at": "/影片/新片"})[1] == {"at": "/影片/新片", "up": "/影片", "folders": []}
    assert site.post("/api/openlist", {"act": "choose", "folder": "/影片/新片"})[1]["folder"] == "/影片/新片"
    assert site.post("/api/openlist", {"act": "choose", "tool": "PikPak"})[1]["ready"]
    assert json.loads(site("GET", "/api/status")[1])["links"] is True and Downloads(site.library).setup.folder == "/影片/新片"
    assert site.post("/api/openlist", {"act": "connect", "address": there.address, "key": KEY})[1]["ready"]  # a new key for the same one keeps the rest
    assert site.post("/api/openlist", {"act": "forget"})[1] == nothing and KEY not in (site.library.data / "openlist.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("wish, words", [({"key": "wrong-wrong-wrong"}, "不認得這個令牌"), ({"key": VISITOR}, "沒有離線下載的權限"), ({"key": "短"}, "不像 OpenList 的令牌"), ({"key": "a\r\nX: 12345678"}, "不像 OpenList 的令牌"),
                                         ({"address": "http://127.0.0.1:1"}, "是不是沒開"), ({"address": "what is this"}, "不像 OpenList 的網址")])
def test_what_can_go_wrong_is_said_and_nothing_is_kept(site, there, wish, words):  # noqa: F811
    status, said = site.post("/api/openlist", {"act": "connect", "address": there.address, "key": KEY, **wish})
    assert status == 400 and words in said["error"] and not (site.library.data / "openlist.json").exists()


def test_choosing_what_is_not_there(ready, there):
    for tool in ("115 Cloud", "SimpleHttp"):  # the second one is there, but takes no magnets
        assert "沒有這個下載工具" in ready.post("/api/openlist", {"act": "choose", "tool": tool})[1]["error"]
    assert "object not found" in ready.post("/api/openlist", {"act": "choose", "folder": "/nowhere"})[1]["error"]
    assert (ready.downloads.setup.tool, ready.downloads.setup.folder) == ("PikPak", "/影片") and ready.post("/api/openlist", {"act": "other"})[0] == 400


def test_a_paste_is_read(ready):
    said = ready.post("/api/links/read", {"text": f"{LINK}\nABC-123 {B}"})[1]["links"]
    assert [(row["code"], row["have"], row["sent"]) for row in said] == [("CORAL-012", False, ""), ("ABC-123", True, "")]
    for letters, status in ((200_000, 200), (200_001, 400)):  # as a browser writes it
        assert ready("POST", "/api/links/read", json.dumps({"text": "字" * letters}, ensure_ascii=False).encode(), OURS)[0] == status


def test_a_link_is_handed_over(ready, there):
    assert ready.post("/api/links/send", {"link": LINK}) == (200, {"ok": True})
    path, key, body = next(a for a in there.asked if a[0].endswith("add_offline_download"))
    assert key == KEY and body == {"urls": [LINK], "path": "/影片", "tool": "PikPak", "delete_policy": "delete_on_upload_succeed"}
    assert ready.post("/api/links/read", {"text": A})[1]["links"][0]["sent"]  # next time it says that this one was handed over
    assert Downloads(ready.library).sent[A]["code"] == "CORAL-012"


def test_what_stood_beside_a_bare_number_is_kept(ready):
    [row] = ready.post("/api/links/read", {"text": f"CORAL-012 山間的地圖 {B}"})[1]["links"]
    assert ready.post("/api/links/send", {"link": row["link"], "name": row["name"], "code": row["code"]})[0] == 200
    assert [(r["code"], r["name"]) for r in json.loads(ready("GET", "/api/links")[1])["rows"]] == [("CORAL-012", "CORAL-012 山間的地圖")]
    assert [(r["code"], r["name"]) for r in ready.post("/api/links/read", {"text": B})[1]["links"]] == [("CORAL-012", "CORAL-012 山間的地圖")]  # next time without
    assert ready.post("/api/links/send", {"link": A, "name": "x\n" * 900, "code": "no code"})[0] == 200
    assert ready.downloads.sent[A]["code"] == "" and len(ready.downloads.sent[A]["name"]) == 300 and "\n" not in ready.downloads.sent[A]["name"]


@pytest.mark.skipif(os.name == "nt", reason="Windows has other means")
def test_other_people_on_the_computer_cannot_read_the_key(ready):
    assert KEY in (ready.library.data / "openlist.json").read_text(encoding="utf-8") and (ready.library.data / "openlist.json").stat().st_mode & 0o077 == 0


def test_what_openlist_does_not_take(ready, there):
    there.refuse = "failed get storage: storage not found"
    status, said = ready.post("/api/links/send", {"link": LINK})
    assert status == 400 and said["error"] == "OpenList 說：failed get storage: storage not found" and not ready.downloads.sent
    for nonsense in ("", "https://example.org/x.mp4", "--flag", f"{A} {B}"):
        assert ready.post("/api/links/send", {"link": nonsense})[0] == 400
    assert len(there.links()) == 1


def test_ed2k_with_a_tool_that_openlist_does_not_let_take_it(ready, there):
    """OpenList 4.2.10 lets only 115 and Thunder take ed2k. With Thunder set up beside PikPak it changes over by itself, so this is said and not forbidden."""
    ed2k = f"ed2k://|file|CORAL-012.mp4|123456|{'ab' * 16}|/"
    rows = ready.post("/api/links/read", {"text": f"{ed2k}\n{LINK}"})[1]["links"]
    assert "PikPak" in rows[0]["doubt"] and rows[1]["doubt"] == ""
    status, said = ready.post("/api/links/send", {"link": ed2k})
    assert status == 400 and "ed2k" in said["error"] and "PikPak" in said["error"] and "磁力連結" in said["error"] and "protocol" not in said["error"] and not ready.downloads.sent
    there.tools.append("Thunder")
    assert ready.post("/api/links/send", {"link": ed2k})[0] == 200
    assert ready.post("/api/openlist", {"act": "choose", "tool": "Thunder"})[0] == 200
    assert ready.post("/api/links/read", {"text": ed2k})[1]["links"][0]["doubt"] == ""


def test_nothing_goes_anywhere_before_it_is_set_up(site):  # noqa: F811
    assert "還沒接上" in site.post("/api/links/send", {"link": LINK})[1]["error"]
    assert json.loads(site("GET", "/api/links")[1]) == {"on": False, "rows": [], "error": ""}


def test_how_far_they_are(ready, there, monkeypatch):
    monkeypatch.setattr(Downloads, "watch", lambda self: None)
    ready.post("/api/links/send", {"link": LINK})
    ready.post("/api/links/send", {"link": B})
    there.tasks["offline_download"][0].update(state=1, progress=45.4)
    there.tasks["offline_download"][1].update(state=7, error="no seeds")
    there.task("offline_download", "download https://example.org/tax.pdf to (/雲端)", 1, 10)  # his own business
    there.task("offline_download_transfer", "transfer [/雲端](/tmp/1/DUNE-007/DUNE-007.mp4) to [/影片](/DUNE-007)", 1, 80)
    there.task("offline_download_transfer", "transfer [/雲端](/tmp/2/DUNE-008.mp4) to [/雲端](/papers)", 1, 80)
    there.task("offline_download_transfer", "transfer [/雲端](/tmp/1/DUNE-007/cover.jpg) to [/影片](/DUNE-007)", 1, 80)  # nothing to look at
    said = json.loads(ready("GET", "/api/links")[1])
    assert (said["on"], said["tool"], said["folder"], said["error"]) == (True, "PikPak", "/影片", "")
    assert [(r["code"], r["name"], r["moves"], r["state"], r["part"], r["error"]) for r in said["rows"]] == [
        ("DUNE-007", "DUNE-007.mp4", True, "run", 80, ""), ("CORAL-012", "CORAL-012.mp4", False, "run", 45, ""), ("", B, False, "failed", 0, "no seeds")]


def test_a_program_on_windows_that_downloads(ready, there):
    there.task("offline_download_transfer", r"transfer [](D:\openlist\temp\qBittorrent\1\[x] DUNE-007 (1)\DUNE-007.mp4) to [/影片](/[x] DUNE-007 (1))", 1, 80)
    assert [(r["code"], r["name"]) for r in json.loads(ready("GET", "/api/links")[1])["rows"]] == [("DUNE-007", "DUNE-007.mp4")]
    partly = ready.downloads._arriving()
    assert partly("D:/films/[x] DUNE-007 (1)/DUNE-007.mp4", 5) and not partly("D:/films/DUNE-007.mp4", 5)


def test_what_runs_comes_first_and_then_the_latest(ready, there):
    """OpenList itself answers in any order."""
    for n, (state, minute) in enumerate([(2, 1), (2, 9), (1, 2), (7, 5), (0, 3)]):
        there.task("offline_download_transfer", f"transfer [/雲端](/tmp/{n}.mp4) to [/影片](/)", state, minute=minute)
    assert [r["name"] for r in json.loads(ready("GET", "/api/links")[1])["rows"]] == ["4.mp4", "2.mp4", "1.mp4", "3.mp4", "0.mp4"]


def test_a_film_has_one_line(ready, there, monkeypatch):
    monkeypatch.setattr(Downloads, "watch", lambda self: None)
    ready.post("/api/links/send", {"link": LINK})
    ready.post("/api/links/send", {"link": LINK})  # the first one had failed
    first, second = there.tasks["offline_download"]
    first.update(state=7, error="no seeds")
    second.update(state=1, progress=100, total_bytes=0, start_time="2026-01-02T03:30:05+08:00")  # still looking for the description of the torrent
    lines = lambda: [(r["code"], r["moves"], r["state"], r["part"]) for r in json.loads(ready("GET", "/api/links")[1])["rows"]]  # noqa: E731
    assert lines() == [("CORAL-012", False, "run", -1)]
    second.update(total_bytes=90_000)  # it has it
    assert lines() == [("CORAL-012", False, "run", -1)]
    second.update(progress=3, total_bytes=5 << 30)
    assert lines() == [("CORAL-012", False, "run", 3)]
    second.update(state=2, progress=100, total_bytes=9)
    move = there.task("offline_download_transfer", "transfer [/雲端](/tmp/1/CORAL-012.mp4) to [/影片](/)", 1, 50, minute=40)
    assert lines() == [("CORAL-012", True, "run", 50)]
    move.update(state=2, progress=100)
    assert lines() == [("CORAL-012", True, "done", 100)]


def test_openlist_was_closed(ready, there):
    there.close()
    said = json.loads(ready("GET", "/api/links")[1])
    assert said["on"] and said["rows"] == [] and "是不是沒開" in said["error"]
    assert "是不是沒開" in json.loads(ready("GET", "/api/openlist")[1])["error"]
    assert "是不是沒開" in ready.post("/api/links/send", {"link": LINK})[1]["error"]


def test_a_film_that_arrives_shows_up_by_itself(ready, there):
    ready.post("/api/links/send", {"link": LINK})
    there.tasks["offline_download"][0].update(state=1)
    move = there.task("offline_download_transfer", "transfer [/雲端](/tmp/1/CORAL-012.mp4) to [/影片](/)", 1, 50)
    until(lambda: ready.downloads._going)
    ready.disk.film("CORAL-012.mp4")
    there.tasks["offline_download"][0].update(state=2)
    move.update(state=2)
    until(lambda: "CORAL-012" in finished(ready.library).films)  # nobody has the page open
    until(lambda: not ready.downloads._watcher.is_alive())  # and it stops asking


def test_a_file_that_is_only_partly_there_waits(ready, there):
    ready.disk.film("CORAL-012/CORAL-012.mp4")
    ready.disk.film("DUNE-007/DUNE-007.mp4")
    move = there.task("offline_download_transfer", "transfer [/雲端](/tmp/1/CORAL-012/CORAL-012.mp4) to [/影片](/CORAL-012)", 1, 50)
    ready("GET", "/api/links")
    ready.library.start()
    films = finished(ready.library).films
    assert "DUNE-007" in films and "CORAL-012" not in films
    move.update(state=2, progress=100)
    ready("GET", "/api/links")
    assert "CORAL-012" in finished(ready.library).films


def until(true) -> None:
    for _ in range(500):
        if true():
            return
        time.sleep(.01)
    raise AssertionError("it never happened")


def test_a_phone_may_hand_links_over_but_not_see_the_connection(ready, there):
    ask, key = connect(ready)
    ours = scan(ask, key)
    assert ask("POST", "/api/links/send", {"link": LINK}, ours)[0] == 200 and there.links() == [LINK]
    assert json.loads(ask("GET", "/api/links", headers=ours)[1])["on"] and ask("GET", "/api/openlist", headers=ours)[0] == 404
    assert ask("POST", "/api/links/send", {"link": LINK}, OURS)[0] == 403  # a stranger


def test_the_key_goes_nowhere_else(there):
    """Whoever answers at the address cannot send the key on."""
    class Elsewhere(Server):
        pass
    from http.server import BaseHTTPRequestHandler

    class Sends(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", there.address + "/api/me")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass
    server = Elsewhere(("127.0.0.1", 0), Sends)
    threading.Thread(target=server.serve_forever, args=(.01,), daemon=True).start()
    with pytest.raises(Trouble, match="不像 OpenList"):
        OpenList(f"http://127.0.0.1:{server.server_port}", KEY).check()
    server.shutdown()
    server.server_close()
    assert there.asked == []


MOVE = "transfer [/雲端](/tmp/1/CORAL-012.mp4) to [/影片](/)"


def test_a_file_that_was_on_its_way_when_the_program_was_closed_still_waits(ready, there, monkeypatch):
    monkeypatch.setattr(downloads, "WATCH_SECONDS", 60)
    ready.disk.film("CORAL-012.mp4", 900)
    move = there.task("offline_download_transfer", MOVE, 1, 50, size=1000 << 20)
    again = Downloads(ready.library)  # as after a new start: it has asked nothing yet
    assert not again._looked[0]
    ready.library.start()
    assert "CORAL-012" not in finished(ready.library).films
    move.update(state=7)  # the disk is full, say: half a film stays behind
    ready.library.start()
    assert "CORAL-012" not in finished(ready.library).films
    ready.disk.film("CORAL-012.mp4", 1000)  # he has put the whole film there himself
    ready.library.start()
    assert "CORAL-012" in finished(ready.library).films


def test_a_move_that_begins_during_the_scan_is_noticed(ready, there, monkeypatch):
    monkeypatch.setattr(downloads, "WATCH_SECONDS", 60)
    ready.disk.film("CORAL-012.mp4", 900)
    from app import library
    real, moves = library.scan, []

    def scan(*args, **more):
        report = real(*args, **more)
        moves or moves.append(there.task("offline_download_transfer", MOVE, 1, 50))
        return report
    monkeypatch.setattr(library, "scan", scan)
    ready.library.start()
    assert "CORAL-012" not in finished(ready.library).films


def test_the_key_is_in_no_message(ready, there):
    there.refuse = f"no such storage, asked by {KEY}"
    said = ready.post("/api/links/send", {"link": LINK})[1]["error"]
    assert "no such storage" in said and KEY not in said
    there.task("offline_download_transfer", MOVE, 7, 0, f"cannot open http://x/?token={KEY}")
    assert "cannot open" in (text := ready("GET", "/api/links")[1].decode()) and KEY not in text


def test_a_long_list_goes_on_after_the_first_hundred(ready):
    text = "\n".join(f"{n:040x}" for n in range(1, 131))
    first = ready.post("/api/links/read", {"text": text})[1]
    assert len(first["links"]) == 100 and first["more"] == 30
    ready.downloads.sent = {r["key"]: {"key": r["key"], "at": "2026-01-02"} for r in first["links"]}
    then = ready.post("/api/links/read", {"text": text})[1]
    assert [r["key"] for r in then["links"][:30]] == [f"{n:040x}" for n in range(101, 131)] and then["more"] == 0


def test_it_looks_again_once_openlist_is_back(ready, there):
    until(lambda: not (ready.downloads._watcher and ready.downloads._watcher.is_alive()))
    there.task("offline_download_transfer", MOVE, 1, 50)
    ready("GET", "/api/links")
    assert ready.downloads._watcher.is_alive()


def test_a_failed_move_hides_no_film_that_was_there_before(ready, there, monkeypatch):
    """OpenList keeps the failed ones for ever, and with a folder of its own as root the end of the path is only the name."""
    monkeypatch.setattr(downloads, "WATCH_SECONDS", 60)
    old, half = ready.disk.film("old/CORAL-012.mp4", 900), ready.disk.film("new/CORAL-013.mp4", 900)
    os.utime(old, (1_700_000_000,) * 2)
    for name in ("CORAL-012", "CORAL-013"):
        there.task("offline_download_transfer", MOVE.replace("CORAL-012", name), 7, 50, size=1000 << 20)
    ready.library.start()
    films = finished(ready.library).films
    assert "CORAL-012" in films and "CORAL-013" not in films and half.exists()


def test_what_openlist_says_about_a_time():
    assert downloads._seconds("2026-01-02T03:04:05.123456789+08:00") == pytest.approx(1767294245.1, abs=.1)
    assert [downloads._seconds(x) for x in ("", "soon")] == [0.0, 0.0] and downloads._seconds("0001-01-01T00:00:00Z") <= 0
    assert downloads._written("/not/there.mp4") == float("inf")


def test_what_he_has_does_not_stand_in_the_way_of_the_rest_of_a_long_list(ready):
    ready.disk.film("CORAL-012.mp4")
    ready.library.start(), finished(ready.library)
    have = "\n".join(f"magnet:?xt=urn:btih:{n:040x}&dn=CORAL-012.mp4" for n in range(1, 121))
    said = ready.post("/api/links/read", {"text": have + "\n" + "\n".join(f"{n:040x}" for n in range(500, 530))})[1]
    assert [r["key"] for r in said["links"][:30]] == [f"{n:040x}" for n in range(500, 530)] and said["more"] == 0 and said["links"][40]["have"]
