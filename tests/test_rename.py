"""Tidy names for the files of films: what the list offers, that nothing else happens, and that it can be taken back."""
import errno
import json
import os
import random
import time
from pathlib import Path

import pytest

from app import newname, rename
from app.library import Library
from app.rename import Renames
from conftest import weekly_file
from test_library import finished
from test_server import site  # noqa: F401
from test_sources import FILM

SRT = "1\n00:00:01,000 --> 00:00:02,000\n你好，今天天氣很好我們一起出去走走吧，明天再回來看看這裡的風景\n"
MESS = "example.com@abc-123 中文字幕"


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(rename, "STILL_SECONDS", -1)  # the films of a test have just been written
    monkeypatch.setattr(rename, "BUSY_WAITS", (0, 0))


class Shelf:
    """A library with its list of names, driven the way the page does it."""

    def __init__(self, disk, data) -> None:
        self.disk, self.data = disk, data
        data.mkdir(exist_ok=True)
        self.library = Library(data)
        self.library.change({"folders": [str(disk.root)]})
        finished(self.library)
        self.renames = Renames(self.library)

    def look(self) -> None:
        self.library.start()
        finished(self.library)

    def rows(self) -> dict[str, dict]:
        return {r["code"]: r for r in self.renames.state()["rows"]}

    def offered(self) -> dict[str, str]:
        return {old: new for r in self.rows().values() if not r["why"] for old, new in [m[1:] for m in r["films"]] + r["beside"]}

    def do(self, *codes: str) -> dict:
        self.renames.start([r["id"] for c, r in self.rows().items() if not codes or c in codes])
        finished(self.library)
        assert not self.library.status()["error"]
        return self.renames.last

    def undo(self) -> dict:
        self.renames.undo()
        finished(self.library)
        return self.renames.last

    def names(self) -> list[str]:
        return sorted(str(p.relative_to(self.disk.root)).replace("\\", "/") for p in self.disk.root.rglob("*") if p.is_file())


@pytest.fixture
def shelf(disk, data):
    return lambda: Shelf(disk, data)


def test_a_film_and_what_goes_by_its_name(shelf, disk):
    disk.film(f"in/{MESS}.mp4"), disk.text(f"in/{MESS}.zh-TW.srt", SRT), disk.text(f"in/{MESS}.nfo", "<movie><num>ABC-123</num></movie>")
    disk.picture(f"in/{MESS}-poster.png"), disk.film(f"in/{MESS}-trailer.mp4", 5), disk.picture("in/fanart.png"), disk.text("in/read me.txt", "x")
    one, before, named = shelf(), disk.state(), disk.files()
    row = one.rows()["ABC-123"]
    assert [m[1:] for m in row["films"]] == [[f"{MESS}.mp4", "ABC-123-C.mp4"]] and len(row["beside"]) == 4 and not row["why"]
    assert disk.state() == before  # looking at the list changes nothing
    assert one.do() == {"act": "do", "films": 1, "failed": [], "changed": 0}
    assert one.names() == ["in/ABC-123-C-poster.png", "in/ABC-123-C-trailer.mp4", "in/ABC-123-C.mp4", "in/ABC-123-C.nfo", "in/ABC-123-C.zh-TW.srt", "in/fanart.png", "in/read me.txt"]
    film = one.library.films["ABC-123"]
    assert Path(film.subs[0]).name == "ABC-123-C.zh-TW.srt" and Path(film.nfo).name == "ABC-123-C.nfo" and film.burned and not one.rows()
    assert one.undo()["films"] == 1 and disk.files() == named and one.renames.state()["undo"] is None


