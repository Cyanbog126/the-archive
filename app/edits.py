"""The owner's corrections, by code and then by catalogue number. Missing keys follow the sources, even after a new scan."""
import unicodedata
from datetime import date

from . import namesakes
from .people import norm
from .sources import r18

FIELDS = {"title", "cast", "release"}


def _text(value: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit or any(unicodedata.category(c) in ("Cc", "Cs") for c in value):
        raise ValueError(f"最多可填 {limit} 個字，不能有換行或控制字元")
    return value.strip()


def person(person: dict, lookup: bool) -> dict:
    if not isinstance(person, dict) or person.keys() - {"id", "name"}:
        raise ValueError("女優資料有誤")
    name = _text(person.get("name"), 100)
    if not norm(name):
        raise ValueError("請填女優名字")
    who = person.get("id")
    if isinstance(who, str) and _text(who, 200).startswith("extra:"):
        return {"name": name}
    if who is None and lookup:
        matches = r18.people(name)
        if len(matches) == 1:
            who = matches[0]
    if who is None:
        return {"name": name}
    if type(who) is not int or not 0 < who < 2**53:
        raise ValueError("女優編號有誤")
    return {"name": name, "id": who}


def checked(changes: dict, *, lookup: bool = True) -> dict:
    """Null restores one field. Only resolve typed names on save, never on reload."""
    if not isinstance(changes, dict) or not changes or changes.keys() - FIELDS:
        raise ValueError("只能修改片名、女優和發售日")
    out = changes.copy()
    if changes.get("title") is not None:
        out["title"] = _text(changes["title"], 500) or None
    if (day := changes.get("release")) is not None and day != "":
        try:
            if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except ValueError:
            raise ValueError("請填正確的發售日，格式為 YYYY-MM-DD") from None
    if (cast := changes.get("cast")) is not None:
        if not isinstance(cast, list) or len(cast) > 100:
            raise ValueError("女優最多可填 100 位")
        out["cast"] = [person(a, lookup) for a in cast]
    return out


def number(source: dict) -> str:
    same = source.get("same")
    return same["films"][same["on"]]["number"] if same else source.get("number", "")


def _key(rows: dict, source: dict) -> str:
    """A lone old correction is not evidence that the code belonged to just one film."""
    current = number(source)
    if current in rows:
        return current
    if "" in rows:
        return ""
    if not source.get("same") and len(rows) == 1:
        key, row = next(iter(rows.items()))
        if isinstance(row, dict) and row.get("_single") is True:
            return key
    numbers = source.get("same", {}).get("editions") or [current]
    return next((n for n in rows if any(namesakes.same_number(n, other) for other in numbers)), current)


def entry(rows: dict, source: dict) -> tuple[str, dict]:
    """Leave malformed records intact, including when a different film is saved."""
    try:
        if not isinstance(rows, dict):
            raise ValueError
        which = _key(rows, source)
        row = rows.get(which)
        if isinstance(row, dict) and row.get("_single") is True:
            row = {k: v for k, v in row.items() if k != "_single"}
        patch = checked(row, lookup=False) if which in rows else {}
        if None in patch.values():
            raise ValueError
        return which, patch
    except ValueError:
        raise ValueError("這部片的修改紀錄讀不到，請先檢查 data/edits.json") from None


def moved(saved: dict, old: str, new: str, source: dict) -> dict:
    """What was said of the film in use goes along to its new code, without the number: that one belongs to the old code. The rest stays."""
    try:
        which, patch = entry(saved[old], source)
    except ValueError:
        return saved
    if not patch:
        return saved
    rest = {k: v for k, v in saved[old].items() if k != which}
    return {**{k: v for k, v in saved.items() if k != old}, **({old: rest} if rest else {}), new: {"": patch}}


def apply(source: dict, patch: dict, people: dict) -> dict:
    result = {**source, **patch}
    if "title" in patch:
        result.pop("title_zh", None)
    if "cast" in patch:
        # A name alone must not be assigned to the first of two women sharing it.
        result["cast"] = [people.get(a["id"], a) if "id" in a else {**a, "id": "extra:" + norm(a["name"])} for a in patch["cast"]]
    return result


def overlay(details: dict, saved: dict, weekly: bool = True) -> tuple[dict, dict]:
    """Bind an unnumbered correction as soon as the film has a number. weekly: whether the weekly file may be asked."""
    visible, bound, patches = details.copy(), saved.copy(), {}
    for code, rows in saved.items():
        if code not in details:
            continue
        source = details[code]
        if source.get("same") and isinstance(rows, dict):
            # Once we have seen two films, remember the distinction even if the next weekly file loses one.
            for key, row in rows.items():
                if isinstance(row, dict) and row.get("_single") is True:
                    rows = bound[code] = {**rows, key: {k: v for k, v in row.items() if k != "_single"}}
        try:
            which, patch = entry(rows, source)
        except ValueError:
            continue
        if not patch:
            continue
        patches[code] = patch
        if not which and number(source):  # at once: when another film with this code comes later, it is too late to tell whose it was
            row = rows[which]
            if not source.get("same") and len(rows) == 1:
                row = {**row, "_single": True}
            bound[code] = {**rows, number(source): row}
            del bound[code][""]
    people = r18.actresses({a["id"] for patch in patches.values() for a in patch.get("cast", []) if "id" in a}) if weekly else {}
    for code, patch in patches.items():
        visible[code] = apply(details[code], patch, people)
    return visible, bound


def fields(details: dict) -> dict:
    return {"title": details.get("title_zh") or details.get("title", ""), "release": details.get("release", ""),
            "cast": [{k: a[k] for k in ("name", "id") if k in a} for a in details.get("cast", [])]}
