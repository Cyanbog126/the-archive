import random
import struct

import pytest

from app import interleave, media


def box(kind: bytes, *body: bytes) -> bytes:
    return struct.pack(">I4s", sum(map(len, body)) + 8, kind) + b"".join(body)


def table(kind: bytes, *rows: tuple, form: str = ">I") -> bytes:
    return box(kind, struct.pack(">II", 0, len(rows)), *(struct.pack(form, n) for row in rows for n in row))


def trak(kind: bytes, name: bytes, sizes: list[int], chunks: list[tuple[int, int]], step: int, wide: bool) -> bytes:
    """chunks: (place, how many samples). The clock goes 1,000 times a second."""
    stsd = box(b"stsd", struct.pack(">III", 0, 1, 16), name, bytes(8))
    places = table(b"co64" if wide else b"stco", *((place,) for place, _ in chunks), form=">Q" if wide else ">I")
    tables = box(b"stbl", stsd, table(b"stts", (len(sizes), step)), table(b"stsc", *((n, many, 1) for n, (_, many) in enumerate(chunks, 1))),
                 box(b"stsz", struct.pack(">III", 0, 0, len(sizes)), struct.pack(f">{len(sizes)}I", *sizes)), places)
    return box(b"trak", box(b"tkhd", bytes(84)), box(b"mdia", box(b"mdhd", struct.pack(">IIIII", 0, 0, 0, 1000, 0), bytes(4)), box(b"hdlr", bytes(8), kind, bytes(13)), box(b"minf", tables)))


def film(*, sound: bool = True, apart: bool = True, wide: bool = False, name: bytes = b"avc1", extra: bytes = b"", first: bool = False) -> bytes:
    """20 seconds of invented picture (25 a second) and sound (50 a second)."""
    dice = random.Random(1)
    streams = [(b"vide", name, [dice.randint(100, 900) for _ in range(500)], 40, 7)] + ([(b"soun", b"mp4a", [dice.randint(10, 60) for _ in range(1000)], 20, 13)] if sound else [])
    order = []
    for t, (_, _, sizes, step, each) in enumerate(streams):
        order += [(t if apart else n * step, t, n, min(each, len(sizes) - n)) for n in range(0, len(sizes), each)]
    order.sort()

    def index(begin: int) -> tuple[bytes, bytes]:
        chunks, data = [[] for _ in streams], bytearray()
        for _, t, n, many in order:
            chunks[t].append((begin + len(data), many))
            for i in range(n, n + many):
                data += random.Random(t * 10_000 + i).randbytes(streams[t][2][i])
        return box(b"moov", box(b"mvhd", bytes(100)), *(trak(kind, name, sizes, there, step, wide) for (kind, name, sizes, step, _), there in zip(streams, chunks, strict=True)), extra), bytes(data)
    ftyp = box(b"ftyp", b"isom", bytes(4))
    if first:
        moov, data = index(len(ftyp) + len(index(0)[0]) + 8)
        return ftyp + moov + box(b"mdat", data)
    moov, data = index(len(ftyp) + 8)
    return ftyp + box(b"mdat", data) + moov


def samples(data: bytes) -> list[list[tuple[int, bytes]]]:
    """(place, bytes) of every sample of every stream, read the slow and simple way."""
    out, at = [], 0
    while (at := data.find(b"stbl", at + 1)) != -1:
        def rows(kind: bytes, form: str, skip: int = 8, at: int = at) -> list[tuple]:
            begin = data.index(kind, at)
            length = struct.unpack_from(">I", data, begin - 4)[0]
            return list(struct.iter_unpack(form, data[begin + 4 + skip:begin - 4 + length]))
        sizes, runs, stream = [n for n, in rows(b"stsz", ">I", 12)], rows(b"stsc", ">III"), []
        wide = data.find(b"co64", at, at + struct.unpack_from(">I", data, at - 4)[0]) != -1
        for n, (place,) in enumerate(rows(b"co64", ">Q") if wide else rows(b"stco", ">I"), 1):
            for _ in range([many for begin, many, _ in runs if begin <= n][-1]):
                stream.append((place, data[place:place + sizes[len(stream)]]))
                place += len(stream[-1][1])
        assert len(stream) == len(sizes)
        out.append(stream)
    return out


