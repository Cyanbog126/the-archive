"""Women who stand in the data under several names that no source connects (漢字 here, かな there, another stage name). The user says that they are one.

data/aliases.json keeps {"groups": [[person, ...], ...]}, a person being {"name", "id"?} with her number in the weekly file. The first of a group gives the
name that is shown. Only the page is built with it: the sources, the NFO files and the user's corrections stay as they are, so it can be taken back."""
import sqlite3

from . import edits
from .people import name_keys, norm
from .sources import r18

BROKEN = "別名紀錄讀不到，請先檢查 data/aliases.json"


def _named(a: dict, b: dict) -> bool:
    """The very entry the page speaks of."""
    return a.get("id") == b.get("id") and ("id" in a or norm(a["name"]) == norm(b["name"]))


def _is(a: dict, b: dict, weekly: bool) -> bool:
    """One woman, though she may have got a longer name, 新名（旧名）, or a number since. Women share names: one without a number is the one with it only
    when the weekly file knows nobody else of that name."""
    if "id" in a and "id" in b:
        return a["id"] == b["id"]
    if weekly and ("id" in a or "id" in b):
        numbered, bare = (a, b) if "id" in a else (b, a)
        if found := r18.people(bare["name"]):
            return found == [numbered["id"]]
    return bool(name_keys(a["name"]) & name_keys(b["name"]))


def _groups(saved: dict) -> list[list[dict]]:
    groups = saved.get("groups", [])
    if not isinstance(groups, list) or not all(isinstance(g, list) and len(g) > 1 for g in groups):
        raise ValueError(BROKEN)
    try:
        return [[edits.person(p, lookup=False) for p in g] for g in groups]
    except ValueError:
        raise ValueError(BROKEN) from None


def groups(saved: dict, weekly: bool = True) -> list[list[dict]]:
    """A damaged list joins nobody, and the page still opens. "many": several women have that name, so it is nobody with a number."""
    try:
        saved_groups = _groups(saved)
    except ValueError:
        return []
    try:
        return [[{**p, "many": True} if weekly and "id" not in p and len(r18.people(p["name"])) > 1 else p for p in g] for g in saved_groups]
    except sqlite3.Error:  # Without a lookup, a bare name cannot identify a numbered woman.
        return [[p if "id" in p else {**p, "many": True} for p in g] for g in saved_groups]


def changed(saved: dict, act: str, who: dict, other: dict, weekly: bool = True) -> dict:
    """join: other is who as well. part: other is a woman of her own again. lead: other gives the name from now on.
    who may stand under any of her names. weekly: whether the weekly file may be asked. ValueError, and nothing is changed, when that makes no sense."""
    now = _groups(saved)
    who, other = edits.person(who, lookup=False), edits.person(other, lookup=weekly and act == "join")

    def of(person: dict) -> list[list[dict]]:  # more than one when names turned out to be the same woman later
        return [g for g in now if any(_is(p, person, weekly) for p in g)]
    mine = of(who)
    hers = [p for g in mine for p in g] or [who]
    if act == "join":
        if any(_is(p, other, weekly) for p in hers):
            raise ValueError(f"「{other['name']}」已經是她了")
        theirs = of(other)
        new = [[*hers, *([p for g in theirs for p in g] or [other])]]
    elif act in ("part", "lead"):
        one = [p for p in hers if _named(p, other)]
        if not one or len(hers) < 2:
            raise ValueError("這個別名已經不在了，請重新整理")
        theirs, rest = [], [p for p in hers if p not in one]
        new = [[*one, *rest]] if act == "lead" else [rest] if len(rest) > 1 else []
    else:
        raise ValueError("內容不對")
    return {"groups": [*(g for g in now if g not in mine and g not in theirs), *new]}
