"""The server: what it answers, and to whom."""
import gzip
import http.client
import json
import socket
import threading
from types import SimpleNamespace

import pytest

from app import folders
from app.desk import serve
from app.downloads import Downloads
from app.library import Library
from app.phones import Door
from app.server import MOST_BODY
from app.watch import Watch
from conftest import png
from test_library import finished
from test_media import mp4

OURS = {"X-Shelf": "1", "Content-Type": "application/json"}


def started(server) -> int:
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
    return server.server_port


def asker(port: int):
    """ask(method, path, body, headers) -> (status, body, headers)"""
    def ask(method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request(method, path, body=body if body is None or isinstance(body, bytes) else json.dumps(body), headers=headers or {})
        r = c.getresponse()
        answer = r.status, r.read(), dict(r.getheaders())
        c.close()
        return answer
    ask.port = port
    ask.post = lambda path, body: (lambda r: (r[0], json.loads(r[1])))(ask("POST", path, body, OURS))
    return ask


@pytest.fixture
def site(disk, data):
    film = disk.film("ABC-123/ABC-123-CD1.mp4", 30)
    with film.open("r+b") as f:
        f.write(mp4(b"hev1"))
    disk.film("ABC-123/ABC-123-CD2.mp4", 30)
    disk.text("ABC-123/ABC-123-CD1.zh.srt", "1\n00:00:01,000 --> 00:00:02,000\n你好\n")
    disk.picture("ABC-123/ABC-123-fanart.png")
    disk.film("DUNE-007.mkv", 30)
    data.mkdir()
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    finished(library)
    watch = Watch(data / "watch.json")
    downloads = Downloads(library)
    door = Door(library, watch, downloads, 0)
    server = serve(library, watch, downloads, door, 0)
    ask = asker(started(server))
    ask.library, ask.disk, ask.watch, ask.downloads, ask.door = library, disk, watch, downloads, door
    yield ask
    door.shut()
    server.shutdown()
    server.server_close()


def test_starts_without_asking_the_network_for_a_name(data, monkeypatch):
    monkeypatch.setattr(socket, "getfqdn", lambda *a: pytest.fail("this can take half a minute"))
    server = serve(Library(data), Watch(data / "watch.json"), None, None, 0)
    assert server.server_port > 0
    server.server_close()


def test_the_computer_keeps_the_pictures_beside_the_films(site):
    status, _, headers = site("GET", "/picture/ABC-123/cover")
    assert status == 200 and headers["Cache-Control"].startswith("private, max-age=")
    assert site("GET", "/picture/DUNE-007/cover")[2]["Cache-Control"] == "no-store"  # none there: it may come later


def test_a_second_copy_cannot_take_the_same_port(site):
    with pytest.raises(OSError):
        serve(site.library, site.watch, site.downloads, site.door, site.port)


def test_the_page(site):
    status, body, headers = site("GET", "/")
    assert status == 200 and b"ABC-123" in body and headers["Cache-Control"] == "no-store" and "frame-ancestors 'none'" in headers["Content-Security-Policy"] and b"__" + b"DATA__" not in body and b"__NAME__" not in body
    status, zipped, headers = site("GET", "/", headers={"Accept-Encoding": "gzip"})
    assert headers["Content-Encoding"] == "gzip" and gzip.decompress(zipped) == body


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Host": "evil.example:80"}, {"Origin": "http://evil.example"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}])
def test_other_pages_get_nothing(site, headers):
    assert site("GET", "/api/status", headers=headers)[0] == 403
    assert site("GET", "/video/ABC-123/1.mp4", headers=headers)[0] == 403
    assert site("POST", "/api/scan", {}, {**OURS, **headers})[0] == 403


def test_a_link_from_elsewhere_may_open_the_page_but_nothing_else(site):
    link = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}
    assert site("GET", "/", headers=link)[0] == 200 and site("GET", "/api/watch", headers=link)[0] == 403


def test_a_change_needs_our_header(site):
    assert site("POST", "/api/scan", {})[0] == 403


def test_sends_a_film_in_pieces(site):
    whole = mp4(b"hvc1")
    status, body, headers = site("GET", "/video/ABC-123/1.mp4", headers={"Range": "bytes=0-99"})
    assert (status, body, headers["Content-Range"]) == (206, whole[:100], f"bytes 0-99/{30 << 20}")
    assert site("GET", "/video/ABC-123/1.mp4", headers={"Range": f"bytes={30 << 20}-"})[0] == 416
    status, body, headers = site("GET", "/video/ABC-123/2.mp4")
    assert status == 200 and len(body) == 30 << 20 and headers["Accept-Ranges"] == "bytes"


@pytest.mark.parametrize("path", ["/video/ABC-123/3.mp4", "/video/ABC-123/0.mp4", "/video/ABC-999/1.mp4", "/video/DUNE-007/1.mp4", "/subs/ABC-123/2.vtt", "/jasubs/ABC-123/1.vtt",
                                  "/picture/DUNE-007/cover", "/picture/ABC-123/other", "/../settings.json", "/api/other", "/video/../1.mp4"])
def test_there_is_nothing_else_to_get(site, path):
    status, body, _ = site("GET", path)
    assert status == 404 and json.loads(body)["error"]


def test_subtitles_and_pictures(site):
    status, body, headers = site("GET", "/subs/ABC-123/1.vtt")
    assert status == 200 and body.decode().startswith("WEBVTT") and "00:00:01.000 --> 00:00:02.000\n你好" in body.decode() and headers["Content-Type"].startswith("text/vtt")
    status, body, headers = site("GET", "/picture/ABC-123/cover?1234")
    assert (status, body, headers["Content-Type"]) == (200, png(800, 538), "image/png")


