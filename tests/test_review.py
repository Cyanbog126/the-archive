"""Regression cases from the pre-release review. Only invented media and local services."""
import os
from dataclasses import replace
from unittest.mock import patch

import pytest

from app import copies, downloads, openlist, rename, subtitles
from app.library import Library
from app.sources import r18, weekly
from conftest import weekly_file
from test_copies import copy, write
from test_library import finished
from test_measure import FILM, mp4
from test_namesakes import NEW, OLD
from test_rename import Shelf
from test_sources import FILM as FILM_ROW


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(rename, "STILL_SECONDS", -1)


def test_preview_identifies_files(disk, data):
    old = disk.film("abc-123 test.mp4", 40)
    disk.text("abc-123 test - notes.docx", "notes")
    one = Shelf(disk, data)
    row = one.rows()["ABC-123"]
    old.rename(old.with_suffix(".away"))
    disk.film(old.name, 40)
    one.look()
    one.renames.start([row["id"]])
    finished(one.library)
    assert old.exists() and one.renames.last["changed"] == 1
    assert row["doubt"] and not row["beside"]


def test_undo_leaves_a_film_that_took_the_name(disk, data):
    disk.film("abc-123 test.mp4", 40)
    disk.text("abc-123 test.zh.srt", "test")
    disk.film("abc-124 test.mp4", 41)
    one = Shelf(disk, data)
    assert one.do("ABC-124")["films"] == one.do("ABC-123")["films"] == 1
    target = disk.root / "ABC-123.mp4"
    target.rename(disk.root / "elsewhere")
    disk.text(target.name, "test")
    again = Shelf(disk, data)
    said = again.undo()
    assert said["films"] == 0 and "abc-123 test.mp4" in said["failed"][0]["why"]  # he learns the old name
    assert target.read_text() == "test" and (disk.root / "ABC-123.zh.srt").exists()
    assert again.undo()["films"] == 1 and (disk.root / "abc-124 test.mp4").exists() and not again.renames.batches  # what is older can still be taken back


def test_undo_after_the_files_beside_were_written_anew(disk, data):
    disk.film("abc-123 test.mp4", 40)
    for end in (".nfo", ".srt"):
        disk.text("abc-123 test" + end, "old")
    one = Shelf(disk, data)
    one.do()
    disk.text("ABC-123.nfo", "<movie><num>ABC-123</num></movie>")  # in place, as Jellyfin does
    disk.text("new", "another subtitle").replace(disk.root / "ABC-123.srt")
    assert one.undo() == {"act": "undo", "films": 1, "failed": [], "changed": 0}
    assert sorted(p.name for p in disk.root.iterdir()) == ["abc-123 test.mp4", "abc-123 test.nfo", "abc-123 test.srt"]
    assert (disk.root / "abc-123 test.srt").read_text() == "another subtitle"


def test_what_goes_along_with_a_film(disk, data):
    disk.film("abc-123 test.mp4", 40)
    along = {"idx", "sub", "sup", "smi", "ja.srt", "ass", "mka", "nfo", "jpg", "bif"}
    for end in (*along, "txt", "docx"):
        disk.text("abc-123 test." + end, "x")
    Shelf(disk, data).do()
    assert {p.name for p in disk.root.iterdir()} == {"ABC-123.mp4", "abc-123 test.txt", "abc-123 test.docx", *(f"ABC-123.{end}" for end in along)}


def test_what_he_said_goes_along_with_a_folder(disk, data):
    disk.film("x/a/holiday.mp4", 300), disk.film("x/ad.mp4", 301)
    lib = Library(data)
    lib.change({"folders": [str(disk.root / "x")]})
    finished(lib).name_files("ABC-123", path=str(disk.root / "x/a/holiday.mp4"))
    lib.name_files("-", path=str(disk.root / "x/ad.mp4"))
    (disk.root / "x").rename(disk.root / "y")
    lib.change({"folders": [str(disk.root / "y")]})
    assert set(finished(lib).films) == {"ABC-123"} and lib.result.skipped == (str(disk.root / "y/ad.mp4"),)
    lib.name_files("", film="ABC-123")  # taken back: the old place must not bring it back
    lib.start()
    assert not finished(lib).films and len(lib.result.strays) == 1
    lib.start()
    assert not finished(lib).films


