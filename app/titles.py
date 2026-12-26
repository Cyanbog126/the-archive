"""What is known about one film. Every source answers in the same form (`Details`, a plain dict); merge() makes one out of several.

Details: title, title_zh, release (YYYY-MM-DD), runtime (minutes), maker, label, series, directors [str], genres [str, Japanese], cast [{name, kana, romaji, photo, id}],
cover (the whole jacket: back, spine, front), thumb (the front or a small picture), gallery, url, own_tags [str]. What a source does not know is left out or empty.
"""
import re

from . import tags
from .nfo import HAN, KANA

Details = dict
PHOTOS = "https://pics.dmm.co.jp/mono/actjpgs/"
# Their tags and names are written the same way from film to film. Those of an NFO are not, so it is asked last for these two
CATALOGUES = ("r18", "jav321")
LISTS_FROM_CATALOGUES = ("genres", "cast")
GALLERY = re.compile(r"^https://pics\.dmm\.co\.jp/digital/(video|amateur)/([^/]+)/([^/]+?)([a-z]*-)(\d+)\.jpg$")


def compact_gallery(raw: list[dict] | None) -> str | list[list[str]] | None:
    """The sample pictures of most films are numbered: 'v:<name>:<how many>' instead of up to 40 addresses (web/detail.js writes them out again).
    'v' small = big, 'vj' with a big one, 'a' amateur. Others stay [[big, small], ...]."""
    pairs = [(g.get("image_full") or "", g.get("image_thumb") or g.get("image_full") or "") for g in raw or [] if isinstance(g, dict)]
    pairs = [(big, small) for big, small in pairs if big.startswith("https://") and small.startswith("https://")]
    if not pairs:
        return None
    big, small = [GALLERY.match(b) for b, _ in pairs], [GALLERY.match(s) for _, s in pairs]
    if all(big) and all(small):
        (kind, folder, stem, end, first), (kind2, folder2, stem2, end2, first2) = big[0].groups(), small[0].groups()
        row = list(range(1, len(pairs) + 1))
        if (kind == kind2 and folder == stem == folder2 == stem2 and [int(m[5]) for m in big] == row == [int(m[5]) for m in small]
                and all(m.groups()[:4] == big[0].groups()[:4] for m in big) and all(m.groups()[:4] == small[0].groups()[:4] for m in small)):
            padded = [len(n) if n.startswith("0") else 0 for n in (first, first2)]
            if kind == "video" and end2 == "-" and end in ("-", "jp-") and padded == [0, 0]:
                return f"{'v' if end == '-' else 'vj'}:{stem}:{len(pairs)}"
            if kind == "amateur" and (end, end2) == ("jp-", "js-") and padded == [3, 3]:
                return f"a:{stem}:{len(pairs)}"
    return [[b] if b == s else [b, s] for b, s in pairs]


def whole_jacket(url: str) -> str:
    """FANZA has the whole jacket as ...pl.jpg beside the small front ...ps.jpg. Amateur titles (...jp.jpg) have none."""
    url = re.sub(r"ps\.jpg$", "pl.jpg", url or "")
    return url if url.endswith("pl.jpg") else ""


def from_r18(full: dict) -> Details:
    """An answer of r18.dev."""
    return {
        "title": full.get("title_ja") or "", "release": full.get("release_date") or "", "runtime": full.get("runtime_mins") or 0,
        "maker": full.get("maker_name_ja") or "", "label": (full.get("label_name_ja") or "").strip(),
        "series": (full.get("series_name_ja") or "").strip(),
        "directors": list(dict.fromkeys(n for d in full.get("directors") or [] if (n := (d.get("name_kanji") or d.get("name_romaji") or "").strip()))),
        "genres": [c["name_ja"] for c in full.get("categories") or [] if c.get("name_ja")],
        "cast": [{"name": a.get("name_kanji") or a.get("name_romaji") or "?", "kana": a.get("name_kana") or "", "romaji": a.get("name_romaji") or "",
                  "photo": PHOTOS + a["image_url"] if a.get("image_url") else "", "id": a.get("id")} for a in full.get("actresses") or []],
        "cover": whole_jacket(full.get("jacket_full_url") or full.get("jacket_thumb_url") or ""), "thumb": full.get("jacket_thumb_url") or "",
        "gallery": compact_gallery(full.get("gallery")),
    }


def merge(answers: list[tuple[str, Details]]) -> Details:
    """One film out of what several sources say, in the order the user gave them: the first that knows something is believed."""
    answers = [(source, d) for source, d in answers if d]
    out: Details = {}
    for _, d in answers:
        for key, value in d.items():
            if value and not out.get(key):
                out[key] = value
    sorted_ones = sorted(answers, key=lambda a: a[0] not in CATALOGUES)  # stable: else as the user has them
    for key in LISTS_FROM_CATALOGUES:
        out[key] = next((d[key] for _, d in sorted_ones if d.get(key)), [])
    out["genres"] = [g for g in dict.fromkeys(map(tags.canonical, out["genres"])) if tags.is_content(g)]
    said = [d["title"] for _, d in answers if d.get("title")]
    out["title"] = next((t for t in said if KANA.search(t)), said[0] if said else "")
    translated = [d["title_zh"] for _, d in answers if d.get("title_zh")] + [t for t in said if HAN.search(t) and not KANA.search(t)]
    out["title_zh"] = next((t for t in translated if t != out["title"]), "") if KANA.search(out["title"]) else ""
    return out
