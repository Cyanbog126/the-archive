"""Corrections belong to the owner, separate from both the sources and the films."""
import json
import sqlite3
from dataclasses import replace

import pytest

from app import page
from app.library import Library
from app.sources import BY_ID, r18
from conftest import weekly_file
from test_library import finished, shown
from test_namesakes import DISC, NEW, OLD, look, title, two, weekly  # noqa: F401
from test_outing import WORLD, needs_node, node, run_page, script
from test_outing import shown as demo
from test_phones import phone  # noqa: F401
from test_server import site  # noqa: F401

CODE = "ABC-123"


@pytest.fixture
def one(disk, data):
    weekly_file(data / "r18.sqlite", [NEW])
    disk.film("ABC-123.mp4")
    return look(disk, data)


def replace_weekly(*films):
    r18.path().unlink()
    weekly_file(r18.path(), list(films))


@pytest.mark.parametrize("field,value", [("title", "藍橋的雨"), ("cast", [{"name": "雲朵九號"}]), ("release", "2020-02-29")])
def test_each_field_follows_only_until_edited(one, disk, data, field, value):
    before = disk.state()
    cache = data / "cache" / "details.json"
    raw = cache.read_bytes()
    assert not one.edit(CODE, {field: value})
    assert cache.read_bytes() == raw
    new = {**NEW, "title_ja": "小鳥の船", "actresses": "8", "release_date": "2026-04-12"}
    replace_weekly(new)
    one.start()
    finished(one)
    restarted = Library(data)  # the last scan, before any job runs
    form = restarted.editing(CODE)
    assert form["source"] == {"title": "小鳥の船", "cast": [{"id": 8, "name": "森野こずえ"}], "release": "2026-04-12"}
    t = title(restarted)
    expected = {**form["source"], field: value}
    assert (t["title"], t["release"]) == (expected["title"], expected["release"])
    assert [a["kanji"] for a in t["actresses"]] == [a["name"] for a in expected["cast"]]
    restarted.edit(CODE, {field: None})
    assert restarted.editing(CODE)["current"] == form["source"]
    assert disk.state() == before


def test_clear_restore_and_translation(one, disk, data):
    disk.text("ABC-123.nfo", "<movie><title>風鈴的信</title></movie>")
    one.start()
    assert title(finished(one))["title_zh"] == "風鈴的信"
    one.edit(CODE, {"title": "森林車票", "cast": [], "release": ""})
    assert "title_zh" not in title(one)
    one.edit(CODE, {"title": "   "})
    one.start()
    finished(one)
    t = title(Library(data))
    assert t["title_zh"] == "風鈴的信" and not t["actresses"] and "release" not in t
    one.edit(CODE, {"cast": None, "release": None})
    assert title(one)["actresses"][0]["id"] == 7 and title(one)["release"] == NEW["release_date"]


def test_order_unique_ambiguous_extra_and_new_weekly_name(one, data):
    with sqlite3.connect(r18.path()) as db:
        db.execute("INSERT INTO actress VALUES (9, '森野こずえ', '', '', NULL)")
    db.close()
    one.edit(CODE, {"cast": [{"name": "森野こずえ"}, {"name": "霧島泡泡", "id": "extra:unstable"}, {"name": "田中花子"}, {"id": 8, "name": "小森"}]})
    saved = json.loads((data / "edits.json").read_text(encoding="utf-8"))[CODE]["abc00123"]["cast"]
    assert saved == [{"name": "森野こずえ"}, {"name": "霧島泡泡"}, {"name": "田中花子", "id": 7}, {"id": 8, "name": "小森"}]
    with sqlite3.connect(r18.path()) as db:
        db.execute("UPDATE actress SET name_kanji='海雲星', name_kana='ほし', name_romaji='Hoshi', image_url='star.jpg' WHERE id=7")
    db.close()
    cast = title(Library(data))["actresses"]
    assert [a["id"] for a in cast] == ["extra:森野こずえ", "extra:霧島泡泡", 7, 8]
    assert (cast[2]["kanji"], cast[2]["kana"], cast[2]["romaji"]) == ("海雲星", "ほし", "Hoshi")
    assert cast[2]["photo"].endswith("/star.jpg")
    r18.path().unlink()
    assert [a["kanji"] for a in title(Library(data))["actresses"]][-2:] == ["田中花子", "小森"]


