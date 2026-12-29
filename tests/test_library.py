"""The whole job: folders -> films -> details -> page."""
import json
import os
import time

import pytest

from app.library import SILENT_LIMIT, Library, _below
from app.sources import BY_ID, web
from conftest import weekly_file
from test_sources import FILM

NFO = "<movie><title>溫室的來信</title><num>{0}</num><premiered>2024-05-06</premiered><genre>劇情</genre><genre>單體作品</genre><actor><name>田中花子</name></actor></movie>"


def finished(library: Library) -> Library:
    end = time.monotonic() + 10
    while library.status()["state"] != "idle":
        assert time.monotonic() < end, library.status()
        time.sleep(.005)
    return library


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_a_film_that_may_not_be_opened_is_counted_on_a_nas(tmp_path, disk, monkeypatch):
    disk.film("ABC-123.mp4"), disk.film("ABC-124.mp4").chmod(0)
    monkeypatch.setattr("app.config.server", lambda: True)
    library = Library(tmp_path / "data")
    library.change({"folders": [str(disk.root)]})
    about = shown(finished(library))["about"]
    assert about["locked"] == 1 and about["account"] == os.getuid() and not about["unreadable"]
    again = Library(tmp_path / "data")
    again.start(folders=False)
    assert shown(finished(again))["about"]["locked"] == 1, "kept in the list on the disk"
    disk.film("mystery.mp4", 50).chmod(0)  # not in any list
    disk.film("other/ABC-125.mp4").chmod(0)
    library.start()
    assert shown(finished(library))["about"]["locked"] == 2
    library.name_files("-", film="ABC-125")  # he does not want to see it
    library.start()
    assert shown(finished(library))["about"]["locked"] == 1
    (disk.root / "ABC-124.mp4").chmod(0o644)
    library.start()
    assert "locked" not in shown(finished(library))["about"]


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_what_lies_beside_a_film_is_read_once_it_may_be(tmp_path, disk):
    """The right to read changes neither size nor date of a file."""
    disk.film("ABC-123.mp4")
    beside = disk.text("ABC-123.nfo", NFO.format("ABC-123"))
    beside.chmod(0)
    library = Library(tmp_path / "data")
    library.change({"folders": [str(disk.root)]})
    assert "溫室的來信" not in json.dumps(shown(finished(library)), ensure_ascii=False)
    beside.chmod(0o644)
    library.start()
    assert "溫室的來信" in json.dumps(shown(finished(library)), ensure_ascii=False)


@pytest.mark.skipif(os.name == "nt" or os.getuid() == 0, reason="everything may be read there")
def test_a_folder_that_is_gone_is_not_one_without_the_right(tmp_path, disk):
    (disk.root / "shut").mkdir()
    disk.film("gone/ABC-123.mp4")
    library = Library(tmp_path / "data")
    library.change({"folders": [str(disk.root / "gone"), str(disk.root / "shut")]})
    finished(library)
    (disk.root / "gone").rename(disk.root / "away")
    library.start()
    about = shown(finished(library))["about"]
    assert about["unreadable"] and "denied" not in about
    (disk.root / "shut").chmod(0)
    library.start()
    about = shown(finished(library))["about"]
    (disk.root / "shut").chmod(0o755)
    assert len(about["unreadable"]) == 2 and about["denied"] == 1


def test_below_many_roots():
    here = os.path.abspath(os.sep)
    root = lambda *parts: os.path.join(here, *parts)  # noqa: E731
    inside = _below((root("films", "a"), root("films", "b") + os.sep))
    assert inside(root("films", "a")) and inside(root("films", "a", "x", "y.mp4")) and inside(root("films", "b", "y.mp4"))
    assert not inside(root("films")) and not inside(root("films", "ab")) and not inside(os.path.join("films", "a")) and not inside("")
    assert not _below(())(root("films")) and _below((here,))(root("films"))


def shown(library: Library) -> dict:
    """The data as the page gets it."""
    text = library.page.body.decode()
    begin = text.index('{"stats":')
    return json.JSONDecoder().raw_decode(text[begin:])[0]


@pytest.fixture
def library(disk, data) -> Library:
    disk.film("ABC-123/ABC-123.mp4")
    disk.film("DUNE-007/DUNE-007-C.mkv")
    disk.text("DUNE-007/DUNE-007.nfo", NFO.format("DUNE-007"))
    disk.picture("DUNE-007/DUNE-007-fanart.png")
    disk.film("holiday video.mp4")
    weekly_file(data / "r18.sqlite", [FILM])
    data.mkdir(exist_ok=True)
    made = Library(data)
    made.change({"folders": [str(disk.root)]})
    return finished(made)


