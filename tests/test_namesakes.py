"""One code, several films: telling them apart, taking the right one, letting the user choose. All films are invented."""
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import replace

import pytest

from app import namesakes
from app.library import Library
from app.sources import BY_ID, r18
from conftest import weekly_file
from test_library import finished, shown
from test_measure import FILM as PICTURE
from test_measure import mp4, track
from test_phones import phone  # noqa: F401  the fixture
from test_server import site  # noqa: F401  the fixture

NEW = {"content_id": "abc00123", "dvd_id": "ABC-123", "title_ja": "晴れの日の約束", "runtime_mins": 121, "release_date": "2024-01-05", "maker_id": 4, "actresses": "7", "categories": "1",
       "jacket_full_url": "digital/video/{}/{}pl", "jacket_thumb_url": "digital/video/{}/{}ps"}
DISC = {**NEW, "content_id": "abc123", "service_code": "mono", "title_ja": "晴れの日の約束 山田花子", "release_date": "2024-01-09", "runtime_mins": 120}
RENTED = {**NEW, "content_id": "9abc123r", "dvd_id": "ABC123", "service_code": "rental", "release_date": "2024-03-05"}
OLD = {"content_id": "48abc00123", "dvd_id": "ABC-123", "title_ja": "雪の夜の手紙", "runtime_mins": 89, "release_date": "2010-02-18", "actresses": "8", "categories": "3",
       "jacket_full_url": "digital/video/{}/{}pl", "jacket_thumb_url": "digital/video/{}/{}ps"}
NFO = '<?xml version="1.0" encoding="utf-8"?><movie><title>{}</title><num>ABC-123</num><premiered>{}</premiered></movie>'


def edition(number: str, title: str = "", release: str = "", runtime: int = 0, maker: int | None = None, cast: str = "") -> dict:
    return {"number": number, "title": title, "release": release, "runtime": runtime, "maker": maker, "cast": set(cast.split())}


@pytest.fixture
def weekly(data):
    def make(*films):
        weekly_file(data / "r18.sqlite", list(films))
    return make


# --- which editions are one film ---

@pytest.mark.parametrize("one, other, same", [
    (edition("abc00123", "一番目の話"), edition("abc123", "別の題名です"), True),                                      # download and disc of one maker
    (edition("118abc123", "晴れの日の約束"), edition("436abc123", "【数量限定】晴れの日の約束 山田花子"), True),
    (edition("118abc123", "晴れの日の約束 第二章"), edition("436abc123", "晴れた日の約束・第2章"), True),              # another spelling
    (edition("118abc123", "晴れの日の約束", cast="7 8"), edition("436abc123", "海辺にて", cast="8"), False),            # she made both, years apart
    (edition("118abc123", "晴れの日の約束", "2024-01-05", cast="7"), edition("436abc123", "海辺にて", "2024-01-25", cast="7"), True),
    (edition("118abc123", "晴れの日の約束", "2024-01-05", maker=4), edition("436abc123", "", "2024-01-05", maker=4), True),
    (edition("118abc123", "晴れの日の約束", "2024-01-05", maker=4), edition("436abc123", "", "2024-01-05", maker=5), False),
    (edition("118abc123", "晴れの日の約束"), edition("436abc123", "雪の夜の手紙"), False),
    (edition("118abc123", "晴れの日の約束"), edition("436abc123"), False),                                              # nothing is known: better one line too many
    (edition("118abc123", "約束"), edition("436abc123", "雪の夜の約束"), False),                                        # a short title stands in many
])
def test_two_editions_are_one_film_or_two(one, other, same):
    assert len(namesakes.apart([one, other])) == len(namesakes.apart([other, one])) == (1 if same else 2)


def test_an_edition_can_join_two_others():
    one, other, both = edition("1abc123", "晴れの日の約束"), edition("2abc123", "海辺にて"), edition("3abc123", "晴れの日の約束 海辺にて")
    assert [[e["number"] for e in f] for f in namesakes.apart([one, other, edition("4abc123", "雪の夜の手紙"), both])] == [["1abc123", "2abc123", "3abc123"], ["4abc123"]]