def test_switch_both_ways_and_editions(two, data):
    two.edit(CODE, {"title": "早班船"})
    two.mean(CODE, OLD["content_id"])
    assert title(two)["title"] == OLD["title_ja"]
    with pytest.raises(ValueError):
        two.edit(CODE, {"title": "錯棚"}, NEW["content_id"])
    two.edit(CODE, {"title": "夜班船"})
    two.mean(CODE, DISC["content_id"])
    assert title(two)["title"] == "早班船"
    replace_weekly(DISC, OLD)
    two.start()
    assert title(finished(two))["title"] == "早班船"
    two.mean(CODE, OLD["content_id"])
    assert title(Library(data))["title"] == "夜班船"


def test_one_film_even_if_the_number_changes(one):
    one.edit(CODE, {"title": "紙船"})
    replace_weekly(OLD)
    one.start()
    assert title(finished(one))["title"] == "紙船"


def test_no_number_then_two_films(disk, data):
    disk.film("ABC-123.mp4")
    lib = look(disk, data)
    lib.edit(CODE, {"title": "春日航班"})
    weekly_file(r18.path(), [NEW, OLD])
    lib.start()
    assert title(finished(lib))["title"] == "春日航班"
    lib.mean(CODE, OLD["content_id"])
    assert title(lib)["title"] == OLD["title_ja"]
    lib.mean(CODE, NEW["content_id"])
    assert title(Library(data))["title"] == "春日航班"


def test_code_changes_and_taking_one_back(one, data):
    one.edit(CODE, {"title": "青鳥"})
    one.name_files("ABC-234", film=CODE)
    one.start()
    assert title(finished(one), "ABC-234")["title"] == "青鳥"
    one.name_files("", film="ABC-234")
    one.start()
    assert title(finished(one))["title"] == NEW["title_ja"]
    assert list(Library(data).edits) == ["ABC-234"]


def test_the_new_code_belongs_to_several_films(one, data):
    replace_weekly(NEW, {**NEW, "content_id": "xyz00234", "dvd_id": "XYZ-234"}, {**OLD, "content_id": "48xyz00234", "dvd_id": "XYZ-234"})
    one.edit(CODE, {"title": "青鳥"})
    one.name_files("XYZ-234", film=CODE)
    one.start()
    assert len(finished(one).films) == 1 and shown(one)["library"][0]["same"]
    assert title(one, "XYZ-234")["title"] == "青鳥"
    one.mean("XYZ-234", OLD["content_id"].replace("abc", "xyz").replace("123", "234"))
    assert title(one, "XYZ-234")["title"] == OLD["title_ja"]


def test_only_what_he_said_of_the_film_in_use_goes_to_the_new_code(two, data):
    two.edit(CODE, {"title": "早班船"})
    two.mean(CODE, OLD["content_id"])
    two.edit(CODE, {"title": "夜班船"})
    two.name_files("ABC-234", film=CODE)
    two.start()
    assert title(finished(two), "ABC-234")["title"] == "夜班船"
    assert Library(data).edits == {"ABC-234": {"": {"title": "夜班船"}}, CODE: {NEW["content_id"]: {"title": "早班船"}}}


@pytest.mark.parametrize("absent", [False, True])
def test_new_code_already_has_a_film_or_edits(site, data, absent):
    lib = site.library
    lib.edit(CODE, {"title": "青鳥"})
    if absent:
        lib.edit("DUNE-007", {"title": "黃沙"})
        (site.disk.root / "DUNE-007.mkv").unlink()
        lib.start()
        assert "DUNE-007" not in finished(lib).films
    raw = (data / "edits.json").read_bytes()
    status, answer = site.post("/api/code", {"film": CODE, "code": "DUNE-007"})
    assert status == 200 and CODE in answer["warning"]
    assert title(finished(lib), "DUNE-007")["title"] == ("黃沙" if absent else "")
    assert (data / "edits.json").read_bytes() == raw