def test_a_file_left_out_can_be_taken_back_after_its_folder_moved(disk, data):
    disk.film("x/holiday.mp4", 300)
    one = Shelf(disk, data)
    one.library.name_files("-", path=str(disk.root / "x/holiday.mp4"))
    (disk.root / "x").rename(disk.root / "y")
    one.look()
    assert one.library.result.skipped == (str(disk.root / "y/holiday.mp4"),)
    one.library.name_files("", path=str(disk.root / "y/holiday.mp4"))
    one.look()
    assert not one.library.result.skipped and len(one.library.result.strays) == 1


@pytest.mark.skipif(os.name == "nt", reason="links need a right of their own there")
def test_undo_leaves_a_link_beside_a_film(disk, data):
    disk.film("abc-123 test.mp4", 40)
    disk.text("abc-123 test.srt", "test")
    one = Shelf(disk, data)
    one.do()
    (disk.root / "ABC-123.srt").unlink()
    (disk.root / "ABC-123.srt").symlink_to(disk.text("other", "x"))
    assert one.undo()["films"] == 1 and not one.library.job["error"] and (disk.root / "abc-123 test.mp4").exists()


def test_what_he_said_does_not_go_to_one_of_two(disk, data):
    disk.film("x/holiday.mp4", 300)
    one = Shelf(disk, data)
    one.library.name_files("ABC-123", path=str(disk.root / "x/holiday.mp4"))
    (disk.root / "x").rename(disk.root / "y")
    disk.film("z/holiday.mp4", 300)
    one.look()
    assert not one.library.films and len(one.library.result.strays) == 2


def test_the_library_keeps_its_titles_while_a_folder_is_added(disk, data, monkeypatch):
    from app import library

    disk.film("a/ABC-123.mp4"), disk.film("b/ABC-124.mp4")
    weekly_file(data / "r18.sqlite", [FILM_ROW])
    lib = Library(data)
    lib.change({"folders": [str(disk.root / "a")]})
    before, seen, really = finished(lib).page.body, [], library.scan
    monkeypatch.setattr(library, "scan", lambda *a, **k: (seen.append(lib.page.body), really(*a, **k))[1])
    lib.change({"folders": [str(disk.root / "a"), str(disk.root / "b")]})
    assert set(finished(lib).films) == {"ABC-123", "ABC-124"} and seen == [before]


def test_unmount_and_remove(disk, data):
    a, b = disk.root / "film", disk.root / "film2"
    disk.film("film/ABC-123.mp4", 70)
    other = disk.film("film2/ABC-123.mp4", 60)
    disk.film("film2/ABC-124.mp4")
    disk.picture("film2/ABC-124.png")
    lib = Library(data)
    lib.change({"folders": [str(a), str(b)]})
    finished(lib).choose("ABC-123", str(other))
    a.rename(disk.root / "gone")
    lib.change({"folders": [str(a)]})
    assert lib.picture("ABC-124", "cover") is None
    for view in (finished(lib), Library(data)):
        assert set(view.films) == {"ABC-123"}
        assert len(view.films["ABC-123"].copies) == 1
        assert str(b) not in view.films["ABC-123"].files[0].path
    with patch.object(lib, "start"):
        lib.change({"folders": []})
    assert not lib.films and not Library(data).films


def test_manual_corrections_are_scoped_and_validated(disk, data):
    path = str(disk.film("A/movie.mp4"))
    disk.film("B/movie.mp4")
    one = Shelf(disk, data)
    lib = one.library
    lib.name_files("ABC-123", path=path)
    one.look()
    assert len(lib.result.strays) == 1
    with pytest.raises(ValueError):
        lib.name_files("oops", film="ABC-123")
    assert lib.said() == {"ABC-123"}


def test_nfo_toggle_and_unsupported_encoding(disk, data):
    disk.film("movie.mp4")
    disk.text("movie.nfo", "<movie><num>ABC-123</num></movie>")
    disk.film("ABC-124.mp4")
    disk.text("ABC-124.nfo", '<?xml version="1.0" encoding="Big5"?><movie/>')
    lib = Shelf(disk, data).library
    assert set(lib.films) == {"ABC-123", "ABC-124"}
    lib.change({"on": []})
    assert set(finished(lib).films) == {"ABC-124"}


def test_whole_and_parts(disk, data):
    for suffix in ("", "-CD1", "-CD2"):
        disk.film("ABC-123" + suffix + ".mp4")
    assert sorted(len(c.files) for c in Shelf(disk, data).library.films["ABC-123"].copies) == [1, 2]


