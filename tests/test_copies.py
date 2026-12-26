"""One film, several copies: what the program says about them, and that the one somebody chose stays chosen."""
import json
import shutil
from pathlib import Path

import pytest

from app import desk
from app.copies import advice, as_good
from app.library import Library
from app.scan import Copy, File, scan
from test_library import finished, shown
from test_measure import FILM, mkv, mp4, track

GB = 1 << 30


def copy(size: float, *, name: str = "a.mp4", lines: int = 1080, minutes: float = 120, codec: str = "H.264", **more) -> Copy:
    return Copy((File(f"/films/{name}", int(size * GB), "2026-01-02"),), width=lines * 16 // 9, height=lines, seconds=minutes * 60, codec=codec, **more)


def test_the_better_one_would_do_alone():
    assert advice([copy(6), copy(3, lines=720)], 0) == {"keep": 0, "say": "可先試播第 1 個，畫面比較清楚、檔案比較大。刪除前請自行核對內容。"}
    assert advice([copy(6), copy(6.1, burned=True)], 0) == {"keep": 1, "say": "可先試播第 2 個，有中文字幕。刪除前請自行核對內容。"}
    assert advice([copy(6), copy(5.9)], 1)["keep"] == 1  # as good as each other: the one that plays


def test_first_what_the_fewest_others_have():
    said = advice([copy(6), copy(6, burned=True), copy(1, lines=360, minutes=120), copy(3, name="a.mkv")], 0)
    assert said == {"keep": 1, "say": "可先試播第 2 個，有中文字幕、檔案比較大、瀏覽器可以播。刪除前請自行核對內容。"}


def test_nobody_is_told_to_give_something_up():
    said = advice([copy(6, lines=2160), copy(3, subs=("a.srt",))], 0)
    assert said == {"keep": None, "say": "各有長處：第 1 個畫面比較清楚、檔案比較大；第 2 個有中文字幕。"}
    assert advice([copy(3), copy(6, name="a.mkv")], 0)["say"] == "各有長處：第 1 個瀏覽器可以播；第 2 個檔案比較大。"
    assert advice([copy(6), copy(6, uncut=True)], 0)["keep"] is None  # some want the one, some the other


def test_a_copy_that_lacks_the_end_is_named():
    said = advice([copy(3, burned=True, minutes=61), copy(6)], 0)
    assert said["keep"] is None and "第 1 個短了 59 分鐘，可能不完整。" in said["say"] and "第 2 個片長比較長" in said["say"]


def test_what_is_not_known_speaks_against_it():
    unread = Copy((File("/films/b.wmv", 2 * GB, "2026-01-02"),))
    said = advice([copy(6), unread], 0)
    assert said["keep"] is None and "第 2 個讀不出畫面大小或片長" in said["say"]
    same = advice([unread, Copy((File("/films/c.wmv", 2 * GB, "2026-01-02"),))], 0)
    assert same["keep"] is None and "讀不出" in same["say"]


@pytest.mark.parametrize("one, other, enough", [
    (copy(4, codec="H.265"), copy(6), False), (copy(6, codec="H.265"), copy(6), True), (copy(6), copy(4, codec="H.265"), False), (copy(8), copy(4, codec="H.265"), True),
    (copy(5.5), copy(6), True), (copy(5), copy(6), False), (copy(6, minutes=119), copy(6), True), (copy(6, minutes=118), copy(5.9), False),
])
def test_a_smaller_file_is_only_as_good_when_that_is_sure(one, other, enough):
    assert as_good(one, other) is enough


# --- in the library ---

def write(disk, path: str, head: bytes, megabytes: int) -> str:
    """A film with a real head. A box of nothing, or for MKV simply nothing, makes it large."""
    file = disk.film(path, megabytes)
    with file.open("r+b") as f:
        f.write(head + ((megabytes << 20) - len(head)).to_bytes(4, "big") + b"free")
    return str(file)


@pytest.fixture
def paths(disk) -> dict[str, str]:
    return {"large": write(disk, "ABC-123.mp4", mp4(FILM), 900), "small": write(disk, "more/ABC-123-C.mp4", mp4(track(b"vide", b"hvc1", 1280, 720)), 400),
            "mkv": write(disk, "ABC-123.mkv", mkv(), 1500), "alone": write(disk, "ABC-124.mp4", mp4(FILM), 300)}


@pytest.fixture
def library(disk, data, paths) -> Library:
    disk.text("more/ABC-123-C.zh.srt", "1\n00:00:01,000 --> 00:00:02,000\n你好\n")
    made = Library(data)
    made.change({"folders": [str(disk.root)]})
    return finished(made)


def line(library: Library, code: str = "ABC-123") -> dict:
    return next(r for r in shown(library)["library"] if r["code"] == code)


def test_only_films_with_several_copies_are_measured(disk, paths):
    asked = []
    films = {f.code: f for f in scan([str(disk.root)], measure=lambda path: asked.append(path)).films}
    assert sorted(asked) == sorted([paths["large"], paths["small"], paths["mkv"]]) and [len(f.copies) for f in films.values()].count(1) == 1


def test_the_page_gets_what_there_is_to_compare(library, paths):
    row = line(library)
    assert "copies" not in line(library, "ABC-124") and row["others"] == 2 and row["copies"]["on"] == 0 and row["copies"]["keep"] is None
    assert [(c["files"], c["height"], c["codec"], c["seconds"], c["subs"]) for c in row["copies"]["rows"]] == [
        ([paths["large"]], 1080, "H.264", 7200, "none"), ([paths["small"]], 720, "H.265", 7200, "burned-in"), ([paths["mkv"]], 720, "H.265", 5400, "none")]


def test_a_phone_hears_nothing_of_the_files(library, paths):
    body = library.phone_page().body.decode()
    assert '"others":2' in body and '"rows"' not in body.split("<script>")[0] and str(paths["small"]).replace("\\", "\\\\") not in body


def test_the_chosen_one_plays_and_stays(library, disk, data, paths):
    before, state, place = line(library), disk.state(), [r["code"] for r in shown(library)["library"]]
    row = library.choose("ABC-123", paths["small"])
    assert library.films["ABC-123"].files[0].path == paths["small"] and library.films["ABC-123"].subs[0].endswith(".zh.srt")
    after = line(library)
    assert after == row and after["copies"]["on"] == 1 and after["copies"]["rows"] == before["copies"]["rows"] and after["subtitle_type"] == "external"
    assert [r["code"] for r in shown(library)["library"]] == place and after["date"] == before["date"]
    library.start()
    assert line(finished(library))["copies"]["on"] == 1 and line(finished(Library(data)))["copies"]["on"] == 1
    assert disk.state() == state


def test_the_choice_goes_with_the_file_and_ends_with_it(library, disk, paths):
    library.choose("ABC-123", paths["small"])
    shutil.move(disk.root / "more", disk.root / "elsewhere")
    library.start()
    assert finished(library).films["ABC-123"].files[0].path == str(disk.root / "elsewhere" / "ABC-123-C.mp4")
    (disk.root / "elsewhere" / "ABC-123-C.mp4").unlink()
    library.start()
    assert finished(library).films["ABC-123"].files[0].path == paths["large"]


def test_the_choice_follows_a_new_name(library, disk, data, paths):
    library.choose("ABC-123", paths["small"])
    new = str(disk.root / "more" / "ABC-123-U.mp4")
    shutil.move(paths["small"], new)
    library.renamed("ABC-123", {paths["small"]: new})
    assert json.loads((data / "copies.json").read_text(encoding="utf-8"))["ABC-123"]["path"] == new
    library.start()
    assert finished(library).films["ABC-123"].files[0].path == new


def test_chosen_while_the_folders_are_looked_through(library, paths, monkeypatch):
    look = Library._look

    def slow(self):
        monkeypatch.setattr(Library, "_look", look)
        self.choose("ABC-123", paths["mkv"])
        look(self)
    monkeypatch.setattr(Library, "_look", slow)
    library.start()
    assert line(finished(library))["copies"]["on"] == 2


def test_two_copies_with_one_name_and_size(disk, data):
    one, two = str(disk.film("a/ABC-123.mp4")), str(disk.film("b/ABC-123.mp4"))
    library = Library(data)
    library.change({"folders": [str(disk.root)]})
    finished(library)
    for path in (one, two, one):
        library.choose("ABC-123", path)
        row = line(library)
        assert row["copies"]["rows"][row["copies"]["on"]]["files"] == [path] and row["copies"]["keep"] is None


def test_what_is_not_there_cannot_be_chosen(library, paths):
    for code, path in (("ABC-123", "/etc/passwd"), ("ABC-123", paths["alone"]), ("ZZZ-999", paths["large"])):
        with pytest.raises(ValueError, match="重新掃描"):
            library.choose(code, path)
    assert not library.chosen


def test_the_computer_opens_the_copy_that_was_pressed(library, paths, monkeypatch):
    opened = []
    monkeypatch.setattr(desk.folders, "show", lambda path, play: opened.append((str(path), play)))
    page = desk.Desk.__new__(desk.Desk)
    page.library = library
    page._open({"code": "ABC-123", "copy": paths["mkv"]})
    page._open({"code": "ABC-123", "file": True})
    assert opened == [(paths["mkv"], False), (paths["large"], True)]
    with pytest.raises(ValueError):
        page._open({"code": "ABC-123", "copy": paths["alone"]})
    assert page.acts()["/api/copy"]({"code": "ABC-123", "copy": paths["small"]})["version"] == library.page.version


def test_what_a_program_restored_is_another_version_and_is_called_so(disk):
    for name in ("ABC-123", "ABC-123-LTX", "ABC-123_restored", "ABC-124-LTX-1", "ABC-124-LTX-2"):
        disk.film(f"{name}.mp4", 900)
    films = {f.code: f for f in scan([str(disk.root)]).films}
    assert sorted((Path(c.files[0].path).stem, c.made, c.files[0].tidy) for c in films["ABC-123"].copies) == [
        ("ABC-123", "", "ABC-123"), ("ABC-123-LTX", "LTX", "ABC-123-LTX"), ("ABC-123_restored", "restored", "ABC-123-restored")]
    assert [f.tidy for f in films["ABC-124"].files] == ["ABC-124-LTX-CD1", "ABC-124-LTX-CD2"]
    assert advice([copy(6, uncut=True), copy(6, uncut=True, made="LTX")], 0)["keep"] is None and "是 LTX 版" in advice([copy(6), copy(6, uncut=True, made="LTX")], 0)["say"]
