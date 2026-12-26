"""開始用: which step is open when, when the page opens by itself, and the note in the zip."""
import json
import zipfile

import pytest

from test_outing import needs_node, run_page
from tools import pack

SITE = {"id": "jav321", "name": "Jav321", "about": "", "online": True, "on": False}


def data(films: int = 0, found: int = 0, *, folder: bool = True, weekly: str = "", site_on: bool = False) -> dict:
    rows = [{"code": f"ABC-{n:03}", "folder": "/films", "file": f"{n}.mp4", "subtitle_type": "none", "date": "2026-01-02", "seq": n, "bytes": 1} for n in range(films)]
    titles = [{"code": r["code"], "found": n < found, "title": "x" if n < found else "", "actresses": [], "genres": [], **({"cover": f"https://x/{n}.jpg"} if n < found else {})} for n, r in enumerate(rows)]
    about = {"folders": ["/films"] if folder else [], "scanned": "2026-01-02 10:00" if folder else "", "version": 1, "data": "D:\\the-archive\\data", "weekly": weekly, "sources": [{**SITE, "on": site_on}]}
    return {"stats": {"films": films, "found": found, "strays": 0}, "titles": titles, "library": rows, "library_meta": {}, "actresses": [], "person_tag_labels": {}, "genre_zh": {}, "genre_aliases": {},
            "strays": [], "about": about, "kanji_fold": {}}


def look(js: str, shown: dict, kept: dict | None = None):
    return run_page(f"job = {{ state: 'idle', version: 1 }}; console.log(JSON.stringify({js}));", shown, {"shelf-start": json.dumps(kept)} if kept else {})


@needs_node
@pytest.mark.parametrize("shown, kept, states, ready", [
    (data(folder=False), {}, ["now", "later", "later"], False),
    (data(0), {}, ["now", "later", "later"], False),  # a folder without a film
    (data(3), {}, ["done", "now", "later"], False),
    (data(3), {"weekly": True}, ["done", "skipped", "now"], True),
    (data(3, 2, weekly="2026-12-22"), {}, ["done", "done", "now"], True),
    (data(3, 2, weekly="2026-12-22"), {"phone": True}, ["done", "done", "skipped"], True)])
def test_one_step_after_the_other(shown, kept, states, ready):
    assert look("[startStates(), startReady(startStates())]", shown, kept) == [states, ready]


@needs_node
def test_it_says_where_the_download_goes():
    assert "程式的資料夾裡：D:\\the-archive\\data<" in look("startWeekly('now')[1]", data(3))


@needs_node
def test_the_phone_need_not_wait_for_the_download():
    assert look("(weekly = { state: 'download', done: 1, total: 2 }, [startStates(), startReady(startStates()), startWeekly('now')[0].includes('下載中')])", data(3)) == [["done", "now", "now"], False, True]


@needs_node
def test_it_opens_by_itself_until_its_end():
    asked = "[startWanted(), state.tab]"
    assert look(asked, data(folder=False)) == [True, "start"] and look(asked, data(3), {"on": True}) == [True, "start"]
    assert look(asked, data(3)) == [False, "library"]            # somebody who had the program before
    assert look(asked, data(folder=False), {"on": False}) == [False, "library"]


@needs_node
def test_web_sites_are_offered_but_never_ticked_for_him():
    offer = look("startWeekly('done')[1]", data(3, 2, weekly="2026-12-22"))
    assert 'data-start-site="jav321"' in offer and "checked" not in offer and "番號會送到那個網站" in offer
    for shown, kept in ((data(3, 3, weekly="2026-12-22"), {}), (data(3, 2, weekly="2026-12-22", site_on=True), {}), (data(3, 2, weekly="2026-12-22"), {"net": True})):
        assert "data-start-site" not in look("startWeekly('done')[1]", shown, kept)


@needs_node
def test_his_own_films_stand_beside_it():
    assert look("[startLook().includes('出現在這裡'), startLook().split('start-none').length - 1]", data(folder=False)) == [True, 9]
    bare = look("startLook()", data(12))
    assert "現在只有番號" in bare and bare.count("lib-cover") == 9 and "<img" not in bare
    some = look("startLook()", data(12, 1))
    assert "你的片庫" in some and some.index("https://x/0.jpg") < some.index("ABC-001")  # the ones with a cover first


def test_the_note_lies_beside_the_folder_in_the_zip(tmp_path):
    (tmp_path / "the-archive").mkdir()
    (tmp_path / "the-archive" / "start.bat").write_text("x")
    pack.pack(tmp_path / "the-archive", tmp_path / "x.zip")
    with zipfile.ZipFile(tmp_path / "x.zip") as z:
        assert z.namelist() == ["先看我.txt", "the-archive/start.bat"]
        note = z.read("先看我.txt")
    assert note.startswith(b"\xef\xbb\xbf") and b"\r\n" in note and all(words in note.decode("utf-8-sig") for words in ("解壓縮全部", "無法確認發行者", "取消勾選", "仍要執行", "不知道哪裡來的，就不要開"))


def test_package_includes_licenses(tmp_path, monkeypatch):
    monkeypatch.setattr(pack, "python", lambda to: None)
    folder = tmp_path / "the-archive"
    pack.program(folder)
    assert (folder / "給AI看的說明.txt").is_file()
    assert (folder / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    assert "END OF TERMS AND CONDITIONS" in (folder / "licenses/Apache-2.0.txt").read_text(encoding="utf-8")
    assert not (folder / "PROGRESS.md").exists() and not (folder / "data").exists()
