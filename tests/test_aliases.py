"""Several names, one woman: the user says so, and can take it back. All names are invented."""
import json
import sqlite3

import pytest

from app import aliases, page
from app.library import Library
from app.sources import r18
from conftest import weekly_file
from test_edits import replace_weekly
from test_library import finished
from test_namesakes import NEW, look
from test_outing import WORLD, needs_node, node, run_page
from test_outing import shown as demo
from test_phones import phone  # noqa: F401
from test_server import site  # noqa: F401

SEVEN, EIGHT = {"id": 7, "name": "山田花子（田中花子）"}, {"id": 8, "name": "森野こずえ"}
HERS = {**NEW, "content_id": "dune00007", "dvd_id": "DUNE-007", "title_ja": "砂の町", "actresses": "8"}
MISSING = {**NEW, "content_id": "grove00101", "dvd_id": "GROVE-101", "title_ja": "森の奥の話", "actresses": "8"}


@pytest.fixture
def two(disk, data):
    weekly_file(data / "r18.sqlite", [NEW, HERS, MISSING])
    disk.film("ABC-123.mp4")
    disk.film("DUNE-007.mp4")
    return look(disk, data)


def women(library):
    return {a["kanji"]: sorted(a["codes"]) for a in library._shown["actresses"]}


def also(library, name):
    return [b["name"] for a in library._shown["actresses"] if a["kanji"] == name for b in a.get("also", [])]


def test_joined_shown_under_one_name_and_parted_again(two, disk, data):
    before, page_before, cache = disk.state(), women(two), (data / "cache" / "details.json").read_bytes()
    assert len(page_before) == 2
    assert not two.alias("join", SEVEN, EIGHT)
    assert women(two) == {SEVEN["name"]: ["ABC-123", "DUNE-007"]} and also(two, SEVEN["name"]) == [EIGHT["name"]]
    assert women(Library(data)) == women(two)
    two.start()
    assert women(finished(two)) == {SEVEN["name"]: ["ABC-123", "DUNE-007"]}
    two.alias("lead", SEVEN, EIGHT)
    assert women(two) == {EIGHT["name"]: ["ABC-123", "DUNE-007"]} and also(two, EIGHT["name"]) == [SEVEN["name"]]
    two.alias("part", EIGHT, SEVEN)
    assert women(two) == page_before and json.loads((data / "aliases.json").read_text(encoding="utf-8")) == {"groups": []}
    assert disk.state() == before and (data / "cache" / "details.json").read_bytes() == cache


def test_what_she_lacks_is_that_of_all_her_names(two):
    assert two.lacking(7, SEVEN["name"]) == []
    two.alias("join", SEVEN, EIGHT)
    for who, name in ((7, SEVEN["name"]), (8, EIGHT["name"]), (None, EIGHT["name"])):
        assert [f["code"] for f in two.lacking(who, name)] == ["GROVE-101"]
    away = two.elsewhere("GROVE-101", "grove00101")
    assert [(a["id"], a["kanji"]) for a in away["actresses"]] == [(7, SEVEN["name"])]


def test_names_without_numbers_and_the_number_that_comes_later(disk, data):
    for code, name in (("ABC-123", "山田花子"), ("DUNE-007", "森野梢")):
        disk.film(f"{code}.mp4")
        disk.text(f"{code}.nfo", f"<movie><title>x</title><actor><name>{name}</name></actor></movie>")
    library = look(disk, data)
    library.alias("join", {"id": "extra:山田花子", "name": "山田花子"}, {"id": "extra:森野梢", "name": "森野梢"})
    assert women(library) == {"山田花子": ["ABC-123", "DUNE-007"]}
    weekly_file(data / "r18.sqlite", [NEW])  # now one of them has a number and a longer name
    library.start()
    finished(library)
    assert women(library) == {SEVEN["name"]: ["ABC-123", "DUNE-007"]} and also(library, SEVEN["name"]) == ["森野梢"]
    library.alias("join", SEVEN, {"name": "霧島泡泡"})  # known by the name he joined, not taken for a new one
    assert len(library.aliases["groups"]) == 1 and also(library, SEVEN["name"]) == ["森野梢", "霧島泡泡"]
    library.alias("part", SEVEN, {"name": "霧島泡泡"})
    library.alias("part", SEVEN, {"name": "森野梢"})
    assert women(library) == {SEVEN["name"]: ["ABC-123"], "森野梢": ["DUNE-007"]}


def test_her_number_counts_no_more_while_the_weekly_file_is_off(two, disk):
    two.alias("join", SEVEN, EIGHT)
    disk.text("ABC-123.nfo", "<movie><title>x</title><actor><name>田中花子</name></actor></movie>")
    disk.text("DUNE-007.nfo", "<movie><title>y</title><actor><name>森野こずえ</name></actor></movie>")
    two.change({"on": ["nfo"]})
    two.start()
    finished(two)
    assert list(women(two).values()) == [["ABC-123", "DUNE-007"]]


