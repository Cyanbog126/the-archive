"""Subtitle files beside a film: which language they are in, and as WebVTT for the browser."""
import re
from pathlib import Path

from .diskpaths import disk_path

KINDS = (".srt", ".vtt", ".ass", ".ssa")
_BEGIN, _END = r"(?:^|[._\- \[(])", r"[\])\s]*(?:[._ ]?\(?\d\)?)?$"  # as a word of its own at the end, perhaps with the number of a second one behind it
IN_NAME = (  # what stands at the end first: "中文字幕.ja" is Japanese
    (re.compile(_BEGIN + r"(?:zh(?:[-_]?(?:tw|hk|cn|hant|hans))?|cht|chs|chi|zho|chinese|tc|sc|big5|gb)(?:[&+_](?:ja|jp|jpn|en|eng))?" + _END, re.I), "zh"),
    (re.compile(_BEGIN + r"(?:繁|簡|简|中)(?:[日英]?(?:雙[語字]|双[语字])?)" + _END), "zh"),
    (re.compile(_BEGIN + r"(?:ja|jp|jpn|japanese)" + _END, re.I), "ja"),
    (re.compile(_BEGIN + r"(?:en|eng|english)" + _END, re.I), "en"),
    (re.compile(r"中文|繁[體体中]|[簡简][體体中]"), "zh"),
    (re.compile(r"日文|日本語"), "ja"),
)
KANA, HAN = re.compile(r"[ぁ-ゖァ-ヺ]"), re.compile(r"[\u4e00-\u9fff]")
EVERYDAY = "的是不了我你在有人這这個个他她們们來来好嗎吗啊吧麼么什那就都也要說说會会沒没對对很到啦呢上大一下去看想快等知道"
SAMPLE = 64 << 10
MOST_BYTES = 8 << 20
SRT_TIME = re.compile(r"\b(\d{1,2}):(\d{2}):(\d{2}),(\d{3})\b")
ASS_LINE = re.compile(r"^Dialogue:\s*[^,]*,([^,]+),([^,]+),(?:[^,]*,){6}(.*)$", re.M)


def _japanese(text: str) -> bool:
    han, kana = len(HAN.findall(text)), len(KANA.findall(text))
    return kana * 10 > han + kana


def _as(body: bytes, encoding: str) -> str | None:
    try:
        return body.decode(encoding)
    except UnicodeDecodeError as error:
        return body[:error.start].decode(encoding, "replace") if error.start >= len(body) - 4 else None  # a sample may end in the middle of a character


def _everyday(text: str) -> int:
    return sum(map(text.count, EVERYDAY))


def decode(body: bytes) -> str:
    """Old files are often in the code page of the machine they were made on."""
    if body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return body.decode("utf-16", "replace")
    for encoding in ("utf-8-sig", "big5", "cp932", "gb18030"):
        text = _as(body, encoding)
        if text is not None and (encoding != "cp932" or _japanese(text)):  # nearly anything can be read as gb18030, so kana are looked for before
            if encoding == "big5" and (other := _as(body, "gb18030")) is not None and _everyday(other) > _everyday(text):
                return other  # most of what is written in gb18030 can be read as big5 too, as rare characters
            return text
    return body.decode("utf-8", "replace")


def language(path: Path) -> str:
    """zh, ja, en or '' (cannot tell). The name says it, else the text does."""
    stem = path.stem
    for pattern, answer in IN_NAME:
        if pattern.search(stem):
            return answer
    try:
        with disk_path(path).open("rb") as f:
            text = decode(f.read(SAMPLE))
    except OSError:
        return ""
    if _japanese(text):
        return "ja"
    return "zh" if len(HAN.findall(text)) > 20 else "en" if re.search(r"[a-z]{3}", text) else ""


def _ass_time(value: str) -> str:
    if not re.fullmatch(r"\d{1,2}:[0-5]\d:[0-5]\d(?:\.\d{1,3})?", value.strip()):
        return ""
    h, m, s = value.strip().split(":")
    return f"{int(h):02d}:{int(m):02d}:{float(s):06.3f}"


def to_vtt(path: Path) -> str:
    with disk_path(path).open("rb") as f:
        body = f.read(MOST_BYTES + 1)
        if len(body) > MOST_BYTES:
            raise ValueError("字幕超過 8 MiB，無法載入")
        text = decode(body).replace("\r\n", "\n").replace("\r", "\n")
    if path.suffix.lower() == ".vtt":
        return text
    if path.suffix.lower() in (".ass", ".ssa"):
        cues = []
        for start, end, said in ASS_LINE.findall(text):
            said = re.sub(r"\{[^}]*\}", "", said).replace("\\N", "\n").replace("\\n", "\n").strip()
            start, end = _ass_time(start), _ass_time(end)
            if said and start and start < end:
                cues.append(f"{start} --> {end}\n{said}")
        return "WEBVTT\n\n" + "\n\n".join(cues) + "\n"
    body = SRT_TIME.sub(lambda m: f"{int(m[1]):02d}:{m[2]}:{m[3]}.{m[4]}", text)
    return "WEBVTT\n\n" + body.strip() + "\n"