def test_all_spellings_of_a_code_are_found_and_the_first_is_the_one_taken_so_far(weekly):
    weekly(OLD, DISC, RENTED, NEW, {**OLD, "content_id": "48abc123", "dvd_id": "ABC-000123", "service_code": "mono"}, {**OLD, "content_id": "abc00124", "dvd_id": "ABC-124"}, {**OLD, "content_id": "1abc123", "dvd_id": "XYZ-9"})
    found = r18.editions("ABC-123")
    assert {e["number"] for e in found} == {"48abc00123", "48abc123", "abc00123", "abc123", "9abc123r"} and found[0]["title"] == r18.look_up("ABC-123")["title"]
    assert [{e["number"] for e in f} for f in namesakes.apart(found)] == [{"abc00123", "abc123", "9abc123r"}, {"48abc00123", "48abc123"}]
    assert r18.editions("ABC-999") == [] and r18.editions("FC2-PPV-1234567") == []


def test_no_question_reads_the_whole_file(weekly, monkeypatch):
    weekly(NEW)
    asked = []
    keep = r18._open

    class Db:
        def __init__(self, db): self.db = db

        def execute(self, sql, *args):
            asked.extend(row[3] for row in self.db.execute("EXPLAIN QUERY PLAN " + sql, *args))
            return self.db.execute(sql, *args)

    @contextmanager
    def spy():
        with keep() as db:
            db.execute("SELECT 1")
            yield Db(db)
    with sqlite3.connect(r18.path()) as db:
        db.execute("CREATE INDEX film_code ON film(dvd_id) WHERE dvd_id IS NOT NULL")
        db.execute("INSERT INTO film(content_id, dvd_id) VALUES ('abc123dod', 'ABC-123DOD')")
    db.close()
    monkeypatch.setattr(r18, "_open", spy)
    for code in ("ABC-123", "ABC-123DOD"):  # the second has no number of the shop
        assert r18.editions(code)
    assert asked and not [plan for plan in asked if plan.startswith("SCAN film")]


# --- which of them is here ---

FILMS = [[edition("abc00123", "晴れの日の約束", "2024-01-05", 121), edition("abc123", "", "2024-01-09", 120)], [edition("48abc00123", "雪の夜の手紙", "2010-02-18", 89)]]


@pytest.mark.parametrize("wish, beside, minutes, answer", [
    ("", {}, 0, (0, "")), ("48abc00123", {"release": "2024-01-05"}, 121, (1, "user")), ("abc123", {}, 0, (0, "user")), ("gone00001", {}, 0, (0, "")),
    ("", {"release": "2010-02-18", "title": "雪夜的信"}, 121, (1, "nfo")), ("", {"title": "雪の夜の手紙"}, 0, (1, "nfo")), ("", {"title": "雪夜的信"}, 0, (0, "")), ("", {"title": ""}, 0, (0, "")),
    ("", {}, 90, (1, "length")), ("", {}, 119, (0, "length")), ("", {}, 100, (0, "")), ("", {}, 60, (0, "")),
])
def test_who_says_which_one_it_is(wish, beside, minutes, answer):
    assert namesakes.pick(FILMS, wish, beside, minutes * 60) == answer


def test_the_length_says_nothing_when_another_one_is_nearly_as_long_or_not_known():
    long = edition("abc00123", "晴れの日の約束", "", 121)
    for minutes in (0, 115, 121):
        assert namesakes.pick([[long], [edition("48abc00123", "雪の夜の手紙", "", minutes)]], "", {}, 121 * 60) == (0, "")


# --- in the library ---

def look(disk, data) -> Library:
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    return finished(library)


def line(library: Library, code: str = "ABC-123") -> dict:
    return next(r for r in shown(library)["library"] if r["code"] == code)


def title(library: Library, code: str = "ABC-123") -> dict:
    return next(t for t in shown(library)["titles"] if t["code"] == code)