@pytest.mark.parametrize("old, new", [
    (["ABC-123 title-CD1", "ABC-123 title-CD2"], ["ABC-123-CD1", "ABC-123-CD2"]), (["abc00123hhb1", "abc00123hhb2"], ["ABC-123-CD1", "ABC-123-CD2"]),
    (["ABC-123", "ABC-123-2"], ["ABC-123-CD1", "ABC-123-CD2"]), (["ABC-123-A", "ABC-123-B"], ["ABC-123-CD1", "ABC-123-CD2"]),
    (["ABC-123-2-C", "ABC-123-1-C"], ["ABC-123-C-CD2", "ABC-123-C-CD1"]), (["ABC-123/CD1/movie", "ABC-123/CD2/movie"], ["ABC-123/CD1/ABC-123-CD1", "ABC-123/CD2/ABC-123-CD2"]),
    (["[4K]abc-123 title"], ["ABC-123-4K"]), (["ABC-123-UC_X1080X"], ["ABC-123-UC"]), (["[GROUP无码破解]ABC-123"], ["ABC-123-无码破解"]), (["[無碼] heyzo 1234 title"], ["HEYZO-1234"]),
    (["abc-123"], ["ABC-123"]), (["ABC-123-UC/ABC-123"], ["ABC-123-UC/ABC-123-UC"]), (["fc2 ppv 1234567 title"], ["FC2-PPV-1234567"])])
def test_the_new_name_says_what_counts(shelf, disk, old, new):
    sizes = {disk.film(f"{name}.mp4", 900 + n).stat().st_size: new[n] for n, name in enumerate(old)}
    one = shelf()
    [film] = one.library.films.values()
    one.do()
    [again] = one.library.films.values()
    assert {p.stat().st_size: str(p.relative_to(disk.root))[:-4].replace("\\", "/") for p in disk.root.rglob("*.mp4")} == sizes
    assert ([f.bytes for f in again.files], again.code, again.burned) == ([f.bytes for f in film.files], film.code, film.burned) and not one.rows()


@pytest.mark.parametrize("name", ["ABC-123", "ABC-123-C", "ABC-123-cd1", "ABC-123-4K-C", "ABC-123-C-CD2", "ABC-123-流出", "FC2-PPV-1234567", "300MIUM-852"])
def test_a_tidy_name_stays(shelf, disk, name):
    disk.film(f"{name}.mp4")
    assert not shelf().rows()


def test_everything_can_be_taken_back_step_by_step(shelf, disk):
    disk.film("x@abc-123.mp4"), disk.film("x@abc-124.mp4")
    one, before = shelf(), disk.files()
    one.do("ABC-123")
    middle = disk.files()
    one.do("ABC-124")
    assert one.names() == ["ABC-123.mp4", "ABC-124.mp4"]
    one.renames = Renames(one.library)  # the notes are on the disk, not in the memory of the program
    one.undo()
    assert disk.files() == middle
    one.undo()
    assert disk.files() == before
    with pytest.raises(ValueError):
        one.renames.undo()


def test_only_what_was_ticked_and_seen(shelf, disk):
    disk.film("x@abc-123.mp4"), disk.film("x@abc-124.mp4")
    one = shelf()
    seen = one.rows()["ABC-123"]["id"]
    disk.text("x@abc-123.srt", SRT)  # came after he had looked
    one.renames.start([seen, "0123456789abcdef"])
    finished(one.library)
    assert one.renames.last == {"act": "do", "films": 0, "failed": [], "changed": 2} and one.names() == ["x@abc-123.mp4", "x@abc-123.srt", "x@abc-124.mp4"]
    assert not one.renames.batches
    with pytest.raises(ValueError):
        one.renames.start([])


def why(one: Shelf, code: str = "ABC-123") -> str:
    row = one.rows()[code]
    before = one.disk.state()
    one.do(code)
    assert one.disk.state() == before
    return row["why"]


def test_no_file_takes_the_place_of_another(shelf, disk):
    disk.film("x@abc-123.mp4"), disk.film("x@abc-123 720p.mp4", 700)
    disk.film("x@abc-124.mp4"), disk.text("x@abc-124.srt", SRT), disk.text("ABC-124.srt", SRT)
    disk.film("x@abc-125.mp4"), (disk.root / "ABC-125.mp4").mkdir()
    one = shelf()
    assert why(one) == "有兩個檔案都會變成 ABC-123.mp4" and why(one, "ABC-124") == "資料夾裡已經有 ABC-124.srt" and why(one, "ABC-125") == "資料夾裡已經有 ABC-125.mp4"