def test_missing_folder_and_damaged_edits(one, data):
    one.edit(CODE, {"title": "青鳥"})
    one.change({"folders": []})
    assert CODE in finished(one).edits and not one.films
    (data / "edits.json").write_bytes(b"{broken")
    assert not Library(data).edits
    assert next(data.glob("edits-damaged-*.json")).read_bytes() == b"{broken"


def test_an_old_cache_without_numbers_before_the_first_scan(one, data):
    cache = data / "cache" / "details.json"
    raw = json.loads(cache.read_text(encoding="utf-8"))
    del raw[CODE]["number"]
    cache.write_text(json.dumps(raw), encoding="utf-8")
    lib = Library(data)
    lib.edit(CODE, {"title": "青鳥"})
    replace_weekly(DISC, OLD)  # the digital edition of another film now comes first
    lib.start()
    assert title(finished(lib))["title"] == OLD["title_ja"]
    lib.mean(CODE, DISC["content_id"])
    assert title(lib)["title"] == "青鳥"


def test_damaged_record_is_not_overwritten(one, data):
    path = data / "edits.json"
    path.write_text(json.dumps({CODE: {"abc00123": {"cast": 1}}}), encoding="utf-8")
    raw = path.read_bytes()
    lib = Library(data)
    assert title(lib)["title"] == NEW["title_ja"]
    with pytest.raises(ValueError):
        lib.edit(CODE, {"title": "青鳥"})
    assert path.read_bytes() == raw


def test_bad_input_changes_nothing(site, data):
    site.library.edit(CODE, {"title": "青鳥"})
    path = data / "edits.json"
    before = path.read_bytes()
    for changes in [None, [], {}, {"maker": "x"}, {"title": 9}, {"title": "x\n"}, {"title": "x" * 501}, {"title": "\ud800"},
                    {"release": "2022-02-29"}, {"release": "20230304"}, {"release": 1}, {"cast": {}}, {"cast": [""]},
                    {"cast": [{"name": " "}]}, {"cast": [{"name": "x", "id": True}]}, {"cast": [{"name": "x", "photo": "a"}]},
                    {"cast": [{"name": "x"}] * 101}, {"title": "ok", "cast": [{"name": "x\t"}]}]:
        assert site.post("/api/edit", {"code": CODE, "changes": changes})[0] == 400
    assert site.post("/api/edit", {"code": "ABC-555", "changes": {"title": "x"}})[0] == 400
    assert path.read_bytes() == before and title(site.library)["title"] == "青鳥"


def test_saving_while_a_scan_runs(one, monkeypatch):
    ahead, busy = Library._look, []

    def slow(self):
        monkeypatch.setattr(Library, "_look", ahead)
        ahead(self)
        busy.append(self.edit(CODE, {"title": "雨天航班"}))

    monkeypatch.setattr(Library, "_look", slow)
    one.start()
    assert title(finished(one))["title"] == "雨天航班" and busy == [True]


def test_corrected_films_still_ask_for_missing_source_data(site, monkeypatch):
    lib, asked = site.library, []
    lib.edit(CODE, {"title": "雨天航班"})
    lib.edit("DUNE-007", {"cast": [{"name": "雲朵九號"}]})
    assert not lib.unknown()
    # The owner's title would complete this otherwise partial answer.
    monkeypatch.setattr(lib, "_offline", lambda film: {"nfo": {"genres": ["ドラマ"], "cover": "/picture"}})
    monkeypatch.setitem(BY_ID, "jav321", replace(BY_ID["jav321"], look_up=lambda code: asked.append(code)))
    lib.change({"on": ["nfo", "jav321"]})
    finished(lib)
    assert set(asked) == {CODE, "DUNE-007"} and not lib.unknown()
    assert shown(lib)["actresses"][0]["codes"] == ["DUNE-007"]