def test_the_drawings_of_the_outside_mode_and_no_other_file(site):
    status, body, headers = site("GET", "/comic/scene-1.webp")
    assert (status, headers["Content-Type"], body[8:12]) == (200, "image/webp", b"WEBP")
    assert [site("GET", f"/comic/{name}")[0] for name in ("nothing.webp", "../page.py", "..%2fpage.py", "Scene-1.webp", "scene-1.webp/", "")] == [404] * 6


def test_what_can_be_played(site):
    status, said = site.post("/api/play", {"code": "ABC-123"})
    assert status == 200 and [(p["zh"], p["ja"]) for p in said["parts"]] == [(True, False), (False, False)]
    (site.disk.root / "ABC-123/ABC-123-CD1.mp4").unlink()
    status, said = site.post("/api/play", {"code": "ABC-123"})
    assert status == 503 and "硬碟" in said["error"]


def test_keeps_what_was_watched(site):
    status, said = site.post("/api/watch", {"code": "ABC-123", "action": "part-progress", "pos": 5, "dur": 10, "part": 1, "parts": 2})
    assert status == 200 and said["entry"]["pos"] == 5
    assert json.loads(site("GET", "/api/watch")[1])["ABC-123"]["part"] == 1
    assert site.post("/api/watch", {"code": "ABC-999", "action": "rating", "value": 1})[0] == 404
    assert site.post("/api/watch", {"code": "ABC-123", "action": "rating", "value": 9})[0] == 400


def test_settings_and_folders(site, tmp_path):
    status, said = site.post("/api/settings", {"sources": ["r18", "nfo", "fc2", "jav321"], "on": ["nfo"]})
    assert status == 200 and [(s["id"], s["on"]) for s in said["sources"]] == [("r18", False), ("nfo", True), ("fc2", False), ("jav321", False)]
    status, said = site.post("/api/folders", {"at": str(site.disk.root)})
    assert status == 200 and [f["name"] for f in said["folders"]] == ["ABC-123"] and said["up"] == str(site.disk.root.parent)
    assert site.post("/api/folders", {"at": ""})[1]["folders"]
    for wish in ({"at": "relative"}, {"at": str(tmp_path / "none")}, {"at": 5}):
        assert site.post("/api/folders", wish)[0] == 400
    assert "找不到這個資料夾" in site.post("/api/settings", {"folders": [str(tmp_path / "none")]})[1]["error"]


def test_the_window_for_choosing_a_folder(site, monkeypatch):
    ran, answer = [], SimpleNamespace(returncode=0, stdout="D:\\影片 2".encode())
    monkeypatch.setattr(folders, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(folders.subprocess, "run", lambda command, **more: ran.append(command) or answer)
    assert site.post("/api/folders/ask", {}) == (200, {"window": False, "path": ""}) and not ran  # the page shows its list then
    monkeypatch.setattr(folders, "os", SimpleNamespace(name="nt"))
    assert site.post("/api/folders/ask", {}) == (200, {"window": True, "path": "D:\\影片 2"}) and ran[0][1:] == ["-m", "app.chooser"]
    answer.stdout = b""
    assert site.post("/api/folders/ask", {}) == (200, {"window": True, "path": ""})  # he closed it
    answer.returncode = 1
    assert site.post("/api/folders/ask", {}) == (200, {"window": False, "path": ""})  # it could not be opened
    with folders._window:
        status, said = site.post("/api/folders/ask", {})
    assert status == 400 and "已經開著" in said["error"]
    assert site.post("/api/folders/ask", {})[0] == 200  # and it is free again


def test_names_a_film(site):
    assert site.post("/api/code", {"film": "DUNE-007", "code": "grove-12"}) == (200, {"code": "GROVE-012"})
    finished(site.library)
    assert "GROVE-012" in site.library.films and "DUNE-007" not in site.library.films
    assert "看起來不是番號" in site.post("/api/code", {"film": "GROVE-012", "code": "something"})[1]["error"]
    assert "GROVE-012" in finished(site.library).films  # and what he had typed before stays


@pytest.mark.parametrize("body", [b"", b"[]", b"{", b'{"at": ' + b"[" * 5000])
def test_a_body_that_makes_no_sense(site, body):
    assert site("POST", "/api/folders", body, OURS)[0] == 400


def test_a_body_that_is_too_long_is_not_read(site):
    assert site("POST", "/api/folders", b"", {**OURS, "Content-Length": str(MOST_BODY + 1)})[0] == 400


def test_opens_the_folder_or_the_player_of_the_computer(site, monkeypatch):
    opened = []
    monkeypatch.setattr(folders, "show", lambda path, play: opened.append((path.name, play)))
    assert site.post("/api/open", {"code": "DUNE-007", "file": True}) == (200, {"ok": True}) and site.post("/api/open", {"code": "DUNE-007"})[0] == 200
    assert opened == [("DUNE-007.mkv", True), ("DUNE-007.mkv", False)]
    (site.disk.root / "DUNE-007.mkv").unlink()
    assert site.post("/api/open", {"code": "DUNE-007"})[0] == 404 and len(opened) == 2


def test_desktop_support_and_retry(site):
    status, answer = site.post("/api/support", {})
    assert status == 200 and "ABC-123" not in answer["text"]
    assert site.post("/api/retry", {"code": "MADE-999"})[0] == 400
    assert site.post("/api/update", {"act": "unsupported"})[0] == 400
