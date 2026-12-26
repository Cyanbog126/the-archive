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