def test_only_the_computer_gets_originals_and_can_edit(site, phone, data):
    weekly_file(r18.path(), [NEW])
    site.library.start()
    finished(site.library)
    edit = {"code": CODE, "changes": {"title": "小小青鳥", "cast": []}}
    assert site.post("/api/edit", edit) == (200, {"busy": False})
    status, form = site.post("/api/edit", {"code": CODE})
    assert status == 200 and form["source"]["title"] == NEW["title_ja"] and set(form["edited"]) == {"title", "cast"}
    assert phone.act("/api/edit", edit)[0] == phone.act("/api/edit", {"code": CODE})[0] == 404
    body = phone.get("/")[1].decode()
    assert "小小青鳥" in body and NEW["title_ja"] not in body and "山田花子" not in body and '"edited":' not in body


# The page uses the same Node browser stand-in as the outing tests.
@needs_node
def test_rebuilt_page_uses_edits_in_cards_search_actress_and_analysis(one):
    one.edit(CODE, {"title": "風島星圖", "cast": [{"name": "雲朵九號"}], "release": "2020-04-01"})
    assert run_page("""
const film = D.library[0], card = libCard(film), record = anaIndex().records[0];
state.q = '星圖 雲朵';
console.log(JSON.stringify([card.includes('風島星圖'), card.includes('手動修改'), libSearchMatch(film),
  herTitles('雲朵九號').map(r => r.code), record.year, record.actresses]));
""", shown(one)) == [True, False, True, [CODE], 2020, ["雲朵九號"]]


@needs_node
def test_buttons_only_for_local_films_on_the_computer():
    script = """
const hasEdit = s => s.includes('data-edit-film');
console.log(JSON.stringify([hasEdit(renderDetailSheet('ABC-100')), hasEdit(renderDetailSheet('LOST-001')),
  hasEdit(renderDetailSheet('AWAY-109')), hasEdit(R.library()), R.missing?.().includes('自己填') || false]));
"""
    data = demo()
    assert run_page(script, data) == [True, True, False, False, True]
    assert run_page(script, data, out=True) == [False] * 5
    data["about"] = {"phone": True}
    assert run_page(script, data) == [False] * 5


@needs_node
def test_suggestions_share_the_page_search_and_escape_text():
    data = demo()
    data["kanji_fold"] = "雲云"
    data["actresses"] = [{"id": 55, "kanji": "雲木（霧鳥）", "kana": "くもき", "romaji": "Kumō Ki", "photo": "/photo", "codes": ["A", "B"]}]
    got = run_page("""
state.q = 'no match';
const queries = ['云木', '霧鳥', 'くもき', 'kumoki', '雲 木 KI', 'other'];
console.log(JSON.stringify([queries.map(q => editMatches(q, []).length), editMatches('木', [{id:55, name:'霧鳥'}]).length,
 editOptions('<霧>', editMatches('くもき', [])), state.q, editExact('雲木（霧鳥）', [])?.id, editExact('雲', []) === undefined]));
""", data)
    assert got[0] == [1, 1, 1, 1, 1, 0] and got[1] == 0 and got[3:] == ["no match", 55, True]
    assert 'src="/photo"' in got[2] and "2 部" in got[2] and got[2].endswith("新增「&lt;霧&gt;」</button>")


