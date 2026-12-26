"""r18.dev puts its whole database of FANZA's films on the web once a week (CC0, https://r18.dev/dumps). Packed into data/r18.sqlite (weekly.py) it
answers here, without a network and without telling anybody what is asked."""
import os
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from ..config import data_folder
from ..people import name_keys, norm, query_name
from ..titles import from_r18

PICTURES = "https://pics.dmm.co.jp/"
# FANZA's number of a film: a distributor (118, h_1234), the label, the number, and r or s for another edition
INSIDE = re.compile(r"(?:(?:[HN]_)?([0-9]+))?([A-Z]+)([0-9]+)(?:R(?:E[0-9]+)?|S)?")


_using = threading.Lock()  # Windows cannot replace a file while somebody reads it


def path() -> Path:
    return data_folder() / "r18.sqlite"


@contextmanager
def _open() -> Iterator[sqlite3.Connection]:
    with _using, closing(sqlite3.connect(f"{path().resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        yield db


def take(new: Path) -> None:
    """Puts a new file in the place of the one we have."""
    with _using:
        os.replace(new, path())


def _one(question: str, otherwise: str | int) -> str | int:
    """The only answer to a question about the file, `otherwise` when there is no file or it is damaged."""
    if not path().exists():
        return otherwise
    try:
        with _open() as db:
            return next(iter(db.execute(question)), [otherwise])[0]
    except sqlite3.Error:
        return otherwise


def day() -> str:
    """The date of the file, "" when there is none."""
    return str(_one("SELECT value FROM about WHERE key = 'date'", ""))


def films() -> int:
    return int(_one("SELECT count(*) FROM film", 0))


def plain(code: str) -> str:
    """ABC-00123 and abc123 are one code."""
    return re.sub(r"(?<![0-9])0+(?=[0-9]+$)", "", code.upper().replace("-", ""))


def same_code(code: str, dvd_id: str | None, content_id: str) -> bool:
    """Whether a row is the film that was asked for. A code of the row beats its number."""
    if dvd_id:
        return plain(code) == plain(dvd_id)
    asked, inside = re.fullmatch(r"([0-9]*)([A-Z]+)([0-9]+)", plain(code)), INSIDE.fullmatch(content_id.upper().replace("-", ""))
    if not asked or not inside:
        return plain(code) == plain(content_id)
    return (not asked[1] or not inside[1] or asked[1] == inside[1]) and asked[2] == inside[2] and int(asked[3]) == int(inside[3])


def numbers(code: str) -> list[str]:
    """The numbers FANZA may use for a code: new films often have no code in the file yet."""
    m = re.fullmatch(r"([0-9]*)([A-Z]+)([0-9]+)", plain(code))
    if not m:
        return []
    maker, label, n = m[1], m[2].lower(), int(m[3])
    return list(dict.fromkeys([*([f"{maker}{label}{n:03d}", f"{maker}{label}{n:05d}"] if maker else []), f"1{label}{n:03d}", f"{label}{n:05d}", f"{label}{n:03d}"]))


def _number(db: sqlite3.Connection, code: str) -> str:
    """The content_id of a code. Of several films one with a Japanese title, then the downloadable edition, then the shortest number."""
    row = db.execute("SELECT content_id FROM film WHERE dvd_id = ? ORDER BY coalesce(title_ja, '') = '', service_code != 'digital', service_code != 'mono', "
                     "length(content_id), content_id", (code,)).fetchone()
    if row:
        return row[0]
    for number in numbers(code):
        row = db.execute("SELECT content_id, dvd_id FROM film WHERE content_id = ?", (number,)).fetchone()
        if row and same_code(code, row["dvd_id"], row["content_id"]):
            return row["content_id"]
    alternatives = spellings(code)[1:]
    if alternatives:
        marks = ", ".join("?" for _ in alternatives)
        row = db.execute(f"SELECT content_id FROM film WHERE dvd_id IN ({marks}) ORDER BY coalesce(title_ja, '') = '', "
                         "service_code != 'digital', service_code != 'mono', length(content_id), content_id LIMIT 1", alternatives).fetchone()
        if row:
            return row[0]
    return ""


def spellings(code: str) -> list[str]:
    """How the file may write a code: rented films without the hyphen, others with more zeros."""
    label, _, figures = code.rpartition("-")
    if not label or not figures.isdigit():
        return [code]
    widths = dict.fromkeys(f"{int(figures):0{n}d}" for n in range(1, 7))
    return list(dict.fromkeys([code, *(f"{label}{hyphen}{n}" for n in widths for hyphen in ("-", ""))]))


def editions(code: str) -> list[dict]:
    """Every row that may be meant by a code, the one look_up takes first. They can belong to different films: namesakes.py."""
    if not path().exists():
        return []
    with _open() as db:
        first, names = _number(db, code), spellings(code)
        if not first:
            return []
        inside = [first, *numbers(code)]  # never empty: with nothing in one of the two lists sqlite reads the whole table
        rows = db.execute("SELECT content_id, dvd_id, title_ja, release_date, runtime_mins, maker_id, actresses, service_code FROM film "
                          f"WHERE dvd_id IN ({', '.join('?' * len(names))}) OR content_id IN ({', '.join('?' * len(inside))})", (*names, *inside)).fetchall()
    rows = [r for r in rows if r["content_id"] == first or r["dvd_id"] in names or same_code(code, r["dvd_id"], r["content_id"])]
    rows.sort(key=lambda r: (r["content_id"] != first, not r["title_ja"], r["service_code"] != "digital", r["service_code"] != "mono", len(r["content_id"]), r["content_id"]))
    return [{"number": r["content_id"], "title": r["title_ja"] or "", "release": r["release_date"] or "", "runtime": r["runtime_mins"] or 0, "maker": r["maker_id"],
             "cast": {i for i in str(r["actresses"] or "").split(",") if i}} for r in rows]


def _gallery(row: sqlite3.Row, picture) -> list[dict]:
    """The file names the first and the last sample picture."""
    first, last, small = (re.fullmatch(r"(.*?)(\d+)", row[c] or "") for c in ("gallery_full_first", "gallery_full_last", "gallery_thumb_first"))
    if not first or not last or first[1] != last[1]:
        return []
    small = small or first
    return [{"image_full": picture(f"{first[1]}{n:0{len(first[2])}d}"), "image_thumb": picture(f"{small[1]}{n:0{len(small[2])}d}")} for n in range(int(first[2]), int(last[2]) + 1)]


def _picture(where: str | None, number: str) -> str:
    return f"{PICTURES}{where.replace('{}', number)}.jpg" if where else ""


def _film(db: sqlite3.Connection, number: str) -> dict | None:
    row = db.execute("SELECT * FROM film WHERE content_id = ?", (number,)).fetchone()
    if row is None:
        return None

    def picture(where: str | None) -> str:
        return _picture(where, number)

    def named(table: str, ids: object) -> list[dict]:
        found = (db.execute(f"SELECT * FROM {table} WHERE id = ?", (i,)).fetchone() for i in str(ids or "").split(",") if i)  # table: one of the six below
        return [dict(r) for r in found if r]

    return from_r18({
        "title_ja": row["title_ja"], "release_date": row["release_date"], "runtime_mins": row["runtime_mins"],
        "actresses": named("actress", row["actresses"]), "categories": named("category", row["categories"]), "directors": named("director", row["directors"]),
        **{f"{t}_name_ja": next((r["name_ja"] for r in named(t, row[f"{t}_id"])), "") for t in ("maker", "label", "series")},
        "jacket_full_url": picture(row["jacket_full_url"]), "jacket_thumb_url": picture(row["jacket_thumb_url"]), "gallery": _gallery(row, picture)})


def look_up(code: str) -> dict | None:
    if not path().exists():
        return None
    with _open() as db:
        return _film(db, _number(db, code))


def by_number(number: str) -> dict | None:
    """The film with this number of FANZA."""
    if not number or not path().exists():
        return None
    with _open() as db:
        return _film(db, number)


def knows(code: str) -> bool:
    if not path().exists():
        return False
    with _open() as db:
        return bool(_number(db, code))


def actresses(ids: set[int]) -> dict[int, dict]:
    """Look up saved cast members by stable id, even if their names have changed."""
    if not ids or not path().exists():
        return {}
    try:
        with _open() as db:
            rows = [dict(row) for who in ids if (row := db.execute("SELECT * FROM actress WHERE id = ?", (who,)).fetchone())]
    except sqlite3.Error:  # the last page still opens with the saved names
        return {}
    return {a["id"]: a for a in from_r18({"actresses": rows})["cast"]}


def people(name: str) -> list[int]:
    """The actresses with this name, or with it as a part of 新名（旧名）. The present name counts first, a former one only when nobody has that."""
    if not norm(name) or not path().exists():
        return []
    plain = "lower(name_kanji)"
    for mark in " ・·　":  # as people.norm
        plain = f"replace({plain}, '{mark}', '')"
    with _open() as db:
        for key in dict.fromkeys((norm(query_name(name)), *sorted(name_keys(name)))):
            rows = db.execute(f"SELECT id, name_kanji FROM actress WHERE instr({plain}, ?)", (key,)).fetchall()
            if found := [row["id"] for row in rows if name_keys(name) & name_keys(row["name_kanji"])]:
                return found
    return []


def films_with(who: int) -> list[dict]:
    """Every edition of every film with this actress, in no order. It reads the whole table: her films lie all over it, and fetching some thousands of them one by one would take a hard disk longer."""
    if not path().exists():
        return []
    with _open() as db:
        genres = {str(row["id"]): row["name_ja"] for row in db.execute("SELECT id, name_ja FROM category")}
        rows = db.execute("SELECT content_id, dvd_id, title_ja, runtime_mins, release_date, jacket_thumb_url, actresses, categories FROM film "
                          "WHERE ',' || actresses || ',' LIKE ?", (f"%,{int(who)},%",)).fetchall()
    return [{"number": row["content_id"], "dvd_id": row["dvd_id"], "title": row["title_ja"] or "", "runtime": row["runtime_mins"] or 0, "release": row["release_date"] or "",
             "thumb": _picture(row["jacket_thumb_url"], row["content_id"]), "cast": len(str(row["actresses"]).split(",")),
             "genres": {genres.get(i, "") for i in str(row["categories"] or "").split(",")}} for row in rows]
