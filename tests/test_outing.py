"""外出模式: the whole page turns into an invented collection of comics. No name, code, title, tag, maker or file of the library may be read on any page while it is on, every picture is one
of app/comic/, and turning it off brings everything back. The scripts run in node; without node on the computer these tests are left out."""
import json
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

import pytest

from app import page, tags
from app.config import NAME
from app.scan import Copy, File, Film, Stray

HERE = Path(__file__).resolve().parent
COMIC = page.WEB.parent / "comic"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs node")


def script(*names: str) -> str:
    return "\n".join((page.WEB / name).read_text(encoding="utf-8") for name in names)


WORLD = (HERE / "page.js").read_text(encoding="utf-8") + script(*page.HEAD_JS[:-1])  # all but the switch


def node(js: str):
    with tempfile.TemporaryDirectory() as folder:  # too long for a command line on Windows
        file = Path(folder) / "test.js"
        file.write_text(js, encoding="utf-8")
        out = subprocess.run(["node", str(file)], capture_output=True, encoding="utf-8", timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout)


def said(texts: list[str], data: dict) -> list[str]:
    return node(f"{WORLD}\ndisguise.learn({json.dumps(data)}); console.log(JSON.stringify({json.dumps(texts)}.map(disguise.words)));")


def people(*names: str) -> dict:
    return {"actresses": [{"kanji": n} for n in names]}


def title(code: str, *names: str, **more) -> dict:
    return {"code": code, "found": True, "actresses": [{"kanji": n} for n in names], **more}


# --- the words ---

@needs_node
def test_every_person_is_somebody_else_and_stays_that_one():
    names = [f"青木{c}{d}" for c in "あいうえおかきくけこさしすせ" for d in "たちつてと"]  # more than there are drawn characters
    got = said(names + names[:3], people(*names))
    assert len(names) == 70 and len(set(got[:70])) == 70 and got[70:] == got[:3]
    assert not [x for x in got if re.search("[ぁ-ゖァ-ヺ]|青木", x)] and said(names, people(*names)) == got[:70]  # the same after the page is loaded again


@needs_node
def test_a_former_name_is_the_same_character():
    first, second, *rest = said(["山田花子（田中花子）", "森野こずえ", "田中花子", "山田花子", "Kozue Morino", "森野こずえ、山田花子 × 田中花子"],
                                {"actresses": [{"kanji": "山田花子（田中花子）"}, {"kanji": "森野こずえ", "romaji": "Kozue Morino"}]})
    assert first != second and rest == [first, first, second, f"{second}、{first} × {first}"]


@needs_node
def test_a_code_is_an_issue_numbered_by_its_day():
    data = {"titles": [title("ABC-573", "青木はるか", release="2022-11-08"), title("ABC-001", "青木はるか", release="2021-02-19"), title("XYZ-100", "森野こずえ", release="2020-01-01"), title("FC2-PPV-1234567")]}
    late, early, other, seller, *rest = said(["ABC-573", "ABC-001", "XYZ-100", "FC2-PPV-1234567", "已複製 ABC-573", "ZZZ-999", "ZZZ-999", "300ZZZZ-123"], data)
    issue = re.compile(r"(.+) #(\d+)")
    series, number = zip(*(issue.fullmatch(x).groups() for x in (late, early, other)))
    assert series[0] == series[1] != series[2] and number == ("2", "1", "1") and seller.startswith("Small Press #")
    assert rest[0] == f"已複製 {late}" and rest[1] == rest[2] and all(issue.fullmatch(x) for x in rest[1:])  # also a code nobody has heard of


@needs_node
def test_numbers_dates_and_other_words_are_left_alone():
    data = people("20", "Rio", "RION") | {"titles": [title("AAA-001", "Rio", genres=["６９"])], "genre_zh": {"６９": "69"}}
    same = ["2020-12-01", "Riot", "TRIO", "讀到 20:00", "×1.69", "69 分", "69", "20", "", "部分", "全部"]
    assert said(same, data) == same


@needs_node
def test_titles_tags_makers_and_directors_are_invented():
    data = {"titles": [title("AAA-001", "青木はるか", title="晴れの日の約束", title_zh="晴天的約定", maker="北風映像", label="BLUE", directors=["監督太郎"], genres=["旅行"], own_tags=["自己寫的"])], "genre_zh": {"旅行": "出遊"}}
    real = ["晴れの日の約束", "晴天的約定", "北風映像", "BLUE", "監督太郎", "旅行", "出遊", "自己寫的", "標籤：出遊 ✕", "知らない言葉"]
    got = said(real, data)
    assert got[0] == got[1] and got[5] == got[6] and got[8] == f"題材：{got[5]} ✕"
    assert not set(real) & set(got) and not re.search("[ぁ-ゖァ-ヺ]|BLUE|北風|監督", "".join(got))


