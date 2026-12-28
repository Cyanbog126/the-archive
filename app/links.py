"""Finds the links in whatever somebody pastes: one link, a list, a whole page of a forum. What is handed on is written anew from the parts that count."""
import base64
import html
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from operator import itemgetter
from urllib.parse import parse_qsl, quote, unquote

from . import names

MOST_TEXT = 200_000  # letters
MOST_LINKS = 100    # that are shown at once
MOST_READ = 5000
MOST_TRACKERS = 10
MOST_NAME = 300
NEAR_LINES = 6  # so far below its heading a link still belongs to it
MAGNET = re.compile(r"magnet:\?[^\s\"'<>]+", re.I)
HASH = re.compile(r"urn:btih:(?:([0-9a-f]{40})|([a-z2-7]{32}))(?![0-9a-z])", re.I)
HASH_2 = re.compile(r"urn:btmh:(1220[0-9a-f]{64})(?![0-9a-z])", re.I)  # of newer torrents
BARE = re.compile(r"(?<![0-9a-z])[0-9a-f]{40}(?![0-9a-z])", re.I)  # only the number of a torrent, as forums like to write it
TRACKER = re.compile(r"(?:https?|udp|wss?)://[^\s\"'<>|]{3,200}", re.I)
ED2K = re.compile(r"ed2k://\|file\|([^|\r\n]{1,600})\|(\d{1,15})\|([0-9a-f]{32})\|(?:[^\s\"'<>|]*\|)*/?", re.I)
ED2K_CODED = re.compile(r"ed2k:(?://|%2f%2f)%7c\S+", re.I)  # the way some browsers copy it
FILM_END = re.compile(r"\.(?:mp4|m4v|mkv|avi|wmv|ts|iso|mov|zip|rar|7z)$", re.I)
Known = Callable[[str], bool] | None


@dataclass(frozen=True)
class Link:
    key: str   # the same for the same file, however its link is written
    link: str
    name: str  # what the link, or else the text beside it, calls the file
    code: str  # "" when nobody says which film it is


def found(text: str, known: Known = None, most: int = MOST_LINKS) -> list[Link]:
    """Every link once, in the order of the text. known: whether a source has a film under this code."""
    out: dict[str, Link] = {}
    heading, below = ("", ""), 0  # the last line that named a film and had no link itself, the code, and how far that is above
    for line in text[:MOST_TEXT].splitlines():
        line = ED2K_CODED.sub(lambda m: unquote(m[0]), html.unescape(line))
        links = sorted(_in_line(line), key=itemgetter(0))
        beside = tidy(BARE.sub(" ", ED2K.sub(" ", MAGNET.sub(" ", line))))
        own = (beside, _code(beside, known))
        if own[1]:
            heading, below = ("", "") if links else own, 0
        said = own if own[1] else heading if below <= NEAR_LINES else ("", "")
        for _, link in links:
            code = _code(link.name, known)
            out.setdefault(link.key, replace(link, name=link.name or said[0], code=code or said[1]))
        below += 1
    return list(out.values())[:most]


def _in_line(line: str) -> Iterator[tuple[int, Link]]:
    for m in MAGNET.finditer(line):
        if link := _magnet(m[0]):
            yield m.start(), link
    for m in ED2K.finditer(line):
        name, key = tidy(unquote(m[1])), m[3].lower()
        yield m.start(), Link(key, f"ed2k://|file|{quote(name)}|{m[2]}|{key}|/", name, "")
    for m in BARE.finditer(ED2K.sub(lambda m: " " * len(m[0]), MAGNET.sub(lambda m: " " * len(m[0]), line))):
        yield m.start(), Link(m[0].lower(), f"magnet:?xt=urn:btih:{m[0].lower()}", "", "")


def _magnet(text: str) -> Link | None:
    parts = parse_qsl(text.partition("?")[2])
    key = next((k for name, value in parts if name.lower().startswith("xt") for k in [_key(value)] if k), "")
    if not key:
        return None
    name = tidy(next((value for name, value in parts if name.lower() == "dn"), ""))
    trackers = list(dict.fromkeys(value for part, value in parts if part.lower().startswith("tr") and TRACKER.fullmatch(value)))[:MOST_TRACKERS]
    link = f"magnet:?xt=urn:{'btih' if len(key) == 40 else 'btmh'}:{key}"
    return Link(key, link + (f"&dn={quote(name, safe='')}" if name else "") + "".join(f"&tr={quote(t, safe='')}" for t in trackers), name, "")


def _key(value: str) -> str:
    if m := HASH.match(value):
        return (m[1] or base64.b32decode(m[2].upper()).hex()).lower()
    m = HASH_2.match(value)
    return m[1].lower() if m else ""


def tidy(name: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in name).split())[:MOST_NAME]


def _code(text: str, known: Known) -> str:
    name = names.read(FILM_END.sub("", text), known) if text else None
    return name.code if name and (name.sure or known and known(name.code)) else ""