def sent(shown: media.Shown, step: int = 1 << 30) -> bytes:
    out = []
    for at in range(0, shown.size, step):
        media.send(shown, at, min(at + step, shown.size) - 1, out.append)
    return b"".join(out)


def apart(streams: list) -> int:
    picture, sound = streams
    return max(abs(place - sound[min(2 * n, len(sound) - 1)][0]) for n, (place, _) in enumerate(picture))


@pytest.fixture(autouse=True)
def small_films(monkeypatch):
    monkeypatch.setattr(interleave, "FAR_BYTES", 50_000)


@pytest.fixture
def look(tmp_path):
    def there(data: bytes) -> media.Shown:
        path = tmp_path / f"{random.random()}.mp4"
        path.write_bytes(data)
        return media.look(path)
    return there


@pytest.mark.parametrize("wide", [False, True])
@pytest.mark.parametrize("first", [False, True])
def test_brings_picture_and_sound_together_and_loses_nothing(look, wide, first):
    data = film(wide=wide, first=first)
    shown = look(data)
    new = sent(shown)
    assert shown.woven and len(new) == shown.size
    before, after = samples(data), samples(new)
    assert [[body for _, body in stream] for stream in after] == [[body for _, body in stream] for stream in before] and len(before[0]) == 500 and len(before[1]) == 1000
    assert apart(before) > 200_000 and apart(after) < 40_000
    assert new.index(b"moov") < new.index(b"mdat")
    assert shown.path.read_bytes() == data


def test_the_same_in_pieces_of_any_size(look):
    shown = look(film())
    whole = sent(shown)
    assert all(sent(shown, step) == whole for step in (997, 4096, 100_003))
    dice = random.Random(3)
    for _ in range(300):
        first = dice.randrange(shown.size)
        last = min(shown.size - 1, first + dice.randrange(20_000))
        out = []
        media.send(shown, first, last, out.append)
        assert b"".join(out) == whole[first:last + 1]


def test_an_iphone_gets_its_name_for_the_stream_there_too(look):
    shown = look(film(name=b"hev1"))
    assert shown.woven and b"hvc1" in sent(shown) and b"hev1" not in sent(shown, 777)


@pytest.mark.parametrize("data", [film(apart=False), film(sound=False), film(extra=box(b"mvex", bytes(8))), film()[:-200], film(first=True)[:-5000], b"\0" * 5000, b""],
                         ids=["close together", "no sound", "in fragments", "index cut off", "film cut off", "no mp4", "empty"])
def test_everything_else_is_sent_as_it_is(look, data):
    shown = look(data)
    assert not shown.woven and shown.size == len(data) and sent(shown) == data


def test_a_broken_index_never_stops_a_film(look):
    good, dice = film(first=True), random.Random(5)
    end = good.index(b"mdat")
    for _ in range(400):
        data = bytearray(good)
        for _ in range(dice.choice((1, 1, 3))):
            at = dice.randrange(24, end)
            data[at] = dice.choice((0, 1, 255, dice.randrange(256)))
        shown = look(bytes(data))
        assert len(sent(shown)) == shown.size


def test_a_film_that_became_another_is_looked_at_again(look):
    shown = look(film())
    shown.path.write_bytes(film(apart=False) + bytes(3))
    assert shown.woven and not media.look(shown.path).woven


def test_a_film_that_became_shorter_ends_instead_of_going_wrong(look):
    shown = look(film())
    whole = sent(shown)
    shown.path.write_bytes(shown.path.read_bytes()[:100_000])
    assert whole.startswith(sent(shown))
