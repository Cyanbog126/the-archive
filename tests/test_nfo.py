from app import nfo, pictures
from app.subtitles import to_vtt
from conftest import png

FULL = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<movie><title>ABC-123 晴天的約定</title><originaltitle>ABC-123 晴れの日の約束</originaltitle><num>ABC-123</num><studio>片商</studio><label>廠牌</label>
<set><name>系列名</name></set><director>監督</director><runtime>121</runtime><premiered>2026-01-02</premiered>
<genre>ドラマ</genre><tag>ドラマ</tag><tag>系列:系列名</tag><tag>片商</tag><tag>山田花子</tag><tag>4K</tag><tag>旅行</tag>
<actor><name>山田花子</name></actor><actor><name>未知演員</name></actor><website>https://example.com/a?b=1&c=2</website></movie>
https://example.com/more"""


def test_reads_an_nfo_of_a_media_manager():
    found = nfo.parse(FULL.encode())
    assert found["code"] == "ABC-123" and found["title"] == "晴れの日の約束" and found["title_zh"] == "晴天的約定"
    assert found["genres"] == ["ドラマ", "旅行"] and found["cast"] == [{"name": "山田花子"}]
    assert (found["release"], found["runtime"], found["maker"], found["label"], found["directors"]) == ("2026-01-02", 121, "片商", "廠牌", ["監督"])


def test_refuses_what_is_no_film_and_what_could_blow_up():
    assert nfo.parse(b"<tvshow><title>x</title></tvshow>") is None
    assert nfo.parse(b"not xml at all") is None
    assert nfo.parse(b'<!DOCTYPE m [<!ENTITY a "aaaa">]><movie><title>&a;</title></movie>') is None


def test_the_shape_tells_a_whole_jacket_from_a_front(tmp_path):
    for name, size in {"whole": (800, 538), "front": (379, 538), "tiny": (90, 60)}.items():
        (tmp_path / f"{name}.png").write_bytes(png(*size))
    sizes = [(n, pictures.size(tmp_path / f"{n}.png")) for n in ("tiny", "front", "whole")]
    assert sizes[2][1] == (800, 538)
    assert pictures.choose(sizes) == {"cover": "whole", "thumb": "front"}
    assert pictures.choose(sizes[1:2]) == {"thumb": "front"} and pictures.choose([]) == {}


def test_subtitles_become_webvtt(tmp_path):
    (tmp_path / "a.srt").write_bytes("1\r\n0:00:01,500 --> 0:00:02,000\r\n你好\r\n".encode("utf-8-sig"))
    assert to_vtt(tmp_path / "a.srt") == "WEBVTT\n\n1\n00:00:01.500 --> 00:00:02.000\n你好\n"
    (tmp_path / "a.ass").write_text("[Events]\nDialogue: 0,0:00:01.50,0:00:02.00,Default,,0,0,0,,{\\an8}你好\\N嗎\n", encoding="utf-8")
    assert to_vtt(tmp_path / "a.ass") == "WEBVTT\n\n00:00:01.500 --> 00:00:02.000\n你好\n嗎\n"
