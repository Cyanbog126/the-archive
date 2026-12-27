"""An MKV on a phone: where its pieces begin, that they fit together, and the program that makes them."""
import hashlib
import io
import json
import shutil
import struct
import subprocess
import threading
import tarfile
import os
import zipfile

import pytest

from app import component, stream
from app.component import Component
from app.measure import index
from app.stream import Broken, Reel, Streams, pieces
from test_library import finished
from test_phones import phone  # noqa: F401  the fixture
from test_server import site  # noqa: F401  the fixture

FFMPEG = shutil.which("ffmpeg")
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="no FFmpeg here")
VIEWER = "0123abcd"


# --- an MKV made by hand ---
def row(key: int, body: bytes) -> bytes:
    return key.to_bytes((key.bit_length() + 7) // 8, "big") + (len(body) | 1 << 56).to_bytes(8, "big") + body


def number(key: int, value: int) -> bytes:
    return row(key, value.to_bytes(4, "big"))


def mkv(times=(0, 5000, 9000), codec=b"V_MPEG4/ISO/AVC", private=b"\1\x64\0\x28", cues=True, seconds=60.0) -> bytes:
    info = row(0x1549A966, number(0x2AD7B1, 1_000_000) + row(0x4489, struct.pack(">d", seconds * 1000)))
    picture = number(0xD7, 2) + number(0x83, 1) + row(0x86, codec) + row(0x63A2, private) + row(0xE0, number(0xB0, 1920) + number(0xBA, 1080))
    tracks = row(0x1654AE6B, row(0xAE, number(0xD7, 1) + number(0x83, 2) + row(0x86, b"A_AC3")) + row(0xAE, picture))
    cluster = row(0x1F43B675, b"\0" * 5000)

    def head(at: int) -> bytes:
        return row(0x114D9B74, row(0x4DBB, row(0x53AB, bytes.fromhex("1C53BB6B")) + number(0x53AC, at)))
    before = len(head(0) + info + tracks + cluster)
    points = b"".join(row(0xBB, number(0xB3, t) + row(0xB7, number(0xF7, 2))) for t in times) + row(0xBB, number(0xB3, 7000) + row(0xB7, number(0xF7, 1)))
    return row(0x1A45DFA3, b"\0" * 8) + row(0x18538067, head(before) + info + tracks + cluster + (row(0x1C53BB6B, points) if cues else b""))


def test_index_names_the_moments_of_the_picture_only(tmp_path):
    path = tmp_path / "a.mkv"
    path.write_bytes(mkv())
    found = index(path)
    assert (found.seconds, found.codec, found.deep, found.sound, found.keys) == (60.0, "H.264", False, "A_AC3", (0.0, 5.0, 9.0))


@pytest.mark.parametrize("data", [b"", b"\0" * 500, mkv(cues=False), mkv(times=()), mkv()[:-60]])
def test_a_file_without_an_index(tmp_path, data):
    path = tmp_path / "a.mkv"
    path.write_bytes(data)
    assert index(path) is None or index(path).keys  # never half of one


def test_pieces_are_about_a_second_and_begin_at_key_pictures_where_they_can():
    assert pieces((0.0, 1.0, 2.0, 4.4, 4.5, 5.6), 8.9) == (0.0, 1.0, 2.0, 3.0, 4.4, 5.6, 6.6, 7.6)


@pytest.mark.parametrize("data, says", [(mkv(codec=b"V_VP9"), "VP9"), (mkv(private=b"\1\x6e\0\x28"), "10 bit"), (mkv(codec=b"V_OTHER"), "不認得"), (b"\0" * 900, "沒有索引")])
def test_what_no_phone_plays_is_said_before(tmp_path, monkeypatch, data, says):
    path, streams = tmp_path / "a.mkv", Streams(tmp_path)
    path.write_bytes(data)
    monkeypatch.setattr(streams.component, "program", lambda: "ffmpeg")
    with pytest.raises(ValueError, match=says):
        streams.look(path)


def test_without_the_program(tmp_path, monkeypatch):
    streams = Streams(tmp_path)
    monkeypatch.setattr(streams.component, "program", lambda: "")
    assert not streams.ready
    with pytest.raises(ValueError, match="下載播放元件"):
        streams.look(tmp_path / "a.mkv")


# --- with a real one ---
def film(path, *more: str, seconds: int = 30, sound: str = "ac3"):
    made = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=160x90:r=25:d={seconds}", "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-bf", "2",
                           "-force_key_frames", "0,5,5.08,10,16,16.04,22", "-g", "500", "-c:a", sound, *more, str(path)], capture_output=True)
    if made.returncode:
        pytest.skip("this FFmpeg cannot make the film")
    return path


