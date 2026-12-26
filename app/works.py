"""What an actress made that is not in the library: her films in the weekly file, less those that are there. Every edition of a film is a row of its own in that file (download, disc, rental,
sold with photographs, sold again years later), so they are first put together."""
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable

from .page import MANY_ACTRESSES, MANY_MINUTES
from .sources.r18 import INSIDE, plain

SHORT_MINUTES = 30  # below that it is a scene of another film, sold alone
NO_WORK = frozenset(("ベスト・総集編", "女優ベスト・総集編", "セット商品", "特典付き・セット商品", "AI生成", "AI生成作品"))  # her best, or a disc with something beside it: the film itself stands there too
ON_DISC = re.compile(r"(?<=\d)(?:BOD|DOD)$")  # printed when it is ordered
REMARKS = re.compile(r"【[^】]*】|\([^)]*\)|\[[^\]]*\]")  # 【数量限定】, （ブルーレイディスク）
LEAST_TITLE = 4  # letters; a shorter title says too little to join two films


def code_of(film: dict) -> str:
    """The code of an edition. New films have none in the file yet, only the number of the shop; rented ones are written without the hyphen."""
    code = ON_DISC.sub("", (film["dvd_id"] or film["number"]).upper())
    inside = None if "-" in code else INSIDE.fullmatch(code)
    return f"{inside[2]}-{int(inside[3]):03d}" if inside else code


def bare(title: str) -> str:
    return "".join(c for c in REMARKS.sub("", unicodedata.normalize("NFKC", title)).lower() if c.isalnum())


def _marks(film: dict) -> Iterable[tuple]:
    """Two editions that share one of these are the same film. 7ABC-123 and ABC-123 have the title and the figures in common."""
    code, title = code_of(film), bare(film["title"])
    yield "code", plain(code)
    figures = re.search(r"(\d+)\D*$", code)
    if figures and len(title) >= LEAST_TITLE:
        yield "title", title, int(figures[1])


def together(films: list[dict]) -> list[list[dict]]:
    """The editions of each film, the one it is known by first."""
    leads = list(range(len(films)))

    def lead(n: int) -> int:
        while leads[n] != n:
            n = leads[n]
        return n

    first: dict[tuple, int] = {}
    for n, film in enumerate(films):
        for mark in _marks(film):
            leads[lead(n)] = lead(first.setdefault(mark, n))
    groups = defaultdict(list)
    for n, film in enumerate(films):
        groups[lead(n)].append(film)
    return [sorted(g, key=lambda f: ("-" not in (f["dvd_id"] or "-"), f["release"] or "9", len(code_of(f)), f["number"])) for g in groups.values()]


def _is_work(editions: list[dict]) -> bool:
    """Compilations count for nobody, as in the library."""
    minutes = [f["runtime"] for f in editions if f["runtime"]]
    return max(f["cast"] for f in editions) < MANY_ACTRESSES and (not minutes or SHORT_MINUTES <= max(minutes) < MANY_MINUTES) and not all(f["genres"] & NO_WORK for f in editions)


def _owned(codes: Iterable[str]) -> set[str]:
    """Also without the figures of a maker in front: 300ABC-123 may stand in the file as ABC-123."""
    return {p for code in codes for p in (plain(code), plain(code.lstrip("0123456789")))}


def lacking(films: list[dict], have: Iterable[str]) -> list[dict]:
    """films: every edition with her. have: the codes of the library. The newest first."""
    mine, out = _owned(have), []
    for editions in together(films):
        if not _is_work(editions) or any(plain(code_of(f)) in mine for f in editions):
            continue
        best = editions[0]
        out.append({"code": code_of(best), "number": best["number"], "title": best["title"], "release": min((f["release"] for f in editions if f["release"]), default=""),
                    "thumb": next((f["thumb"] for f in editions if f["thumb"]), "")})
    return sorted(out, key=lambda f: (f["release"], f["code"]), reverse=True)
