"""One code, several films: makers use a label again after years, or two of them have the same one. Which films a code can mean, out of the weekly file, and which of them is the one that is here."""
from datetime import date
from difflib import SequenceMatcher

from .sources import r18
from .sources.r18 import INSIDE
from .works import bare

ALIKE = .6            # titles of two editions: a word more, another spelling
NEAR_DAYS = 60        # a disc comes some weeks after the download
LEAST_TITLE = 4       # letters; a shorter one stands in too many others
SAME_MINUTES = 3      # the file against the shop's figure
OTHER_MINUTES = 10    # so far away it has to be from all the others


def _stem(number: str) -> tuple:
    """48abc00002 and 48abc002 are the download and the disc of one film."""
    m = INSIDE.fullmatch(number.upper())
    return (m[1], m[2], int(m[3])) if m else (number,)


def same_number(one: str, other: str) -> bool:
    return _stem(one) == _stem(other)


def _days(one: dict, other: dict) -> float:
    try:
        return abs((date.fromisoformat(one["release"]) - date.fromisoformat(other["release"])).days)
    except ValueError:
        return float("inf")


def _same_film(one: dict, other: dict) -> bool:
    """Two editions with one code. In doubt they are two films: one line too many does no harm, a film nobody can choose does."""
    if same_number(one["number"], other["number"]):
        return True
    a, b = bare(one["title"]), bare(other["title"])
    if a and b and (a == b or min(len(a), len(b)) >= LEAST_TITLE and (a in b or b in a) or SequenceMatcher(None, a, b).ratio() >= ALIKE):
        return True
    near = _days(one, other) <= NEAR_DAYS
    return bool(one["cast"] & other["cast"]) and (near or not (a and b)) or near and one["maker"] is not None and one["maker"] == other["maker"]


def apart(editions: list[dict]) -> list[list[dict]]:
    """The editions of each film; films and editions keep their order."""
    films: list[list[dict]] = []
    for edition in editions:
        mine = [f for f in films if any(_same_film(edition, e) for e in f)]
        if mine:
            mine[0].extend([*(e for f in mine[1:] for e in f), edition])
            films = [f for f in films if not any(f is m for m in mine[1:])]
        else:
            films.append([edition])
    return films


def tells_of(details: dict, film: list[dict]) -> bool:
    """Whether what another source says is about this film."""
    title = bare(details.get("title") or "")
    return any(details.get("number") == e["number"] or e["release"] and details.get("release") == e["release"] or title and title == bare(e["title"]) for e in film)


def _only(fits: list[bool]) -> int | None:
    return fits.index(True) if fits.count(True) == 1 else None


def _by_length(films: list[list[dict]], minutes: float) -> int | None:
    """The one film that is as long as the file, when all the others are clearly longer or shorter."""
    off = [min((abs(e["runtime"] - minutes) for e in film if e["runtime"]), default=None) for film in films]
    at = _only([d is not None and d <= SAME_MINUTES for d in off])
    return at if minutes and at is not None and all(d is not None and d >= OTHER_MINUTES for i, d in enumerate(off) if i != at) else None


def pick(films: list[list[dict]], wish: str, beside: dict, seconds: float) -> tuple[int, str]:
    """-> (which of them, who says so): the user ("user"), the NFO beside the film ("nfo"), its length ("length"), or nobody (""): then the first."""
    chosen = _only([any(e["number"] == wish for e in film) for film in films]) if wish else None
    if chosen is not None:
        return chosen, "user"
    told = _only([tells_of(beside, film) for film in films]) if beside else None
    if told is not None:
        return told, "nfo"
    long = _by_length(films, seconds / 60)
    return (long, "length") if long is not None else (0, "")


def line(film: list[dict]) -> dict:
    """What the page shows of it, to tell it from the others."""
    known = r18.by_number(film[0]["number"]) or {}
    return {"number": film[0]["number"], "title": known.get("title", ""), "release": known.get("release", ""), "runtime": known.get("runtime", 0), "maker": known.get("maker", ""),
            "thumb": known.get("thumb", ""), "cast": [a["name"] for a in known.get("cast") or []]}
