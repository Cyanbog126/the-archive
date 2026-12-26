"""What an actress made that is not in the library."""
import json

import pytest

from app import works
from app.sources import r18
from conftest import weekly_file
from test_library import finished
from test_phones import phone  # noqa: F401  the fixture
from test_server import site  # noqa: F401  the fixture


def edition(number: str, dvd_id: str | None = None, title: str = "晴れの日の約束", release: str = "2024-01-05", **more) -> dict:
    return {"number": number, "dvd_id": dvd_id, "title": title, "runtime": 120, "release": release, "thumb": f"https://x/{number}ps.jpg", "cast": 1, "genres": set(), **more}


def codes(films: list[dict], have=()) -> list[str]:
    return [f["code"] for f in works.lacking(films, have)]


ONE = [edition("blue00069", None), edition("blue069", "BLUE-069", release="2024-01-09"), edition("blue069bod", "BLUE-069BOD", "晴れの日の約束 （BOD）"), edition("4blue069", "4BLUE069"),
       edition("7blue069", "7BLUE-069", "【ベストヒッツ】晴れの日の約束【アウトレット】", "2025-06-01"), edition("tkblue069", "TKBLUE-069", "【数量限定】晴れの日の約束")]


def test_all_editions_are_one_film_with_the_code_and_the_day_it_is_known_by():
    assert [(f["code"], f["release"]) for f in works.lacking(ONE, [])] == [("BLUE-069", "2024-01-05")]
    assert [(f["code"], f["release"]) for f in works.lacking(ONE[::-1], [])] == [("BLUE-069", "2024-01-05")]


@pytest.mark.parametrize("have", ["BLUE-069", "7BLUE-069", "TKBLUE-069"])
def test_whoever_has_one_edition_has_the_film(have):
    assert codes(ONE, [have]) == []


def test_a_maker_with_figures_in_front_is_the_same_code():
    assert codes([edition("300dune00852", None)], ["300DUNE-852"]) == [] and codes([edition("dune00852")], ["DUNE-0852"]) == [] and codes([edition("dune00852")], ["DUNE-853"]) == ["DUNE-852"]


def test_two_films_are_not_taken_for_one():
    other = [edition("blue00070", title="別の題名"), edition("blue00071"), edition("coral00069", title="海")]  # another title, the same title with another number, a title that says too little
    assert sorted(codes([*ONE, *other, edition("dune00069", title="海")])) == ["BLUE-069", "BLUE-070", "BLUE-071", "CORAL-069", "DUNE-069"]


@pytest.mark.parametrize("more, there", [({}, True), ({"cast": 4}, True), ({"cast": 5}, False), ({"runtime": 479}, True), ({"runtime": 480}, False), ({"runtime": 10}, False), ({"runtime": 0}, True),
                                         ({"genres": {"ベスト・総集編"}}, False), ({"genres": {"特典付き・セット商品", "旅行"}}, False), ({"genres": {"旅行"}}, True), ({"title": ""}, True)])
def test_compilations_scenes_and_sets_are_left_out(more, there):
    assert codes([edition("blue00069", **more)]) == (["BLUE-069"] if there else [])


def test_a_disc_with_photographs_does_not_hide_the_film():
    assert codes([*ONE, edition("k9blue069", "K9BLUE-069", genres={"セット商品"})]) == ["BLUE-069"]


def test_the_newest_comes_first():
    assert codes([edition("blue00001", title="一番目の話", release="2020-01-01"), edition("blue00002", title="二番目の話", release=""), edition("blue00003", title="三番目の話", release="2024-01-01")]) == ["BLUE-003", "BLUE-001", "BLUE-002"]


FILMS = [{"content_id": "abc00123", "title_ja": "持っている作品", "actresses": "7", "release_date": "2020-01-01", "runtime_mins": 100},
         {"content_id": "coral00005", "title_ja": "珊瑚の一日", "actresses": "8,7", "categories": "3,2", "release_date": "2021-01-01", "runtime_mins": 100, "maker_id": 4,
          "jacket_full_url": "digital/video/{}/{}pl", "jacket_thumb_url": "digital/video/{}/{}ps", "gallery_full_first": "digital/video/{}/{}jp-1", "gallery_full_last": "digital/video/{}/{}jp-2",
          "gallery_thumb_first": "digital/video/{}/{}-1", "gallery_thumb_last": "digital/video/{}/{}-2"},
         {"content_id": "dune00080", "title_ja": "砂丘", "actresses": "77,8", "release_date": "2022-01-01"}]


@pytest.fixture
def known(site, data):  # noqa: F811
    weekly_file(data / "r18.sqlite", FILMS)
    site.library.start()
    finished(site.library)
    return site


@pytest.mark.parametrize("wish", [{"id": 7}, {"name": "山田花子（田中花子）"}, {"name": "田中花子"}, {"name": "山田 花子"}, {"id": "7", "name": "山田花子"}])
def test_the_page_asks_by_number_or_by_name(known, wish):
    status, said = known.post("/api/works", wish)
    assert status == 200 and [w["code"] for w in said["works"]] == ["CORAL-005"]  # 77 is somebody else, ABC-123 is there
    assert said["works"][0]["thumb"] == "https://pics.dmm.co.jp/digital/video/coral00005/coral00005ps.jpg"


def test_nobody_is_guessed(known, data):
    assert [known.post("/api/works", wish)[1]["works"] for wish in ({"name": "山田"}, {"name": ""}, {"name": "%"}, {"id": 99}, {})] == [[]] * 5
    import sqlite3
    with sqlite3.connect(data / "r18.sqlite") as db:
        db.execute("INSERT INTO actress(id, name_kanji) VALUES (9, '森野こずえ')")
    db.close()
    assert known.post("/api/works", {"name": "森野こずえ"})[1]["works"] == [] and len(known.post("/api/works", {"id": 8})[1]["works"]) == 2


def test_one_of_them_with_everything_known_about_it(known):
    status, film = known.post("/api/work", {"code": "CORAL-005", "number": "coral00005"})
    assert status == 200 and (film["code"], film["title"], film["maker"], film["genres"], film["gallery"]) == ("CORAL-005", "珊瑚の一日", "北風映像", ["旅行"], "vj:coral00005:2")
    assert [a["kanji"] for a in film["actresses"]] == ["森野こずえ", "山田花子（田中花子）"] and film["cover"].endswith("pl.jpg")
    assert known.post("/api/work", {"code": "X-1", "number": "nothing"})[0] == 400


def test_a_source_that_is_off_or_missing_says_nothing(known, data):
    known.library.change({"on": ["nfo"]})
    assert known.post("/api/works", {"id": 7}) == (200, {"works": []})
    finished(known.library).change({"on": ["nfo", "r18"]})
    finished(known.library)
    r18.path().write_bytes(b"no database at all" * 100)
    assert known.post("/api/works", {"id": 7})[0] == 503
    r18.path().unlink()
    assert known.post("/api/works", {"id": 7, "name": "山田花子"}) == (200, {"works": []})


def test_a_phone_may_look_too(known, phone):  # noqa: F811
    status, said = phone.act("/api/works", {"id": 7})
    assert status == 200 and [w["code"] for w in said["works"]] == ["CORAL-005"] and "/films" not in json.dumps(said)
