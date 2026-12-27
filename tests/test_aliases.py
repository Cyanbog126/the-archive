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
from test_outing import WORLD, needs_node, node, readable, run_page, unseen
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


def twins(disk, data, *codes):
    """Two women called 森野こずえ, 8 and 9, and 佐藤, 10."""
    weekly_file(data / "r18.sqlite", [NEW, HERS, {**MISSING, "actresses": "9"}, {**MISSING, "content_id": "coral00005", "dvd_id": "CORAL-005", "title_ja": "海の話", "actresses": "10"}])
    with sqlite3.connect(r18.path()) as db:
        db.execute("INSERT INTO actress VALUES (9, '森野こずえ', '', '', NULL), (10, '佐藤', '', '', NULL)")
    db.close()
    for code in codes:
        disk.film(f"{code}.mp4")
    return look(disk, data)


ALL, SATO = ("ABC-123", "DUNE-007", "GROVE-101", "CORAL-005"), {"id": 10, "name": "佐藤"}


def groups(library):
    return sorted(sorted(a["codes"]) for a in library._shown["actresses"])


def test_a_typed_name_that_two_have_joins_neither_and_not_her_group(disk, data):
    library = twins(disk, data, *ALL)
    library.alias("join", SEVEN, EIGHT)
    library.alias("join", SATO, {"name": "森野こずえ"})
    assert groups(library) == [["ABC-123", "DUNE-007"], ["CORAL-005"], ["GROVE-101"]]
    library.alias("part", SATO, {"name": "森野こずえ"})
    library.alias("part", SEVEN, EIGHT)
    library.alias("join", SEVEN, {"name": "森野こずえ"})
    library.alias("join", EIGHT, SATO)
    assert groups(library) == [["ABC-123"], ["CORAL-005", "DUNE-007"], ["GROVE-101"]]
    library.alias("join", SEVEN, EIGHT)  # and the numbered one may still be chosen
    assert groups(library) == [["ABC-123", "CORAL-005", "DUNE-007"], ["GROVE-101"]]


def test_the_only_one_here_with_a_common_name_is_not_taken_for_her(disk, data):
    library = twins(disk, data, "ABC-123", "GROVE-101")
    library.alias("join", SEVEN, {"name": "森野こずえ"})
    assert groups(library) == [["ABC-123"], ["GROVE-101"]] and also(library, SEVEN["name"]) == ["森野こずえ"]


def test_two_with_one_name_can_be_joined_with_each_other(disk, data):
    library = twins(disk, data, *ALL)
    library.alias("join", EIGHT, {"id": 9, "name": "森野こずえ"})
    assert groups(library) == [["ABC-123"], ["CORAL-005"], ["DUNE-007", "GROVE-101"]]
    library.alias("part", EIGHT, {"id": 9, "name": "森野こずえ"})
    assert len(groups(library)) == 4


def grown(disk, data):
    """Joined by the names of the NFO files; now the weekly file has longer names and numbers."""
    data.mkdir(parents=True, exist_ok=True)
    (data / "aliases.json").write_text(json.dumps({"groups": [[{"name": "田中花子"}, {"name": "別名甲"}], [{"id": 10, "name": "佐藤"}, {"name": "別名乙"}]]}), encoding="utf-8")
    return twins(disk, data, *ALL)


def test_nobody_falls_out_when_a_name_has_grown(disk, data):
    library = grown(disk, data)
    library.alias("join", SATO, SEVEN)
    assert also(library, "佐藤") == ["別名乙", "田中花子", "別名甲"] and ["ABC-123", "CORAL-005"] in groups(library)
    for name in ("別名甲", "田中花子", "別名乙"):
        library.alias("part", SATO, {"name": name})
    assert library.aliases == {"groups": []} and len(groups(library)) == 4


