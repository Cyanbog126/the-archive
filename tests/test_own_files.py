"""Settings, caches and what somebody watched."""
import json
import os
from pathlib import Path

import pytest

from app import config
from app.cache import Answers, FileFacts
from app.files import atomic_write, load_own
from app.watch import MOST_MARKS, Watch, valid

KNOWN = ("nfo", "weekly", "site")


def test_a_newcomer_gets_the_sources_that_send_nothing(tmp_path):
    now = config.load(tmp_path / "settings.json", KNOWN, ("nfo", "weekly"))
    assert (now.folders, now.sources, now.on) == ((), KNOWN, ("nfo", "weekly"))


def test_settings_are_kept_and_a_new_source_comes_last(tmp_path):
    path = tmp_path / "settings.json"
    config.save(path, config.changed(config.load(path, KNOWN[:2], ("nfo",)), {"folders": [str(tmp_path)], "sources": ["weekly", "nfo"], "on": ["weekly"]}, KNOWN[:2]))
    now = config.load(path, KNOWN, ("nfo", "weekly"))
    assert (now.folders, now.sources, now.on) == ((str(tmp_path),), ("weekly", "nfo", "site"), ("weekly",))


@pytest.mark.parametrize("wish", [{"folders": "x"}, {"folders": [1]}, {"sources": ["unknown"]}, {"on": None}, {"folders": ["relative"]}, {"folders": ["/no/such/folder"]}])
def test_refuses_settings_that_make_no_sense(wish):
    with pytest.raises(ValueError):
        config.changed(config.Settings(sources=KNOWN), wish, KNOWN)


def test_a_folder_on_a_disk_that_is_away_can_stay():
    away = str(Path("/no/such/folder"))  # as this system writes it
    now = config.Settings(folders=(away,), sources=KNOWN)
    assert config.changed(now, {"folders": [away], "on": ["nfo"]}, KNOWN).folders == (away,)


def test_a_damaged_file_is_put_aside(tmp_path):
    path = tmp_path / "watch.json"
    path.write_text('{"ABC-123": {"pos": 1', encoding="utf-8")
    assert load_own(path) == {} and not path.exists()
    assert [p.read_text(encoding="utf-8") for p in tmp_path.glob("watch-damaged-*.json")] == ['{"ABC-123": {"pos": 1']


def test_a_file_that_is_busy_is_tried_again(tmp_path, monkeypatch):
    really, tries = os.replace, []

    def replace(a, b):
        tries.append(b)
        if len(tries) < 3:
            raise PermissionError("busy")
        really(a, b)
    monkeypatch.setattr(os, "replace", replace)
    atomic_write(tmp_path / "a.json", "new")
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == "new" and len(tries) == 3


def test_reads_a_small_file_again_only_when_it_changed(tmp_path):
    file, reads = tmp_path / "a.nfo", []
    file.write_text("one", encoding="utf-8")

    def read(path):
        reads.append(path)
        with open(path, encoding="utf-8") as f:
            return {"text": f.read()}
    for _ in range(2):
        facts = FileFacts(tmp_path / "facts.json")
        assert facts.get("nfo", str(file), read) == {"text": "one"}
        facts.save()
    assert len(reads) == 1
    file.write_text("three", encoding="utf-8")
    facts = FileFacts(tmp_path / "facts.json")
    assert facts.get("nfo", str(file), read) == {"text": "three"} and len(reads) == 2
    assert facts.get("nfo", str(tmp_path / "gone.nfo"), read) is None


def test_what_a_site_did_not_know_is_asked_again_after_a_week(tmp_path):
    answers = Answers(tmp_path / "site.json")
    assert answers.due("ABC-123")
    answers.put("ABC-123", None)
    answers.put("ABC-124", {"title": "x"})
    answers.save()
    again = Answers(tmp_path / "site.json")
    assert not again.due("ABC-123") and not again.due("ABC-124") and again.get("ABC-124") == {"title": "x"} and again.get("ABC-123") is None
    again.kept["ABC-123"]["day"] = "2020-01-01"
    again.kept["ABC-124"]["day"] = "2020-01-01"
    assert again.due("ABC-123") and not again.due("ABC-124")


@pytest.mark.parametrize("wish", [
    {"action": "progress", "pos": 1, "dur": 2, "parts": 1}, {"action": "part-progress", "pos": 1, "dur": 2, "part": 2, "parts": 2}, {"action": "watched", "value": True},
    {"action": "rating", "value": 5}, {"action": "mark", "t": 3, "kind": "highlight"}, {"action": "part-mark", "t": 3, "part": 2, "kind": "issue", "note": "暗"}, {"action": "unmark", "id": "abcdef"}])
def test_accepts_what_the_player_says(wish):
    assert valid(wish)


@pytest.mark.parametrize("wish", [
    {}, {"action": "progress", "pos": 1, "dur": 2}, {"action": "progress", "pos": float("nan"), "dur": 2, "parts": 1}, {"action": "progress", "pos": -1, "dur": 2, "parts": 1},
    {"action": "part-progress", "pos": 1, "dur": 2, "part": 3, "parts": 2}, {"action": "watched", "value": 1}, {"action": "rating", "value": 6}, {"action": "rating", "value": True},
    {"action": "mark", "t": 3, "kind": "other"}, {"action": "part-mark", "t": 3, "kind": "issue"}, {"action": "mark", "t": 3, "kind": "issue", "note": "a\nb"},
    {"action": "mark", "t": 3, "kind": "issue", "note": "a" * 101}, {"action": "unmark", "id": "../x"}, {"action": "drop"}])
def test_refuses_the_rest(wish):
    assert not valid(wish)


def test_keeps_the_place_the_stars_and_the_marks(tmp_path):
    watch = Watch(tmp_path / "watch.json")
    assert watch.apply("ABC-123", {"action": "progress", "pos": 10, "dur": 100, "parts": 1})["watched"] is False
    watch.apply("ABC-123", {"action": "rating", "value": 4})
    marked = watch.apply("ABC-123", {"action": "mark", "t": 12, "kind": "highlight"})["marks"]
    entry = watch.apply("ABC-123", {"action": "progress", "pos": 95, "dur": 100, "parts": 1})
    assert entry["watched"] and entry["rating"] == 4 and len(marked) == 1
    assert watch.apply("ABC-123", {"action": "unmark", "id": marked[0]["id"]})["marks"] == []
    assert json.loads((tmp_path / "watch.json").read_text(encoding="utf-8")).keys() == {"ABC-123"}


def test_only_the_end_of_the_last_part_counts_as_watched(tmp_path):
    watch = Watch(tmp_path / "watch.json")
    first = watch.apply("ABC-123", {"action": "part-progress", "pos": 99, "dur": 100, "part": 1, "parts": 2})
    assert (first["watched"], first["part"]) == (False, 1)
    assert watch.apply("ABC-123", {"action": "part-progress", "pos": 99, "dur": 100, "part": 2, "parts": 2})["watched"]


def test_there_is_an_end_to_marks(tmp_path):
    watch = Watch(tmp_path / "watch.json")
    (tmp_path / "watch.json").write_text(json.dumps({"ABC-123": {"pos": 0, "dur": 0, "watched": False, "rating": 0, "marks": [{"id": "a" * 12}] * MOST_MARKS}}), encoding="utf-8")
    assert watch.apply("ABC-123", {"action": "mark", "t": 1, "kind": "issue"}) is None
