"""What the second review of the whole program found: names that say more than was read, a disk that is away, and what stands in the way at the first start."""
import json
import os
from pathlib import Path

import pytest

from app import config, names, subtitles
from app.library import Library
from app.scan import scan
from test_first_start import data as shown_at_start
from test_first_start import look
from test_library import finished
from test_outing import needs_node, people, run_page, said, shown, title
from test_rename import Shelf

NFO = "<movie><num>ABC-123</num><title>夏日</title></movie>"
JAPANESE = "1\n00:00:01,000 --> 00:00:02,000\nこんにちは、今日はいい天気ですね。一緒に行きましょう\n" * 5
CHINESE = "1\n00:00:01,000 --> 00:00:02,000\n今天天氣很好，我們一起出去走走吧，你覺得怎麼樣\n" * 5


def stems(film) -> list[list[tuple[str, str]]]:
    return [[(Path(f.path).stem, f.tidy) for f in copy.files] for copy in film.copies]


@pytest.mark.parametrize("one, two, tidy, burned", [
    ("ABC-123-C-A", "ABC-123-C-B", "ABC-123-C-CD", True), ("ABC-123-A-C", "ABC-123-B-C", "ABC-123-C-CD", True), ("ABC-123-4K-A", "ABC-123-4K-B", "ABC-123-4K-CD", False),
    ("ABC-123-A 中文字幕", "ABC-123-B 中文字幕", "ABC-123-C-CD", True), ("ABC-123-A", "ABC-123-B", "ABC-123-CD", False)])
def test_letters_are_parts_behind_any_mark(disk, one, two, tidy, burned):
    disk.film(f"{one}.mp4", 300), disk.film(f"{two}.mp4", 301)
    [film] = scan([str(disk.root)]).films
    assert stems(film) == [[(one, f"{tidy}1"), (two, f"{tidy}2")]] and film.burned is burned


def test_a_third_part_has_no_subtitles_but_a_whole_film_with_a_c_has(disk):
    for name in ("ABC-123-A", "ABC-123-B", "ABC-123-C", "ABC-124-C-A", "ABC-124-C-B", "ABC-124-C-C", "ABC-125-C-A", "ABC-125-C-B", "ABC-125-C"):
        disk.film(f"{name}.mp4", 300)
    films = {f.code: f for f in scan([str(disk.root)]).films}
    assert [len(c.files) for c in films["ABC-123"].copies] == [3] and not films["ABC-123"].burned
    assert [len(c.files) for c in films["ABC-124"].copies] == [3] and films["ABC-124"].burned
    assert sorted(len(c.files) for c in films["ABC-125"].copies) == [1, 2] and all(c.burned for c in films["ABC-125"].copies)


def test_what_an_nfo_names_keeps_what_its_file_says(disk):
    for name in ("a/movie_CD1", "a/movie_CD2", "b/abc123 中文字幕", "c/Summer 2"):
        disk.film(f"{name}.mp4", 300), disk.text(f"{name}.nfo", NFO.replace("ABC-123", {"a": "ABC-123", "b": "ABC-124", "c": "ABC-125"}[name[0]]))
    films = {f.code: f for f in scan([str(disk.root)]).films}
    assert stems(films["ABC-123"]) == [[("movie_CD1", "ABC-123-CD1"), ("movie_CD2", "ABC-123-CD2")]]
    assert films["ABC-124"].burned and films["ABC-124"].files[0].tidy == "ABC-124-C"
    assert films["ABC-125"].files[0].tidy == "ABC-125"  # Summer 2 is a title


def test_one_folder_written_in_two_ways_counts_once(disk, data, monkeypatch):
    monkeypatch.setattr(os.path, "normcase", str.lower)  # as on Windows
    disk.film("Videos/sub/ABC-123.mp4")
    top, inside = disk.root / "Videos", disk.root / "videos" / "SUB"
    if not inside.exists():
        pytest.skip("this disk tells large letters from small ones")
    [film] = scan([str(top), str(inside)]).films
    assert [len(c.files) for c in film.copies] == [1]
    lib = Library(data)
    lib.change({"folders": [str(top), f"{disk.root / 'videos'}{os.sep}"]})
    assert finished(lib).settings.folders == (str(top),)


@pytest.mark.parametrize("name, stays", [
    ("[180_LR] SIVR-123", True), ("VR180_SIVR-123", True), ("SIVR-123_180_LR", True), ("SIVR-123 title", False), ("ABC-180 title", False), ("[180] LR-180 LR", True)])
def test_words_for_vr_players_are_seen_before_the_code_too(disk, data, name, stays):
    disk.film(f"{name}.mp4")
    [row] = Shelf(disk, data).rows().values()
    assert ("VR" in (row["why"] or "")) is stays


@pytest.mark.parametrize("name, text, answer", [
    ("ABC-123 中出し", JAPANESE, "ja"), ("GB-123", JAPANESE, "ja"), ("SC-123", JAPANESE, "ja"), ("ABC-123 中文字幕.ja", JAPANESE, "ja"), ("ABC-123 中文字幕.en", CHINESE, "en"), ("ABC-123 中文字幕", "", "zh"),
    ("ABC-123.zh-TW", "", "zh"), ("ABC-123.chs", "", "zh"), ("ABC-123_tc", "", "zh"), ("ABC-123.chs&jpn", "", "zh"), ("ABC-123.中", "", "zh"), ("ABC-123[中日雙語]", "", "zh"), ("ABC-123.zh(1)", "", "zh"), ("chs", "", "zh"),
    ("ABC-123.日文", "", "ja"), ("ABC-123.jpn", "", "ja"), ("GB-123.srt", CHINESE, "zh")])
