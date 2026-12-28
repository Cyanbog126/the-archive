"""A library of thousands: only what is near the window is drawn, nothing is lost, and the shelf fetches its pictures a few at a time."""
import json

from test_outing import needs_node, run_page, shown

# A list on the page that only counts: every card is 10 px high
MANY = """
const many = Array.from({ length: 5000 }, (_, i) => ({ code: `MANY-${1000 + i}`, date: '2026-01-01', files: 1 }));
let html = '', cards = 0;
const grid = { dataset: { more: '1' }, style: {}, insertAdjacentHTML(at, more) { html += more; cards = html.split('<i>').length - 1; }, getBoundingClientRect: () => ({ top: 0 }),
  get lastElementChild() { return cards ? { getBoundingClientRect: () => ({ bottom: cards * 10 }) } : null; } };
const real = document.querySelector; document.querySelector = s => s === '#view [data-more]' ? ('more' in grid.dataset ? grid : null) : real(s);
"""


@needs_node
def test_a_list_is_drawn_as_far_as_it_is_needed_and_the_rest_keeps_its_place():
    out = run_page(MANY + """
html = longList('x', many.map((r, i) => () => `<i>${i}`)); cards = html.split('<i>').length - 1; const steps = [cards];
fillDown(500); steps.push(cards); fillDown(5000); steps.push(cards); keepFree(); const free = grid.style.minHeight;
fillTo(1999); steps.push(cards); fillTo(3); steps.push(cards); fillDown(1e9); steps.push(cards); keepFree();
console.log(JSON.stringify({ steps, free, left: [listRest.length, grid.style.minHeight, 'more' in grid.dataset], order: html.split('<i>').slice(1).map(x => parseInt(x)).every((n, i) => n === i) }));""", shown())
    assert out["steps"][:2] == [60, 60] and 500 <= out["steps"][2] <= 560 and out["free"] == "50000px"
    assert out["steps"][3:] == [2000, 2000, 5000]  # as far as that card; it is there already; all of them
    assert out["left"] == [0, "", False] and out["order"]


@needs_node
def test_every_title_comes_onto_the_shelf_once_and_in_its_order():
    out = run_page(MANY + """
D.library = many; const first = libShelf(many), count = listDrawn; let all = first; for (const draw of listRest) all += draw();
console.log(JSON.stringify({ first: first.split('class="spine"').length - 1, drawn: count, codes: [...all.matchAll(/data-detail-code="([^"]+)"/g)].map(m => m[1]), order: libOrder, peeks: all.split('spine-peek').length - 1 }));""", shown())
    assert 200 < out["first"] == out["drawn"] - 1 < 500  # a window full; 抽一本 stands in front
    assert out["codes"] == out["order"] and len(set(out["codes"])) == 5000 and out["peeks"] == 1


@needs_node
def test_a_dozen_pictures_at_a_time_and_none_while_the_shelf_rushes_by():
    out = run_page("""
const made = Array.from({ length: 30 }, (_, i) => ({ isConnected: true, dataset: { src: `/picture/${i}` }, on: {}, addEventListener(type, f) { this.on[type] = f; } }));
const asked = () => made.filter(m => m.src).length, steps = []; let clock = 0; performance.now = () => clock;
const timers = []; globalThis.setTimeout = (f, ms) => ms === SPINE_WAIT_MS ? 0 : timers.push(f); globalThis.clearTimeout = id => { if (id) timers.length = 0; };
made.forEach(m => spineWait.add(m)); spineNext(); steps.push(asked());
made[0].on.load(); steps.push(asked()); made[1].on.error(); steps.push(asked());
window.scrollY = 100; clock = 1000; spinesMoved(); made[2].on.load(); steps.push(asked());  // slowly: they go on coming
window.scrollY = 2000; clock = 1016; spinesMoved(); made[3].on.load(); steps.push(asked());
spineWait.delete(made[29]); timers.splice(0).forEach(f => f()); steps.push(asked());
for (let i = 4; i < 29; i++) made[i].on.load(); steps.push(asked()); console.log(JSON.stringify({ steps, passed: made[29].src || null }));""", shown())
    assert out == {"steps": [12, 13, 14, 15, 15, 16, 29], "passed": None}, json.dumps(out)


@needs_node
def test_no_picture_starts_once_the_comics_are_on_and_a_silent_host_does_not_hold_up_the_others():
    out = run_page("""
const made = Array.from({ length: 40 }, (_, i) => ({ isConnected: i !== 12, dataset: { src: `/picture/${i}` }, on: {}, addEventListener(type, f) { this.on[type] = f; } }));
const asked = () => made.filter(m => m.src).length, steps = [], timers = [];
globalThis.setTimeout = (f, ms) => timers.push({ f, ms }); globalThis.clearTimeout = () => {};
made.forEach(m => spineWait.add(m)); spineNext(); steps.push(asked());
BROWSER.outing(true); made[0].on.load(); made[1].on.error(); steps.push(asked()); BROWSER.outing(false); spineNext(); steps.push(asked());
timers.filter(t => t.ms === SPINE_WAIT_MS).slice(2, 5).forEach(t => t.f()); steps.push(asked());  // three that never answered
console.log(JSON.stringify({ steps, gone: made[12].src || null }));""", shown())
    assert out == {"steps": [12, 12, 14, 17], "gone": None}, json.dumps(out)  # number 12 is not on the page any more


@needs_node
def test_the_files_to_be_renamed_are_all_on_the_page():
    out = run_page("""
ren = { rows: Array.from({ length: 500 }, (_, i) => ({ id: `r${i}`, code: `MANY-${1000 + i}`, films: [['/films', `${i}.mp4`, `MANY-${1000 + i}.mp4`]], beside: [], pick: true })) };
const drawn_ = renHtml(); console.log(JSON.stringify({ boxes: drawn_.split('data-ren-pick=').length - 1, left: listRest.length }));""", shown())
    assert out == {"boxes": 500, "left": 0}  # the find of the browser is how somebody looks whether a certain file is among them
