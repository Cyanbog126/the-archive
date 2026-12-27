from pathlib import Path

import pytest

from app.scan import scan

CHINESE = "1\n00:00:01,000 --> 00:00:02,000\n你好，今天天氣很好我們一起出去走走吧，明天再回來看看這裡的風景\n"
JAPANESE = "1\n00:00:01,000 --> 00:00:02,000\nこんにちは、きょうはいいてんきですね\n"


def names(files) -> list[str]:
    return [Path(f.path).name for f in files]


def by_code(report) -> dict:
    return {f.code: f for f in report.films}


def test_a_mixed_folder(disk):
    disk.film("ABC-101.mp4")
    disk.film("Somebody/ABC-102/hhd800.com@ABC-102.mp4")
    disk.film("ABC-103/ABC-103-CD1.mp4"), disk.film("ABC-103/ABC-103-CD2.mp4")
    disk.film("ABC-104/ABC-104-A.mp4"), disk.film("ABC-104/ABC-104-B.mp4"), disk.film("ABC-104/ABC-104-C.mp4")
    disk.film("ABC-105/CD1/movie.mp4"), disk.film("ABC-105/CD2/movie.mp4")
    disk.film("ABC-106-C.mp4")
    disk.film("ABC-107.mkv")
    disk.film("ABC 108.mp4")
    disk.film("家庭影片.mp4")
    disk.film("ABC-101-trailer.mp4", 60), disk.film("最新位址.mp4", 30), disk.film("ABC-109.mp4", 5)
    before = disk.state()
    report = scan([str(disk.root)])
    films = by_code(report)
    assert sorted(films) == ["ABC-101", "ABC-102", "ABC-103", "ABC-104", "ABC-105", "ABC-106", "ABC-107"]
    assert names(films["ABC-103"].files) == ["ABC-103-CD1.mp4", "ABC-103-CD2.mp4"]
    assert names(films["ABC-104"].files) == ["ABC-104-A.mp4", "ABC-104-B.mp4", "ABC-104-C.mp4"] and not films["ABC-104"].burned
    assert [Path(f.path).parent.name for f in films["ABC-105"].files] == ["CD1", "CD2"]
    assert films["ABC-106"].burned
    assert sorted((Path(s.file.path).name, s.guess) for s in report.strays) == [("ABC 108.mp4", "ABC-108"), ("家庭影片.mp4", "")]
    assert disk.state() == before


def test_versions_of_one_film_are_one_card_and_the_browser_gets_the_mp4(disk):
    disk.film("ABC-201.mkv", 5000), disk.film("ABC-201.mp4", 900), disk.film("other/ABC-201-C.mp4", 1200)
    film = by_code(scan([str(disk.root)]))["ABC-201"]
    assert names(film.files) == ["ABC-201-C.mp4"] and sorted(names(film.others)) == ["ABC-201.mkv", "ABC-201.mp4"]


@pytest.mark.parametrize("files, tidied", [
    (["ABC-123 title-CD1", "ABC-123 title-CD2"], ["ABC-123-CD1", "ABC-123-CD2"]), (["ABC-123 title 1", "ABC-123 title 2"], ["ABC-123-CD1", "ABC-123-CD2"]),
    (["abc00123hhb1", "abc00123hhb2"], ["ABC-123-CD1", "ABC-123-CD2"]), (["ABC-123-C-1", "ABC-123-C-2"], ["ABC-123-C-CD1", "ABC-123-C-CD2"]),
    (["ABC-123", "ABC-123-2"], ["ABC-123-CD1", "ABC-123-CD2"]), (["ABC-123-A", "ABC-123-B", "ABC-123-C"], ["ABC-123-CD1", "ABC-123-CD2", "ABC-123-CD3"]),
    (["ABC-123/CD1/ABC-123-CD1", "ABC-123/CD2/ABC-123-CD2"], ["ABC-123-CD1", "ABC-123-CD2"]),
])
def test_the_parts_of_a_film_in_order(disk, files, tidied):
    for name in reversed(files):
        disk.film(f"{name}.mp4")
    [film] = scan([str(disk.root)]).films
    assert [f.tidy for f in film.files] == tidied and not film.others
    assert "" in tidied or names(film.files) == [f"{Path(name).name}.mp4" for name in files]


@pytest.mark.parametrize("suffix", ["-1", "-CD1"])
def test_whole_and_first_part_are_separate_and_neither_is_renamed(disk, suffix):
    disk.film("ABC-123 extra.mp4")
    disk.film(f"ABC-123{suffix} extra.mp4")
    [film] = scan([str(disk.root)]).films
    assert [len(c.files) for c in film.copies] == [1, 1]
    assert all(not f.tidy for c in film.copies for f in c.files)


@pytest.mark.parametrize("one, other", [("ABC-123 1080p", "ABC-123 720p"), ("ABC-123-v1", "ABC-123-v2"), ("ABC-123 title 1", "ABC-123 title 3"), ("ABC-123 title 1", "ABC-123 other 2")])
def test_two_copies_are_no_parts(disk, one, other):
    disk.film(f"{one}.mp4", 1000), disk.film(f"{other}.mp4", 900)
    [film] = scan([str(disk.root)]).films
    assert names(film.files) == [f"{one}.mp4"] and names(film.others) == [f"{other}.mp4"]


