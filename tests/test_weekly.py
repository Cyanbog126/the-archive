"""The weekly file of r18.dev, fetched from a site on this computer, with invented films."""
import gzip
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.library import Library
from app.sources import r18, weekly
from test_library import finished, shown

VIDEO = ("content_id", "dvd_id", "title_en", "title_ja", "comment_en", "runtime_mins", "release_date", "sample_url", "maker_id", "label_id", "series_id", "jacket_full_url",
         "jacket_thumb_url", "gallery_full_first", "gallery_full_last", "gallery_thumb_first", "gallery_thumb_last", "site_id", "service_code")
NONE = r"\N"


def film(number: str, code: str = NONE, title: str = "題名", service: str = "digital", site: str = "2") -> list[str]:
    d = f"digital/video/{number}/{number}"
    return [number, code, NONE, title, NONE, "120", "2026-01-02", NONE, "1", "1", NONE, d + "pl", d + "ps", d + "jp-1", d + "jp-2", d + "-1", d + "-2", site, service]


FILMS = [film("1blue00069", "BLUE-069"), film("1blue069", "BLUE-069", service="mono"), film("dune00080", title=r"a\\b\tc\nd '); DROP TABLE film; --"),
         film("abc00001", "ABC-001", "rented", "rental"), film("abc00001", "ABC-001", "elsewhere", site="1"), film("abc00001", "ABC-001", "bought"), film("book00001", service="ebook")]
CAST = [("1blue00069", "7", "2"), ("1blue00069", "8", "1"), ("dune00080", "8", "1"), ("abc00001", "7", "1"), ("abc00001", "7", "1")]


def dump(films: list[list[str]] = FILMS, video: tuple = VIDEO) -> bytes:
    tables = [
        ("derived_actress", ("id", "name_romaji", "image_url", "name_kanji", "name_kana"), [("7", "Hanako", "a.jpg", "山田花子", "やまだはなこ"), ("8", NONE, NONE, "森野こずえ", NONE)]),
        ("source_page", ("id", "body"), [("1", "COPY public.derived_video (content_id) FROM stdin;"), ("2", r"a\tb")]),  # not ours, passed over
        ("derived_category", ("id", "name_en", "name_ja"), [("1", "Drama", "ドラマ")]), ("derived_director", ("id", "name_kanji", "name_kana", "name_romaji"), [("3", "監督太郎", NONE, NONE)]),
        ("derived_maker", ("id", "name_en", "name_ja"), [("1", "M", "北風映像")]), ("derived_label", ("id", "name_ja"), [("1", "レーベル")]), ("derived_series", ("id", "name_ja"), []),
        ("derived_video", video, films), ("derived_video_actress", ("content_id", "actress_id", "ordinality"), CAST),
        ("derived_video_category", ("content_id", "category_id"), [(f[0], "1") for f in films]), ("derived_video_director", ("content_id", "director_id"), [(f[0], "3") for f in films])]
    text = "-- PostgreSQL database dump\nSET statement_timeout = 0;\nCREATE TABLE public.derived_video (content_id text);\n\n"
    for name, columns, rows in tables:
        text += f"COPY public.{name} ({', '.join(columns)}) FROM stdin;\n" + "".join("\t".join(r) + "\n" for r in rows) + "\\.\n\n"
    return text.encode()


