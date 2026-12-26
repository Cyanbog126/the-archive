"""Series on the page of a film, among the similar ones, and which part of a film ▶ begins with."""
import json

import pytest

from app import page
from app.scan import Copy, File, Film
from test_outing import needs_node, run_page, shown

TAGS = ["海", "夏"]


def library(**more: dict) -> dict:
    films = [Film(code, (Copy((File(f"/films/{code}.mp4", 3 << 30, "2026-01-02"),)),)) for code in more]
    return page.data(films, {code: {"title": "港の話" + code, "genres": ["海"], "cast": [], **d} for code, d in more.items()}, [], {"folders": ["/films"], "sources": [], "scanned": "2026-01-02"})


COAST = library(**{"ABC-101": {"series": "Coast", "genres": TAGS}, "ABC-102": {"series": "Coast", "genres": ["海", "山"]}, "ABC-103": {"series": "Alone", "genres": TAGS}, "ABC-104": {"genres": TAGS}})
ROW = "const row = code => renderDetailSheet(code, 'library', [code], 'all', []).match(/<dt class=\"made-by\">系列.*?<\\/dd>/s)?.[0] || '';"


@needs_node
def test_a_series_is_pressed_only_where_it_leads_somewhere():
    two, one, none = run_page(f"{ROW} console.log(JSON.stringify(['ABC-101', 'ABC-103', 'ABC-104'].map(row)));", COAST)
    assert "<button" in two and "Coast" in two and "2 部" in two
    assert "<button" not in one and "Alone" in one and "部" not in one
    assert none == ""


@needs_node
def test_a_film_that_is_not_here_leads_to_the_ones_of_its_series():
    got = run_page(f"{ROW} for (const [code, series] of [['LACK-201', 'Alone'], ['LACK-202', 'Nobody']]) AWAY.set(code, {{ ...byCode['ABC-104'], code, series, whole: true }}); console.log(JSON.stringify(['LACK-201', 'LACK-202'].map(row)));", COAST)
    assert "<button" in got[0] and "1 部" in got[0] and "Nobody" in got[1] and "<button" not in got[1]


@needs_node
def test_the_same_series_comes_first_and_a_tag_of_every_film_is_no_reason():
    series, plain = run_page("console.log(JSON.stringify(['ABC-101', 'ABC-103'].map(c => similarTitles(byCode[c]).map(s => [s.title.code, s.reasons.join(' ')]))));", COAST)
    assert series == [["ABC-102", "同系列"], ["ABC-103", "1 同標籤"], ["ABC-104", "1 同標籤"]]  # 海 is on all four
    assert plain == [["ABC-101", "1 同標籤"], ["ABC-104", "1 同標籤"]]


@needs_node
@pytest.mark.parametrize("kept, part", [
    ({}, 1), ({"pos": 6000, "dur": 7200}, 1), ({"part": 1, "pos": 100, "dur": 3600}, 1), ({"part": 1, "pos": 3560, "dur": 3600}, 1), ({"part": 1, "pos": 3600, "dur": 3600}, 2), ({"part": 2, "pos": 3598, "dur": 3600}, 3),
    ({"part": 3, "pos": 1000, "dur": 3600}, 3), ({"part": 3, "pos": 3570, "dur": 3600}, 1), ({"part": 3, "pos": 10, "dur": 40}, 3), ({"part": 4, "pos": 9, "dur": 40}, 1), ({"part": 1, "pos": 0, "dur": 0}, 1)])
def test_which_part_begins(kept, part):
    assert run_page(f"WATCH = {{ 'ABC-101': {json.dumps(kept)} }}; console.log(JSON.stringify(partToPlay('ABC-101', 3)));", COAST) == part


@needs_node
def test_a_compilation_counts_among_the_films_of_a_series():
    data = shown()
    code = data["titles"][0]["code"]
    for t in data["titles"]:
        t.pop("series", None)
    data["titles"][0]["series"] = data["library_meta"]["MANY-001"]["series"] = "叢"
    assert run_page(f"console.log(JSON.stringify(['{code}', 'MANY-001'].map(c => renderDetailSheet(c).match(/detail-held\">([^<]*)/)?.[1])));", data) == ["2 部"] * 2