@needs_node
def test_words_of_the_site_change():
    was = {"搜尋女優、番號、標籤": "搜尋角色、編號、題材", "片庫 839 部": "書櫃 839 本", "▶︎ 播放": "翻開", "看到一半": "讀到一半", "熱門片商": "熱門出版社", "她的書架": "角色書架", "3 部": "3 本", "外掛中字": "中文版",
           "10 同標籤 · 同賣家": "10 同題材 · 同作者", "5.4 GB": "540 MB", "等硬碟醒來…": "載入中…", "FC2（179）": "獨立刊物（179）", "另有 2 個檔案": "另有 2 個版本"}
    assert dict(zip(was, said(list(was), {}), strict=True)) == was


@needs_node
def test_no_invented_word_reads_like_the_real_site():
    films = [title(f"AA{chr(65 + i % 26)}-{100 + i}", f"名{i}木", maker=f"社{i}", label=f"廠{i}", directors=[f"監{i}"], genres=[f"類{i}型", f"類{i + 1}型"], title=f"題{i}") for i in range(599)]
    data = {"titles": films, "actresses": [{"kanji": f"名{i}木", "person_tags": [f"特{i}徴"]} for i in range(120)]}
    made, changed = node(f"{WORLD}\ndisguise.learn({json.dumps(data)}); const {{ said, people, words, numbers }} = world.pairs(), made = [...new Set([said, people, words, numbers].flatMap(m => [...m.values()]))];"
                         "disguise.learn({}); console.log(JSON.stringify([made, made.filter(t => disguise.words(t) !== t)]));")
    assert len(made) > 900 and changed == [] and not [t for t in made if re.search("種子|磁力|成人|無碼|裸|露骨", t)]


# --- the page ---

CARD = f"""<html><head><title>{NAME}</title></head><body><header><h1><span class="brand">{NAME}</span></h1><button title="搜尋番號">女優</button><input placeholder="搜尋女優"></header><main><div class="card" title="真的片名">
<div class="lib-cover" style="--tone:12;--of:&quot;ABC-573&quot;"><div class="lib-ph">ABC</div></div><h3 class="lib-title">查不到的片名</h3><b>ABC-573</b><p>森野こずえ</p>
<div class="face" style="--tone:40;--of:&quot;%E6%A3%AE&quot;">森</div></div>  片庫 </main><script>{{"actresses":["森野こずえ","女優"]}}</script></body></html>"""
OPEN = f"""{WORLD}
const page = TestPage.show(TestPage.parse({json.dumps(CARD)}).children[0]), {{ find, html, tell, Text, Element }} = TestPage;
disguise.learn({{ actresses: [{{ kanji: '森野こずえ' }}, {{ kanji: '青木はるか' }}], titles: [{{ code: 'ABC-573', actresses: [{{ kanji: '森野こずえ' }}], title_zh: '真的片名' }}] }});
"""


@needs_node
def test_the_page_changes_when_it_is_turned_on_and_comes_back_when_it_is_turned_off():
    got = node(OPEN + """
const before = html(page); disguise.on(); const on = html(page), art = find(page, '.lib-cover').style.getPropertyValue('--art');
const main = find(page, 'main'), card = new Element('p', { title: '別的片名' }).append(new Text('青木はるか')); main.append(card);  // drawn while it is on
tell({ type: 'childList', target: main, addedNodes: [card, { nodeType: 8 }] }); const drawn = html(card);
const note = main.children.find(n => n.data?.trim()); note.data = '已加入 青木はるか'; tell({ type: 'characterData', target: note }); const text = note.data;
note.data = '後來寫的字'; const button = disguise.said(find(page, 'button')); disguise.off(); console.log(JSON.stringify({ before, on, art, drawn, text, button, off: html(page) }));""")
    on = re.sub("--of:&quot;[^&]*&quot;", "", got["on"])  # whose picture it is stays in the box, out of sight
    assert not [w for w in ("ABC", "片名", "女優", "番號", "片庫", "森野") if w in on.split("<script>")[0]] and 'title="' not in on
    assert "<title>我的書櫃</title>" in on and '<span class="brand">我的書櫃</span>' in on and 'placeholder="搜尋角色"' in on
    assert '{"actresses":["森野こずえ","女優"]}' in on.replace("&quot;", '"') and "url(/comic/" in got["art"]  # the data of the page is never touched
    assert "青木" not in got["drawn"] + got["text"] and got["text"].startswith("已加入 ") and got["button"] == "女優"
    assert got["off"] == got["before"].replace("  片庫 ", "後來寫的字").replace("</main>", '<p title="別的片名">青木はるか</p></main>')


@needs_node
def test_the_name_of_the_site_goes_whatever_it_is():
    got = node(f"""{WORLD}
const page = TestPage.show(TestPage.parse('<title>My Films</title><span class="brand">My Films</span>')); disguise.learn({{}}); disguise.on(); console.log(JSON.stringify(TestPage.html(page)));""")
    assert "Films" not in got and got.count("我的書櫃") == 2