def test_a_file_that_came_in_the_last_moment_is_safe(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4"), disk.text("x@abc-123.srt", SRT)
    one, planned = shelf(), rename.plan
    ids = [r["id"] for r in one.rows().values()]
    monkeypatch.setattr(rename, "plan", lambda *a: (planned(*a), disk.text("ABC-123.mp4", "mine"))[0])  # right after the last look
    one.renames.start(ids)
    finished(one.library)
    last = one.renames.last
    assert last["films"] == 0 and last["failed"] == [{"code": "ABC-123", "why": "資料夾裡已經有 ABC-123.mp4"}]
    assert one.names() == ["ABC-123.mp4", "x@abc-123.mp4", "x@abc-123.srt"] and (disk.root / "ABC-123.mp4").read_text(encoding="utf-8") == "mine" and not one.renames.batches


def test_a_download_that_comes_this_very_moment_is_not_replaced(shelf, disk, monkeypatch):
    """Between the last look and the renaming itself: only the system can see to that."""
    disk.film("x@abc-123.mp4"), disk.film("x@abc-124.mp4")
    one, really, looked = shelf(), rename.move_file, []

    def move(old, new):
        looked.append(new)
        if new.endswith("ABC-123.mp4"):
            Path(new).write_text("a download", encoding="utf-8")
        really(old, new)
    monkeypatch.setattr(rename, "move_file", move)
    last = one.do()
    assert last["films"] == 1 and last["failed"] == [{"code": "ABC-123", "why": "資料夾裡已經有 ABC-123.mp4"}] and len(looked) == 2
    assert (disk.root / "ABC-123.mp4").read_text(encoding="utf-8") == "a download" and one.names() == ["ABC-123.mp4", "ABC-124.mp4", "x@abc-123.mp4"]


@pytest.mark.skipif(os.name == "nt", reason="Windows always knows it")
def test_a_disk_that_can_promise_nothing(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4")
    one, before = shelf(), disk.files()
    monkeypatch.setattr(newname, "_ordered", lambda old, new: errno.EINVAL)
    assert "沒辦法保證不蓋掉" in one.do()["failed"][0]["why"] and disk.files() == before


@pytest.mark.parametrize("act", ["do", "undo"])
def test_the_program_stops_between_two_films(shelf, disk, monkeypatch, act):
    disk.film("x@abc-123.mp4"), disk.film("x@abc-124.mp4"), disk.film("x@abc-125.mp4")
    one, before, really = shelf(), disk.files(), rename.move_file
    if act == "undo":
        one.do()

    def move(old, new):
        one.library.closing = True  # while the first one is under way
        really(old, new)
    with monkeypatch.context() as m:
        m.setattr(rename, "move_file", move)
        assert one.do()["films"] == 1 if act == "do" else one.undo()["films"] == 1
    next_time = Shelf(disk, one.data)
    next_time.look()
    assert next_time.renames.state()["undo"]["films"] == (1 if act == "do" else 2)
    next_time.undo()
    assert disk.files() == before


@pytest.mark.parametrize("beside", ["x@abc-123.mp4.aria2", "x@abc-123.mp4.!qB"])
def test_a_download_is_left_alone(shelf, disk, beside):
    disk.film("x@abc-123.mp4"), disk.text(beside, "")
    assert beside in why(shelf())


def test_a_film_that_is_being_written_is_left_alone(shelf, disk, monkeypatch):
    film = disk.film("x@abc-123.mp4")
    one = shelf()
    monkeypatch.setattr(rename, "STILL_SECONDS", 120)
    assert "還在寫入" in why(one)
    os.utime(film, (time.time() - 3600,) * 2)
    assert not one.rows()["ABC-123"]["why"]
    disk.film("x@abc-123.mp4", 950), os.utime(film, (time.time() - 3600,) * 2)  # it has grown since the scan
    assert "重新掃描" in one.rows()["ABC-123"]["why"]
    one.look()
    assert not one.rows()["ABC-123"]["why"]


@pytest.mark.parametrize("name", ["SIVR-123_180_LR", "x@SIVR-123 part1 180x180_3dh_LR"])
def test_a_name_the_player_for_goggles_reads_stays(shelf, disk, name):
    disk.film(f"{name}.mp4")
    assert "VR" in why(shelf(), "SIVR-123")


@pytest.mark.parametrize("name", ["ABC-123/VIDEO_TS/VTS_01_1.VOB", "ABC-123/VTS_01_1.VOB", "ABC-123/VIDEO_TS/VIDEO_TS.VOB", "BDMV/STREAM/x@abc-123.m2ts"])
def test_the_contents_of_a_disc_stay(shelf, disk, name):
    disk.film(name)
    assert "光碟" in why(shelf())


def test_what_somebody_should_look_at_first(shelf, disk, data):
    disk.film("x@abc-123.mp4"), disk.film("abc-124 def-456.mp4"), disk.film("x@zed-900.mp4"), disk.film("x@fc2-ppv-1234567.mp4")
    disk.film("x@zed-901.mp4"), disk.film("x@zed-902 def-456.mp4", 901)
    doubts = lambda one: {code: r["doubt"] for code, r in one.rows().items() if r["doubt"]}  # noqa: E731
    more = "檔名裡還有 DEF-456"
    one = shelf()
    assert doubts(one) == {"ABC-124": more, "ZED-902": more, **dict.fromkeys(("ABC-123", "ZED-900", "ZED-901", "FC2-PPV-1234567"), "尚未核對番號")}
    weekly_file(data / "r18.sqlite", [FILM, {**FILM, "content_id": "abc00124", "dvd_id": "ABC-124"}])
    one.look()
    assert doubts(one) == {"ABC-124": more, "ZED-902": more, "FC2-PPV-1234567": "查不到資料", "ZED-900": "查不到資料", "ZED-901": "查不到資料"}
    one.library.name_files("ZED-901", film="ZED-901"), one.library.name_files("ZED-902", film="ZED-902")  # he knows it
    assert doubts(one) == {"ABC-124": more, "FC2-PPV-1234567": "查不到資料", "ZED-900": "查不到資料"}


def busy(monkeypatch, *names: str):
    """These files are open in another program, as Windows has it."""
    really = rename.move_file

    def one(old, new):
        if Path(old).name in names:
            raise PermissionError(13, "in use", old)
        really(old, new)
    monkeypatch.setattr(rename, "move_file", one)


def test_a_film_that_is_playing_stops_nothing_but_itself(shelf, disk, monkeypatch):
    disk.film("x@abc-123-CD1.mp4"), disk.film("x@abc-123-CD2.mp4"), disk.text("x@abc-123-CD1.srt", SRT), disk.film("x@abc-124.mp4")
    one, before = shelf(), disk.files()
    busy(monkeypatch, "x@abc-123-CD2.mp4")
    last = one.do()
    assert last["films"] == 1 and [f["code"] for f in last["failed"]] == ["ABC-123"] and "正在使用中" in last["failed"][0]["why"]
    assert one.names() == ["ABC-124.mp4", "x@abc-123-CD1.mp4", "x@abc-123-CD1.srt", "x@abc-123-CD2.mp4"]
    busy(monkeypatch, "ABC-124.mp4")
    assert one.undo()["films"] == 0 and one.renames.state()["undo"]["films"] == 1  # it can be tried again
    monkeypatch.undo()
    assert one.undo()["films"] == 1 and disk.files() == before


@pytest.mark.skipif(os.name != "nt", reason="elsewhere a file in use can have another name")
def test_a_film_another_program_really_has_open(shelf, disk):
    film = disk.film("x@abc-123.mp4")
    disk.text("x@abc-123.srt", SRT), disk.film("x@abc-124.mp4")
    one, before = shelf(), disk.files()
    with film.open("rb"):
        last = one.do()
    assert last["films"] == 1 and [f["code"] for f in last["failed"]] == ["ABC-123"] and "正在使用中" in last["failed"][0]["why"]
    assert one.names() == ["ABC-124.mp4", "x@abc-123.mp4", "x@abc-123.srt"]
    assert one.do()["films"] == 1 and one.names() == ["ABC-123.mp4", "ABC-123.srt", "ABC-124.mp4"]  # now it is free
    one.undo(), one.undo()
    assert disk.files() == before


def test_nobody_waits_long_for_a_folder_that_lets_nobody_write(shelf, disk, monkeypatch):
    names = [disk.film(f"x@abc-{n}.mp4").name for n in range(200, 230)]
    one, waited = shelf(), []
    busy(monkeypatch, *names)
    monkeypatch.setattr(rename, "BUSY_WAITS", (0, .2, 1))
    monkeypatch.setattr(rename.time, "sleep", waited.append)
    ids = {r["id"] for r in one.rows().values()}
    one.renames._do(ids)
    assert len(one.renames.last["failed"]) == 30 and sum(waited) < 7 and not one.renames.batches


def test_when_not_even_the_way_back_works_the_notes_know_it(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4"), disk.text("x@abc-123.srt", SRT)
    one, before = shelf(), disk.files()
    with monkeypatch.context() as m:
        busy(m, "x@abc-123.mp4", "ABC-123.srt")  # the film cannot go, and then the subtitles cannot come back
        assert one.do()["films"] == 0
    assert one.names() == ["ABC-123.srt", "x@abc-123.mp4"]
    one.undo()
    assert disk.files() == before


class Crash(BaseException):
    """The program ends here."""


@pytest.mark.parametrize("after", range(5))
def test_closed_half_way(shelf, disk, monkeypatch, after):
    disk.film("x@abc-123-CD1.mp4"), disk.film("x@abc-123-CD2.mp4"), disk.text("x@abc-123-CD1.srt", SRT), disk.picture("x@abc-123-CD1-poster.png"), disk.film("x@abc-124.mp4")
    one, before, really, count = shelf(), disk.files(), rename.move_file, []

    def dies(old, new):
        if len(count) == after:
            raise Crash
        count.append(old)
        really(old, new)
    ids = {r["id"] for r in one.rows().values()}
    with monkeypatch.context() as m:
        m.setattr(rename, "move_file", dies)
        with pytest.raises(Crash):
            one.renames._do(ids)
    next_time = Shelf(disk, one.data)
    next_time.look()
    assert next_time.renames.state()["undo"]["whole"] is False
    if after % 2:  # he goes on ...
        next_time.do()
        assert next_time.names() == ["ABC-123-CD1-poster.png", "ABC-123-CD1.mp4", "ABC-123-CD1.srt", "ABC-123-CD2.mp4", "ABC-124.mp4"]
        next_time.undo()
    next_time.undo()  # ... or takes it back
    assert disk.files() == before


def test_a_disk_that_is_away_can_be_undone_later(shelf, disk):
    disk.film("in/x@abc-123.mp4")
    one, before, away = shelf(), disk.files(), disk.root.with_name("away")
    one.do()
    disk.root.rename(away)
    assert "硬碟" in one.undo()["failed"][0]["why"] and one.renames.state()["undo"]["films"] == 1
    away.rename(disk.root)
    one.undo()
    assert disk.files() == before


def test_what_was_deleted_meanwhile_does_not_stop_the_undo(shelf, disk):
    disk.film("x@abc-123.mp4"), disk.text("x@abc-123.srt", SRT), disk.film("x@abc-124.mp4")
    one = shelf()
    one.do()
    (disk.root / "ABC-123.srt").unlink(), (disk.root / "ABC-124.mp4").unlink()
    assert one.undo() == {"act": "undo", "films": 1, "failed": [], "changed": 0}
    assert one.names() == ["x@abc-123.mp4"] and not one.renames.batches


def test_a_code_somebody_typed_goes_along(shelf, disk):
    path = str(disk.film("holiday.mp4"))
    one = shelf()
    one.library.name_files("GROVE-1", path=path)  # too short to be read out of a name
    one.look()
    before = disk.files()
    one.do()
    assert one.names() == ["GROVE-1.mp4"] and set(one.library.films) == {"GROVE-1"}
    one.undo()
    assert disk.files() == before and set(one.library.films) == {"GROVE-1"}


def test_a_film_goes_on_playing_while_the_folders_are_looked_through(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4"), disk.text("x@abc-123.srt", SRT), disk.picture("x@abc-123-fanart.png")
    one, seen = shelf(), []

    def scan(self):
        film = self.films["ABC-123"]
        seen.append([Path(p).exists() for p in (film.files[0].path, film.subs[0], film.pictures[0], self.picture("ABC-123", "cover"))])
    monkeypatch.setattr(Library, "_scan", scan)
    one.do()
    assert seen == [[True] * 4]


def test_small_files_are_not_read_again(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4"), disk.text("x@abc-123.srt", SRT), disk.text("x@abc-123.nfo", "<movie><num>ABC-123</num></movie>"), disk.picture("x@abc-123-fanart.png")
    one, read = shelf(), []
    really = Path.open
    monkeypatch.setattr(Path, "open", lambda self, *a, **k: (read.append(self.name) if disk.root in self.parents else None, really(self, *a, **k))[1])
    one.do()
    assert read == [] and one.library.films["ABC-123"].subs[0].endswith("ABC-123.srt")


def test_what_the_page_of_the_computer_asks(site):  # noqa: F811
    site.disk.film("x@abc-124.mp4")
    site.post("/api/scan", {})
    finished(site.library)
    status, body, _ = site("GET", "/api/rename")
    said = json.loads(body)
    assert status == 200 and [r["code"] for r in said["rows"]] == ["ABC-124"] and said["undo"] is None and not said["busy"]
    for wish in ({"act": "do"}, {"act": "do", "ids": []}, {"act": "do", "ids": [1]}, {"act": "do", "ids": "x"}, {"act": "else"}, {"act": "undo"}, {}):
        assert site.post("/api/rename", wish)[0] == 400, wish
    assert site.post("/api/rename", {"act": "do", "ids": [said["rows"][0]["id"]]}) == (200, {"ok": True})
    finished(site.library)
    assert (site.disk.root / "ABC-124.mp4").exists() and json.loads(site("GET", "/api/rename")[1])["last"]["films"] == 1
    assert site.post("/api/rename", {"act": "undo", "id": json.loads(site("GET", "/api/rename")[1])["undo"]["id"]})[0] == 200
    finished(site.library)
    assert (site.disk.root / "x@abc-124.mp4").exists()


def test_not_while_something_else_goes_on(shelf, disk):
    disk.film("x@abc-123.mp4")
    one = shelf()
    ids = [one.rows()["ABC-123"]["id"]]
    one.library.job["state"] = "scan"
    assert one.renames.state()["busy"] and one.renames.state()["rows"] == []
    with pytest.raises(ValueError):
        one.renames.start(ids)
    one.library.job["state"] = "idle"


def test_the_notes_are_written_before_anything_happens(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4")
    one, noted = shelf(), []
    really = rename.move_file
    monkeypatch.setattr(rename, "move_file", lambda old, new: (noted.append(json.loads((one.data / "renames.json").read_text(encoding="utf-8"))["batches"][-1]), really(old, new)))
    one.do()
    assert noted[0]["whole"] is False and noted[0]["films"][0]["moves"][0][:3] == [str(disk.root), "x@abc-123.mp4", "ABC-123.mp4"]
    assert noted[0]["films"][0]["moves"][0][3]


# --- a lot of invented folders ---
FRONT = ["", "", "[example.com]", "example.com@", "【某站】", "[4K]", "[無碼破解] ", "1080p-"]
BEHIND = ["", "", "-C", "-UC", "-U", " 中文字幕", " 夏の約束", "_4K", "-流出", ".1080p", " title in English", "hhb"]
PARTS = [[""], [""], [""], ["-CD1", "-CD2"], ["-1", "-2"], ["-A", "-B", "-C"], [" part1", " part2"], ["", "-2"], ["_1", "_2", "_3"]]
SIDE = [".srt", ".zh-TW.srt", ".ja.srt", ".nfo", "-poster.png", "-fanart.png", ".txt", "-trailer.mp4", ".chs.ass"]


def fill(disk, dice: random.Random) -> None:
    """Folders as somebody might have them. Every film has a size of its own, by which it is known again."""
    for i in range(14):
        label = dice.choice(["ABC", "T28", "300MIUM", "GROVE"])
        code = dice.choice([str, str.lower])(f"{label}-{100 + i}") if dice.random() < .8 else dice.choice([f"abc00{100 + i}", f"FC2-PPV-12345{i:02d}", f"heyzo_{1000 + i}"])
        folder = dice.choice(["", f"{code}/", "mixed/", f"[example.com]{code} title/"])
        front, behind, parts, last = dice.choice(FRONT), dice.choice(BEHIND), dice.choice(PARTS), dice.random() < .5
        for n, part in enumerate(parts):
            stem = f"{folder}{front}{code}{behind}{part}" if last else f"{folder}{front}{code}{part}{behind}"
            disk.film(f"{stem}{dice.choice(['.mp4', '.mp4', '.MP4', '.mkv']) if len(parts) == 1 else '.mp4'}", 500 + 20 * i + n)
            for end in dice.sample(SIDE, dice.randint(0, 3)):
                stem = stem if dice.random() < .8 else f"{folder}{code}"  # some of them say only the code
                disk.film(stem + end, 1) if end.endswith("mp4") else disk.picture(stem + end) if end.endswith("png") else disk.text(stem + end, SRT if end != ".nfo" else "<movie><title>題</title></movie>")


def content(library: Library) -> dict:
    """The library without the names of its files."""
    return {code: ([f.bytes for f in film.files], sorted(f.bytes for f in film.others), [bool(s) for s in film.subs], [bool(s) for s in film.ja_subs], film.burned, bool(film.nfo), len(film.pictures))
            for code, film in library.films.items()}


@pytest.mark.parametrize("seed", range(40))
def test_the_library_is_the_same_afterwards(shelf, disk, seed):
    fill(disk, random.Random(seed))
    one, before = shelf(), disk.files()
    was, rows = content(one.library), one.rows()
    offered = [c for c, r in rows.items() if not r["why"]]
    last = one.do(*offered)
    assert last["films"] == len(offered) and not last["failed"] and len(disk.files()) == len(before)
    assert content(one.library) == was
    assert not [r for r in one.rows().values() if not r["why"]]  # nothing is offered twice
    if offered:
        one.undo()
    assert disk.files() == before


def test_a_typed_code_with_two_words_lasts_through_a_new_name_and_back(shelf, disk):
    disk.film("ABC-DE-123 old name.mp4"), disk.film("DE-124.mp4")
    one = shelf()
    assert "DE-123" in one.library.films  # what the name alone says
    assert one.library.name_files("abc-de-123", film="DE-123") == "ABC-DE-123"
    one.look()
    assert set(one.library.films) == {"ABC-DE-123", "DE-124"}
    assert one.do("ABC-DE-123")["films"] == 1 and "ABC-DE-123.mp4" in one.names()
    one.look()
    assert set(one.library.films) == {"ABC-DE-123", "DE-124"}
    assert one.undo()["films"] == 1 and "ABC-DE-123 old name.mp4" in one.names()
    one.look()
    assert set(one.library.films) == {"ABC-DE-123", "DE-124"}


def test_two_names_that_differ_only_in_their_letters(shelf, disk):
    """Two files on Linux, one on Windows and most Macs."""
    disk.film("abc-123.mp4")
    if (disk.root / "ABC-123.mp4").exists():
        pytest.skip("this disk takes both for one name")
    disk.text("ABC-123.mp4", "mine")
    assert "已經有 ABC-123.mp4" in why(shelf())


def test_no_scan_begins_when_the_program_ends(shelf, disk, monkeypatch):
    disk.film("x@abc-123.mp4")
    one, really, scans = shelf(), rename.move_file, []

    def move(old, new):
        one.library.closing = True
        really(old, new)
    monkeypatch.setattr(rename, "move_file", move)
    monkeypatch.setattr(one.library, "_scan", lambda: scans.append(1))
    assert one.do()["films"] == 1 and not scans and one.names() == ["ABC-123.mp4"]
