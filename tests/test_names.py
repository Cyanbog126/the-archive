from pathlib import PurePosixPath

import pytest

from app.names import named, read, read_path, tidy, typed

SURE = {
    "ABC-123": "ABC-123", "abc-123": "ABC-123", "ABC-12": "ABC-012", "SERO-0011": "SERO-0011", "T28-567": "T28-567", "S1-123": "S1-123",
    "hhd800.com@ABC-123": "ABC-123", "[44x.me]ABC-123-C": "ABC-123", "www.site.la@abc-123-uc": "ABC-123", "【x.com】ABC-123": "ABC-123",
    "ABC-123-1080p": "ABC-123", "1080p-ABC-123": "ABC-123", "x264-1080 ABC-123": "ABC-123", "ABC-123_4K60fps": "ABC-123", "Sakura-01 ABC-123": "ABC-123",
    "abc00123": "ABC-123", "118abc00123": "ABC-123", "h_1234abc00123": "ABC-123", "3DSVR-0123": "3DSVR-0123", "JUL-123": "JUL-123",
    "259LUXU-1234": "259LUXU-1234", "300MIUM-852": "300MIUM-852", "[Site 2026] 300MIUM-852": "300MIUM-852",
    "fc2ppv 1234567": "FC2-PPV-1234567", "FC2-PPV-1234567_2": "FC2-PPV-1234567", "HEYZO 0113": "HEYZO-0113", "heyzo_hd_1234_full": "HEYZO-1234",
    "1pondo_010120_001": "1PONDO-010120-001", "010120-001-CARIB": "CARIB-010120-001", "carib-010120-001": "CARIB-010120-001",
    "caribpr-010120_001": "CARIBPR-010120-001", "10musume_010120_01": "10MUSUME-010120-01", "Tokyo-Hot-n1234": "TOKYO-HOT-N1234",
}
GUESS = {"ABC 123": "ABC-123", "ABC_123": "ABC-123", "abc123": "ABC-123", "[LTX-02] qzx781": "QZX-781", "010120-001": "CARIB-010120-001", "010120_001": "1PONDO-010120-001"}
NOTHING = ["最新位址獲取", "video12345", "JUL-2024 holiday", "x264-1080", "2024-01-02", "IMG_1234", "Season 1", "1000", "LTX-002", "QZX-781９"]  # the last one: a number is not cut in two


@pytest.mark.parametrize("text", SURE)
def test_reads_what_a_name_says_clearly(text):
    assert (read(text).code, read(text).sure) == (SURE[text], True)


@pytest.mark.parametrize("text", GUESS)
def test_a_loose_shape_is_only_a_guess_until_a_source_knows_it(text):
    assert (read(text).code, read(text).sure) == (GUESS[text], False)
    assert read(text, known={GUESS[text]}.__contains__).sure


@pytest.mark.parametrize("text", NOTHING)
def test_no_code_is_no_code(text):
    assert read(text) is None


def test_a_source_picks_among_several_readings():
    assert read("Hello-001 ABC 123", known={"ABC-123"}.__contains__).code == "ABC-123"


@pytest.mark.parametrize("text,part,letter,burned", [
    ("ABC-123-CD1", 1, "", False), ("ABC-123 part2", 2, "", False), ("ABC-123_2", 2, "", False), ("ABC-123-A", 0, "A", False), ("ABC-123 第1段", 1, "", False),
    ("ABC-123-C", 0, "C", True), ("ABC-123-UC", 0, "", True), ("ABC-123ch", 0, "", True), ("ABC-123 中文字幕", 0, "", True), ("ABC-123-1-C", 1, "", True),
    ("ABC-123(1)", 0, "", False), ("FIX-180 60 fps", 0, "", False), ("ABC-123-Censored", 0, "", False),
    ("ABC-123 title CD2", 2, "", False), ("ABC-123 title part 2", 0, "", False), ("ABC-123-C-CD2", 2, "", True), ("ABC-123-C-2", 2, "", True), ("ABC-123-UC_1", 1, "", True),
])
def test_parts_and_subtitles_in_the_name(text, part, letter, burned):
    name = read(text)
    assert (name.part, name.letter, name.burned) == (part, letter, burned)


@pytest.mark.parametrize("path,code,part,burned", [
    ("Somebody/ABC-123/cd1.mp4", "ABC-123", 1, False), ("ABC-123-C/movie.mp4", "ABC-123", 0, True), ("ABC-123-C/ABC-123.mp4", "ABC-123", 0, True),
    ("ABC-123/abc123.mp4", "ABC-123", 0, False), ("DEF-456/ABC-123.mp4", "ABC-123", 0, False),
])
def test_the_folder_helps_when_the_file_says_too_little(path, code, part, burned):
    name = read_path(PurePosixPath(path))
    assert (name.code, name.sure, name.part, name.burned) == (code, True, part, burned)