@needs_node
def test_when_something_breaks_nothing_real_shows():
    on, told, back = node(OPEN + """
const told = []; console.error = e => told.push(String(e)); world.issue = world.hero = world.titleOf = () => { throw new Error('broken'); };
disguise.on(); const on = html(page).split('<script>')[0]; disguise.off(); console.log(JSON.stringify([on, told.length, html(page).includes('森野こずえ')]));""")
    assert "--art" not in on and "--tone:12" in on  # the plain colour of outing.css
    assert not [w for w in ("ABC-573<", "片名", "森野") if w in on] and told == 1 and back


@needs_node
def test_every_picture_is_drawn_from_files_that_are_there():
    got = node(f"""{WORLD}
const D = {{ actresses: Array.from({{ length: 130 }}, (_, i) => ({{ kanji: `名${{i}}木` }})), titles: Array.from({{ length: 400 }}, (_, i) => ({{ code: `ABC-${{100 + i}}`, actresses: i % 7 ? [{{ kanji: `名${{i % 130}}木` }}] : [], release: `20${{10 + i % 15}}-01-01`, compilation: i % 50 === 0 }})) }};
world.learn(D); const art = D.titles.flatMap(t => {{ const it = world.issue(t.code); return [comic.cover(it), comic.jacket(it), comic.spine(it, 5).art]; }}).concat(D.actresses.map(a => comic.face(world.hero(a.kanji), a.kanji)));
const open = a => a.replace(/(?:%[0-9A-F]{{2}})+/g, c => {{ try {{ return decodeURIComponent(c); }} catch (e) {{ return c; }} }});
console.log(JSON.stringify({{ used: [...new Set(art.join(' ').match(/\\/comic\\/[\\w-]+\\.webp/g))], odd: art.filter(a => /NaN|undefined|null|ABC-|名\\d/.test(open(a))).slice(0, 3), drawn: world.HEROES.every(h => COMIC_ART.figures[h.id]?.length === h.pictures),
  known: [...Object.entries(COMIC_ART.figures).flatMap(([id, p]) => p.map((_, i) => `${{id}}-${{i + 1}}`)), ...Object.keys(COMIC_ART.titles).map(id => `title-${{id}}`), ...Array.from({{ length: COMIC_ART.scenes }}, (_, i) => `scene-${{i + 1}}`)] }}));""")
    there = {f.stem for f in COMIC.glob("*.webp")}
    assert got["odd"] == [] and got["drawn"] and len(got["used"]) > 150 and there == set(got["known"]) and {Path(u).stem for u in got["used"]} <= there


# --- nothing real can be read ---
# Every text of the library carries a mark. The pages are drawn and dressed, the rules of outing.css are applied, and a mark that is still there would be read by a stranger.

MARK = "〖露〗"
CAST = [{"name": f"露木{c}", "id": i, "kana": f"つゆき{c}", "romaji": f"Tsuyuki {i}x", "photo": "https://pics.dmm.co.jp/a.jpg"} for i, c in enumerate("あいうえおかき", 1)]
MORE = {"title": "日本の題名" + MARK, "title_zh": "中文片名" + MARK, "maker": "片商" + MARK, "label": "LABEL" + MARK, "series": "北岸" + MARK, "directors": ["導演" + MARK], "runtime": 120, "release": "2024-05-01",
        "genres": [*list(tags.TRAITS)[:2], "ドラマ", "標籤" + MARK], "own_tags": ["自訂" + MARK], "cover": "https://pics.dmm.co.jp/apl.jpg", "thumb": "https://pics.dmm.co.jp/aps.jpg", "gallery": "vj:abc00123:3",
        "url": "https://example.com/" + MARK}


def shown() -> dict:
    def film(code: str, *names: str) -> Film:
        """Each name is a copy of its own."""
        return Film(code, tuple(Copy((File(f"/films{MARK}/{n}", 3 << 30, "2026-01-02"),), uncut=bool(names), width=1920, height=1080, codec="H.265") for n in names or (f"{code}{MARK}.mp4",)))
    codes = [f"ABC-{100 + i}" for i in range(14)]
    films = [*map(film, codes), film("PAIR-001", f"PAIR-001{MARK}.mkv", f"x{MARK}.mp4"), film("MANY-001"), film("FC2-PPV-1234567"), film("LOST-001"), film("BARE-001")]
    details = {**{c: {**MORE, "cast": CAST[:1]} for c in codes}, "PAIR-001": {**MORE, "cast": CAST[1:3]}, "MANY-001": {**MORE, "cast": CAST}, "FC2-PPV-1234567": {**MORE, "cast": []},
               "BARE-001": {"title": "只有片名" + MARK, "cast": [{"name": "露木だけ"}]}}
    details["ABC-101"]["same"] = {"on": 0, "by": "", "seconds": 7200, "films": [{"number": f"x{i}", "title": "別の作品" + MARK, "release": "2010-01-01", "runtime": 90, "maker": "露の社" + MARK, "thumb": "https://pics.dmm.co.jp/x.jpg",
                                                                                 "cast": ["露木だけ"]} for i in range(2)]}
    return page.data(films, details, [Stray(File(f"/films/{MARK}.mp4", 5, "2026-01-02"), "XYZ-1")], {"folders": ["/films" + MARK], "sources": [], "scanned": "2026-01-02"})