def test_the_language_in_the_name(disk, name, text, answer):
    assert subtitles.language(disk.text(f"{name}.srt", text)) == answer


@pytest.mark.parametrize("text, encoding, answer", [(JAPANESE, "cp932", "ja"), (CHINESE, "big5", "zh"), (CHINESE.translate(str.maketrans("氣們覺麼樣", "气们觉么样")), "gb18030", "zh"), (CHINESE, "gb18030", "zh")])
def test_old_code_pages(disk, text, encoding, answer):
    file = disk.text("ABC-123.srt", text * 200, encoding)  # longer than the sample
    assert subtitles.language(file) == answer and text.splitlines()[2] in subtitles.to_vtt(file)


@pytest.mark.parametrize("encoding", ["big5", "gb18030"])
@pytest.mark.parametrize("text", ["你好，明天见。", "我在这里等你。", "你怎麼還沒回來？", "他們明天會來嗎", "好的", "ABC 123"])
def test_a_short_line_in_an_old_code_page(disk, text, encoding):
    """Nearly every text in gb18030 can be read as big5 as well, as rare characters."""
    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        pytest.skip("cannot be written in it")
    file = disk.text("ABC-123.zh.srt", f"1\n00:00:01,000 --> 00:00:03,000\n{text}\n", encoding)
    assert text in subtitles.to_vtt(file)


@pytest.mark.parametrize("slash", ["", os.sep])
def test_a_disk_that_is_away_keeps_its_films_as_they_were(disk, data, slash):
    disk.film("d/ABC-123.mp4"), disk.text("d/ABC-123.nfo", NFO), disk.picture("d/ABC-123.png"), disk.film("e/ABC-124.mp4")
    first = Library(data)
    first.change({"folders": [f"{disk.root / 'd'}{slash}", str(disk.root / "e")]})

    def seen(lib: Library) -> tuple:
        shown = finished(lib)._shown
        return [r["code"] for r in shown["library"]], [(t["code"], t["title"], t["found"], t.get("cover")) for t in shown["titles"]]
    before = seen(first)
    assert sorted(before[0]) == ["ABC-123", "ABC-124"] and ("ABC-123", "夏日", True) == next(t for t in before[1] if t[0] == "ABC-123")[:3]
    (disk.root / "d").rename(disk.root / "away")
    again = Library(data)  # also when the program was started anew
    for _ in range(2):
        again.start()
        assert seen(again) == before
    again.start(folders=False)
    assert seen(again) == before
    (disk.root / "away").rename(disk.root / "d")
    again.start()
    assert seen(again) == before
    (disk.root / "d" / "ABC-123.nfo").unlink()  # this one is really gone
    again.start()
    assert not next(t for t in seen(again)[1] if t[0] == "ABC-123")[2] or not next(t for t in seen(again)[1] if t[0] == "ABC-123")[1]


@needs_node
def test_a_name_of_one_character_is_hidden_where_it_stands_alone():
    data = {**people("葵", "青木あお"), "titles": [title("ABC-123", "葵")]}
    alone, among, word = said(["葵", "只看 葵 的片：葵、青木あお（葵）", "向日葵"], data)
    assert "葵" not in alone + among and among.count(alone) == 3 and word == "向日葵"


@needs_node
def test_the_way_back_to_the_library_stays_in_sight():
    css = (Path(config.ROOT) / "app/web/outing.css").read_text(encoding="utf-8")
    assert css.count('[data-tab="missing"]') == 1 and '#subnav :is([data-tab="missing"], [data-tab="copies"])' in css  # not the button in the bar, which leads to the page used last
    assert run_page("openTab('library'); console.log(JSON.stringify(state.tab));", shown(), {"shelf-nav": json.dumps({"library": "missing"})}, out=True) == "library"


STRAYS = [{"path": "/films/abc123.mp4", "bytes": 1, "guess": "ABC-123"}]


@needs_node
def test_names_that_only_the_weekly_file_can_tell_do_not_stop_the_first_start():
    before, after = {**shown_at_start(0), "strays": STRAYS}, {**shown_at_start(0, weekly="2026-12-22"), "strays": STRAYS}
    before["about"]["sources"].append({"id": "r18", "name": "r18.dev", "about": "", "online": False, "on": True})
    assert look("[startStates(), startReady(startStates())]", before) == [["now", "now", "later"], False]
    assert look("startFolder('now')[1].includes('做完下一步') && startWeekly('now')[1].includes('data-weekly-get') && weeklyHint().includes('去下載')", before) is True
    assert look("[startStates(), startFolder('now')[1].includes('做完下一步'), startWeekly('done')]", after) == [["now", "done", "later"], False, ["<p>下載好了</p>", ""]]


@needs_node
def test_the_page_says_which_version_it_is(data):
    assert Library(data).choices()["program"] == config.VERSION
    page = {**shown_at_start(3)}
    page["about"] = {**page["about"], "program": "2026.12.26"}
    assert look("R.settings().includes('版本 2026.12.26') && HELP.flatMap(([, rows]) => rows).find(([id]) => id === 'update')[2]().includes('<code>data</code>')", page) is True


def test_a_code_with_vr_digits_of_its_own():
    assert names.words("SIVR-123_180.LR") == "sivr 123 180 lr"
