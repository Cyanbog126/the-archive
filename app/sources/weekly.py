"""Fetches r18.dev's weekly file and packs it into data/r18.sqlite, which r18.py answers from.

r18.dev puts its whole database (CC0) on another host every Tuesday, about 270 MB: https://r18.dev/dumps. It is fetched only when the user presses the button.
The file we have stays until the new one has proved good. What a run that broke off left is continued by the next one.
"""
import gzip
import io
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import zlib
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

from ..config import data_folder
from . import r18

LATEST = "https://r18.dev/dumps/latest"
ADDRESS = re.compile(r"https://r18dotdev\.s3\.[a-z0-9-]+\.wasabisys\.com/dumps/r18dotdev_dump_(\d{4}-\d\d-\d\d)\.sql\.gz")  # nothing else is ever fetched
PARTS = 12               # one connection gives 150 KB/s, twelve together 1.5 MB/s
ROUNDS = 4               # a part that broke off is asked for again, what is there of it stays
ROUND_PAUSE = 5.0
DOWNLOAD_SECONDS = 3600  # then it can be continued with another press
TELL_SECONDS = .5
ROOM = 4_000_000_000     # bytes that have to be free; the work takes 2.5
BYTES = (150_000_000, 2_000_000_000)  # a file outside of this is not what we expect
MIN_FILMS = 1_500_000
MIN_SHARE = 0.98         # of the films of the file before
BATCH = 20_000
LONGEST_LINE = 1_000_000
Told = Callable[[str, int, int], None]  # download | read | pack, how much, of how much

# The file we make. Pictures without host and .jpg, {} stands for content_id; actresses, categories and directors are ids with commas in between
FILM_COLUMNS = ("content_id", "dvd_id", "title_ja", "runtime_mins", "release_date", "maker_id", "label_id", "series_id", "jacket_full_url", "jacket_thumb_url",
                "gallery_full_first", "gallery_full_last", "gallery_thumb_first", "gallery_thumb_last", "site_id", "service_code", "actresses", "categories", "directors")
TABLES = f"""
CREATE TABLE about(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE film({FILM_COLUMNS[0]} TEXT PRIMARY KEY, {", ".join(FILM_COLUMNS[1:])}) WITHOUT ROWID;
CREATE TABLE actress(id INTEGER PRIMARY KEY, name_kanji, name_kana, name_romaji, image_url);
CREATE TABLE category(id INTEGER PRIMARY KEY, name_ja, name_en);
CREATE TABLE director(id INTEGER PRIMARY KEY, name_kanji, name_kana, name_romaji);
CREATE TABLE maker(id INTEGER PRIMARY KEY, name_ja);
CREATE TABLE label(id INTEGER PRIMARY KEY, name_ja);
CREATE TABLE series(id INTEGER PRIMARY KEY, name_ja);
"""
INDEX = "CREATE INDEX film_code ON film(dvd_id) WHERE dvd_id IS NOT NULL"  # after the rows, that is much quicker
NAMED = ("actress", "category", "director", "maker", "label", "series")
# table of the dump -> ours, its columns
RAW = {
    "derived_actress": ("actress", ("id", "name_kanji", "name_kana", "name_romaji", "image_url")),
    "derived_category": ("category", ("id", "name_ja", "name_en")),
    "derived_director": ("director", ("id", "name_kanji", "name_kana", "name_romaji")),
    "derived_maker": ("maker", ("id", "name_ja")), "derived_label": ("label", ("id", "name_ja")), "derived_series": ("series", ("id", "name_ja")),
    "derived_video": ("video", FILM_COLUMNS[:-3]),
    "derived_video_actress": ("video_actress", ("content_id", "actress_id", "ordinality")),
    "derived_video_category": ("video_category", ("content_id", "category_id")),
    "derived_video_director": ("video_director", ("content_id", "director_id")),
}
LINKS = {"actresses": ("video_actress", "actress_id", "ordinality"), "categories": ("video_category", "category_id", "category_id"),
         "directors": ("video_director", "director_id", "director_id")}
WHOLE_NUMBERS = frozenset(("id", "runtime_mins", "maker_id", "label_id", "series_id", "site_id", "actress_id", "category_id", "director_id", "ordinality"))
ESCAPED = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v"}


class NotGood(RuntimeError):
    """There is no new file; the words are for the user."""