def reel(path) -> Reel:
    return Reel(path, index(path), FFMPEG)


def moments(front: bytes, piece: bytes) -> list[float]:
    """When its pictures are shown."""
    clock, out, moof = stream._clock(front[front.index(b"moov") - 4:]), [], b""
    for kind, body, end in stream._boxes(piece):
        if kind == b"moof":
            moof = piece[body - 8:end]
        else:
            out += [shown / clock for _, shown, _, _ in stream._samples(moof, piece[body - 8:end])]
    return sorted(out)


@needs_ffmpeg
@pytest.mark.parametrize("sound", ["ac3", "aac"])
def test_every_piece_begins_where_the_list_says(tmp_path, sound):
    one = reel(film(tmp_path / "a.mkv", sound=sound))
    assert {0.0, 5.0, 10.0, 16.0, 22.0} < set(one.starts) and len(one.starts) == one.playlist().count("#EXTINF") == 30
    front = one.front()
    in_order = [moments(front, one.piece(n)) for n in range(30)]
    every = sum(in_order, [])
    assert len(every) == 750 and max(b - a for a, b in zip(sorted(every), sorted(every)[1:])) == pytest.approx(.04, abs=.002)  # each once, none missing
    for n in (18, 5, 23, 0, 16, 8, 10):  # jumps, also back, also a short way; 5 and 16 have another key picture close behind
        jumped = moments(front, one.piece(n))
        assert jumped[0] == pytest.approx(one.starts[n], abs=.015), n  # a player takes this for the time the list promised
        assert len([t for t in jumped if t >= one.starts[n] - .001]) >= len(in_order[n]), n
        keys = [k for k in one.film.keys if k <= one.starts[n]]
        assert len(jumped) >= round((one.starts[n] - keys[-1]) * 25), n  # with everything since the key picture
    one.stop()
    assert one._run is None


@needs_ffmpeg
def test_the_file_stays_as_it_is_and_silence_is_fine(tmp_path):
    path = film(tmp_path / "a.mkv", "-an")
    before = path.read_bytes(), path.stat().st_mtime_ns
    one = reel(path)
    assert all(one.piece(n) for n in range(len(one.starts))) and (path.read_bytes(), path.stat().st_mtime_ns) == before
    one.stop()


@needs_ffmpeg
def test_it_waits_when_it_is_far_enough_ahead_and_ends_when_nobody_asks(tmp_path, monkeypatch):
    monkeypatch.setattr(stream, "IDLE_SECONDS", .5)
    one = reel(film(tmp_path / "a.mkv", "-force_key_frames", "expr:gte(t,n_forced*4)", seconds=60))
    one.piece(0)
    run = one._run
    assert run.wait(20) is not None and one._making <= stream.AHEAD + 1 and not one._held
    assert one.piece(1)  # begins again
    one.stop()


@needs_ffmpeg
def test_a_jump_ends_the_waiting_for_the_old_place(tmp_path, monkeypatch):
    one, said = reel(film(tmp_path / "a.mkv")), []
    monkeypatch.setattr(one, "_sort", lambda *a: threading.Event().wait(5) and "" or "")  # never gets anywhere
    old = threading.Thread(target=lambda: said.append(pytest.raises(stream.Overtaken, one.piece, 0)))
    old.start()
    while not one._run:
        pass
    with one._change:
        one._jumps += 1
        one._start(4, True)
    old.join(5)
    assert said
    one.stop()


def test_a_program_that_does_nothing(tmp_path):
    path = tmp_path / "a.mkv"
    path.write_bytes(mkv())
    with pytest.raises((Broken, OSError)):
        Reel(path, index(path), shutil.which("true") or shutil.which("whoami")).piece(0)


# --- through the server ---
@needs_ffmpeg
def test_a_phone_plays_an_mkv(site, phone, monkeypatch):  # noqa: F811
    with film(site.disk.root / "TEST-001.mkv").open("r+b") as f:
        f.truncate(30 << 20)  # large enough to count as a film
    site.library.start()
    finished(site.library)
    component_ = site.door.streams.component
    monkeypatch.setattr(component_, "program", lambda: "")
    assert phone.act("/api/play", {"code": "TEST-001"})[0] == 400 and not json.loads(phone.get("/api/status")[1])["mkv"]
    monkeypatch.setattr(component_, "program", lambda: FFMPEG)
    assert phone.act("/api/play", {"code": "TEST-001"})[1]["parts"][0]["stream"] is True and json.loads(phone.get("/api/status")[1])["mkv"]
    where = f"/stream/TEST-001/1/{VIEWER}/"
    status, body, headers = phone.get(where + "list.m3u8")
    assert status == 200 and headers["Content-Type"] == "application/vnd.apple.mpegurl" and b"\n29.m4s" in body and str(site.disk.root).encode() not in body
    assert phone.get(where + "front.mp4")[1][4:8] == b"ftyp" and phone.get(where + "2.m4s")[1][4:8] == b"moof"
    assert phone.get(where + "30.m4s")[0] == phone.get(where + "other")[0] == 404 == phone.get(f"/stream/ABC-123/1/{VIEWER}/list.m3u8")[0]
    site.door.streams.stop()


