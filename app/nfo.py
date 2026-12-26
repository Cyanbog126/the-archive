"""NFO files: what a media manager (Kodi, Jellyfin, MDCX, JavSP, OpenAver ...) already wrote down about a film."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .diskpaths import disk_path

MOST_BYTES = 1 << 20
END = b"</movie>"  # some programs put a link behind it
BARE_AND = re.compile(rb"&(?!#?\w{1,8};)")
KANA = re.compile(r"[ぁ-ゖァ-ヺ]")
HAN = re.compile(r"[\u4e00-\u9fff]")
DAY = re.compile(r"(?:19|20)\d{2}-\d{2}-\d{2}")
NO_TAG = re.compile(r"[:：]|^\d+$|^(?:HD|FHD|4K|字幕|中文字幕|中字|有碼|有码|無碼|无码|Censored|Uncensored)$", re.I)  # 系列:..., and what is no theme


def _tree(body: bytes) -> ET.Element | None:
    if b"<!ENTITY" in body or len(body) > MOST_BYTES:
        return None
    at = body.rfind(END)
    body = body[:at + len(END)] if at >= 0 else body
    for text in (body, BARE_AND.sub(b"&amp;", body)):
        try:
            return ET.fromstring(text)
        except (ET.ParseError, LookupError, ValueError):
            continue
    return None


def _all(tree: ET.Element, *names: str) -> list[str]:
    found = (" ".join((e.text or "").split()) for name in names for e in tree.findall(name))
    return list(dict.fromkeys(t for t in found if t))


def without_code(title: str, code: str) -> str:
    """'ABC-123 title' and '[ABC-123] title' -> 'title'"""
    return re.sub(rf"^\s*[\[【]?{re.escape(code)}[\]】]?[\s:：-]*", "", title, flags=re.I).strip() if code else title


def parse(body: bytes) -> dict | None:
    """The details in one NFO, in the form of titles.py; None when it is not one of a film."""
    tree = _tree(body)
    if tree is None or tree.tag != "movie":
        return None
    first = lambda *names: next(iter(_all(tree, *names)), "")  # noqa: E731
    code = first("num", "id", "javdbid").upper()
    code = code if re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,30}", code) and re.search(r"\d", code) else ""
    if re.fullmatch(r"TT\d+", code) and not first("num"):
        code = ""  # an IMDb identifier in a generic id field
    shown, original = without_code(first("title"), code), without_code(first("originaltitle"), code)
    japanese = original if KANA.search(original) or not KANA.search(shown) else shown
    cast = [" ".join((a.findtext("name") or "").split()) for a in tree.findall(".//actor")]
    cast = list(dict.fromkeys(n for n in cast if n and not re.search(r"未知|不明|unknown", n, re.I)))
    maker, label, series = first("studio", "maker"), first("label", "publisher"), first("set/name", "set", "series")
    not_tags = {maker, label, series, *cast, code.partition("-")[0], code}
    minutes = re.match(r"\d+", first("runtime"))
    dates = _all(tree, "premiered", "releasedate", "release", "year")
    year = next((s for s in dates if re.fullmatch(r"(?:19|20)\d{2}", s)), "")
    return {
        "code": code,
        "title": japanese or shown,
        # A title without kana is a translated one, unless the original has none either
        "title_zh": shown if shown and shown != japanese and HAN.search(shown) and not KANA.search(shown) else "",
        "release": next((d[0] for d in map(DAY.match, dates) if d), year),
        "runtime": int(minutes[0]) if minutes and len(minutes[0]) <= 5 else 0,
        "maker": maker, "label": label, "series": series, "directors": _all(tree, "director"),
        "genres": [t for t in _all(tree, "genre", "tag") if t not in not_tags and not NO_TAG.search(t)],
        "cast": [{"name": name} for name in cast],
        "url": next((u for u in _all(tree, "website") if u.startswith(("http://", "https://"))), ""),
    }


def read(path: Path) -> dict | None:
    try:
        with disk_path(path).open("rb") as f:
            return parse(f.read(MOST_BYTES + 1))
    except OSError:
        return None
