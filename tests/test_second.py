"""Regression cases for the second Windows package, using invented files."""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import names, nfo, page, rename, scan
from app.cache import FileFacts
from app.library import Library
from app.sources import web
from test_library import finished, shown


@pytest.mark.parametrize("pick", ["ABC-123", "DEF-456"])
def test_conflict_waits_for_the_owner(data, disk, pick):
    path = disk.film("ABC-123 title.mp4")
    disk.text("ABC-123 title.nfo", "<movie><num>DEF-456</num><title>Elsewhere</title></movie>")
    disk.picture("poster.png")
    before = disk.state()
    lib = Library(data)
    lib.change({"folders": [str(disk.root)]})
    row, = shown(finished(lib))["strays"]
    assert (row["guess"], row["conflict"]) == ("ABC-123", "DEF-456")
    assert not rename.plan(lib.films.values())
    assert not page.for_phone(shown(lib))["strays"]
    lib = Library(data)
    assert lib.result.strays[0].conflict == "DEF-456"
    lib.name_files(pick, path=str(path))
    lib.start()
    film = finished(lib).films[pick]
    assert bool(film.nfo) == bool(film.pictures) == (pick == "DEF-456")
    assert ("Elsewhere" in str(shown(lib)["titles"])) == (pick == "DEF-456")
    assert disk.state() == before


def test_spelling_and_nested_fields(disk):
    disk.film("ABC-123.mp4")
    body = "<movie><num>abc00123</num><year>2025</year><actors><actor><name>Rain</name></actor></actors></movie>"
    disk.text("ABC-123.nfo", body)
    assert scan.scan([str(disk.root)]).films[0].nfo
    record = nfo.parse(body.encode())
    assert record["cast"] == [{"name": "Rain"}] and record["release"] == "2025"


@pytest.mark.parametrize("code", ["S2MBD-001", "259LUXU-12345"])
def test_prefix_is_never_lost(code):
    assert names.read(code, lambda other: other != code).code == code


@pytest.mark.parametrize("name, code", [("0912ABC-123", "ABC-123"), ("site.com-0912abc-123-h264", "ABC-123"), ("2024ABC-123", "ABC-123"), ("01ABC-123", "ABC-123"), ("9ABC-123", "ABC-123"),
                                        ("3DSVR-123", "3DSVR-123"), ("3DSVR-0123", "3DSVR-0123"), ("300MIUM-852", "300MIUM-852"), ("T28-567", "T28-567"), ("S2MBD-001", "S2MBD-001")])
def test_digits_in_front_of_a_code(name, code):
    found = names.read(name)
    assert found.code == code and found.sure


@pytest.mark.parametrize("name", ["1080pABC-123", "60fpsABC-123"])
def test_a_size_in_front_is_no_part_of_the_label(name):
    assert names.read(name) is None or not names.read(name).code.startswith(("P", "FPS"))


@pytest.mark.parametrize("name, noted", [("LUXU-1234", "259LUXU-1234"), ("259LUXU-1234", "LUXU-1234"), ("300MIUM-852", "MIUM-852"), ("SERO-0011", "SERO-011"), ("3DSVR-0123", "DSVR-0123")])
def test_two_spellings_are_no_conflict(disk, name, noted):
    disk.film(name + ".mp4")
    disk.text(name + ".nfo", f"<movie><num>{noted}</num><title>Small</title></movie>")
    report = scan.scan([str(disk.root)], read_nfo=lambda path: nfo.parse(Path(path).read_bytes()))
    assert [f.code for f in report.films] == [name] and report.films[0].nfo and not report.strays


@pytest.mark.parametrize("name, noted", [("ABC-123", "ABD-123"), ("ABC-123", "ABC-1230"), ("300MIUM-852", "300MAAN-852"), ("T28-567", "T38-567")])
def test_other_films_stay_a_conflict(disk, name, noted):
    disk.film(name + ".mp4")
    disk.text(name + ".nfo", f"<movie><num>{noted}</num><title>Small</title></movie>")
    report = scan.scan([str(disk.root)], read_nfo=lambda path: nfo.parse(Path(path).read_bytes()))
    assert not report.films and [s.conflict for s in report.strays] == [noted]


@pytest.mark.parametrize("code", ["n0123", "k1234"])
def test_short_codes_need_confirmation(code):
    guess = names.read(code)
    assert guess.code == "TOKYO-HOT-" + code.upper() and not guess.sure


def test_broken_date():
    assert scan._added(SimpleNamespace(st_birthtime=10**25)) == ""


def test_interrupted_body(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess([], 18, "half\n200 https://example.invalid/"))
    with pytest.raises(web.Silent):
        web.ask("https://example.invalid/", pause=0)


def test_small_change_in_one_second(disk, data):
    p = disk.text("sample.nfo", "old")
    facts = FileFacts(data / "cache.json")
    stamp = 1700000000000000000
    for i, s in enumerate(("old", "new")):
        p.write_text(s)
        os.utime(p, ns=(stamp, stamp + i * 400000000))
        assert facts.get("nfo", str(p), lambda _: p.read_text()) == s