@needs_node
def test_editor_composition_back_restore_error_and_save():
    got = node(f"{WORLD}\nBROWSER.start({json.dumps(demo())});\n{script(*page.MAIN_JS)}" + """
const boxes = {}, requests = [], stack = [];
function element() {
  const el = { ...document.body, validity: { valid: true }, showModal() { this.open = true; }, close() { this.open = false; },
    querySelector: s => boxes[s] ??= element(), addEventListener(k, handler) { this[k] = handler; } };
  return el;
}
document.createElement = element;
history.pushState = function(s) { stack.push(this.state); this.state = s; };
history.back = function() { this.state = stack.pop(); handleOverlayPopstate({state:this.state}); };
let reloaded = 0;
location.reload = () => reloaded++;
Object.assign(detailState, {open:true, code:'ABC-100', stack:['ABC-100']});
history.state = {overlay:'detail', code:'ABC-100', stack:['ABC-100']};
const source = {title:'<雨>', cast:[{id:9,name:'雲'}], release:'2020-04-01'};
showEditor('ABC-100', {number:'abc100', source, current:{...source, title:'雪'}, edited:['title']});
const box = editor.box, names = boxes['#edit-cast'], titleBox = boxes['#edit-title'], day = boxes['#edit-release'];
const press = dataset => box.click({target:{closest: () => ({dataset})}});
const key = (key, isComposing) => box.keydown({key, target:names, isComposing, stopPropagation(){}, preventDefault(){}});
const mark = !boxes['[data-mark="title"]'].hidden && boxes['[data-mark="cast"]'].hidden && box.innerHTML.includes('&lt;雨&gt;');
press({restore:'title'});
names.value = '雨星'; key('Enter', true);
const composing = names.value;
key('Enter', false);
press({drop:'0'});
day.value = ''; day.input();
history.go = () => history.back();
detailHost.querySelector = () => ({});
pauseEditor(); BROWSER.outing(true);
if (box.open || history.state.overlay !== 'detail') throw Error('still visible');
BROWSER.outing(false); resumeEditor();
if (!box.open || history.state.overlay !== 'edit') throw Error('lost draft');
key('Escape', false);
const escaped = !boxes['[data-check]'].hidden;
press({stay:''});
history.back();
const guarded = box.open && !boxes['[data-check]'].hidden && history.state.overlay === 'edit';
press({stay:''});
ask = async (path, body) => { requests.push(JSON.stringify(body)); return requests.length === 1 ? {error:'請再試一次'} : {said:{busy:false}}; };
(async () => {
  await boxes.form.submit({preventDefault(){}});
  const kept = box.open && boxes['[role="alert"]'].textContent === '請再試一次' && boxes['.edit-chips'].innerHTML.includes('雨星');
  await boxes.form.submit({preventDefault(){}});
  console.log(JSON.stringify([mark, titleBox.value, composing, escaped, guarded, kept, requests.map(s => JSON.parse(s)), reloaded, history.state.code]));
  process.stdout.write('', () => process.exit());
})();
""")
    assert got[:6] == [True, "<雨>", "雨星", True, True, True]
    assert got[6] == [{"code": "ABC-100", "number": "abc100", "changes": {"title": None, "cast": [{"name": "雨星"}], "release": ""}}] * 2
    assert got[7:] == [1, "ABC-100"]


@needs_node
def test_unchanged_fields_are_omitted_and_empty_cast_is_deliberate():
    assert run_page("""
const changes = {}, info = {edited:[], current:{title:'雪', cast:[{name:'空'}], release:'2022-01-02'}};
editChange(info, changes, 'title', '雨');
editChange(info, changes, 'title', '雪');
editChange(info, changes, 'cast', []);
console.log(JSON.stringify(changes));
""", demo()) == {"cast": []}


def test_an_edit_from_before_the_weekly_file_knew_the_film_stays_with_it(disk, data):
    weekly_file(data / "r18.sqlite", [])
    disk.film("ABC-123.mp4")
    library = look(disk, data)
    library.edit(CODE, {"title": "藍橋的雨"})
    replace_weekly(OLD)
    library.start()
    finished(library)
    assert title(library)["title"] == "藍橋的雨" and list(library.edits[CODE]) == [OLD["content_id"]]
    replace_weekly(OLD, NEW)  # another film with this code, and it stands first
    library.start()
    finished(library)
    assert title(library)["title"] == NEW["title_ja"]
    library.mean(CODE, OLD["content_id"])
    assert title(library)["title"] == "藍橋的雨"


