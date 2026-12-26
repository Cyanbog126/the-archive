import sqlite3
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import phones  # noqa: E402
from app.sources import weekly  # noqa: E402
from holes import hole  # noqa: E402

MB = 1 << 20


def png(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = zlib.compress(b"".join(b"\0" + b"\x40\x60\x80" * width for _ in range(height)))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")


class Disk:
    """A folder of films as somebody might have it. The films are holes: they have a size and take no space."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def film(self, path: str, megabytes: float = 900) -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("wb") as f:
            hole(f, int(megabytes * MB))
        return file

    def text(self, path: str, text: str, encoding: str = "utf-8") -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode(encoding))
        return file

    def picture(self, path: str, width: int = 800, height: int = 538) -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(png(width, height))
        return file

    def state(self) -> list[tuple]:
        """Everything a careless program could have changed."""
        return sorted((str(p.relative_to(self.root)), p.stat().st_size, p.stat().st_mtime_ns, p.stat().st_mode) for p in self.root.rglob("*"))

    def files(self) -> list[tuple]:
        """The same of the files alone: a folder gets a new date when a name in it changes, and keeps it when that is taken back."""
        return [row for row in self.state() if not (self.root / row[0]).is_dir()]


@pytest.fixture(autouse=True)
def nobody_else_gets_in(monkeypatch):
    """A test never opens a door to the network it happens to run in."""
    monkeypatch.setattr(phones, "ADDRESS", "127.0.0.1")
    monkeypatch.setattr(phones, "addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(phones, "SHUT_SECONDS", .01)


@pytest.fixture
def disk(tmp_path: Path) -> Disk:
    return Disk(tmp_path / "films")


NAMES = """
INSERT INTO about VALUES ('date', '2026-01-06');
INSERT INTO actress VALUES (7, '山田花子（田中花子）', 'やまだはなこ', 'Hanako Yamada', 'yamada_hanako.jpg'), (8, '森野こずえ', 'もりのこずえ', 'Kozue Morino', NULL);
INSERT INTO category VALUES (1, 'ドラマ', 'Drama'), (2, 'ハイビジョン', 'HD'), (3, '旅行', 'Travel');
INSERT INTO maker VALUES (4, '北風映像');
INSERT INTO label VALUES (5, 'BLUE');
INSERT INTO director VALUES (6, '監督太郎', '', '');
"""


def weekly_file(path: Path, films: list[dict]) -> Path:
    """data/r18.sqlite with a few invented films."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.executescript(weekly.TABLES + NAMES)
        for film in films:
            row = {"service_code": "digital", "site_id": 2, **film}
            db.execute(f"INSERT INTO film({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    db.close()
    return path


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The program's own folder, a new one for each test."""
    monkeypatch.setenv("SHELF_DATA", str(tmp_path / "data"))
    return tmp_path / "data"