@pytest.fixture
def two(weekly, disk, data) -> Library:
    weekly(NEW, DISC, OLD, {**NEW, "content_id": "abc00124", "dvd_id": "ABC-124"})
    disk.film("ABC-123.mp4")
    disk.film("ABC-124.mp4")
    return look(disk, data)


def test_the_page_gets_all_of_them_and_only_where_there_are_several(two):
    same = line(two)["same"]
    assert (same["on"], same["by"], same["seconds"]) == (0, "", 0) and "same" not in line(two, "ABC-124") and "same" not in title(two)
    assert [(f["number"], f["title"], f["release"], f["runtime"], f["cast"]) for f in same["films"]] == [
        ("abc00123", "晴れの日の約束", "2024-01-05", 121, ["山田花子（田中花子）"]), ("48abc00123", "雪の夜の手紙", "2010-02-18", 89, ["森野こずえ"])]


def test_the_chosen_one_is_shown_and_stays(two, disk, data):
    before = disk.state()
    assert title(two)["title"] == "晴れの日の約束" and two.mean("ABC-123", "48abc00123") is False
    for library in (two, finished(Library(data))):
        t = title(library)
        assert (t["title"], t["release"], t["runtime"], [a["kanji"] for a in t["actresses"]], t["genres"], t["cover"].split("/")[-1]) == ("雪の夜の手紙", "2010-02-18", 89, ["森野こずえ"], ["旅行"], "48abc00123pl.jpg")
        assert line(library)["same"]["by"] == "user" and line(library)["same"]["on"] == 1
    two.start()
    assert title(finished(two))["title"] == "雪の夜の手紙" and title(two, "ABC-124")["title"] == "晴れの日の約束"
    two.mean("ABC-123", "")
    assert title(two)["title"] == "晴れの日の約束" and line(two)["same"]["by"] == "" and json.loads((data / "namesakes.json").read_text(encoding="utf-8")) == {}
    assert disk.state() == before


def test_an_nfo_of_the_wrong_film_does_not_stand_between(weekly, disk, data):
    weekly(NEW, OLD)
    disk.film("ABC-123.mp4")
    disk.text("ABC-123.nfo", NFO.format("晴天的約定", "2024-01-05"))
    disk.picture("ABC-123-fanart.png")
    library = look(disk, data)
    assert line(library)["same"]["by"] == "nfo" and title(library)["title_zh"] == "晴天的約定" and title(library)["cover"].startswith("/picture/")
    library.mean("ABC-123", "48abc00123")
    t = title(library)
    assert t["title"] == "雪の夜の手紙" and "title_zh" not in t and t["cover"].endswith("48abc00123pl.jpg") and t["release"] == "2010-02-18"
    library.mean("ABC-123", "abc00123")  # and what is right about it stays
    assert title(library)["title_zh"] == "晴天的約定" and line(library)["same"]["by"] == "user"


def test_an_nfo_tells_which_one_it_is(weekly, disk, data):
    weekly(NEW, OLD)
    disk.film("ABC-123.mp4")
    disk.text("ABC-123.nfo", NFO.format("雪夜的信", "2010-02-18"))
    library = look(disk, data)
    t = title(library)
    assert (t["title"], t["title_zh"], [a["kanji"] for a in t["actresses"]]) == ("雪の夜の手紙", "雪夜的信", ["森野こずえ"])


def test_saying_yes_to_what_is_shown_takes_nothing_away(weekly, disk, data):
    weekly(NEW, OLD)
    disk.film("ABC-123.mp4")
    disk.text("ABC-123.nfo", NFO.format("晴天的約定", ""))  # says nothing that could be compared
    library = look(disk, data)
    before = title(library)
    library.mean("ABC-123", "abc00123")
    assert before["title_zh"] == "晴天的約定" and title(library) == before and line(library)["same"]["by"] == "user"


def test_the_picture_beside_the_film_helps_out(weekly, disk, data):
    weekly(NEW, {k: v for k, v in OLD.items() if not k.startswith("jacket")})
    disk.film("ABC-123.mp4")
    disk.picture("ABC-123-fanart.png")
    library = look(disk, data)
    library.mean("ABC-123", "48abc00123")
    assert title(library)["cover"].startswith("/picture/") and title(library)["title"] == "雪の夜の手紙"