# --- fetching it ---
def test_only_the_program_and_what_it_needs_is_unpacked(tmp_path, monkeypatch):
    here, ran = Component(tmp_path), []
    here.build = component.WINDOWS
    with zipfile.ZipFile(tmp_path / "ffmpeg.zip.part", "w") as z:
        for name in ("bin/ffmpeg.exe", "bin/ffplay.exe", "bin/avcodec-62.dll", "LICENSE.txt", "doc/a.html", "../../out.dll"):
            z.writestr(f"ffmpeg-n9/{name}", name)
    monkeypatch.setattr(component.subprocess, "run", lambda said, **more: ran.append(said))
    here._unpack()
    assert sorted(p.name for p in here.folder.iterdir()) == ["LICENSE.txt", "avcodec-62.dll", "ffmpeg.exe"] and ran and not (tmp_path / "ffmpeg.new").exists()
    here.remove()
    assert not here.folder.exists()


def linux_archive(path, program: bytes) -> None:
    with tarfile.open(path, "w:xz") as t:
        for name, content in {"bin/ffmpeg": program, "bin/ffplay": b"x", "LICENSE.txt": b"LGPL", "doc/a.html": b"x", "../../bin/ffmpeg": b"x", "man/bin/ffmpeg": b"x"}.items():
            info = tarfile.TarInfo(f"ffmpeg-n9/{name}")
            info.size = len(content)
            t.addfile(info, io.BytesIO(content))
        link = tarfile.TarInfo("ffmpeg-n8/bin/ffmpeg")
        link.type, link.linkname = tarfile.SYMTYPE, "/bin/sh"
        t.addfile(link)


@pytest.mark.skipif(os.name == "nt", reason="Windows runs no such program")
def test_on_a_nas_it_is_the_one_for_linux(tmp_path, monkeypatch):
    monkeypatch.setenv("SHELF_SERVER", "1")
    monkeypatch.setattr(component.platform, "machine", lambda: "aarch64")
    here = Component(tmp_path)
    assert here.build is component.LINUX["aarch64"] and here.state()["own"] and not here.state()["here"] and here.build.source.endswith("linuxarm64-lgpl-9.1.tar.xz")
    linux_archive(tmp_path / "ffmpeg.zip.part", b"#!/bin/sh\nexit 0\n")
    here._unpack()
    assert sorted(p.name for p in here.folder.iterdir()) == ["LICENSE.txt", "ffmpeg"] and here.program() == str(here.folder / "ffmpeg") and here.state()["here"]
    here.remove()
    linux_archive(tmp_path / "ffmpeg.zip.part", b"#!/bin/sh\nexit 1\n")
    with pytest.raises(ValueError, match="NAS"):
        here._unpack()
    assert not here.program()


def test_nothing_is_fetched_for_an_unknown_processor(tmp_path, monkeypatch):
    monkeypatch.setenv("SHELF_SERVER", "1")
    monkeypatch.setattr(component.os, "name", "posix")
    monkeypatch.setattr(component.platform, "machine", lambda: "armv7l")
    assert Component(tmp_path).build is None


def test_what_a_stopped_download_left_makes_room_first(tmp_path, monkeypatch):
    here, left = Component(tmp_path), [tmp_path / "ffmpeg.zip.part", tmp_path / "ffmpeg.new"]
    left[0].write_bytes(b"x"), left[1].mkdir()

    def usage(folder):
        assert not any(p.exists() for p in left)
        raise ValueError("looked")
    monkeypatch.setattr(component.shutil, "disk_usage", usage)
    with pytest.raises(ValueError, match="looked"):
        here._fetch()


class Answers(io.BytesIO):
    def open(self, request, timeout):
        return self


