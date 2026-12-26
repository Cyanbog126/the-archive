"""擴充: the tree of what can be added. It lights only what the program can see, and every branch says the same four things."""
import re

from app import page
from test_first_start import data, look
from test_outing import needs_node, run_page, shown


@needs_node
def test_every_one_says_what_it_gives_what_it_needs_and_how_it_joins():
    rows = look("GROW.map(row => row.map(one => { growAt = one.id; return [one.id, one.id in GROW_ICONS, growLeaf()]; }))", data(3))
    assert [len(row) for row in rows] == [2, 3, 3, 2]
    ones = [one for row in rows for one in row]
    assert len({one[0] for one in ones}) == 10 and all(drawn for _, drawn, _ in ones)
    assert all("怎麼做</h4><ol><li>" in html and "怎麼接回片庫</h4><p>" in html and "<dt>" in html and "undefined" not in html for *_, html in ones)
    assert all(link.startswith("https://") for *_, html in ones for link in re.findall(r'href="([^"]*)"', html))


@needs_node
def test_only_what_the_program_sees_is_lit():
    lit = "GROW.flat().filter(one => growHow(one) === 'on').map(one => one.id)"
    assert look(lit, data(3)) == ["subs"]
    assert look(f"(phones = {{ phones: [{{ id: 'a', name: 'iPhone' }}], away: true, links: [] }}, linksOn = true, {lit})", data(3)) == ["phone", "away", "subs", "cloud"]
    assert look("(phones = { phones: [{ id: 'a' }, { id: 'b' }] }, growWho(GROW[0][0]))", data(3)) == "已連上 2 支"


@needs_node
def test_the_page_stands_beside_the_settings_and_not_on_a_phone_or_in_outing_mode():
    js = "openTab('grow'); console.log(JSON.stringify([state.tab, typeof R.grow, groupPages('settings')]));"
    assert run_page(js, shown()) == ["grow", "function", ["settings", "rename", "grow", "help"]]
    assert run_page(js, shown(), out=True)[0] == "library"
    phone = shown()
    phone["about"] = {"phone": True}
    assert run_page("console.log(JSON.stringify([typeof R.grow, 'settings' in NAV_GROUPS]));", phone) == ["undefined", False]


def test_an_agent_is_the_shorter_way():
    text = (page.WEB / "grow.js").read_text(encoding="utf-8")
    assert "AI agent" in text and "密碼和令牌不要貼" in text