def test_one_folder_inside_another_counts_once(disk):
    disk.film("in/ABC-301.mp4")
    assert len(scan([str(disk.root), str(disk.root / "in")]).films[0].files) == 1


def test_subtitles_by_name_and_by_what_they_say(disk):
    disk.film("ABC-401.mp4"), disk.text("ABC-401.zh-TW.srt", CHINESE), disk.text("ABC-401.ja.srt", JAPANESE)
    disk.film("ABC-402.mp4"), disk.text("ABC-402.srt", CHINESE, "big5")
    disk.film("ABC-403.mp4"), disk.text("ABC-403.srt", JAPANESE)
    disk.film("ABC-40.mp4")
    disk.film("ABC-404/ABC-404-1.mp4"), disk.film("ABC-404/ABC-404-2.mp4"), disk.text("ABC-404/ABC-404-2.cht.srt", CHINESE)
    films = by_code(scan([str(disk.root)]))
    assert [Path(p).name for p in films["ABC-401"].subs + films["ABC-401"].ja_subs] == ["ABC-401.zh-TW.srt", "ABC-401.ja.srt"]
    assert Path(films["ABC-402"].subs[0]).name == "ABC-402.srt"
    assert films["ABC-403"].subs == ("",) and Path(films["ABC-403"].ja_subs[0]).name == "ABC-403.srt"
    assert films["ABC-040"].subs == ("",)
    assert films["ABC-404"].subs[0] == "" and Path(films["ABC-404"].subs[1]).name == "ABC-404-2.cht.srt"


def test_subtitles_named_by_the_program_that_wrote_them(disk):
    """WhisperJAV puts them beside the film: what it heard, and the translation."""
    short = "1\n00:00:01,000 --> 00:00:03,000\n走吧\n"  # too little to tell the language by the text
    disk.film("ABC-405.mp4"), disk.text("ABC-405.ja.whisperjav.srt", JAPANESE), disk.text("ABC-405.chinese.srt", short)
    [film] = scan([str(disk.root)]).films
    assert [Path(p).name for p in film.subs + film.ja_subs] == ["ABC-405.chinese.srt", "ABC-405.ja.whisperjav.srt"]


def test_an_nfo_says_what_the_name_does_not(disk):
    disk.film("好看的那部/好看的那部.mp4")
    disk.text("好看的那部/好看的那部.nfo", "<movie><title>x</title><num>ABC-501</num></movie>")
    film = by_code(scan([str(disk.root)]))["ABC-501"]
    assert Path(film.nfo).name == "好看的那部.nfo"


def test_one_nfo_for_a_film_in_two_parts(disk):
    disk.film("in/ABC-502-CD1.mp4"), disk.film("in/ABC-502-CD2.mp4"), disk.text("in/ABC-502.nfo", "<movie><title>x</title></movie>"), disk.film("in/ABC-503.mp4")
    films = by_code(scan([str(disk.root)]))
    assert Path(films["ABC-502"].nfo).name == "ABC-502.nfo" and not films["ABC-503"].nfo


def test_pictures_of_a_film_and_of_the_folder(disk):
    disk.film("a/ABC-601.mp4"), disk.picture("a/ABC-601-fanart.png"), disk.picture("a/poster.png", 400, 560)
    disk.film("b/ABC-602.mp4"), disk.film("b/ABC-603.mp4"), disk.picture("b/poster.png"), disk.picture("b/ABC-603.png")
    films = by_code(scan([str(disk.root)]))
    assert [Path(p).name for p in films["ABC-601"].pictures] == ["ABC-601-fanart.png", "poster.png"]
    assert films["ABC-602"].pictures == () and [Path(p).name for p in films["ABC-603"].pictures] == ["ABC-603.png"]


def test_what_the_owner_said_wins(disk):
    disk.film("家庭影片.mp4", 900)
    report = scan([str(disk.root)], said=lambda name, size: "ABC-701" if name == "家庭影片.mp4" and size == 900 << 20 else "")
    assert by_code(report)["ABC-701"] and not report.strays


def test_files_he_named_or_left_out_keep_their_order(disk):
    disk.film("夏天 CD2.mp4"), disk.film("夏天 CD1.mp4"), disk.film("別的.mp4")
    report = scan([str(disk.root)], said=lambda name, size: "ABC-702" if name.startswith("夏天") else "-")
    assert names(by_code(report)["ABC-702"].files) == ["夏天 CD1.mp4", "夏天 CD2.mp4"]
    assert report.skipped == ["別的.mp4"] and not report.strays


@pytest.mark.parametrize("bin", ["@Recycle", "#recycle", "$RECYCLE.BIN", "#snapshot", "@Recently-Snapshot"])
def test_what_was_thrown_away_stays_away(disk, bin):
    disk.film("ABC-123.mp4")
    disk.film(f"{bin}/DUNE-007.mp4")
    disk.film(f"inside/{bin}/DUNE-008.mp4")
    assert [f.code for f in scan([disk.root]).films] == ["ABC-123"]


def test_a_missing_folder_is_reported(disk):
    report = scan([str(disk.root / "gone")])
    assert report.unreadable == [str(disk.root / "gone")] and not report.films