@pytest.mark.parametrize("data, good", [(b"the right one", True), (b"the wrong one", False), (b"the right one and more", False), (b"the right", False)])
def test_only_the_file_with_the_checksum_is_taken(tmp_path, monkeypatch, data, good):
    here, right = Component(tmp_path / "data"), b"the right one"
    here.build = component.Build("x.zip", hashlib.sha256(right).hexdigest(), len(right))
    monkeypatch.setattr(component.urllib.request, "build_opener", lambda *a: Answers(data))
    monkeypatch.setattr(here, "_unpack", lambda: here.folder.mkdir())
    here._work()
    assert here.folder.exists() is good and bool(here.state()["said"]) is not good and not here.state()["busy"] and not (tmp_path / "data/ffmpeg.zip.part").exists()


def test_a_redirect_to_another_place_is_refused():
    with pytest.raises(ValueError):
        component._Redirect().redirect_request(None, None, 302, "", {}, "https://example.com/ffmpeg.zip")


def player(tmp_path, *files):
    from app.scan import Copy, File, Film
    from app.server import Handler
    from types import SimpleNamespace

    handler = object.__new__(Handler)
    paths = []
    for i, content in enumerate(files, 1):
        path = tmp_path / f"ABC-123-CD{i}.mkv"
        if content is not None:
            path.write_bytes(content)
        paths.append(File(str(path), 10000, ""))
    subs = ("",) * len(paths)
    handler.library = SimpleNamespace(films={"ABC-123": Film("ABC-123", (Copy(tuple(paths), subs, subs),))})
    handler.streams = Streams(tmp_path)
    handler.streams.component.program = lambda: "ffmpeg"
    return handler


@pytest.mark.parametrize("bad", [0, 1])
def test_one_bad_mkv_part(tmp_path, bad):
    files = [mkv(), mkv()]
    files[bad] = None if bad == 0 else mkv(cues=False)
    parts = player(tmp_path, *files)._play({"code": "ABC-123"})["parts"]
    assert ("硬碟" if bad == 0 else "沒有索引") in parts[bad]["error"]
    assert parts[1-bad]["stream"] and "error" not in parts[1-bad]


def test_resume_is_only_in_the_requested_list(tmp_path):
    from app.server import Refused

    handler = player(tmp_path, mkv())
    handler.headers = {}
    sent = []
    handler._send = lambda status, body, *args: sent.append(body.decode())

    def playlist(query, viewer=VIEWER):
        handler.path = f"/stream/ABC-123/1/{viewer}/list.m3u8" + query
        handler._get()
        return sent[-1]

    plain = playlist("")
    for viewer, at in [(VIEWER, "34.5"), ("deadbeef", "41.25"), (VIEWER, "31.125")]:
        line = f"#EXT-X-START:TIME-OFFSET={at},PRECISE=YES\n"
        rows = playlist("?start=" + at, viewer)
        assert line in rows and rows.replace(line, "") == plain
    assert playlist("") == playlist("?start=0") == plain
    for bad in ("", "-1", "NaN", "Infinity", "1e900", "60", "61", "x", "2&start=3"):
        with pytest.raises(Refused) as error:
            playlist("?start=" + bad)
        assert error.value.args[0] == 400


@needs_ffmpeg
def test_a_phone_can_resume_beside_a_bad_part(site, phone, monkeypatch):  # noqa: F811
    site.disk.film("TEST-001-CD1.mkv", 30)
    with film(site.disk.root / "TEST-001-CD2.mkv", seconds=105).open("r+b") as f:
        f.truncate(30 << 20)
    site.disk.text("TEST-001-CD2.zh.srt", "1\n00:00:35,250 --> 00:00:36,000\n雲朵\n")
    site.library.start()
    finished(site.library)
    monkeypatch.setattr(site.door.streams.component, "program", lambda: FFMPEG)
    first, second = phone.act("/api/play", {"code": "TEST-001"})[1]["parts"]
    assert "沒有索引" in first["error"] and second["zh"] and second["seconds"] >= 105
    where = f"/stream/TEST-001/2/{VIEWER}/"
    try:
        assert b"#EXT-X-START:TIME-OFFSET=35.25,PRECISE=YES" in phone.get(where + "list.m3u8?start=35.25")[1]
        front, piece = (phone.get(where + file)[1] for file in ("front.mp4", "35.m4s"))
        times = moments(front, piece)
        plain = where.replace(VIEWER, "deadbeef")
        assert b"#EXT-X-START" not in phone.get(plain + "list.m3u8")[1]
        assert times == moments(*(phone.get(plain + file)[1] for file in ("front.mp4", "35.m4s")))
        assert min(times) <= 35.25 <= max(times)  # the cue and the picture still use the same clock
        assert b"00:00:35.250 --> 00:00:36.000" in phone.get("/subs/TEST-001/2.vtt")[1]
    finally:
        site.door.streams.stop()