def test_the_length_of_the_file_tells(weekly, disk, data):
    weekly(NEW, {**OLD, "runtime_mins": 60})
    file = disk.film("ABC-123.mp4")
    head = mp4(PICTURE)
    with file.open("r+b") as f:
        f.write(head + ((900 << 20) - len(head)).to_bytes(4, "big") + b"free")
    same = line(look(disk, data))["same"]
    assert (same["on"], same["by"], same["seconds"]) == (0, "length", 7200)


def test_what_is_not_there_cannot_be_chosen(two):
    for code, number in (("ABC-123", "abc00124"), ("ABC-123", "x"), ("ZZZ-999", ""), ("ZZZ-999", "abc00123")):
        with pytest.raises(ValueError, match="重新掃描"):
            two.mean(code, number)
    assert not two.meant


def test_chosen_while_the_folders_are_looked_through(two, monkeypatch):
    ahead, busy = Library._look, []

    def slow(self):
        monkeypatch.setattr(Library, "_look", ahead)
        ahead(self)
        busy.append(self.mean("ABC-123", "48abc00123"))
    monkeypatch.setattr(Library, "_look", slow)
    two.start()
    assert title(finished(two))["title"] == "雪の夜の手紙" and busy == [True]


def test_a_choice_the_new_weekly_file_does_not_have_is_left_out(two, data, weekly):
    two.mean("ABC-123", "48abc00123")
    r18.path().unlink()
    weekly(NEW, DISC, {**OLD, "content_id": "50abc00123"})
    two.start()
    assert title(finished(two))["title"] == "晴れの日の約束" and line(two)["same"]["by"] == ""


def test_without_the_weekly_file_there_is_nothing_to_choose(two):
    two.mean("ABC-123", "48abc00123")
    two.change({"on": ["nfo"]})
    assert "same" not in line(finished(two))


def test_web_sites_are_not_asked_about_a_chosen_film(two, monkeypatch):
    asked = []
    monkeypatch.setattr("app.library._complete", lambda details: False)
    monkeypatch.setitem(BY_ID, "jav321", replace(BY_ID["jav321"], look_up=asked.append))
    two.settings = replace(two.settings, on=("nfo", "r18", "jav321"))
    two.mean("ABC-123", "48abc00123")
    two.start(folders=False)
    finished(two)
    assert asked == ["ABC-124"]


def test_copies_of_a_code_with_two_films_are_not_said_to_be_the_same(weekly, disk, data):
    weekly(NEW, OLD)
    for name, high in (("ABC-123.mp4", 1080), ("more/ABC-123.mp4", 720)):
        file = disk.film(name, high)
        head = mp4(track(b"vide", b"avc1", high * 16 // 9, high))
        with file.open("r+b") as f:
            f.write(head + ((high << 20) - len(head)).to_bytes(4, "big") + b"free")
    library = look(disk, data)
    copies = line(library)["copies"]
    assert copies["keep"] is None and "可能不是同一部" in copies["say"]
    row = library.choose("ABC-123", str(disk.root / "more" / "ABC-123.mp4"))
    assert row == line(library) and row["copies"]["keep"] is None and row["same"]["films"]


# --- through the server ---

def test_only_the_computer_may_choose(site, data, phone):  # noqa: F811
    weekly_file(data / "r18.sqlite", [NEW, OLD])
    site.library.change({"on": ["nfo", "r18"]})
    site.library.start()
    finished(site.library)
    assert site.post("/api/film", {"code": "ABC-123", "number": "48abc00123"}) == (200, {"busy": False}) and title(site.library)["title"] == "雪の夜の手紙"
    assert site.post("/api/film", {"code": "ABC-123", "number": "nothing"})[0] == 400 and site.post("/api/film", {"code": "ABC-123", "number": 5})[0] == 400
    assert phone.act("/api/film", {"code": "ABC-123", "number": "abc00123"})[0] == 404
    assert '"same":{' in site.library.page.body.decode() and '"same":{' not in site.library.phone_page().body.decode()