STATES = """
const pages = {}, back = [], keep = (name, html) => {  // drawn, dressed and undressed again
  const real = document.documentElement, root = TestPage.show(TestPage.parse(html)), before = TestPage.html(root);
  disguise.on(); pages[name] = TestPage.html(root); disguise.off();
  if (TestPage.html(root) !== before) back.push(name);
  document.documentElement = real;
};
const show = (name, tab, set = {}) => { const was = { ...state }; Object.assign(state, set, { tab }); keep(name, R[tab]()); Object.assign(state, was); };
WATCH = { 'ABC-100': { pos: 900, dur: 7200, rating: 5, updated: '2026-12-01T20:00:00+08:00' } };
const t = byCode['ABC-100'], her = t.actresses[0].kanji, tag = t.genres[0];
for (const tab of OUT_PAGES) show(tab, tab);
show('by actress', 'library', { libSort: 'actress' }); show('shelf', 'library', { libView: 'spine' }); show('drawer', 'library', { libTagDrawer: true });
show('filtered', 'library', { libTags: new Set([tag]), libMaker: t.maker, libLabel: t.label, libSeries: t.series, libDirector: t.directors[0], libExtraActs: new Set([her]), libAct: her });
show('nothing found', 'library', { q: 'zzzz' }); show('by trait', 'actresses', { ptag: D.actresses[0].person_tags[0] }); show('analysis of a search', 'analysis', { q: t.title });
const f = anaState(); Object.assign(f, { maker: t.maker, label: t.label, series: t.series, director: t.directors[0], actresses: new Set([her]), tags: new Set([tag]) }); show('analysis filtered', 'analysis');
for (const r of D.library) { keep('detail ' + r.code, renderDetailSheet(r.code, 'library', [r.code], 'all', D.library.map(x => x.code))); keep('peek ' + r.code, `<div class="spine-peek">${peekHtml(r.code)}</div>`); keep('player ' + r.code, playerTitle(r.code, libTitle(r))); }
for (const a of D.actresses) keep('her ' + a.kanji, renderHer(a.kanji, ['ABC-100', herKey(a.kanji)]));
const before = [...world.pairs().said], away = ['LACK-201', 'LACK-202', 'LACK-203'].map((code, i) => ({ code, number: 'x', title: '露の作品' + MARK + i, release: `2019-0${i + 1}-01`, thumb: 'https://pics.dmm.co.jp/x.jpg', actresses: [{ kanji: her }] }));
AWAY.set('LACK-201', { ...byCode['ABC-100'], ...away[0], whole: true, maker: '露の社' + MARK, genres: ['露の類' + MARK], directors: ['露の監督' + MARK], actresses: [{ kanji: her }, { kanji: '露木ひとり', romaji: 'Tsuyuki Hitori' }] });
learnAway(away); herLacks.set(her, { rows: away.slice(0, 2), soon: away.slice(2) });
keep('lacks', renderHer(her)); keep('lacking', renderDetailSheet('LACK-201', 'library', [herKey(her), 'LACK-201'])); keep('costar', renderHer('露木ひとり'));
const now = new Map(world.pairs().said); if (before.some(([k, v]) => now.get(k) !== v)) back.push('something in the library got another name');
for (const text of ['已複製 ABC-100', '這裡沒有可以抽的影片', '片庫裡沒有這一部']) keep(text, `<p>${text}</p>`);
keep('frame', FRAME);
console.log(JSON.stringify({ pages, back }));
"""
VOID = {"img", "input", "br", "hr", "link", "meta", "wbr"}


class Node:
    def __init__(self, tag: str, attrs: dict, parent: "Node | None") -> None:
        self.tag, self.attrs, self.parent, self.children, self.text = tag, attrs, parent, [], []
        self.classes = set((attrs.get("class") or "").split())

    def below(self):
        for child in self.children:
            yield child
            yield from child.below()


