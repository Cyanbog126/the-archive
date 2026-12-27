"""Tags, names, one film out of several answers, and the page itself."""
import json
import re

import pytest

from app import page, tags
from app.people import name_keys, query_name
from app.scan import Copy, File, Film, Stray
from app.titles import compact_gallery, from_r18, merge

GALLERY = "https://pics.dmm.co.jp/digital/video/abc00123/abc00123"


@pytest.mark.parametrize("tag, answer", [("劇情", "ドラマ"), ("ドラマ", "ドラマ"), (" 自訂標籤 ", "自訂標籤")])
def test_a_tag_goes_by_the_name_of_the_shop(tag, answer):
    assert tags.canonical(tag) == answer


@pytest.mark.parametrize("tag", ["単体作品", "單體作品", "单体作品", "ハイビジョン", "4K", "高畫質", "冬のセール", ""])
def test_formats_and_sales_are_no_theme(tag):
    assert not tags.is_content(tag)


def test_a_former_name_is_the_same_person():
    assert name_keys("山田 花子（田中花子）") & name_keys("田中花子") and query_name("山田花子（田中花子）") == "山田花子"


def test_the_first_source_is_believed_and_the_next_fills_the_gaps():
    nfo = {"title": "晴天的約定", "release": "2026-01-02", "genres": ["劇情"], "cast": [{"name": "田中花子"}], "thumb": "/picture/x/thumb"}
    weekly = {"title": "晴れの日の約束", "release": "2026-02-02", "runtime": 121, "genres": ["旅行"], "cast": [{"name": "山田花子（田中花子）", "id": 7}], "cover": "https://x/pl.jpg"}
    one = merge([("nfo", nfo), ("r18", weekly)])
    assert (one["title"], one["title_zh"], one["release"], one["runtime"]) == ("晴れの日の約束", "晴天的約定", "2026-01-02", 121)
    assert one["cast"][0]["id"] == 7 and one["thumb"].startswith("/picture") and one["cover"] == "https://x/pl.jpg"  # her page needs one way of writing names
    assert merge([("nfo", nfo), ("r18", {})])["genres"] == ["ドラマ"] and merge([]) == {"genres": [], "cast": [], "title": "", "title_zh": ""}


def test_sample_pictures_are_written_short_when_they_are_numbered():
    numbered = [{"image_full": f"{GALLERY}jp-{n}.jpg", "image_thumb": f"{GALLERY}-{n}.jpg"} for n in (1, 2, 3)]
    assert compact_gallery(numbered) == "vj:abc00123:3" and compact_gallery(numbered[1:]) == [[g["image_full"], g["image_thumb"]] for g in numbered[1:]]
    assert compact_gallery([]) is None and compact_gallery([{"image_full": "javascript:x"}]) is None


def film(code: str, *names: str) -> Film:
    return Film(code, (Copy(tuple(File(f"/films/{n}", 1 << 30, "2026-01-02") for n in names or (f"{code}.mp4",))),))


def test_a_compilation_counts_for_nobody():
    many = {"title": "総集編", "cast": [{"name": f"女優{n}"} for n in range(6)]}
    shown = page.data([film("ABC-123"), film("ABC-124")], {"ABC-123": many, "ABC-124": {"title": "一人", "cast": [{"name": "女優1"}]}}, [], {})
    assert [t["code"] for t in shown["titles"]] == ["ABC-124"] and "ABC-123" in shown["library_meta"]
    assert [(a["kanji"], a["codes"]) for a in shown["actresses"]] == [("女優1", ["ABC-124"])]


def test_the_newest_comes_first_and_two_parts_are_one_film():
    shown = page.data([film("ABC-123", "a.mp4", "b.mp4"), film("ABC-124")], {}, [Stray(File("/films/x.mp4", 5, "2026-01-02"), "XYZ-1")], {"folders": []})
    assert [(r["code"], r["bytes"] >> 30) for r in shown["library"]] == [("ABC-124", 1), ("ABC-123", 2)]
    assert shown["strays"] == [{"path": "/films/x.mp4", "bytes": 5, "guess": "XYZ-1"}] and shown["stats"] == {"films": 2, "found": 0, "strays": 1}


def test_a_title_cannot_break_out_of_the_page():
    evil = "</script><script>alert(1)</script>"
    html = page.html(page.data([film("ABC-123")], {"ABC-123": {"title": evil}}, [], {}))
    assert evil not in html and not re.search(r"__[A-Z_]+__", html)
    kept = json.JSONDecoder().raw_decode(html[html.index('{"stats":'):])[0]
    assert kept["titles"][0]["title"] == evil


def test_the_page_asks_only_the_hosts_of_the_pictures():
    allowed = {"pics.dmm.co.jp", "javdb.com", "www.w3.org", "github.com", "tailscale.com", "www.qbittorrent.org", "127.0.0.1", "192.168.1.50"}  # the last five: links to other programs, where OpenList usually stands, and a NAS as an example
    assert set(re.findall(r"https?://([a-z0-9.-]+)", page.template())) <= allowed


def test_reads_an_answer_of_r18_without_everything():
    assert from_r18({})["title"] == "" and from_r18({"jacket_full_url": "https://x/a/ajp.jpg"})["cover"] == ""