def test_no_destructive_copy_advice():
    assert copies.advice([copy(6), copy(6)], 0, 2)["keep"] is None
    assert copies.advice([copy(6), copy(6, minutes=10)], 0)["keep"] is None
    assert not copies.as_good(copy(6), copy(6, ja_subs=("ja.srt",)))
    assert not copies.as_good(copy(6), replace(copy(6), files=copy(3).files * 2))


def test_namesake_choice_updates_runtime(disk, data):
    weekly_file(data / "r18.sqlite", [NEW, OLD])
    for folder, minutes in (("A", 121), ("B", 89)):
        write(disk, folder + "/ABC-123.mp4", mp4(FILM, seconds=minutes * 60), 60)
    lib = Shelf(disk, data).library
    other = lib.films["ABC-123"].copies[1]
    assert lib.choose("ABC-123", other.files[0].path)["same"]["seconds"] == other.seconds


def test_catalog_alternate(data):
    weekly_file(data / "r18.sqlite", [{**OLD, "dvd_id": "ABC123", "content_id": "48abc123r"}])
    assert r18.look_up("ABC-123") and r18.editions("ABC-123")


def test_bad_cue_and_size_limit(disk, monkeypatch):
    p = disk.text("a.ass", "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,OK\nDialogue: 0,missing,0:00:03.00,Default,,0,0,0,,bad")
    assert "OK" in subtitles.to_vtt(p) and "bad" not in subtitles.to_vtt(p)
    monkeypatch.setattr(subtitles, "MOST_BYTES", 20)
    with pytest.raises(ValueError):
        subtitles.to_vtt(p)


def test_fast_completion_and_disconnect(data, monkeypatch):
    dl = downloads.Downloads(Library(data))
    dl.setup = downloads.Setup("http://127.0.0.1", "dummy-value", "local", "/a")
    task = openlist.Task("t", True, "transfer [X](/src/ABC-123.mp4) to [a](/)", "done", 100, "", "")
    monkeypatch.setattr(downloads, "FRESH_SECONDS", 0)
    with patch.object(openlist.OpenList, "tasks", return_value=[task]) as tasks, patch.object(dl.library, "start") as start:
        dl.state()
        dl.state()
        assert start.call_count == 1
        tasks.return_value = [replace(task, state="run")]
        dl.state()
        assert dl._arriving()("/films/ABC-123.mp4", 5)
        dl.forget()
        assert not dl._arriving()("/films/ABC-123.mp4", 5)


def test_what_ends_while_openlist_is_asked_is_not_left_out(data, monkeypatch):
    """The running ones and the finished ones are two questions: a film that ends in between is in both answers."""
    dl = downloads.Downloads(Library(data))
    dl.setup = downloads.Setup("http://127.0.0.1", "dummy-value", "local", "/a")
    ends = openlist.Task("t", True, "transfer [X](/src/ABC-123.mp4) to [a](/)", "done", 100, "", "")
    waiting = []
    with patch.object(openlist.OpenList, "tasks", return_value=[replace(ends, state="run"), ends]), patch.object(dl.library, "start", side_effect=lambda: waiting.append(dl._arriving()("/films/ABC-123.mp4", 5))):
        dl.state()
    assert waiting == [False]


def test_accepted_even_if_log_fails(data):
    dl = downloads.Downloads(Library(data))
    dl.setup = downloads.Setup("http://127.0.0.1", "dummy-value", "local", "/a")
    with patch.object(openlist.OpenList, "add") as add, patch.object(downloads, "save_json", side_effect=OSError("full")), patch.object(dl, "watch") as watch:
        assert dl.hand_over("a" * 40)
        assert add.call_count == watch.call_count == 1


def test_wait_for_a_worker_that_is_still_running(tmp_path, monkeypatch):
    import time

    def fetch(args, **kwargs):
        out = kwargs["stdout"]
        time.sleep(.01 if str(out.name).endswith("00") else .12)
        out.write(b"0" * 10)

    calls = []
    monkeypatch.setattr(weekly.subprocess, "run", fetch)
    weekly.download("mock", 10 * weekly.PARTS, tmp_path, lambda *a: calls.append(a))
    assert len(calls) < 100


