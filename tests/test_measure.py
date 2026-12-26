"""The heads of films, written here byte by byte: what is read out of them, and that a broken one stops nothing."""
import random
import struct

import pytest

from app.measure import measure


def box(kind: bytes, *inside: bytes) -> bytes:
    body = b"".join(inside)
    return struct.pack(">I4s", len(body) + 8, kind) + body


def track(kind: bytes, codec: bytes, width: int, height: int) -> bytes:
    entry = box(codec, bytes(24), struct.pack(">HH", width, height), bytes(50))
    return box(b"trak", box(b"tkhd", bytes(84)), box(b"mdia", box(b"mdhd", bytes(24)), box(b"hdlr", bytes(8), kind, bytes(13)), box(b"minf", box(b"stbl", box(b"stsd", bytes(4), struct.pack(">I", 1), entry)))))


def mp4(*tracks: bytes, seconds: int = 7200, long: bool = False) -> bytes:
    head = struct.pack(">B3xQQIQ", 1, 0, 0, 1000, seconds * 1000) if long else struct.pack(">B3xIIII", 0, 0, 0, 1000, seconds * 1000)
    return box(b"ftyp", b"isom", bytes(4)) + struct.pack(">I4sQ", 1, b"mdat", 16 + 5000) + bytes(5000) + box(b"moov", box(b"mvhd", head, bytes(80)), *tracks)


def row(key: int, body: bytes, open_end: bool = False) -> bytes:
    return key.to_bytes((key.bit_length() + 7) // 8, "big") + (b"\x01" + b"\xff" * 7 if open_end else (len(body) | 1 << 56).to_bytes(8, "big")) + body


def mkv(codec: bytes = b"V_MPEGH/ISO/HEVC", live: bool = False) -> bytes:
    video = row(0xAE, row(0x83, b"\1") + row(0x86, codec) + row(0xE0, row(0xB0, (1280).to_bytes(2, "big")) + row(0xBA, (720).to_bytes(2, "big"))))
    info = row(0x1549A966, row(0x2AD7B1, (1_000_000).to_bytes(3, "big")) + (b"" if live else row(0x4489, struct.pack(">d", 5_400_000.0))))
    return row(0x1A45DFA3, b"") + row(0x18538067, info + row(0x1654AE6B, row(0xAE, row(0x83, b"\2") + row(0x86, b"A_AAC")) + video) + row(0x1F43B675, bytes(300), live), live)


SOUND, FILM = track(b"soun", b"mp4a", 0, 0), track(b"vide", b"avc1", 1920, 1080)


@pytest.mark.parametrize("name, body, answer", [
    ("a.mp4", mp4(SOUND, FILM), (1920, 1080, 7200, "H.264")), ("a.M4V", mp4(FILM, long=True), (1920, 1080, 7200, "H.264")),
    ("a.mp4", mp4(track(b"vide", b"jpeg", 300, 400), track(b"vide", b"hev1", 3840, 2160)), (3840, 2160, 7200, "H.265")),  # the first is only a cover
    ("a.mp4", mp4(FILM, seconds=0), (1920, 1080, 0, "H.264")), ("a.mp4", mp4(track(b"vide", b"what", 640, 480)), (640, 480, 7200, "")),
    ("a.mkv", mkv(), (1280, 720, 5400, "H.265")), ("a.webm", mkv(b"V_VP9"), (1280, 720, 5400, "VP9")), ("a.mkv", mkv(live=True), (1280, 720, 0, "H.265")),
])
def test_what_the_head_of_a_film_says(tmp_path, name, body, answer):
    file = tmp_path / name
    file.write_bytes(body)
    assert tuple(measure(file).values()) == answer


@pytest.mark.parametrize("name, body", [("a.mp4", b""), ("a.mp4", bytes(9000)), ("a.mp4", mp4(FILM)[:4000]), ("a.mkv", b""), ("a.mkv", bytes(9000)), ("a.avi", mp4(FILM)), ("a.wmv", b"x")])
def test_what_cannot_be_read_stays_unknown(tmp_path, name, body):
    file = tmp_path / name
    file.write_bytes(body)
    assert measure(file) is None and measure(tmp_path / f"gone-{name}") is None


@pytest.mark.parametrize("name, body", [("a.mp4", mp4(SOUND, FILM)), ("a.mkv", mkv())])
def test_a_damaged_film_stops_nothing(tmp_path, name, body):
    dice, file = random.Random(3), tmp_path / name
    places = [i for i, b in enumerate(body) if b] or [0]
    for _ in range(400):
        broken = bytearray(body)
        for _ in range(dice.randint(1, 6)):
            broken[dice.choice(places)] = dice.randrange(256)
        file.write_bytes(broken[:dice.choice((len(broken), dice.randrange(len(broken))))])
        measure(file)