def test_two_groups_that_turn_out_to_be_one_woman(two, data):
    (data / "aliases.json").write_text(json.dumps({"groups": [[{"name": "田中花子"}, {"name": "別名甲"}], [{"name": "山田花子"}, EIGHT]]}), encoding="utf-8")
    library = Library(data)
    assert women(library) == {SEVEN["name"]: ["ABC-123", "DUNE-007"]} and also(library, SEVEN["name"]) == ["別名甲", EIGHT["name"]]
    library.alias("part", SEVEN, EIGHT)
    assert len(women(library)) == 2 and also(library, SEVEN["name"]) == ["別名甲"]


def test_a_name_typed_for_one_film_draws_nobody_else_to_it(disk, data):
    disk.film("ZZZ-999.mp4")
    disk.text("ZZZ-999.nfo", "<movie><title>x</title><actor><name>森野こずえ</name></actor></movie>")
    weekly_file(data / "r18.sqlite", [NEW, HERS])
    for code in ("ABC-123", "DUNE-007"):
        disk.film(f"{code}.mp4")
    library = look(disk, data)
    library.edit("ABC-123", {"cast": [{"name": "森野こずえ", "id": "extra:x"}]})
    assert {a["id"]: sorted(a["codes"]) for a in library._shown["actresses"]} == {8: ["DUNE-007", "ZZZ-999"], "extra:森野こずえ": ["ABC-123"]}


def test_the_weekly_file_is_left_alone_while_it_is_off(two, monkeypatch):
    two.edit("ABC-123", {"cast": [EIGHT]})
    two.change({"on": ["nfo"]})
    two.start()
    finished(two)
    for ask in ("people", "actresses"):
        monkeypatch.setattr(r18, ask, lambda *_: pytest.fail("asked"))
    two.alias("join", SEVEN, {"name": "霧島泡泡"})
    two.edit("DUNE-007", {"cast": [{"name": "霧島泡泡"}, EIGHT]})
    assert two.editing("ABC-123")["current"]["cast"] == [{"name": EIGHT["name"], "id": 8}]


def test_names_with_dots_and_former_names_are_found(two):
    with sqlite3.connect(r18.path()) as db:
        db.execute("INSERT INTO actress VALUES (11, 'メロディ・雛・マークス', '', '', NULL)")
    db.close()
    assert r18.people("メロディ・雛・マークス") == r18.people("メロディ雛マークス") == [11]
    assert r18.people("新しい名（森野こずえ）") == [8] and r18.people("山田花子（森野こずえ）") == [7]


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


@needs_node
def test_her_page_under_a_name_she_no_longer_leads_with():
    data = joined()
    her = data["actresses"][0]["kanji"]
    for a in [data["actresses"][0], *(a for t in data["titles"] for a in t["actresses"] if a["kanji"] == her)]:
        a["also"] = [{"name": "露木べつ", "now": "露木べつ（露木まえ）"}]
    assert run_page("""
const a = D.actresses[0], old = '露木べつ（露木まえ）', n = herTitles(a.kanji).length, f = anaState();
herInLibrary(old);
const only = [state.libAct, ...state.libExtraActs];
f.actresses.add(old);
console.log(JSON.stringify([n > 0, herTitles(old).length === n, only.includes(a.kanji) && !only.includes(old), anaIndex().records.filter(r => anaMatchRow(r, f)).length === n, renderHer(old).includes(actUrl(a.kanji))]));
""", data) == [True] * 5


@needs_node
def test_of_two_with_one_name_the_page_offers_only_each_other():
    data = demo()
    a = data["actresses"][0]
    data["actresses"].insert(1, {**a, "id": 4242, "codes": ["PAIR-001"]})
    assert run_page("""
const h = renderHer(D.actresses[0].kanji), sent = [];
ask = async (path, body) => { sent.push(body); return {}; };
console.log(JSON.stringify([h.includes('data-alias-act="twin"'), h.includes('alias-name')]));
""", data) == [True, False]


@pytest.mark.parametrize("problem", ["broken", "tables", "locked"])
def test_last_page_with_unreadable_weekly_file(two, data, problem, monkeypatch):
    two.alias("join", SEVEN, {"name": "雲朵九號"})
    path = data / "aliases.json"
    before = path.read_bytes()
    if problem == "locked":
        def locked(*args, **kwargs):
            raise sqlite3.OperationalError("database is locked")
        monkeypatch.setattr(sqlite3, "connect", locked)
    else:
        r18.path().write_bytes(b"broken" if problem == "broken" else b"")
    assert women(Library(data)) == women(two)
    assert path.read_bytes() == before