def test_choosing_a_folder_brings_the_library(library, disk):
    page = shown(library)
    films = {t["code"]: t for t in page["titles"]}
    assert films["ABC-123"]["title"] == "晴れの日の約束" and films["ABC-123"]["genres"] == ["ドラマ", "旅行"]
    assert films["DUNE-007"]["title"] == "溫室的來信" and films["DUNE-007"]["genres"] == ["ドラマ"] and films["DUNE-007"]["cover"].startswith("/picture/DUNE-007/cover?")
    assert library.picture("DUNE-007", "cover").name == "DUNE-007-fanart.png" and library.picture("ABC-123", "cover") is None
    rows = {r["code"]: r["subtitle_type"] for r in page["library"]}
    assert rows == {"ABC-123": "none", "DUNE-007": "burned-in"}
    assert [s["path"] for s in page["strays"]] == [str(disk.root / "holiday video.mp4")]
    names = {a["kanji"]: a["codes"] for a in page["actresses"]}  # 田中花子 is the former name of 山田花子
    assert sorted(names["山田花子（田中花子）"]) == ["ABC-123", "DUNE-007"] and page["about"]["version"] == library.status()["version"]


def test_a_picture_with_other_content_gets_another_address(library, disk, data):
    cover = lambda lib: next(t["cover"] for t in shown(lib)["titles"] if t["code"] == "DUNE-007")  # noqa: E731
    path, first = library.picture("DUNE-007", "cover"), cover(library)
    library.start()
    assert cover(finished(library)) == first == cover(Library(data))  # nothing happened to it: what the browser kept still counts
    path.write_bytes(path.read_bytes() + b"other")
    library.start()
    second = cover(finished(library))
    assert second != first and second.startswith("/picture/DUNE-007/cover?")
    away = disk.root.with_name("away")
    disk.root.rename(away)
    library.start()
    assert cover(finished(library)) == second  # the disk is only away


def test_nothing_in_the_folders_changes(library, disk):
    before = disk.state()
    library.start()
    finished(library)
    library.name_files("GROVE-001", path=str(disk.root / "holiday video.mp4"))
    library.start()
    finished(library)
    assert disk.state() == before


def test_a_file_gets_the_code_somebody_types(library, disk):
    path = str(disk.root / "holiday video.mp4")
    assert library.name_files("grove 1", path=path) == "GROVE-1"
    library.start()
    assert "GROVE-1" in finished(library).films and not shown(library)["strays"]
    library.name_files("-", film="GROVE-1")
    library.start()
    page = shown(finished(library))
    assert "GROVE-1" not in library.films and page["about"]["skipped"] == [path]
    library.name_files("", path=path)
    library.start()
    assert len(shown(finished(library))["strays"]) == 1


def test_does_not_name_what_is_not_there(library):
    with pytest.raises(ValueError):
        library.name_files("GROVE-001", path="/somewhere/else.mp4")


def test_the_next_start_shows_the_library_at_once(library, data):
    again = Library(data)
    assert again.status()["version"] == library.status()["version"] and set(again.films) == {"ABC-123", "DUNE-007"}
    assert again.picture("DUNE-007", "cover").name == "DUNE-007-fanart.png"


def test_the_films_stay_while_their_disk_is_away(library, disk):
    away = disk.root.with_name("away")
    disk.root.rename(away)
    library.start()
    page = shown(finished(library))
    assert set(library.films) == {"ABC-123", "DUNE-007"} and page["about"]["unreadable"] == [str(disk.root)]
    away.rename(disk.root)


def test_a_source_that_is_off_says_nothing(library):
    library.change({"on": ["nfo"]})
    films = {t["code"]: t for t in shown(finished(library))["titles"]}
    assert not films["ABC-123"]["found"] and films["DUNE-007"]["found"]


def test_only_what_is_missing_goes_to_a_web_site(library, monkeypatch):
    asked = []
    monkeypatch.setattr(web, "ask", lambda *a, **k: pytest.fail("the network was asked"))
    monkeypatch.setitem(BY_ID, "jav321", type(BY_ID["jav321"])(**{**BY_ID["jav321"].__dict__, "look_up": lambda code: asked.append(code)}))
    library.change({"on": ["nfo", "r18", "jav321"]})
    finished(library)
    assert asked == []  # both films are known
    library.change({"on": ["nfo", "jav321"]})
    finished(library)
    assert asked == ["ABC-123"]
    library.start()
    finished(library)
    assert asked == ["ABC-123"]  # not known there: asked again after a week


