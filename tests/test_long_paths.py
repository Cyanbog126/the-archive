"""Access long Windows paths without changing the names used by the library."""
import hashlib
import os
import shutil
from pathlib import Path

import pytest

from app import folders, rename
from app.library import Library
from conftest import Disk
from test_library import finished
from test_rename import SRT
from test_server import site  # noqa: F401

PREFIX = "\\\\?\\"
DEEP = ("long folder " + "x" * 64 + "\\") * 4


def test_extended_names_are_only_for_fully_qualified_windows_paths():
    from app.diskpaths import windows_path

    local = "D:\\" + DEEP + "film.mp4"
    share = "\\\\server\\share\\" + DEEP + "film.mp4"
    assert windows_path(local) == PREFIX + local
    assert windows_path(share) == PREFIX + "UNC\\" + share[2:]
    assert windows_path("D:/one/.././" + DEEP + "film.mp4") == PREFIX + local
    for name in ("C:\\short", DEEP, "D:" + DEEP, "\\" + DEEP, PREFIX + local,
                 PREFIX + "UNC\\" + share[2:], "\\\\.\\" + DEEP):
        assert windows_path(name) == name


def test_windows_counts_surrogate_pairs_twice():
    from app.diskpaths import windows_path

    name = "D:\\" + "🎬" * 70 + "\\" + "🎬" * 61 + ".mp4"
    assert len(name) < 248 and windows_path(name) == PREFIX + name


@pytest.fixture
def deep_disk(tmp_path):
    # Create and remove the fixture independently of the program, even with LongPathsEnabled=0.
    root = tmp_path / "deep"
    native = Path(PREFIX + str(root)) if os.name == "nt" else root
    parts = ["中文 film & うみ " + "a" * 50] * 5
    try:
        yield Disk(native.joinpath(*parts)), root.joinpath(*parts)
    finally:
        if native.exists():
            shutil.rmtree(native)


def test_long_path_scan_stream_rename_and_restart_undo(deep_disk, data, site, monkeypatch):
    disk, logical = deep_disk
    monkeypatch.setattr(rename, "STILL_SECONDS", -1)
    stem = "abc-555 old name"
    disk.film(stem + ".mp4", 22)
    disk.text(stem + ".srt", SRT)
    disk.text(stem + ".nfo", "<movie><title>Harbour</title><set>Coast</set></movie>")
    disk.picture(stem + "-fanart.png")

    def snapshot():
        return {p.name: hashlib.sha256(p.read_bytes()).digest() for p in disk.root.iterdir()}

    before = snapshot()
    assert folders.inside(str(logical.parent))["folders"] == [{"name": logical.name, "path": str(logical)}]
    lib = site.library
    lib.change({"folders": [str(logical.parents[4]), str(logical)], "on": ["nfo"]})
    finished(lib)
    assert not lib.result.unreadable
    film = lib.films["ABC-555"]
    assert len(film.copies) == 1 and film.files[0].path == str(logical / (stem + ".mp4"))
    assert b"Coast" in lib.page.body and site("GET", "/picture/ABC-555/cover")[1] == (disk.root / (stem + "-fanart.png")).read_bytes()
    assert site.post("/api/play", {"code": "ABC-555"})[0] == 200
    assert site("GET", "/video/ABC-555/1.mp4", headers={"Range": "bytes=1024-1031"})[:2] == (206, bytes(8))
    assert "你好".encode() in site("GET", "/subs/ABC-555/1.vtt")[1]
    lib.name_files("ABC-555", film="ABC-555")
    runner = rename.Renames(lib)
    row, = runner.state()["rows"]
    assert not row["why"] and len(row["beside"]) == 3 and snapshot() == before
    runner.start([row["id"]])
    finished(lib)
    assert runner.last["films"] == 1 and (disk.root / "ABC-555.mp4").exists()
    assert all(b"\\\\\\\\?\\\\" not in p.read_bytes() for p in data.rglob("*.json"))
    reopened = Library(data)
    undo = rename.Renames(reopened)
    undo.undo()
    finished(reopened)
    assert undo.last["films"] == 1 and snapshot() == before
    assert reopened.films["ABC-555"].files[0].path == str(logical / (stem + ".mp4"))


def test_long_path_conflict_rolls_back_and_does_not_overwrite(deep_disk, monkeypatch):
    disk, logical = deep_disk
    disk.film("abc-555 old.mp4", 22)
    disk.text("abc-555 old.srt", SRT)
    old = disk.files()
    monkeypatch.setattr(rename, "STILL_SECONDS", -1)
    from app.scan import scan
    row, = rename.plan(scan([str(logical)]).films)
    assert not row.why and len(row.moves) == 2
    target = disk.text(row.moves[-1].new, "another file")
    done, why = rename.all_or_nothing(row.moves, (0,))
    assert not done and why and target.read_bytes() == b"another file"
    assert [f for f in disk.files() if f[0] != target.name] == old


def test_long_root_is_not_mistaken_for_a_missing_or_moved_file(deep_disk, data):
    disk, logical = deep_disk
    disk.film("unknown.mp4", 101)
    path = str(logical / "unknown.mp4")
    lib = Library(data)
    lib.change({"folders": [str(logical)], "on": ["nfo"]})
    finished(lib)
    lib.name_files("BAY-407", path=path)
    lib.start()
    assert finished(lib).films["BAY-407"].files[0].path == path
    restored = Library(data)
    restored.start()
    assert finished(restored).films["BAY-407"].files[0].path == path
    assert restored.settings.folders == (str(logical),)
    assert restored.includes(path) and not restored.includes(str(logical.parent / "other.mp4"))
    assert list(restored.codes) == [f"{path}|{101 << 20}"]