def test_two_women_with_one_name_stay_two(disk, data):
    weekly_file(data / "r18.sqlite", [NEW, HERS, {**MISSING, "actresses": "9"}])
    with sqlite3.connect(r18.path()) as db:
        db.execute("INSERT INTO actress VALUES (9, '森野こずえ', '', '', NULL)")
    db.close()
    for code in ("ABC-123", "DUNE-007", "GROVE-101"):
        disk.film(f"{code}.mp4")
    library = look(disk, data)
    library.alias("join", SEVEN, EIGHT)
    assert sorted(sorted(a["codes"]) for a in library._shown["actresses"]) == [["ABC-123", "DUNE-007"], ["GROVE-101"]]
    library.alias("part", SEVEN, EIGHT)
    library.alias("join", SEVEN, {"name": "森野こずえ"})  # only typed: nobody can tell which
    assert len(library._shown["actresses"]) == 3


def test_one_film_that_names_her_twice_counts_her_once(two, data):
    replace_weekly({**NEW, "actresses": "7,8"}, HERS)
    two.start()
    finished(two)
    two.alias("join", SEVEN, EIGHT)
    assert women(two) == {SEVEN["name"]: ["ABC-123", "DUNE-007"]}
    assert [len(t["actresses"]) for t in two._shown["titles"]] == [1, 1]


def test_groups_grow_together_and_the_first_name_stays():
    a, b, c, d = ({"name": n} for n in ("雲", "空", "星", "月"))
    saved = aliases.changed(aliases.changed({}, "join", a, b), "join", c, d)
    assert aliases.changed(saved, "join", b, d) == {"groups": [[a, b, c, d]]}
    assert aliases.changed(saved, "part", c, c) == {"groups": [[a, b]]}


@pytest.mark.parametrize("act, who, other", [("join", SEVEN, SEVEN), ("part", SEVEN, EIGHT), ("lead", SEVEN, EIGHT), ("x", SEVEN, EIGHT), ("join", None, EIGHT), ("join", SEVEN, {"name": " "}), ("join", SEVEN, {"id": True, "name": "x"})])
def test_nonsense_changes_nothing(two, data, act, who, other):
    with pytest.raises(ValueError):
        two.alias(act, who, other)
    assert not (data / "aliases.json").exists()


@pytest.mark.parametrize("bad", [{"groups": 5}, {"groups": [[{"name": "雲"}]]}, {"groups": [[{"name": "雲"}, {"name": ""}]]}])
def test_a_damaged_list_opens_the_page_and_is_not_written_over(two, data, bad):
    (data / "aliases.json").write_text(json.dumps(bad), encoding="utf-8")
    library = Library(data)
    assert len(women(library)) == 2
    with pytest.raises(ValueError):
        library.alias("join", SEVEN, EIGHT)
    assert json.loads((data / "aliases.json").read_text(encoding="utf-8")) == bad


def test_the_computer_asks_and_a_phone_may_not(site, phone):  # noqa: F811
    assert site.post("/api/alias", {"act": "join", "who": {"name": "雲"}, "other": {"name": "空"}}) == (200, {"busy": False})
    assert site.post("/api/alias", {"act": "join", "who": "雲", "other": {"name": "空"}})[0] == 400
    assert phone.post("/api/alias", {"act": "part", "who": {"name": "雲"}, "other": {"name": "空"}})[0] == 403


def joined() -> dict:
    data = demo()
    her = data["actresses"][0]
    for a in [her, *(a for t in data["titles"] for a in t["actresses"] if a["id"] == her["id"])]:
        a["also"] = [{"name": "露木べつ", "romaji": "Betsu Tsuyuki"}]
    return data


@needs_node
def test_any_of_her_names_finds_her_on_every_page():
    assert run_page("""
const a = D.actresses[0], n = D.library.filter(r => libCastHas(libTitle(r), a.kanji)).length;
state.q = '露木べつ';
const rows = D.library.filter(libSearchMatch).length; state.q = a.kanji; const usual = D.library.filter(libSearchMatch).length; state.q = '露木べつ';
console.log(JSON.stringify([herListed('露木べつ') === a, herKey('露木べつ') === herKey(a.kanji), herTitles('露木べつ').length === n, n > 0, rows === usual && rows >= n, R.actresses().split('data-name=').length - 1,
  editMatches('べつ', []).length, editExact('露木べつ', []) === a, renderHer(a.kanji).includes('data-alias-act="part"'),
  herHead('露木べつ', ['x']).includes(queryName(a.kanji))]));
""", joined()) == [True, True, True, True, True, 1, 1, True, True, True]


@needs_node
def test_no_other_name_shows_while_it_is_on():
    data = joined()
    said = node(f"{WORLD}\ndisguise.learn({json.dumps(data)}); console.log(JSON.stringify([{json.dumps(data['actresses'][0]['kanji'])}, '露木べつ', 'Betsu Tsuyuki', '又名 露木べつ'].map(disguise.words)));")
    assert said[0] == said[1] == said[2] and "露" not in "".join(said) and said[0] in said[3]
    assert run_page("console.log(JSON.stringify(renderHer(D.actresses[0].kanji).includes('her-alias')));", data, out=True) is False


@needs_node
def test_a_phone_sees_the_names_and_no_buttons():
    out = run_page("const h = renderHer(D.actresses[0].kanji); console.log(JSON.stringify([h.includes('露木べつ'), h.includes('her-alias')]));", page.for_phone(joined()))
    assert out == [True, False]