# --- fetching ---
def _curl(*args: str) -> str:
    """What curl prints, empty when it fails. It is part of Windows 10 and knows the certificates of the system."""
    try:
        r = subprocess.run(["curl", "-s", "-m", "30", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def newest() -> tuple[str, str, int]:
    """(date, address, bytes) of the newest file."""
    url = _curl("-o", os.devnull, "-w", "%{redirect_url}", LATEST).strip()
    known = ADDRESS.fullmatch(url)
    size = re.search(r"^content-length:\s*(\d+)\s*$", _curl("-f", "-I", url), re.I | re.M) if known else None
    if not size:
        raise NotGood("r18.dev 沒有回應，晚點再試")
    if not BYTES[0] <= int(size[1]) <= BYTES[1]:
        raise NotGood("r18.dev 給的檔案大小不對，先不下載")
    return known[1], url, int(size[1])


def _part(folder: Path, n: int) -> Path:
    return folder / f"{n:02d}"


def _have(folder: Path) -> int:
    return sum(p.stat().st_size for n in range(PARTS) if (p := _part(folder, n)).exists())


def download(url: str, size: int, folder: Path, told: Told) -> bool:
    """The file in PARTS pieces at once. -> whether all of it is there."""
    edges, end = [size * n // PARTS for n in range(PARTS + 1)], time.monotonic() + DOWNLOAD_SECONDS

    def fetch(n: int) -> None:
        path, whole = _part(folder, n), edges[n + 1] - edges[n]
        for attempt in range(ROUNDS):
            have, left = path.stat().st_size if path.exists() else 0, int(end - time.monotonic())
            if have >= whole or left <= 0:
                return
            if attempt:
                time.sleep(ROUND_PAUSE)
            with path.open("ab") as out:  # --max-filesize: a server that ignores the range would send everything twelve times
                # In the console of this program: when somebody closes its window, curl stops as well
                subprocess.run(["curl", "-s", "-f", "-m", str(left), "--max-filesize", str(whole - have), "-r", f"{edges[n] + have}-{edges[n + 1] - 1}", url],
                               stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL, check=False)

    threads = [threading.Thread(target=fetch, args=(n,), daemon=True) for n in range(PARTS)]
    for t in threads:
        t.start()
    while (live := next((t for t in threads if t.is_alive()), None)) is not None:
        told("download", _have(folder), size)
        live.join(TELL_SECONDS)
    return all(_part(folder, n).stat().st_size == edges[n + 1] - edges[n] for n in range(PARTS) if _part(folder, n).exists()) and _have(folder) == size


# --- packing ---
class _Parts(io.RawIOBase):
    """The parts one after the other, as one file."""

    def __init__(self, paths: list[Path]) -> None:
        self.waiting, self.now, self.done = [*paths], None, 0

    def readable(self) -> bool:
        return True

    def readinto(self, into) -> int:
        while self.now or self.waiting:
            self.now = self.now or self.waiting.pop(0).open("rb")
            if got := self.now.readinto(into):
                self.done += got
                return got
            self.now.close()
            self.now = None
        return 0

    def close(self) -> None:
        if self.now:
            self.now.close()
        super().close()


def _value(raw: bytes, column: str) -> str | int | None:
    """One field of PostgreSQL's COPY text."""
    if raw == b"\\N":
        return None
    text = raw.decode("utf-8", "replace")
    if "\\" in text:
        text = re.sub(r"\\(.)", lambda m: ESCAPED.get(m[1], m[1]), text)
    return int(text) if column in WHOLE_NUMBERS else text


def _rows(lines: Iterator[bytes], name: str) -> Iterator[list[bytes]]:
    for row in lines:
        if row.rstrip(b"\r\n") == b"\\.":
            return
        yield row.rstrip(b"\n").split(b"\t")
    raise NotGood(f"下載的檔案不完整（{name}）")


def read_dump(lines: Iterator[bytes], raw: sqlite3.Connection, told: Callable[[], None] = lambda: None) -> None:
    """The tables we need out of the SQL text into raw. Nothing in the text is ever run as SQL."""
    missing = {ours for ours, _ in RAW.values()}
    for line in lines:
        head = re.match(rb"COPY public\.(\w+) \(([^)]*)\) FROM stdin;", line)
        if not head:
            continue
        name = head[1].decode()
        ours, wanted = RAW.get(name, ("", ()))
        columns = [c.strip().strip('"') for c in head[2].decode().split(",")]
        if not set(wanted) <= set(columns):
            raise NotGood(f"r18.dev 的檔案格式變了（{name}），這個版本還看不懂")
        at = [(columns.index(c), c) for c in wanted]
        batch, insert = [], f"INSERT INTO {ours} VALUES ({', '.join('?' * len(wanted))})"
        if ours:
            raw.execute(f"CREATE TABLE {ours}({', '.join(wanted)})")
            missing.discard(ours)
        for fields in _rows(lines, name):
            if not ours:
                continue
            batch.append([_value(fields[i], c) for i, c in at])
            if len(batch) >= BATCH:
                raw.executemany(insert, batch)
                batch = []
                told()
        if ours:
            raw.executemany(insert, batch)
    if missing:
        raise NotGood(f"r18.dev 的檔案格式變了（少了 {'、'.join(sorted(missing))}），這個版本還看不懂")
    raw.commit()


def _fast(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE;")
    return db


def pack(raw_path: Path, out: Path, day: str) -> int:
    """raw tables -> the file r18.py reads; -> number of films. One number can stand there several times (rental, general shop): the adult shop's
    downloadable edition goes first."""
    out.unlink(missing_ok=True)

    def column(c: str) -> str:
        if c.startswith(("jacket", "gallery")):
            return f"replace(v.{c}, v.content_id, '{{}}')"
        return f"{LINKS[c][0]}.ids" if c in LINKS else f"v.{c}"

    with closing(_fast(out)) as db:
        db.executescript(TABLES)
        db.execute("ATTACH ? AS raw", (str(raw_path),))
        for table, one, order in LINKS.values():
            db.execute(f"CREATE TEMP TABLE {table}(content_id TEXT PRIMARY KEY, ids) WITHOUT ROWID")
            db.execute(f"INSERT INTO {table} SELECT content_id, group_concat({one}) FROM (SELECT DISTINCT content_id, {one}, {order} FROM raw.{table} ORDER BY content_id, {order}) "
                       "GROUP BY content_id")
        db.execute(f"INSERT OR IGNORE INTO film SELECT {', '.join(map(column, FILM_COLUMNS))} FROM raw.video v "
                   + " ".join(f"LEFT JOIN temp.{t} ON {t}.content_id = v.content_id" for t, _, _ in LINKS.values())
                   + " WHERE v.content_id != '' AND v.service_code != 'ebook' ORDER BY v.content_id, v.site_id != 2, v.service_code != 'digital', v.service_code != 'mono'")
        for table in NAMED:
            db.execute(f"INSERT INTO {table} SELECT * FROM raw.{table}")
        db.execute("INSERT INTO about VALUES ('date', ?)", (day,))
        db.execute(INDEX)
        db.commit()
        return db.execute("SELECT count(*) FROM film").fetchone()[0]


def _make(folder: Path, day: str, size: int, told: Told) -> Path:
    """The parts -> a packed file that is good."""
    raw, whole = folder / "raw.sqlite", folder / "whole.sqlite"
    raw.unlink(missing_ok=True)
    parts = _Parts([_part(folder, n) for n in range(PARTS)])
    try:
        with closing(parts), closing(_fast(raw)) as db, io.BufferedReader(gzip.GzipFile(fileobj=io.BufferedReader(parts, 1 << 20)), 1 << 20) as text:
            read_dump(iter(lambda: text.readline(LONGEST_LINE), b""), db, lambda: told("read", parts.done, size))
        told("pack", 0, 0)
        films, before = pack(raw, whole, day), r18.films()
    except (sqlite3.Error, ValueError, IndexError, EOFError, zlib.error, gzip.BadGzipFile) as error:
        raise NotGood("下載的檔案壞了，請再下載一次") from error
    if films < max(MIN_FILMS, MIN_SHARE * before):
        raise NotGood(f"新的一份只有 {films:,} 部，比原本少太多，先不換")
    return whole


def update(told: Told) -> bool:
    """Fetches and packs the newest file. -> whether it is newer than the one we have. NotGood says why there is none."""
    day, url, size = newest()
    if day <= r18.day():
        return False
    work = data_folder() / "cache" / "r18_download"
    folder = work / day
    folder.mkdir(parents=True, exist_ok=True)
    for old in work.iterdir():
        if old != folder:
            shutil.rmtree(old)
    if shutil.disk_usage(work).free < ROOM:
        raise NotGood(f"硬碟空間不夠：整理時要空出 {ROOM // 10**9} GB，完成後佔 0.7 GB")
    if not download(url, size, folder, told):
        raise NotGood("下載中斷了，再按一次會從斷掉的地方接著下載")
    try:
        r18.take(_make(folder, day, size, told))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return True
