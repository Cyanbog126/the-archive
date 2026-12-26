"""The word above the library that the weekly file has grown old: only when a newer one may help, and nothing is fetched by itself."""
from datetime import date, timedelta

import pytest

from test_first_start import data
from test_outing import needs_node, run_page

ago = lambda days: (date.today() - timedelta(days=days)).isoformat()


def shelf(file: int, films: dict[str, int], found: int = 0, on: bool = True) -> dict:
    """file: how many days old the weekly file is; films: code -> days since it came; the first ones are found."""
    shown = data(len(films), found, weekly=ago(file))
    for row, title, (code, days) in zip(shown["library"], shown["titles"], films.items()):
        row.update(code=code, date=ago(days))
        title["code"] = code
    shown["about"]["sources"].append({"id": "r18", "name": "r18.dev", "about": "", "online": False, "on": on})
    return shown


def hint(shown: dict, kept: dict | None = None, js: str = "") -> str:
    return run_page(f"job = {{ state: 'idle', version: 1 }}; {js} console.log(JSON.stringify(weeklyHint()));", shown, kept or {})


@needs_node
def test_it_speaks_when_a_newer_file_may_help():
    said = hint(shelf(20, {"ABC-001": 3, "ABC-002": 1, "ABC-003": 30}))
    day = date.today() - timedelta(days=20)
    assert "有 2 部新片查不到" in said and f"是 {day.month}/{day.day} 的" in said and "data-weekly-new" in said  # the third was there before the file


@needs_node
@pytest.mark.parametrize("shown, kept", [
    (shelf(13, {"ABC-001": 1}), {}),                                      # not old yet
    (shelf(20, {"ABC-001": 1}, found=1), {}),                             # everything was found
    (shelf(20, {"ABC-001": 40}), {}),                                     # it would have been in this one
    (shelf(20, {"FC2-PPV-1234567": 1, "HEYZO-1234": 1, "CARIB-010120-001": 1}), {}),  # never in it
    (shelf(20, {"ABC-001": 1}, on=False), {}),                            # he does not use it
    (shelf(20, {"ABC-001": 1}), {"shelf-weekly-later": ago(3)})])         # 先不用
def test_it_keeps_still(shown, kept):
    assert hint(shown, kept) == ""


@needs_node
def test_it_comes_back_after_two_weeks_and_never_on_a_phone():
    shown = shelf(40, {"ABC-001": 1})
    assert "data-weekly-new" in hint(shown, {"shelf-weekly-later": ago(15)})
    assert hint({**shown, "about": {"phone": True}}) == ""


@needs_node
def test_it_says_how_the_update_goes():
    shown = shelf(20, {"ABC-001": 1})
    assert "下載中" in hint(shown, js="weekly = { ...weekly, state: 'download', done: 1, total: 2 };")
    assert "下載沒有完成" in hint(shown, js="weekly = { ...weekly, said: '下載沒有完成，請再試一次' };")
