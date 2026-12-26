"""Women who stand in the data under several names that no source connects (漢字 here, かな there, another stage name). The user says that they are one.

data/aliases.json keeps {"groups": [[person, ...], ...]}, a person being {"name", "id"?} with her number in the weekly file. The first of a group gives the
name that is shown. Only the page is built with it: the sources, the NFO files and the user's corrections stay as they are, so it can be taken back."""
from . import edits
from .people import name_keys, norm

BROKEN = "別名紀錄讀不到，請先檢查 data/aliases.json"


def same(a: dict, b: dict) -> bool:
    """Two women may share a name, so numbers decide when both have one."""
    return a["id"] == b["id"] if "id" in a and "id" in b else norm(a["name"]) == norm(b["name"])


def _near(a: dict, b: dict) -> bool:
    """The page may know her by a longer name than the one he typed, 新名（旧名）, and by a number that came later."""
    return not ("id" in a and "id" in b) and bool(name_keys(a["name"]) & name_keys(b["name"]))


def _groups(saved: dict) -> list[list[dict]]:
    groups = saved.get("groups", [])
    if not isinstance(groups, list) or not all(isinstance(g, list) and len(g) > 1 for g in groups):
        raise ValueError(BROKEN)
    try:
        return [[edits.person(p, lookup=False) for p in g] for g in groups]
    except ValueError:
        raise ValueError(BROKEN) from None


def groups(saved: dict) -> list[list[dict]]:
    """A damaged list joins nobody, and the page still opens."""
    try:
        return _groups(saved)
    except ValueError:
        return []


def changed(saved: dict, act: str, who: dict, other: dict) -> dict:
    """join: other is who as well. part: other is a woman of her own again. lead: other gives the name from now on.
    who may stand under any of her names. ValueError, and nothing is changed, when that makes no sense."""
    now = _groups(saved)
    who, other = edits.person(who, lookup=False), edits.person(other, lookup=act == "join")
    hers = next((g for near in (same, _near) for g in now if any(near(p, who) for p in g)), [who])
    if act == "join":
        if any(same(p, other) for p in hers):
            raise ValueError(f"「{other['name']}」已經是她了")
        theirs = next((g for g in now if any(same(p, other) for p in g)), [other])
        new = [[*hers, *theirs]]
    elif act in ("part", "lead"):
        one = [p for p in hers if same(p, other)]
        if not one or len(hers) < 2:
            raise ValueError("這個別名已經不在了，請重新整理")
        theirs, rest = hers, [p for p in hers if p not in one]
        new = [[*one, *rest]] if act == "lead" else [rest] if len(rest) > 1 else []
    else:
        raise ValueError("內容不對")
    return {"groups": [*(g for g in now if g is not hers and g is not theirs), *new]}
