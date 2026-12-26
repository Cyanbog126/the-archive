"""The sources, with invented pages and films. Nothing here asks the network."""
import pytest

from app.sources import ALL, BY_ID, fc2, jav321, r18, web
from conftest import weekly_file

FILM = {"content_id": "abc00123", "dvd_id": "ABC-123", "title_ja": "晴れの日の約束", "runtime_mins": 121, "release_date": "2026-01-02", "maker_id": 4, "label_id": 5,
        "jacket_full_url": "digital/video/{}/{}pl", "jacket_thumb_url": "digital/video/{}/{}ps", "gallery_full_first": "digital/video/{}/{}jp-1",
        "gallery_full_last": "digital/video/{}/{}jp-12", "gallery_thumb_first": "digital/video/{}/{}-1", "actresses": "7,8", "categories": "1,2,3", "directors": "6"}


@pytest.fixture
def weekly(data):
    def make(*films):
        weekly_file(data / "r18.sqlite", list(films))
    return make


def test_the_weekly_file_answers_without_a_network(weekly):
    weekly(FILM)
    found = r18.look_up("ABC-123")
    assert (found["title"], found["release"], found["runtime"], found["maker"], found["label"], found["directors"]) == ("晴れの日の約束", "2026-01-02", 121, "北風映像", "BLUE", ["監督太郎"])
    assert found["cover"] == "https://pics.dmm.co.jp/digital/video/abc00123/abc00123pl.jpg" and found["gallery"] == "vj:abc00123:12"
    assert [a["name"] for a in found["cast"]] == ["山田花子（田中花子）", "森野こずえ"] and found["genres"] == ["ドラマ", "ハイビジョン", "旅行"]
    assert r18.day() == "2026-01-06" and r18.knows("ABC-123") and not r18.knows("ABC-124") and r18.look_up("ABC-124") is None


def test_without_the_file_nothing_is_known(data):
    assert r18.look_up("ABC-123") is None and not r18.knows("ABC-123") and r18.day() == ""


@pytest.mark.parametrize("number, code", [("abc00123", "ABC-123"), ("1abc123", "ABC-123"), ("h_1234abc00123", None), ("118abc00123", None), ("259luxu01234", "259LUXU-1234")])
def test_a_new_film_without_a_code_is_found_by_its_number(weekly, number, code):
    weekly({**FILM, "content_id": number, "dvd_id": None})
    assert bool(r18.look_up(code or "ABC-123")) is bool(code)


def test_of_two_films_with_one_code_the_one_with_a_title_counts(weekly):
    weekly({**FILM, "content_id": "436abc00123", "title_ja": None}, {**FILM, "content_id": "118abc123", "service_code": "mono"})
    assert r18.look_up("ABC-123")["cover"].endswith("/118abc123pl.jpg")


PAGE = """<html><h3>海辺の午後 <small>ABC-123 山田花子</small></h3><div class="row"><img src="http://pics.dmm.co.jp/digital/video/abc00123/abc00123ps.jpg"></div>
<div class="col-md-9"><b>出演者</b>: <a href="/star/1/1">山田花子</a> &nbsp; <br><b>メーカー</b>: <a href="/company/x/1">北風映像</a><br><b>ジャンル</b>: <a href="/genre/1/1">ドラマ</a>
<a href="/genre/2/1">人妻</a> <br><b>品番</b>: abc-123<br><b>配信開始日</b>: 2026-01-02<br><b>収録時間</b>: 121 minutes<br></div><h3>別の作品</h3></html>"""


def answers(monkeypatch, *said):
    asked, said = [], list(said)

    def ask(url, *, pause, form=None):
        asked.append((url, form))
        return said.pop(0)
    monkeypatch.setattr(web, "ask", ask)
    return asked


def test_jav321_reads_the_page_of_a_film(monkeypatch):
    asked = answers(monkeypatch, (200, PAGE, "https://www.jav321.com/video/abc00123"))
    found = jav321.look_up("ABC-123")
    assert asked == [("https://www.jav321.com/search", {"sn": "ABC-123"})]
    assert (found["title"], found["release"], found["runtime"], found["number"]) == ("海辺の午後", "2026-01-02", 121, "abc00123")
    assert found["cover"] == "https://pics.dmm.co.jp/digital/video/abc00123/abc00123pl.jpg" and found["cast"] == [{"name": "山田花子"}] and found["genres"] == ["ドラマ", "人妻・主婦"]
    assert "maker" not in found  # it is wrong there now and then


def test_jav321_does_not_take_another_film(monkeypatch):
    answers(monkeypatch, (200, PAGE, "https://www.jav321.com/video/abc00124"), (200, "AVが見つかりませんでした", "https://www.jav321.com/search"))
    assert jav321.look_up("ABC-124") is None and jav321.look_up("ABC-125") is None


def test_a_page_nobody_knows_says_nothing_about_the_film(monkeypatch):
    answers(monkeypatch, (200, "please wait", "https://www.jav321.com/search"), (200, "please wait", "https://adult.contents.fc2.com/article/1234567/"))
    with pytest.raises(web.Silent):
        jav321.look_up("ABC-123")
    with pytest.raises(web.Silent):
        fc2.look_up("FC2-PPV-1234567")


def test_fc2_reads_its_own_page(monkeypatch):
    body = """<title>FC2-PPV-1234567 夕方の散歩 | FC2コンテンツマーケット</title><meta property="og:image" content="https://example.com/a.jpg?x=1&amp;y=2">
    <a href="https://adult.contents.fc2.com/users/someone/" class="x">北の人</a><a data-article-tag href="#" data-tag="散歩"></a><a data-article-tag href="#" data-tag="散歩"></a>"""
    asked = answers(monkeypatch, (200, body, ""), (200, "<title>お探しの商品が見つかりません | FC2コンテンツマーケット</title>", ""), (404, "", ""))
    found = fc2.look_up("FC2-PPV-1234567")
    assert asked[0][0] == "https://adult.contents.fc2.com/article/1234567/"
    assert (found["title"], found["thumb"], found["maker"], found["own_tags"]) == ("夕方の散歩", "https://example.com/a.jpg?x=1&y=2", "北の人", ["散歩"])
    assert fc2.look_up("FC2-PPV-1") is None and fc2.look_up("FC2-PPV-2") is None


def test_each_source_is_asked_only_for_what_it_can_know():
    assert BY_ID["fc2"].asked("FC2-PPV-1234567") and not BY_ID["fc2"].asked("ABC-123")
    assert BY_ID["jav321"].asked("300MIUM-852") and BY_ID["jav321"].asked("ABC-123")
    assert not any(BY_ID["jav321"].asked(code) for code in ("FC2-PPV-1234567", "HEYZO-1234", "CARIB-010120-001", "1PONDO-010120-001"))
    assert not any(s.on for s in ALL if s.online)  # nothing is sent to a web site before somebody says so