def test_stale_draft_cannot_be_sent():
    import shutil
    import subprocess
    from pathlib import Path

    if not shutil.which("node"):
        pytest.skip("needs node")
    harness = """
const assert = require('assert'), R = {}, sent = [];
const box = {value:'new', dataset:{linksText:1}}, document = {querySelector:()=>box};
const fillPart = ()=>{}, esc = String, localStorage = new Map();
localStorage.setItem = localStorage.set; localStorage.removeItem = localStorage.delete;
localStorage.getItem = localStorage.get;
const send = async()=>({links:[{key:'new', link:'new'}]});
const ask = async(path, v)=> { sent.push(v.link); return {said:{ok:true}}; };
"""
    check = """
(async()=>{
  askLinks = ()=>{};
  linkRows = [{key:'old',link:'old',pick:true}];
  linksInput({target:box});
  await sendLinks();
  assert.deepEqual(sent, []);
  assert.equal(box.value, 'new');
  assert.ok(!localStorage.has(LINKS_DRAFT));
  clearTimeout(linksTyping);
  await readLinks(box.value);
  await sendLinks();
  assert.deepEqual(sent, ['new']);
  assert.equal(box.value,'');
})();
"""
    js = (Path(__file__).parents[1] / "app/web/links.js").read_text(encoding="utf-8")
    subprocess.run(["node", "-"], input=harness + js + check, text=True, encoding="utf-8", check=True)


@pytest.mark.skipif(os.name != "nt", reason="Windows DPAPI")
def test_windows_token_migration(data):
    import json

    lib = Library(data)
    path = data / "openlist.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"key": "example-admin-token"}), encoding="utf-8")
    assert downloads.Downloads(lib).setup.key == "example-admin-token"
    assert "example-admin-token" not in path.read_text(encoding="utf-8")
    assert downloads.Downloads(lib).setup.key == "example-admin-token"


def test_ambiguous_old_choices_need_confirmation(disk, data):
    import json

    a = disk.film("A/movie.mp4")
    disk.film("B/movie.mp4")
    c = disk.film("C/other.mp4")
    data.mkdir(exist_ok=True)
    legacy = {f"movie.mp4|{a.stat().st_size}": "ABC-123", f"other.mp4|{c.stat().st_size}": "ABC-124"}
    (data / "codes.json").write_text(json.dumps(legacy), encoding="utf-8")
    one = Shelf(disk, data)
    assert set(one.library.films) == {"ABC-124"}
    one.library.name_files("-", path=str(a))
    one.look()
    assert one.library.result.skipped == (str(a),)
    one.library.name_files("", path=str(a))
    one.look()
    assert len(one.library.result.strays) == 2


def test_old_undo_without_identity_is_refused(disk, data):
    disk.film("abc-123 test.mp4")
    one = Shelf(disk, data)
    one.do()
    batch = one.renames.batches[-1]
    batch["films"][0]["moves"][0].pop()
    before = disk.state()
    assert one.undo()["failed"] and disk.state() == before


def test_protection_failure_never_saves_a_clear_token(data, monkeypatch):
    from app import credentials

    dl = downloads.Downloads(Library(data))
    monkeypatch.setattr(credentials, "WINDOWS", True)
    with patch.object(credentials, "_dpapi", side_effect=OSError("unavailable")), pytest.raises(OSError):
        dl._keep(downloads.Setup(key="sensitive"))
    assert not dl.setup_path.exists() and not dl.setup.key


def test_removed_root_hidden_even_if_next_scan_fails(disk, data):
    disk.film("XYZ-987.mp4")
    disk.picture("XYZ-987.png")
    lib = Shelf(disk, data).library
    assert lib.picture("XYZ-987", "cover") is not None
    assert b"XYZ-987" in lib.phone_page().body
    with patch.object(lib, "_scan", side_effect=OSError("read failure")):
        lib.change({"folders": []})
        assert finished(lib).job["error"]
    assert not lib.films and lib.picture("XYZ-987", "cover") is None
    assert b"XYZ-987" not in lib.phone_page().body
    assert not Library(data).films


def test_windows_token_round_trip_without_windows(data, monkeypatch):
    from app import credentials

    monkeypatch.setattr(credentials, "WINDOWS", True)
    monkeypatch.setattr(credentials, "_dpapi", lambda value, protect: value[::-1])
    lib = Library(data)
    dl = downloads.Downloads(lib)
    dl._keep(downloads.Setup(key="test-token"))
    assert "test-token" not in dl.setup_path.read_text(encoding="utf-8")
    assert downloads.Downloads(lib).setup.key == "test-token"
    with patch.object(credentials, "_dpapi", side_effect=OSError("other account")):
        again = downloads.Downloads(lib)
        assert not again.setup.key and again.settings()["error"]