@needs_node
def test_the_editor_knows_her_other_names_and_everybody_with_the_whole_name():
    data = demo()
    her = data["actresses"][0]
    her["also"] = [{"name": "別名", "number": 77}]
    data["actresses"] += [{**her, "id": 1000 + i, "kanji": f"別名{i}", "also": [], "kana": "", "romaji": ""} for i in range(12)]
    assert run_page("""
const a = D.actresses[0], free = editMatches('別名', []);
const change = v => { const c = {}; editChange({edited: [], current: {release: '2020'}}, c, 'release', v); return c; };
console.log(JSON.stringify([free[0] === a, free.length, editExact('別名', []) === a, editMatches('別名', [{ id: 77, name: '別名' }]).includes(a), !!editExact('別名', [{ id: 77, name: '別名' }]), change(''), change('2020-01-02'), change(null)]));
""", data) == [True, 8, True, False, False, {}, {"release": "2020-01-02"}, {}]


@pytest.mark.parametrize("initial", ["two", "one", "legacy"])
def test_a_missing_namesake_keeps_its_correction(two, data, initial):
    if initial == "legacy":
        (data / "edits.json").write_text(json.dumps({CODE: {NEW["content_id"]: {"title": "紙船"}}}), encoding="utf-8")
    else:
        if initial == "one":
            replace_weekly(NEW)
            two.start()
            finished(two)
        two.edit(CODE, {"title": "紙船"})
        replace_weekly(NEW, OLD)
        two.start()
        finished(two).mean(CODE, OLD["content_id"])
    replace_weekly(OLD)
    lib = Library(data)
    lib.start()
    assert title(finished(lib))["title"] == OLD["title_ja"] and not lib.editing(CODE)["edited"]
    lib.edit(CODE, {"title": "月光"})
    assert title(lib)["title"] == "月光"
    lib.edit(CODE, {"title": None})
    replace_weekly(NEW, OLD)
    lib.start()
    finished(lib).mean(CODE, NEW["content_id"])
    assert title(Library(data))["title"] == "紙船"


@needs_node
def test_picking_the_number_of_a_credit(disk, data):
    weekly_file(data / "r18.sqlite", [{**NEW, "actresses": "8,9"}])
    with sqlite3.connect(r18.path()) as db:
        db.execute("INSERT INTO actress VALUES (9, '森野こずえ', '', '', NULL)")
    db.close()
    disk.film("ABC-123.mp4")
    disk.film("XYZ-234.mp4")
    disk.text("XYZ-234.nfo", "<movie><actor><name>森野こずえ</name></actor></movie>")
    lib = look(disk, data)
    info = lib.editing("XYZ-234")
    assert info["current"]["cast"] == [{"name": "森野こずえ"}]
    changes, again = run_page("""
const changes = {}, again = {};
editChange(D.info, changes, 'cast', []);
const picked = editMatches('森野こずえ', changes.cast).find(a => a.id === 9), cast = [{name:picked.kanji, id:picked.id}];
editChange(D.info, changes, 'cast', cast);
editChange({current:{cast}}, again, 'cast', cast.slice());
console.log(JSON.stringify([changes, again]));
""", {**lib._shown, "info": info})
    assert changes == {"cast": [{"name": "森野こずえ", "id": 9}]} and not again
    lib.edit("XYZ-234", changes)
    assert Library(data).editing("XYZ-234")["current"]["cast"] == changes["cast"]


@needs_node
def test_the_same_name_without_a_number_is_no_change(disk, data):
    disk.film("ABC-123.mp4")
    assert run_page("""
const change = (now, cast) => { const c = {}; editChange({edited: [], current: {cast: now}}, c, 'cast', cast); return c; };
const bare = { name: '森野こずえ' }, made = { ...bare, id: 'extra:森野こずえ' };
console.log(JSON.stringify([change([bare], [made]), change([made], [bare]), change([made], [{ ...bare, id: 9 }]).cast[0].id]));
""", look(disk, data)._shown) == [{}, {}, 9]