@needs_node
@pytest.mark.parametrize("reverse", [False, True])
def test_pages_of_namesakes_after_joining(disk, data, reverse):
    lib = twins(disk, data, *ALL[:3])
    lead, other = (EIGHT, SEVEN) if reverse else (SEVEN, EIGHT)
    lib.alias("join", lead, other)
    with sqlite3.connect(r18.path()) as db:
        for who in (7, 8, 9):
            db.execute("INSERT INTO film(content_id, dvd_id, title_ja, actresses) VALUES (?, ?, ?, ?)",
                       (f"wind00{who}00", f"WIND-{who}00", f"星空航班{who}", str(who)))
    db.close()
    check = """
const card = a => TestPage.find(TestPage.parse(actressCard(a)), '.person').dataset.name;
const asked = [];
ask = async (_, body) => { asked.push(body.id); return {}; };
const rows = D.actresses.map(a => {
  const key = herOf(herKey(card(a))), html = renderHer(key), f = anaState();
  const group = libGroups(a.codes[0])[0];
  f.actresses = new Set([group]);
  const filtered = computeAnalysis().matched.map(r => r.code).sort();
  herInLibrary(key);
  herAsk(key);
  const detail = TestPage.find(TestPage.parse(renderDetailSheet(a.codes[0])), '[data-detail-actress]');
  const alias = TestPage.find(TestPage.parse(html), '[data-alias-of]');
  return [herTitles(key).map(r => r.code).sort(), filtered, D.library.filter(r => libFacetMatch(libTitle(r)) && libSearchMatch(r)).map(r => r.code).sort(),
    libOwned()[group], herListed(detail.dataset.detailActress).id, aliasOf(alias).id, html.includes('data-alias-act="part"') && html.includes('data-alias-act="lead"')];
});
anaState().actresses.clear();
const old = herOf('her:森野こずえ');
console.log(JSON.stringify([rows, asked, computeAnalysis().actresses.items.map(i => i.count), herKnown(old),
  TestPage.parse(renderHer(old)).querySelectorAll('[data-detail-actress]').length, herTitles(old).map(r => r.code)]));
"""
    for first, second in ((lead, other), (other, lead)):
        rows, asked, counts, known, choices, old = run_page(check, lib._shown)
        for row, codes, who in zip(rows, [list(ALL[:2]), [ALL[2]]], [first["id"], 9], strict=True):
            assert row == [codes, codes, codes, len(codes), who, who, who != 9]
        assert asked == [first["id"], 9] and counts == [2, 1] and known
        if first == EIGHT:
            assert choices == 2
        else:
            assert old == [ALL[2]]
        assert sorted(f["code"] for f in lib.lacking(first["id"], first["name"])) == ["WIND-700", "WIND-800"]
        assert [f["code"] for f in lib.lacking(9, EIGHT["name"])] == ["WIND-900"]
        lib.alias("lead", first, second)
    lib.alias("part", lead, other)
    assert groups(lib) == [[code] for code in ALL[:3]]


@needs_node
def test_namesakes_in_outing_mode(disk, data):
    lib = twins(disk, data, *ALL[:3])
    lib.alias("join", EIGHT, SEVEN)
    html = run_page("""
const pages = R.actresses() + R.analysis() + R.library() + renderHer('森野こずえ') +
  D.actresses.map(a => renderHer(TestPage.find(TestPage.parse(actressCard(a)), '.person').dataset.name)).join('');
const root = TestPage.show(TestPage.parse(pages));
disguise.on();
console.log(JSON.stringify(TestPage.html(root)));
""", page.for_phone(lib._shown), out=True)
    assert 'data-alias-act=' not in html
    visible = ' '.join(readable(html, unseen()))
    assert visible and not any(s in visible for s in ('森野', '山田', '田中', 'Kozue', 'Hanako', *ALL))