class Tree(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.root = self.at = Node("body", {}, None)
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        node = Node(tag, dict(attrs), self.at)
        self.at.children.append(node)
        if tag not in VOID:
            self.at = node

    def handle_endtag(self, tag: str) -> None:
        node = self.at
        while node.parent and node.tag != tag:
            node = node.parent
        self.at = node.parent or self.root

    def handle_data(self, data: str) -> None:
        self.at.text.append(data)


GROUP = r":(?:is|not|has)\((?:[^()]|\([^()]*\))*\)"
COMPOUND = re.compile(rf"\s*((?:{GROUP}|\[[^\]]*\]|[.#\w-]|\*)+)")
PIECE = re.compile(rf"({GROUP})|(\[[^\]]*\])|([.#][\w-]+)|(\w+|\*)")


def split(text: str) -> list[str]:
    """A list of selectors, cut at its own commas and not at those inside brackets."""
    return [s.strip() for s in re.findall(rf"(?:{GROUP}|[^,()])+", text) if s.strip()]


def fits(node: Node, compound: str) -> bool:
    for group, attr, mark, tag in PIECE.findall(compound):
        if group:
            kind, inner = group[1:].split("(", 1)
            hit = any(matches(n, s) for n in (node.below() if kind == "has" else [node]) for s in split(inner[:-1]))
            if hit == (kind == "not"):
                return False
        elif attr:
            name, _, want = attr[1:-1].partition("=")
            if name not in node.attrs or want and want.strip('"') != node.attrs[name]:
                return False
        elif mark and (mark[1:] not in node.classes if mark[0] == "." else mark[1:] != node.attrs.get("id")) or tag not in ("", "*", node.tag):
            return False
    return True


def matches(node: "Node | None", selector: str) -> bool:
    *above, last = COMPOUND.findall(selector)
    if not fits(node, last):
        return False
    for compound in reversed(above):
        while (node := node.parent) is not None and not fits(node, compound):
            pass
        if node is None:
            return False
    return True


def unseen() -> list[str]:
    css = re.sub(r"/\*.*?\*/", "", (page.WEB / "outing.css").read_text(encoding="utf-8"), flags=re.S)
    rules = [r for r, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if re.search(r"display: none|visibility: hidden|font-size: 0(?![.\d])", body) and "@media" not in r]
    return [s.removeprefix("html.outing").strip() for r in rules for s in split(r)]


def readable(html: str, gone: list[str]) -> list[str]:
    out = []

    def read(node: Node) -> None:
        if node.tag in ("script", "style") or any(matches(node, s) for s in gone):
            return
        out.extend(x.strip() for x in [*node.text, node.attrs.get("placeholder") or "", node.attrs.get("title") or ""] if x.strip())
        for child in node.children:
            read(child)

    for top in Tree(html).root.children:
        read(top)
    return out


END = "process.stdout.write('', () => process.exit());"  # the page has timers that would go on


def run_page(js: str, data: dict, kept: dict | None = None, place: dict | None = None, out: bool = False, waits: bool = False) -> dict:
    return node(f"{WORLD}\nBROWSER.start({json.dumps(data)}, {json.dumps(kept or {})}, {json.dumps(place)}); BROWSER.outing({json.dumps(out)});\n{script(*page.MAIN_JS)}\n{js}\n{'' if waits else END}")


@needs_node
def test_nothing_real_can_be_read_on_any_page_while_it_is_on():
    frame = page.template().replace("__NAME__", NAME).split("<body>", 1)[1].split('<script id="data"')[0]
    out = run_page(f"const FRAME = {json.dumps(frame)}, MARK = {json.dumps(MARK)};{STATES}", shown())
    gone = unseen()
    assert out["back"] == []  # every page is again what it was
    seen = {name: readable(html, gone) for name, html in out["pages"].items()}
    words = [MARK, "露", "つゆき", "Tsuyuki", "LABEL", "女優", "演員", "番號", "FANZA", "JavDB", "r18", "FC2", "片庫", "片商", "片長", "影片", "播放", "字幕", "中字", "她", "合集", "共演", "賣家", "檔案", "資料夾",
             "硬碟", "OpenList", "MKV", "丟連結", "設定", "ドラマ", *tags.TRAITS, *tags.TRAITS.values()]
    code = re.compile(r"[A-Z]{2,}\d*-\d{2,}")
    assert {name: bad for name, texts in seen.items() if (bad := sorted({x for x in texts if any(w in x for w in words) or code.search(x)}))} == {}
    # the check must have had something to look at, and there is still a site to use
    assert len(seen) > 60 and all(len(seen[name]) > 3 for name in ("library", "shelf", "actresses", "analysis", "filtered", "detail PAIR-001", "frame"))
    for name, some in {"library": ["翻開", "書櫃"], "actresses": ["能力"], "analysis": ["閱讀"], "detail PAIR-001": ["角色", "出版社", "作者", "個版本"], "frame": ["書櫃", "角色", "分析"], "lacks": ["沒收到", "即將出版", "合訂本"], "lacking": ["沒收到", "出版社"]}.items():
        assert all(any(w in x for x in seen[name]) for w in some), (name, seen[name][:60])
    assert all(any(re.fullmatch(r".+ #\d+", x) for x in seen[name]) for name in ("library", "detail PAIR-001", "player PAIR-001", "lacks", "lacking"))


@needs_node
def test_every_picture_stands_in_a_box_that_can_show_another_one():
    pages = run_page("""
const pages = {}; for (const tab of OUT_PAGES) { state.tab = tab; pages[tab] = R[tab](); }
state.tab = 'library'; state.libView = 'spine'; pages.spines = renderLibrary(); pages.detail = D.library.map(r => renderDetailSheet(r.code)).join(''); herLacks.set(D.actresses[0].kanji, { rows: [{ code: 'LACK-201', title: 'x', release: '', thumb: 'https://pics.dmm.co.jp/x.jpg' }] }); pages.hers = D.actresses.map(a => renderHer(a.kanji)).join('');
pages.peek = `<div class="spine-peek">${peekHtml('ABC-100')}</div>`; console.log(JSON.stringify(pages));""", shown(), out=True)
    pictures = [(name, n) for name, html in pages.items() for n in Tree(html).root.below() if n.tag == "img"]

    def boxed(n: "Node | None") -> bool:
        return n is not None and ("--of:" in (n.attrs.get("style") or "") or bool({"detail-gallery", "spine-peek"} & n.classes) or boxed(n.parent))
    assert len(pictures) > 40 and [name for name, n in pictures if not boxed(n)] == []
    assert pages["spines"].count("data-src=") > 1 and [name for name, n in pictures if n.attrs.get("loading") != "lazy" and ("src" in n.attrs or not n.attrs.get("data-src"))] == []  # a hidden picture is fetched all the same unless it is a lazy one, or has no address yet (spineLoad)
    assert re.search(r'class="detail-cover-ph" style="--tone', pages["detail"])


@needs_node
def test_pages_with_files_and_settings_are_not_reached_while_it_is_on():
    look = "console.log(JSON.stringify([state.tab, (openTab('rename'), state.tab), (openTab('copies'), state.tab), (state.tab = 'missing', leaveHiddenPage(), state.tab), (openTab('actresses'), leaveHiddenPage(), state.tab), place.y]));"
    kept, place = {"shelf-tab": "settings"}, {"place": {"tab": "settings", "y": 900}}
    assert run_page(look, shown(), kept, place) == ["settings", "rename", "copies", "library", "actresses", 900]
    assert run_page(look, shown(), kept, place, out=True) == ["library", "library", "library", "library", "actresses", 0]


# --- the switch ---

SWITCH = """
class Target { handlers = {}; addEventListener(type, f) { (this.handlers[type] ??= []).push(f); }
  fire(type, e = {}) { const ev = { prevented: 0, stopped: 0, preventDefault() { this.prevented++; }, stopImmediatePropagation() { this.stopped++; }, ...e }; for (const f of this.handlers[type] || []) f(ev); return ev; } }
const classes = new Set(), store = new Map(), log = [], calls = [];
const root = { classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c), toggle: (c, on) => { on ? classes.add(c) : classes.delete(c); return on; } } };
let now = 1000, media = [];
const set = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
set('localStorage', { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: k => store.delete(k) }); set('performance', { now: () => now }); set('matchMedia', () => ({ matches: true }));
const button = { textContent: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } }; set('window', new Target()); window.leaveHiddenPage = () => calls.push(['left', classes.has('outing')]);
set('document', Object.assign(new Target(), { documentElement: root, hidden: false, hasFocus: () => true, activeElement: null, getElementById: () => button, querySelectorAll: () => media }));
const disguise = { on: () => calls.push(['on']), off: () => calls.push(['off']) };
const snap = () => log.push([[...classes].sort().join(' '), store.get('shelf-outing') ?? null, button.textContent, button.attrs['aria-pressed'] ?? null]);
const click = sel => { window.fire('pointerdown'); return window.fire('click', { target: { closest: s => s === sel ? {} : null } }); };
"""


@needs_node
def test_the_switch_keeps_its_word_and_follows_no_link():
    out = node(SWITCH + script("outing.js") + """
document.fire('DOMContentLoaded'); snap(); click('#outing-btn'); snap(); const on = click('a[target="_blank"]').prevented; click('#outing-btn'); snap(); const off = click('a[target="_blank"]').prevented;
console.log(JSON.stringify({ log, calls, on, off }));""")
    assert out["log"] == [["", None, "外出", "false"], ["outing", "1", "外出", "true"], ["", None, "外出", "false"]]
    assert out["calls"] == [["left", True], ["on"], ["off"]] and (out["on"], out["off"]) == (1, 0)


@needs_node
def test_a_film_he_leaves_is_stopped_and_covered():
    out = node(SWITCH + script("outing.js") + """
const v = { paused: false, plays: 0, pause() { this.paused = true; }, play() { this.plays++; this.paused = false; return Promise.resolve(); } }; media = [v];
const at = () => log.push([classes.has('covered'), v.paused, v.plays]);
window.fire('blur'); at(); window.fire('focus'); click('#outing-btn'); window.fire('blur'); at(); window.fire('focus'); now += 5000; click(''); at(); console.log(JSON.stringify(log));""")
    assert out == [[False, False, 0], [True, True, 0], [False, False, 1]]


AWAY = SWITCH + script("outing.js") + """
let mouse = true; matchMedia = () => ({ matches: mouse }); window.returnToPage = () => calls.push(['back']); window.leaveHiddenPage = own => calls.push(['left', own]);
const on = () => classes.has('outing'), choose = checked => document.fire('change', { target: { checked, closest: () => ({}) } }), other = (key, newValue) => window.fire('storage', { key, newValue });
const hide = () => { document.hidden = true; document.fire('visibilitychange'); }, show = () => { document.hidden = false; document.fire('visibilitychange'); }, blur = () => { document.hasFocus = () => false; window.fire('blur'); }, focus = () => { document.hasFocus = () => true; window.fire('focus'); };
"""


@needs_node
def test_it_goes_on_by_itself_only_for_those_who_chose_that_and_again_each_time():
    out = node(AWAY + """
const got = []; blur(); focus(); hide(); show(); got.push(on()); const box = window.outingAuto(); choose(true); got.push(box.includes('checked'), window.outingAuto().includes('checked'), on());
blur(); got.push(on(), store.get('shelf-outing')); focus(); got.push(on()); click('#outing-btn'); got.push(on(), store.has('shelf-outing'));
hide(); got.push(on()); show(); got.push(on()); click('#outing-btn'); got.push(on()); choose(false); blur(); focus(); got.push(on()); console.log(JSON.stringify([got, calls]));""")
    assert out[0] == [False, False, True, False, True, "1", True, False, False, True, True, False, False]
    assert out[1] == [["left", True], ["on"], ["off"], ["back"]] * 2


@needs_node
def test_loading_the_page_again_is_not_leaving_it():
    assert node(AWAY + """
choose(true); window.fire('pagehide'); hide(); const got = [on(), store.has('shelf-outing')]; show(); window.fire('pageshow', { persisted: true }); got.push(on()); hide(); got.push(on()); console.log(JSON.stringify(got));""") == [False, False, False, True]


@needs_node
def test_a_page_out_of_the_memory_of_the_browser_hears_what_was_chosen_meanwhile():
    """It got no storage events there."""
    assert node(AWAY + """
const got = []; store.set('shelf-outing-auto', '1'); window.fire('pageshow', { persisted: true }); blur(); got.push(on()); focus(); click('#outing-btn');
store.delete('shelf-outing-auto'); window.fire('pageshow', { persisted: true }); blur(); got.push(on()); console.log(JSON.stringify(got));""") == [True, False]


@needs_node
def test_the_spines_go_on_coming_when_the_comics_go():
    assert node(AWAY + "let asked = 0; window.spineNext = () => asked++; click('#outing-btn'); const during = asked; click('#outing-btn'); console.log(JSON.stringify([during, asked]));") == [0, 1]


@needs_node
def test_a_phone_has_no_windows_but_other_apps():
    assert node(AWAY + "mouse = false; choose(true); window.fire('blur'); const got = [on()]; hide(); got.push(on()); console.log(JSON.stringify(got));") == [False, True]


@needs_node
def test_a_tab_nobody_looks_at_stays_a_comic_collection():
    assert node(AWAY + """
choose(true); hide(); store.delete('shelf-outing'); other('shelf-outing', null); const got = [on()]; show(); other('shelf-outing', null); got.push(on()); other('shelf-outing', '1'); got.push(on());
choose(false); hide(); store.delete('shelf-outing'); other('shelf-outing', null); got.push(on()); console.log(JSON.stringify(got));""") == [True, False, True, False]


@needs_node
def test_a_film_he_leaves_by_itself_is_covered_too():
    assert node(AWAY + """
const v = { paused: false, pause() { this.paused = true; }, play() { this.paused = false; return Promise.resolve(); } }; media = [v]; choose(true); blur();
const got = [on(), classes.has('covered'), v.paused]; focus(); now += 5000; click(''); got.push(on(), classes.has('covered'), v.paused); console.log(JSON.stringify(got));""") == [True, True, True, True, False, False]


@needs_node
def test_he_is_on_his_page_again_with_what_he_had_typed():
    out = run_page("""
const box = (name, value, film = '') => ({ name, value, defaultValue: '', form: { className: 'f', dataset: { film } }, getAttribute: () => null }), text = boxes => boxes.map(b => b.value);
let boxes = [box('code', 'ABC-1', 'a'), box('code', '', 'b'), box('address', 'http://x')]; document.querySelectorAll = sel => sel.startsWith('#view :is(input') ? boxes : [];
const fresh = () => { boxes = [box('new', ''), box('code', '', 'b'), box('address', ''), box('code', '', 'a')]; }, out = [];
state.tab = 'rename'; leaveHiddenPage(true); out.push(state.tab); fresh(); returnToPage(); out.push(state.tab, text(boxes)); openTab('library'); returnToPage(); out.push(state.tab);
state.tab = 'settings'; leaveHiddenPage(true); openTab('actresses'); returnToPage(); out.push(state.tab); state.tab = 'settings'; leaveHiddenPage(); returnToPage(); out.push(state.tab); console.log(JSON.stringify(out));""", shown())
    assert out == ["library", "rename", ["", "", "http://x", "ABC-1"], "library", "actresses", "library"]


@needs_node
def test_a_code_goes_back_to_the_file_it_was_typed_for():
    assert run_page("""
const box = (path, value) => ({ name: 'code', value, defaultValue: '', form: { className: 'fill', dataset: { path, film: '' } }, getAttribute: () => '番號' });
let boxes = [box('one.mp4', ''), box('two.mp4', 'ABC-1')]; document.querySelectorAll = sel => sel.startsWith('#view :is(input') ? boxes : [];
state.tab = 'missing'; leaveHiddenPage(true); boxes = [box('one.mp4', ''), box('two.mp4', '')]; returnToPage(); const got = boxes.map(b => b.value);
state.tab = 'missing'; leaveHiddenPage(true); boxes = [box('one.mp4', '')]; returnToPage(); console.log(JSON.stringify([got, boxes[0].value]));""", shown()) == [["", "ABC-1"], ""]


@needs_node
def test_the_form_of_openlist_is_drawn_again_only_with_news():
    assert run_page("""
const said = { connected: false, address: '', tools: [], ready: false }; let times = 0; document.querySelector = sel => sel === '[data-openlist]' ? { set innerHTML(html) { times++; } } : null;
Object.defineProperty(globalThis, 'fetch', { value: async () => ({ ok: true, json: async () => ({ ...said }) }) });
const end = process.exit; process.exit = () => {};
(async () => { await askOpenlist(); await askOpenlist(); const same = times; said.error = 'no'; await askOpenlist(); console.log(JSON.stringify([same, times])); process.stdout.write('', () => end()); })();""", shown()) == [1, 2]


@needs_node
def test_a_page_takes_the_choice_of_the_program_but_not_an_old_answer():
    assert run_page("""
const kept = [], end = process.exit; process.exit = () => {}; globalThis.keepOutingAuto = on => kept.push(on); let outing = true, go = null;
const status = () => ({ ok: true, json: async () => ({ state: 'idle', version: ABOUT.version, films: 1, outing }) });
Object.defineProperty(globalThis, 'fetch', { value: async path => path === '/api/status' && go === null ? status() : new Promise(done => { go = () => done(status()); }) });
send = async () => null;
(async () => { await askJob(); const first = kept.splice(0); go = 1; const old = askJob(); outing = false; const saving = saveOutingAuto(true); go(); await old; await saving; console.log(JSON.stringify([first, kept])); process.stdout.write('', () => end()); })();""", shown()) == [[True], [False]]


@needs_node
def test_a_phone_that_lies_open_hears_of_the_choice():
    assert run_page("""
const kept = [], end = process.exit; process.exit = () => {}; globalThis.keepOutingAuto = on => kept.push(on); let ok = true;
Object.defineProperty(globalThis, 'fetch', { value: async () => { if (!ok) throw new Error('off'); return { ok: true, json: async () => ({ outing: true }) }; } });
(async () => { await askOutingAuto(); ok = false; await askOutingAuto(); console.log(JSON.stringify(kept)); process.stdout.write('', () => end()); })();""", shown()) == [True]
    assert "if (PHONE) setInterval" in script("main.js")


def test_the_styles_leave_no_way_back_to_a_picture_and_the_button_looks_the_same():
    css, base = ((page.WEB / name).read_text(encoding="utf-8") for name in ("outing.css", "base.css"))
    assert page.STYLES[-1] == "outing.css" and "html.outing img { display: none !important; }" in css and "var(--art, hsl(var(--tone)" in css
    assert re.findall(r"^.*\.outing-btn.*$", base, flags=re.M) == [".outing-btn { --ico: var(--i-hide); }"] and ".outing-btn" not in css  # who cannot find the switch cannot turn it off
    assert not [name for name in page.STYLES[:-1] if "html.outing" in (page.WEB / name).read_text(encoding="utf-8")]


@needs_node
def test_series_search_exact_filter_and_clear():
    data = shown()
    for i, t in enumerate(data["titles"][:3]):
        t["series"] = 'Blue & "Gold"' + (" II" if i == 2 else "")
    result = run_page("""
const first = D.titles[0], html = renderDetailSheet(first.code, 'library');
const count = () => [D.library.filter(r => libSearchMatch(r) && libFacetMatch(libTitle(r))).length,
                    anaIndex().records.filter(r => anaMatchRow(r, anaState())).length];
state.q = 'blue gold';
const search = count();
state.q = '';
anaState().series = first.series;
jumpAnalysisToLibrary();
const exact = count(), chip = renderLibrary().includes('data-lib-facet-remove="series"');
clearAnaFilters(); libClearFilters();
console.log(JSON.stringify({ search, exact, chip, cleared: count(), button: html.includes('data-detail-facet="series"') && html.includes('Blue &amp; &quot;Gold&quot;') }));
""", data)
    assert result == {"search": [3, 3], "exact": [2, 2], "chip": True, "cleared": [len(data["library"])] * 2, "button": True}


def test_the_note_about_films_that_are_away_is_hidden():
    """It names files and disks, and stands there already when the comics come on."""
    html = '<section class="lib-main"><p class="note">有 3 部影片暫時讀不到</p><p>其他</p></section>'
    assert readable(html, unseen()) == ["其他"]
