"""At the end of a part the player goes on by itself, but only when nobody does anything for five seconds."""
import json

import pytest

from test_first_start import data
from test_outing import needs_node, run_page

STAGE = """
const ticks = []; setInterval = act => ticks.push(act) - 1; clearInterval = i => { if (i != null) ticks[i] = null; };
const tick = n => { for (let i = 0; i < n; i++) ticks.forEach(act => act?.()); };
const thing = (more = {}) => Object.assign(new EventTarget(), { hidden: true, textContent: '' }, more);
const text = thing(), go = thing(), stay = thing(), note = thing(), v = thing();
const line = thing({ querySelector: s => s === 'span' ? text : s.includes('next') ? go : stay });
const box = thing({ querySelector: s => s === '.player-next' ? line : note });
const p = { box, v, part: 1, media: [{}, {}], parts: PARTS }, went = [];
playerSource = new AbortController();
switchPlayerPart = (_, n) => { went.push(n); playerSource.abort(); };
const say = () => [went.length, line.hidden, stay.hidden, text.textContent];
"""


def play(js: str, parts: list[int] | None = None) -> list:
    return run_page(f"{STAGE.replace('PARTS', json.dumps(parts))} {js}", data(1))


@needs_node
def test_five_quiet_seconds_and_the_next_part_plays():
    before, after = play("offerNextPart(p); tick(4); const a = say(); tick(1); console.log(JSON.stringify([a, [went, line.hidden]]));")
    assert before == [0, False, False, "1 秒後播第 2 段"] and after == [[2], True]


@needs_node
@pytest.mark.parametrize("act", ["box.dispatchEvent(new Event('pointerdown'))", "box.dispatchEvent(new Event('keydown'))", "stay.dispatchEvent(new Event('click'))"])
def test_whoever_does_something_decides_himself(act):
    waits, goes = play(f"offerNextPart(p); tick(2); {act}; tick(9); const a = say(); go.dispatchEvent(new Event('click')); console.log(JSON.stringify([a, went]));", [1, 3])
    assert waits == [0, False, True, "接下來是第 3 段"] and goes == [2]  # the second file, which is called part 3


@needs_node
@pytest.mark.parametrize("act", ["v.dispatchEvent(new Event('play'))", "v.dispatchEvent(new Event('seeking'))", "playerSource.abort()"])
def test_going_back_or_closing_ends_it(act):
    assert play(f"offerNextPart(p); tick(2); {act}; tick(9); console.log(JSON.stringify(say().slice(0, 2)));") == [0, True]


@needs_node
def test_not_after_the_last_part_and_not_while_a_note_is_written():
    last, writing = play("p.part = 2; offerNextPart(p); tick(9); const a = say(); p.part = 1; note.hidden = false; offerNextPart(p); tick(9); console.log(JSON.stringify([a, say()]));")
    assert last[:2] == [0, True] and writing == [0, False, True, "接下來是第 2 段"]


PLAYER = """
const nodes = {}, el = () => Object.assign(new EventTarget(), {hidden:true, dataset:{}, setAttribute(){},
  querySelector: s => nodes[s] ??= el(), querySelectorAll: () => []});
const box = el(), v = Object.assign(el(), {textTracks:[], readyState:1, duration:180, currentTime:45,
  play(){ played.push(this.src); return Promise.resolve(); }, load(){}, pause(){}, removeAttribute(){this.src='';}, replaceChildren(){}});
const played = [], saved = [], p = {box, v, code:'ABC-123', part:1, viewer:'0123abcd', sub:'zh',
  media:[{stream:true, seconds:180, zh:true}, {stream:true, error:'沒有索引'}, {stream:true, seconds:180}]};
WATCH[p.code] = {part:1, pos:45.25, dur:180};
saveWatch = async (_, action, fields) => { saved.push(fields.part); return {ok:true}; };
const watchParts = () => setupPlayerWatch(box, v, p.code, () => p.part, 3, n => switchPlayerPart(p, n));
"""


@needs_node
def test_the_bad_part_stops_here_and_keeps_the_place():
    assert run_page(PLAYER + """
watchPlayer = watchParts();
loadPlayerPart(p);
switchPlayerPart(p, 2);
v.dispatchEvent(new Event('pause'));
watchPlayer.saveProgress();
const msg = nodes['.player-loading'], stopped = !msg.hidden && msg.textContent.includes('沒有索引');
switchPlayerPart(p, 3);
console.log(JSON.stringify([played.map(s => s.split('/')[3]), stopped, saved]));
""", data(1)) == [["1", "3"], True, [1]]


@needs_node
def test_resume_url_only_on_open():
    assert run_page(PLAYER + """
switchPlayerPart(p, 3);
switchPlayerPart(p, 1);
const plain = v.src;
loadPlayerPart(p, true);
const tracks = v.innerHTML;
p.media[0].seconds = 90; loadPlayerPart(p, true);
p.media[0].stream = false; loadPlayerPart(p, true);
console.log(JSON.stringify([played[2] === plain+'?start=45.25', tracks.includes('/subs/ABC-123/1.vtt'),
  played[3] === plain, played[4], plain]));
""", data(1)) == [True, True, True, "/video/ABC-123/1.mp4", "/stream/ABC-123/1/0123abcd/list.m3u8"]


@needs_node
def test_open_on_the_saved_part_and_stop_on_the_bad_next_one():
    assert run_page(PLAYER + """
p.media.unshift({stream:true, error:'沒有索引'});
WATCH[p.code].part = 2;
document.createElement = () => Object.assign(box, {focus(){}, style:{}});
nodes.video = v;
v.textTracks.addEventListener = () => {};
let tick;
setInterval = act => { tick = act; return 1; };
openPlayer(p.code, p.media);
v.dispatchEvent(new Event('ended'));
for (let i = 0; i < PLAYER_NEXT_S; i++) tick();
console.log(JSON.stringify([played.length, played[0].split('/')[3], played[0].endsWith('?start=45.25'),
  nodes['.player-loading'].textContent, saved]));
""", data(1)) == [1, "2", True, "第 3 段：沒有索引", [2]]


@needs_node
def test_the_mouse_on_the_bar_of_the_browser_does_not_keep_the_arrow_keys():
    # Chrome and Edge tell the page of no key while their own bar has the keyboard; tried in both, 2026-12-27
    assert run_page("""const calls = [], heard = {}, boxHeard = {}; let at = null;
const v = { addEventListener: (type, f) => { heard[type] = f; }, blur: () => calls.push('blur'), focus: o => calls.push(['focus', o.preventScroll]) }, box = { addEventListener: (type, f) => { boxHeard[type] = f; } };
Object.defineProperty(document, 'activeElement', { get: () => at, configurable: true }); keepPlayerKeys(box, v);
const did = type => { calls.length = 0; heard[type](); return calls.length; }, out = []; at = v; out.push(did('seeked')); boxHeard.pointermove({ pointerType: 'touch' }); out.push(did('seeked'));
boxHeard.pointermove({ pointerType: 'mouse' }); out.push(['play', 'pause', 'seeked', 'volumechange', 'ratechange'].map(did)); calls.length = 0; boxHeard.fullscreenchange(); out.push(calls.slice()); at = {}; out.push(did('seeked')); at = v; boxHeard.keydown({ key: 'Tab' }); out.push(did('seeked'));
console.log(JSON.stringify(out));""", data(1)) == [0, 0, [2] * 5, ["blur", ["focus", True]], 0, 0]