class Site(BaseHTTPRequestHandler):
    """r18.dev and the host its file is on."""
    body, asked, breaks, ranges, target = b"", [], 0, True, "/dumps/r18dotdev_dump_2026-01-06.sql.gz"
    lock = threading.Lock()

    def log_message(self, *_) -> None:
        pass

    def do_GET(self) -> None:
        cls = type(self)
        with cls.lock:
            cls.asked.append((self.command, self.path, self.headers.get("Range", "")))
            broken, cls.breaks = cls.breaks > 0, max(cls.breaks - 1, 0)
        if self.path == "/dumps/latest":
            self.send_response(307)
            self.send_header("Location", cls.target if "://" in cls.target else f"http://127.0.0.1:{self.server.server_port}{cls.target}")
            self.end_headers()
            return
        wanted = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", "")) if cls.ranges else None
        data = cls.body[int(wanted[1]):int(wanted[2]) + 1] if wanted else cls.body
        self.send_response(206 if wanted else 200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(data[:len(data) // 2] if broken else data)
        self.close_connection = True

    do_HEAD = do_GET


@pytest.fixture
def site(data, monkeypatch):
    class Mine(Site):
        body, asked = gzip.compress(dump()), []
    server = ThreadingHTTPServer.__new__(ThreadingHTTPServer)
    monkeypatch.setattr("socket.getfqdn", lambda name="": name)  # half a minute in a bad network
    server.__init__(("127.0.0.1", 0), Mine)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    here = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setattr(weekly, "LATEST", here + "/dumps/latest")
    monkeypatch.setattr(weekly, "ADDRESS", re.compile(re.escape(here) + r"/dumps/r18dotdev_dump_(\d{4}-\d\d-\d\d)\.sql\.gz"))
    for name, value in (("BYTES", (10, 10_000_000)), ("MIN_FILMS", 3), ("ROUND_PAUSE", 0), ("ROOM", 1), ("TELL_SECONDS", .01)):
        monkeypatch.setattr(weekly, name, value)
    data.mkdir()
    yield Mine
    server.shutdown()
    server.server_close()


def left_over(data) -> list[str]:
    return sorted(p.name for p in (data / "cache" / "r18_download").rglob("*"))


def test_fetched_packed_and_asked(site, data):
    states = []
    assert weekly.update(lambda state, done, total: states.append(state))
    found = r18.look_up("BLUE-069")
    assert (found["title"], found["runtime"], found["release"], found["maker"], found["label"], found["directors"]) == ("題名", 120, "2026-01-02", "北風映像", "レーベル", ["監督太郎"])
    assert [a["name"] for a in found["cast"]] == ["森野こずえ", "山田花子"] and found["genres"] == ["ドラマ"] and found["gallery"] == "vj:1blue00069:2"
    assert found["cover"] == "https://pics.dmm.co.jp/digital/video/1blue00069/1blue00069pl.jpg"
    assert r18.by_number("dune00080")["title"] == "a\\b\tc\nd '); DROP TABLE film; --"  # text stays text
    assert r18.look_up("ABC-001")["title"] == "bought" and len(r18.look_up("ABC-001")["cast"]) == 1  # one number three times: the adult shop's downloadable one
    assert r18.by_number("book00001") is None and (r18.films(), r18.day()) == (3 + 1, "2026-01-06")
    assert left_over(data) == [] and states[0] == "download" and states[-1] == "pack"


def test_what_we_have_is_not_fetched_again(site):
    told = lambda *a: None  # noqa: E731
    weekly.update(told)
    site.asked.clear()
    assert not weekly.update(told) and [a[0] for a in site.asked] == ["GET", "HEAD"]  # where is the newest, how large is it
    site.target = "/dumps/r18dotdev_dump_2026-01-13.sql.gz"
    assert weekly.update(told) and r18.day() == "2026-01-13"


def asked_bytes(site) -> int:
    return sum(int(a[2].split("-")[1]) - int(a[2][6:].split("-")[0]) + 1 for a in site.asked if a[2])


def test_parts_that_break_off_are_continued(site):
    site.breaks = 2 + weekly.PARTS + 5  # the two questions, every part once, some twice
    assert weekly.update(lambda *a: None) and asked_bytes(site) < 2.1 * len(site.body)  # not from the start again


def test_another_press_goes_on_where_it_stopped(site, data):
    site.breaks = 10_000
    with pytest.raises(weekly.NotGood, match="接著下載"):
        weekly.update(lambda *a: None)
    left = sum(p.stat().st_size for p in (data / "cache" / "r18_download" / "2026-01-06").iterdir())
    assert 0 < left < len(site.body) and r18.day() == ""
    site.breaks = 0
    site.asked.clear()
    assert weekly.update(lambda *a: None) and asked_bytes(site) == len(site.body) - left


def test_a_host_that_sends_everything_for_every_part_is_not_listened_to(site, data):
    site.ranges = False
    with pytest.raises(weekly.NotGood):
        weekly.update(lambda *a: None)
    assert sum(p.stat().st_size for p in (data / "cache").rglob("*") if p.is_file()) < len(site.body)


@pytest.mark.parametrize("what", ["damaged", "cut", "no cast", "column gone", "few"])
def test_a_bad_file_leaves_the_old_one(site, data, monkeypatch, what):
    weekly.update(lambda *a: None)
    before = r18.path().read_bytes()
    site.target = "/dumps/r18dotdev_dump_2026-01-13.sql.gz"
    good = dump()
    if what == "damaged":
        site.body = site.body[:-8] + bytes(8)  # the text is all there, only the sum at the end is wrong
    elif what == "cut":
        site.body = gzip.compress(good[:good.rindex(b"\\.")])  # in the last table
    elif what == "no cast":
        site.body = gzip.compress(good.replace(b"derived_video_actress", b"derived_video_somebody"))
    elif what == "column gone":
        site.body = gzip.compress(dump([f[:-1] for f in FILMS], VIDEO[:-1]))
    else:
        site.body = gzip.compress(dump(FILMS[:3]))
    with pytest.raises(weekly.NotGood):
        weekly.update(lambda *a: None)
    assert r18.path().read_bytes() == before and left_over(data) == []


@pytest.mark.parametrize("target", ["https://example.org/dumps/r18dotdev_dump_2026-01-13.sql.gz", "/dumps/r18dotdev_dump_2026-01-13.sql.gz.exe", "/dumps/../r18dotdev_dump_2026-01-13.sql.gz"])
def test_only_the_expected_address_is_fetched(site, target):
    site.target = target
    with pytest.raises(weekly.NotGood, match="沒有回應"):
        weekly.update(lambda *a: None)
    assert {a[1] for a in site.asked} == {"/dumps/latest"}


def test_the_address_of_the_real_file():
    real = "https://r18dotdev.s3.eu-west-1.wasabisys.com/dumps/r18dotdev_dump_2026-01-06.sql.gz"
    assert weekly.ADDRESS.fullmatch(real)[1] == "2026-01-06"
    for other in (real.replace("https", "http"), real.replace("r18dotdev.s3", "evil.s3"), real.replace(".wasabisys.com", ".wasabisys.com.evil.org"), real + "?x=1"):
        assert not weekly.ADDRESS.fullmatch(other), other


def test_no_room_no_download(site, monkeypatch):
    monkeypatch.setattr(weekly, "ROOM", 10 ** 18)
    with pytest.raises(weekly.NotGood, match="空間不夠"):
        weekly.update(lambda *a: None)
    assert len(site.asked) == 2


def fetched(library: Library) -> Library:
    for _ in range(2000):
        if not library.status()["weekly"]["state"]:
            return finished(library)
        threading.Event().wait(.005)
    raise AssertionError(library.status())


def test_a_press_brings_the_details_to_the_page(site, disk, data):
    disk.film("BLUE-069.mp4"), disk.film("abc 001.mp4")
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    page = shown(finished(library))
    assert [t["found"] for t in page["titles"]] == [False] and len(page["strays"]) == 1 and page["about"]["weekly"] == ""
    library.fetch_weekly()
    library.fetch_weekly()  # pressed twice
    page = shown(fetched(library))
    assert {t["code"]: t["title"] for t in page["titles"]} == {"BLUE-069": "題名", "ABC-001": "bought"} and not page["strays"]  # what the name left open is settled now
    assert page["about"]["weekly"] == library.status()["weekly"]["day"] == "2026-01-06" and len([a for a in site.asked if a[1] == "/dumps/latest"]) == 1
    library.fetch_weekly()
    assert fetched(library).status()["weekly"]["said"] == "已經是最新的一份"
    site.target = "https://example.org/other"
    library.fetch_weekly()
    assert "沒有回應" in fetched(library).status()["weekly"]["said"]
