"""Two pages are open at once, or one was left open: what an old page asks for never undoes what was done on the other one since."""
import json
import threading

import pytest

from app import library as libraries
from app.library import Library
from test_library import finished
from test_outing import END, needs_node, run_page, shown
from test_rename import quick, shelf  # noqa: F401
from test_server import site  # noqa: F401


def said(site, wish: dict) -> dict:
    status, answer = site.post("/api/settings", wish)
    assert status == 200, answer
    finished(site.library)
    return answer


def on(answer: dict) -> list[str]:
    return [s["id"] for s in answer["sources"] if s["on"]]


def test_a_page_changes_one_folder_and_leaves_the_others_as_they_are_now(site):  # noqa: F811
    a, b, first = site.disk.root / "a", site.disk.root / "b", str(site.disk.root)
    a.mkdir(), b.mkdir()
    assert said(site, {"folder_add": str(a)})["folders"] == [first, str(a)]
    assert said(site, {"folder_remove": first})["folders"] == [str(a)]
    assert said(site, {"folder_add": str(b)})["folders"] == [str(a), str(b)]  # by a page that still shows the first one
    assert said(site, {"folder_remove": first})["folders"] == [str(a), str(b)]  # it is gone already
    assert site.post("/api/settings", {"folder_add": str(a / "none")})[0] == 400 and site.post("/api/settings", {"folder_add": 5})[0] == 400


def test_a_page_switches_one_source_and_leaves_the_others_as_they_are_now(site):  # noqa: F811
    said(site, {"sources": ["nfo", "r18", "fc2", "jav321"], "on": ["nfo", "jav321"]})
    assert on(said(site, {"switch": {"jav321": False}})) == ["nfo"]
    assert on(said(site, {"switch": {"nfo": False}})) == [] and on(said(site, {"switch": {"nfo": True}})) == ["nfo"]  # by a page that still shows jav321 as on
    assert [s["id"] for s in said(site, {"move": ["jav321", -1]})["sources"]][:4] == ["nfo", "r18", "jav321", "fc2"] and on(said(site, {"move": ["nfo", -1]})) == ["nfo"]
    for wrong in ({"switch": {"other": True}}, {"switch": {"nfo": 1}}, {"switch": []}, {"move": ["other", 1]}, {"move": ["nfo", 5]}, {"move": "nfo"}):
        assert site.post("/api/settings", wrong)[0] == 400, wrong


def test_the_page_never_sends_a_whole_list():
    from app import page
    scripts = "".join((page.WEB / name).read_text(encoding="utf-8") for name in ("settings.js", "start.js"))
    assert "saveSettings({ folders" not in scripts and "saveSettings({ sources" not in scripts and scripts.count("saveSettings({") >= 4


def test_an_old_button_takes_back_no_later_names(shelf, disk):  # noqa: F811
    disk.film("x@abc-123.mp4"), disk.film("x@abc-124.mp4")
    one = shelf()
    one.do("ABC-123")
    old = one.renames.state()["undo"]["id"]
    one.do("ABC-124")
    new = one.renames.state()["undo"]["id"]
    assert old != new
    with pytest.raises(ValueError, match="改過"):
        one.renames.undo(old)
    assert one.names() == ["ABC-123.mp4", "ABC-124.mp4"]
    one.renames.undo(new)
    finished(one.library)
    assert one.names() == ["ABC-123.mp4", "x@abc-124.mp4"] and one.renames.state()["undo"]["id"] == old


def test_what_he_wrote_stays_with_a_film_whose_name_is_taken_back(shelf, disk):  # noqa: F811
    disk.film("x@abc-123 whole.mp4", 950), disk.film("two/x@abc-123-1.mp4", 900), disk.film("two/x@abc-123-2.mp4", 901)
    one = shelf()
    lib = one.library
    lib.choose("ABC-123", next(c.files[0].path for c in lib.films["ABC-123"].copies if len(c.files) == 2))
    lib.edit("ABC-123", {"release": "2020-02-03"}), finished(lib)
    one.do()
    lib.name_files("ABC-999", film="ABC-123"), one.look()
    assert list(lib.films) == ["ABC-999"] == list(lib.edits) and len(lib.films["ABC-999"].files) == 2
    one.undo()
    assert list(lib.films) == ["ABC-999"] == list(lib.edits) and len(lib.films["ABC-999"].files) == 2 and "two/x@abc-123-1.mp4" in one.names()
    assert list(Library(one.data).films) == ["ABC-999"]


def test_the_choice_of_the_outing_mode_disturbs_no_look(disk, data, monkeypatch):
    lib = Library(data)
    lib.change({"folders": [str(disk.root)]}), finished(lib)
    disk.film("abc-777.mp4")
    at, go, real = threading.Event(), threading.Event(), libraries.Library._offline

    def slow(self, film):
        at.set(), go.wait(10)
        return real(self, film)
    monkeypatch.setattr(libraries.Library, "_offline", slow)
    lib.start()
    assert at.wait(10)
    lib.change({"outing": True}), go.set(), finished(lib)
    assert "ABC-777" in json.dumps(lib.page.data if hasattr(lib.page, "data") else lib._shown, default=str, ensure_ascii=False)


LATE = """
const waits = [], later = () => new Promise(done => setTimeout(done, 5));
globalThis.fetch = (path, options = {}) => new Promise(done => waits.push({ path, body: options.body && JSON.parse(options.body), say: said => done({ ok: true, status: 200, json: async () => said }) }));
const now = path => waits.findLast(w => w.path === path);
(async () => {
"""


@needs_node
def test_the_page_believes_only_the_last_answer():
    """What was asked for before a press may be answered after it."""
    out = run_page(LATE + """
  let ticks = []; globalThis.keepOutingAuto = on => ticks.push(on);
  saveSettings({ switch: { nfo: false } }); saveSettings({ switch: { fc2: true } }); await later();
  const first = waits.filter(w => w.path === '/api/settings').length;
  now('/api/settings').say({ folders: [], sources: [{ id: 'nfo', on: false }] }); await later();
  const second = now('/api/settings').body;
  now('/api/settings').say({ folders: [], sources: [{ id: 'nfo', on: false }, { id: 'fc2', on: true }] }); await later();
  saveOutingAuto(true); await later(); const saving = now('/api/settings');
  askJob(); await later(); now('/api/status').say({ outing: false }); await later();
  askJob(); await later(); const old = now('/api/status'); saving.say({ folders: [], sources: [] }); await later(); old.say({ outing: false }); await later();
  askJob(); await later(); const before = now('/api/status'); askJob(); await later(); now('/api/status').say({ state: '', films: 2 }); await later(); before.say({ state: 'scan', films: 1 }); await later();
  console.log(JSON.stringify([first, second, SOURCES.map(s => s.on), ticks, job.films, jobRuns()]));
  """ + END + """
})();""", shown(), waits=True)
    assert out == [1, {"switch": {"fc2": True}}, [False, True], [True], 2, False]
