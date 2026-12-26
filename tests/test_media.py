import struct

import pytest

from app.media import byte_range, look, relabelled, send


@pytest.mark.parametrize("header, answer", [(None, None), ("bytes=0-", (0, 99)), ("bytes=10-19", (10, 19)), ("bytes=90-500", (90, 99)), ("bytes=-10", (90, 99)), ("bytes=-500", (0, 99)),
                                            ("bytes=0-1,5-6", None), ("chapters=1-2", None)])
def test_ranges(header, answer):
    assert byte_range(header, 100) == answer


@pytest.mark.parametrize("header", ["bytes=100-", "bytes=20-10", "bytes=-0"])
def test_ranges_outside_the_file(header):
    with pytest.raises(ValueError):
        byte_range(header, 100)


def box(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I4s", len(body) + 8, kind) + body


def mp4(stream: bytes) -> bytes:
    entry = struct.pack(">I", 8 + 78) + stream + b"\0" * 78
    stsd = box(b"stsd", b"\0" * 4 + struct.pack(">I", 1) + entry)
    return box(b"ftyp", b"isom") + box(b"mdat", bytes(range(256)) * 40) + box(b"moov", box(b"trak", stsd)) + box(b"free", b"\0" * 50)


@pytest.mark.parametrize("stream, shown", [(b"hev1", b"hvc1"), (b"avc3", b"avc1"), (b"avc1", b"avc1")])
def test_names_the_stream_so_that_an_iphone_plays_it(tmp_path, stream, shown):
    path = tmp_path / "film.mp4"
    path.write_bytes(mp4(stream))
    out = []
    send(look(path), 0, path.stat().st_size - 1, out.append)
    assert b"".join(out) == mp4(shown) and path.read_bytes() == mp4(stream)


def test_a_piece_that_cuts_the_name_in_two(tmp_path):
    path = tmp_path / "film.mp4"
    path.write_bytes(mp4(b"hev1"))
    changes, whole = look(path).changes, mp4(b"hvc1")
    assert len(changes) == 1
    at = changes[0][0]
    for cut in range(at - 1, at + 5):
        assert relabelled(mp4(b"hev1")[:cut], 0, changes) + relabelled(mp4(b"hev1")[cut:], cut, changes) == whole


def test_a_file_that_is_no_mp4(tmp_path):
    path = tmp_path / "film.mp4"
    path.write_bytes(b"\0" * 4000)
    assert look(path).changes == ()