@pytest.mark.parametrize("name, best", [
    ("[example.com]abc-123 title", "ABC-123"), ("118abc00123hhb", "ABC-123"), ("ABC-12", "ABC-012"), ("ABC-123 1080p x265", "ABC-123"), ("ABC-123(1)", "ABC-123"),
    ("ABC-123 中文字幕", "ABC-123-C"), ("ABC-123ch", "ABC-123-C"), ("ABC-123-UC_X1080X", "ABC-123-UC"), ("ABC-123U", "ABC-123-U"), ("ABC-123 title CD2", "ABC-123-CD2"),
    ("[4K]abc-123", "ABC-123-4K"), ("ABC-123_4K60fps", "ABC-123-4K"), ("ABC-123-UC 8k title-CD1", "ABC-123-UC-8K-CD1"),
    ("[無碼破解] ABC-123 title", "ABC-123-無碼破解"), ("[GROUP无码破解]ABC-123", "ABC-123-无码破解"), ("abc-123 Uncensored Leaked 1080p", "ABC-123-Uncensored-Leaked"), ("ABC-123 流出した夏", "ABC-123"),
    ("[無碼] heyzo_hd_1234_full", "HEYZO-1234"), ("fc2ppv 1234567 無修正 4K", "FC2-PPV-1234567-4K"), ("010120-001-carib", "CARIB-010120-001"), ("300mium-852", "300MIUM-852"),
    ("[LTX模型破解] ABC-123 title", "ABC-123-LTX"), ("[LTX] abc-123 title", "ABC-123-LTX"), ("ABC-123 LTX最新技术无码破解版 title", "ABC-123-LTX"), ("[example.com]ABC-123-LTX.无码破解", "ABC-123-LTX"), ("ABC-123-4k60fps-LTX", "ABC-123-LTX-4K"),
    ("ABC-123_98T LTX", "ABC-123-LTX"), ("ABC-123-UC_LTX title", "ABC-123-UC-LTX"), ("ABC-123_ltx-C", "ABC-123-C-LTX"), ("ABC-123-LTX-CD1 title", "ABC-123-LTX-CD1"), ("abc-123_restored", "ABC-123-restored"), ("ABC-123 LTXABC", "ABC-123"), ("ABC-123-LTX", "ABC-123-LTX"),
    ("ABC-123", "ABC-123"), ("ABC-123-c", "ABC-123-c"), ("ABC-123-4K-C", "ABC-123-4K-C"), ("ABC-123-cd1-C", "ABC-123-cd1-C"), ("ABC-123-流出", "ABC-123-流出"),  # no more than that in it: it stays
])
def test_a_tidy_name_says_only_what_counts(name, best):
    one = read(name)
    assert tidy(one, name) == best
    again = read(best)
    assert (again.code, again.sure, again.part, again.burned, again.marks) == (one.code, True, one.part, one.burned, one.marks) and tidy(again, best) == best


def test_the_folder_says_which_copy_it_is():
    assert tidy(read_path(PurePosixPath("ABC-123-UC 4K/abc-123.mp4")), "abc-123") == "ABC-123-UC-4K"
    assert tidy(read_path(PurePosixPath("ABC-123-流出/cd2.mp4")), "cd2") == "ABC-123-流出-CD2"


def test_a_code_somebody_typed_and_what_the_name_says_besides():
    assert tidy(named("GROVE-1", PurePosixPath("夏天 4K 中字 CD2.mp4")), "夏天 4K 中字 CD2") == "GROVE-1-C-4K-CD2"


@pytest.mark.parametrize("text", ["XXX-AV-22802", "xxx_av_22802", "xxx av 22802"])
def test_a_compound_code_keeps_its_prefix_even_when_only_the_shorter_one_is_known(text):

    result = read(text + "-CD2", known={"AV-22802"}.__contains__)
    assert (result.code, result.sure, result.part) == ("XXX-AV-22802", True, 2)
    assert typed(text) == "XXX-AV-22802"
    assert tidy(result, text + "-CD2").startswith("XXX-AV-22802")


def test_the_same_digits_can_still_belong_to_another_label():
    assert read("AV-22802").code == "AV-22802"
    assert read("XXX-AV-22802 AV-54321", known={"AV-54321"}.__contains__).code == "AV-54321"
    assert read("ABC-123-PT-02").part == 2
    assert read("PT-71") is None


@pytest.mark.parametrize("said, code", [
    ("ABC-DE-123", "ABC-DE-123"), (" abc_de_0123 ", "ABC-DE-0123"), ("xxx-av-123", "XXX-AV-123"), ("R-SDMS-123", "R-SDMS-123"),
    # the way of writing is still tidied, and what is no part of a code goes
    ("abp00123", "ABP-123"), ("ABC-123-C", "ABC-123"), ("FHD-ABC-123", "ABC-123"), ("fc2-ppv-1234567", "FC2-PPV-1234567"), ("heyzo-hd-1234", "HEYZO-1234"),
    ("tokyo-hot-123", "TOKYO-HOT-0123"), ("mkd-s85", "MKD-S85"), ("PT-71", "PT-71"), ("holiday", "")])
def test_a_typed_code_with_two_words_stays_whole(said, code):

    assert typed(said) == code


def test_in_the_name_of_a_file_the_first_word_may_be_anything():
    assert read("holiday-ABC-123").code == "ABC-123"


@pytest.mark.parametrize("text, code", [
    ("XXX-AV-1080p ABC-123", "ABC-123"), ("[XXX AV] 1080p ABC-123", "ABC-123"), ("[XXX-AV] 2024 ABC-123", "ABC-123"), ("XXX_AV_2024_ABC-123", "ABC-123"),
    ("[XXX-AV] 010120-001", "CARIB-010120-001"), ("[XXX-AV] 22802", "XXX-AV-22802"), ("XXX-AV-22802-480p", "XXX-AV-22802"), ("XXX-AV-22802-02", "XXX-AV-22802"),
])
def test_where_a_file_is_from_is_not_its_code(text, code):
    assert read(text).code == code


def test_a_typed_code_with_spaces_and_one_that_is_too_long():
    assert typed("abc de 123") == "ABC-DE-123" and typed("xxx av 123") == "XXX-AV-123" and typed("abc 123") == "ABC-123"
    assert typed("A" * 20 + "-" + "B" * 20 + "-123") == ""