def test_a_site_that_stays_silent_is_left_alone(disk, data, monkeypatch):
    for n in range(8):
        disk.film(f"ABC-{100 + n}.mp4")
    asked = []

    def silent(code):
        asked.append(code)
        raise web.Silent("no answer")
    monkeypatch.setitem(BY_ID, "jav321", type(BY_ID["jav321"])(**{**BY_ID["jav321"].__dict__, "look_up": silent}))
    data.mkdir()
    library = Library(data)
    library.change({"on": ["jav321"], "folders": [str(disk.root)]})
    finished(library)
    assert len(asked) == SILENT_LIMIT and len(library.films) == 8 and not library.status()["error"]
    assert library.answers["jav321"].due("ABC-100")


def test_the_number_of_a_site_leads_to_the_weekly_file(disk, data, monkeypatch):
    disk.film("ZED-900.mp4")
    weekly_file(data / "r18.sqlite", [{**FILM, "content_id": "h_99zed900x", "dvd_id": None}])
    monkeypatch.setitem(BY_ID, "jav321", type(BY_ID["jav321"])(**{**BY_ID["jav321"].__dict__, "look_up": lambda code: {"title": "短い題", "number": "h_99zed900x"}}))
    library = Library(data)
    library.change({"on": ["r18", "jav321"], "folders": [str(disk.root)]})
    assert shown(finished(library))["titles"][0]["genres"] == ["ドラマ", "旅行"]
    library.start()
    assert shown(finished(library))["titles"][0]["genres"] == ["ドラマ", "旅行"]  # still so when nobody asks the site again


def test_an_error_is_told_and_the_next_scan_works(library, monkeypatch):
    look = Library._look
    monkeypatch.setattr(Library, "_look", lambda self: 1 / 0)
    library.start()
    assert "掃描中斷了" in finished(library).status()["error"]
    monkeypatch.setattr(Library, "_look", look)
    library.start()
    assert finished(library).status()["error"] == ""


def test_a_manual_compound_code_survives_a_scan(library, disk):
    name = str(disk.root / "holiday video.mp4")
    assert library.name_files("xxx-av-22802", path=name) == "XXX-AV-22802"
    library.start()
    assert "XXX-AV-22802" in finished(library).films


def test_series_from_the_weekly_file_and_local_sets(disk, data):
    import sqlite3

    db = weekly_file(data / "r18.sqlite", [{**FILM, "series_id": 9}])
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO series VALUES (9, '  North Coast  ')")
    conn.close()
    disk.film("ABC-123.mp4")
    disk.film("SEA-234.mp4")
    disk.text("SEA-234.nfo", "<movie><title>Harbour</title><set><name>Bay &amp; Hill</name></set></movie>")
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    assert {t["code"]: t.get("series") for t in shown(finished(library))["titles"]} == {"ABC-123": "North Coast", "SEA-234": "Bay & Hill"}


def test_upgrading_reads_series_from_an_unchanged_nfo_once(disk, data):
    path = disk.text("ABC-123.nfo", "<movie><title>Bay</title><set>North</set></movie>")
    lib = Library(data)
    lib.facts.get("nfo", str(path), lambda _: {"code": "", "title": "Bay"})
    lib.facts.save()
    assert lib._read_nfo(str(path))["series"] == "North"
    lib.facts.save()
    assert lib.facts.get("nfo", str(path), lambda _: pytest.fail("read twice"))["series"] == "North"


def test_a_typed_code_of_two_words_keeps_the_nfo_that_says_the_same(disk, data):
    disk.film("ABC-DE-123.mp4")
    disk.text("ABC-DE-123.nfo", "<movie><title>森の話</title><num>ABC-DE-123</num></movie>")
    disk.film("DE-124.mp4")
    disk.text("DE-124.nfo", "<movie><title>海の話</title><num>ABC-DE-124</num></movie>")
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    finished(library)
    library.name_files("ABC-DE-123", film=next(c for c in library.films if c.endswith("123")))
    library.start()
    finished(library)
    assert {t["code"]: t["title"] for t in library._shown["titles"]} == {"ABC-DE-123": "森の話", "DE-124": "海の話"}