def test_one_unreadable_subtree(disk, data, monkeypatch):
    lost = disk.film("out/ABC-123.mp4").parent
    disk.film("out/ABC-124.mp4")
    disk.film("out/mystery.mp4")
    disk.film("in/ABC-123.mp4")
    lib = Library(data)
    lib.change({"folders": [str(disk.root)]})
    finished(lib)
    original = os.scandir

    def blocked(path):
        if str(path) == str(lost):
            raise PermissionError
        return original(path)
    with monkeypatch.context() as m:
        m.setattr(os, "scandir", blocked)
        lib.start()
        assert set(finished(lib).films) == {"ABC-123", "ABC-124"}
        assert len(lib.films["ABC-123"].copies) == 2 and lib.result.strays
        lib.change({"folders": [str(disk.root / "in")]})
        assert set(finished(lib).films) == {"ABC-123"} and not lib.result.strays
        assert len(lib.films["ABC-123"].copies) == 1


def test_parts_editions_and_missing_segments(disk):
    for stem in ("ABC-101", "ABC-101-CD1", "ABC-102-CD1", "ABC-102-CD3", "ABC-103partA", "ABC-103partB",
                 "ABC-104_1", "ABC-104_2", "ABC-105_1", "ABC-105_2", "ABC-106"):
        disk.film(stem + ".mp4")
    for code in ("ABC-104", "ABC-105"):
        disk.text(code + ".nfo", "<movie><runtime>100</runtime></movie>")
    measured = []

    def measure(path):
        measured.append(path)
        return {"seconds": 5990 if "104" in path else 3000}
    films = {f.code: f for f in scan.scan([str(disk.root)], measure=measure).films}
    assert len(films["ABC-101"].copies) == 2
    assert len(films["ABC-102"].files) == 2 and page.row(films["ABC-102"], 1)["missing"] == [2]
    assert len(films["ABC-103"].files) == 2
    assert len(films["ABC-104"].copies) == 2 and len(films["ABC-105"].files) == 2
    assert not any("106" in p for p in measured)


def test_retry_questions_only_one_code_and_obeys_switches(data, disk, monkeypatch):
    from dataclasses import replace
    from app.sources import BY_ID
    calls = []

    def lookup(code):
        calls.append(code)
        if len(calls) == 1:
            raise web.Silent("never expose /SECRET/path")
        return None if len(calls) < 3 else {"title": "Found"}

    monkeypatch.setitem(BY_ID, "jav321", replace(BY_ID["jav321"], look_up=lookup))
    for code in ("ABC-123", "ABC-124"):
        disk.film(code + ".mp4")
    lib = Library(data)
    lib.change({"folders": [str(disk.root)], "on": ["r18", "jav321"]})
    why = shown(finished(lib))["about"]["why"]
    assert len(calls) == 2 and why[calls[0]]["jav321"] == "silent" and why[calls[1]]["jav321"] == "absent"
    assert why[calls[0]]["r18"] == "unavailable" and "SECRET" not in str(why)
    assert "why" not in page.for_phone(shown(lib))["about"]
    assert not lib.answers["jav321"].due(calls[1])
    lib.retry(calls[1])
    assert calls[1] not in finished(lib).unknown() and calls == [calls[0], calls[1], calls[1]]
    lib.change({"on": ["nfo"]})
    finished(lib).retry(calls[0])
    assert shown(finished(lib))["about"]["why"][calls[0]]["jav321"] == "off"
    assert len(calls) == 3
    with pytest.raises(ValueError):
        lib.retry("ABC-999")


def test_support_message_has_a_fixed_vocabulary(data, disk, monkeypatch):
    import platform
    from app import config
    monkeypatch.setattr(platform, "node", lambda: "private-node")
    disk.film("ABC-123 private-title.mp4")
    lib = Library(data)
    lib.change({"folders": [str(disk.root)]})
    finished(lib).job["error"] = "ABC-123 private-title private-node " + str(data) + " secret"
    message = lib.support()
    assert config.VERSION in message and "nfo" in message and "1 部" in message
    assert all(word not in message for word in ("private", "ABC-123", "secret", str(data), str(disk.root)))


def test_the_guide_names_actual_buttons():
    import re
    root = Path(__file__).resolve().parents[1]
    guide = (root / "給AI看的說明.txt").read_text(encoding="utf-8-sig")
    labels = re.findall("【([^】]+)】", guide)
    assert len(set(labels)) >= 14
    scripts = "\n".join(p.read_text(encoding="utf-8") for p in (root / "app/web").glob("*.js") if p.name != "help.js")
    assert not [label for label in labels if label not in scripts]


def test_short_code_stays_a_suggestion_even_with_an_answer():
    assert not names.read("N0123", lambda _: True).sure
    assert names.named("GROVE-1", Path("GROVE-1.mp4")).part == 0


def test_database_id_is_not_a_conflicting_code(disk):
    disk.film("ABC-123.mp4")
    disk.text("ABC-123.nfo", "<movie><id>tt12345</id><title>Small</title></movie>")
    assert scan.scan([str(disk.root)]).films[0].nfo


def test_split_across_two_folders_keeps_the_offline_piece(disk, data, monkeypatch):
    path = disk.film("ABC-123/CD1/movie.mp4")
    lost = disk.film("ABC-123/CD2/movie.mp4").parent
    lib = Library(data)
    lib.change({"folders": [str(disk.root)]})
    assert len(finished(lib).films["ABC-123"].files) == 2
    original = os.scandir

    def blocked(folder):
        if str(folder) == str(lost):
            raise PermissionError
        return original(folder)

    with monkeypatch.context() as m:
        m.setattr(os, "scandir", blocked)
        lib.start()
        assert len(finished(lib).films["ABC-123"].files) == 2
        assert shown(lib)["about"]["offline"] == 1
        assert lib.films["ABC-123"].files[0].path == str(path)
    lib.start()
    assert len(finished(lib).films["ABC-123"].files) == 2
    assert not shown(lib)["about"].get("offline")
