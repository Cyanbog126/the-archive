"""jav321.com: one page per film, also for those FANZA does not sell (MGS). Its robots.txt closes only /snapshot/.

The search leads to the page of the film. Its address is FANZA's own number when FANZA sells it (h_1615beaf00048): with that r18.dev may know more.
"""
import html
import re

from . import web

CODE = re.compile(r"(?!FC2|HEYZO|1PONDO|CARIB|10MUSUME|PACOPACOMAMA|TOKYO)[A-Z0-9]{2,9}-\d{3,5}")
SEARCH = "https://www.jav321.com/search"
PAUSE = 2.0
NOTHING = "AVが見つかりませんでした"
PAGE = re.compile(r'<h3>(?P<title>.*?)</h3>(?P<picture>.*?)<div class="col-md-9">(?P<fields>.*?)</div>', re.S)
FIELD = re.compile(r"<b>([^<]+)</b>\s*:(.*?)(?=<br>|$)", re.S)
PICTURE = re.compile(r'<img [^>]*src="(https?://(?:pics\.dmm\.co\.jp|www\.jav321\.com/images)/[^"]+)"')
NUMBER = re.compile(r"(?:[hn]_)?[0-9]*[a-z]+[0-9]+")
MGS = re.compile(r"[0-9]{3}[A-Z]+-[0-9]+")  # 300MIUM-852: the page leaves the three digits out, its address has them
SHORTER = {"人妻": "人妻・主婦", "寝取り・寝取られ": "寝取り・寝取られ・NTR"}  # MGS writes these two tags of FANZA shorter
LEAST_NAME = 3  # amateurs go by two characters, an age and a job


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def _links(field: str, kind: str) -> list[str]:
    return list(dict.fromkeys(filter(None, map(_text, re.findall(rf'<a href="/{kind}/[^"]*"[^>]*>(.*?)</a>', field, re.S)))))


def _key(code: str) -> str:
    return re.sub(r"(?<![0-9])0+(?=[0-9]+$)", "", re.sub(r"^[0-9]{3}(?=[A-Z])|-", "", code.upper()))


def parse(body: str) -> dict | None:
    """What the page of one film says; None when it is no such page. Its lower part lists other films and is not looked at."""
    page = PAGE.search(body)
    title = _text(re.sub(r"<small>.*?</small>", "", page["title"], flags=re.S)) if page else ""
    if not title:
        return None
    fields = {name.strip(): value for name, value in FIELD.findall(page["fields"])}
    shown = PICTURE.search(page["picture"])
    picture = re.sub(r"ps\.jpg$", "pl.jpg", shown[1].replace("http://", "https://").replace("/pb_p_", "/pb_e_")) if shown else ""
    day, actors, minutes = _text(fields.get("配信開始日", "")), fields.get("出演者", ""), re.search(r"\d+", _text(fields.get("収録時間", "")))
    cast = _links(actors, "star") or [n for n in map(_text, actors.split("&nbsp;")) if len(n) >= LEAST_NAME and not re.search(r"[\d\s]", n)]
    return {
        "code": _text(fields.get("品番", "")).upper(), "title": title, "cast": [{"name": name} for name in dict.fromkeys(cast)],
        "release": day if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) else "", "runtime": int(minutes[0]) if minutes else 0,
        "genres": [SHORTER.get(g, g) for g in _links(fields.get("ジャンル", ""), "genre")],
        "thumb": picture, "cover": picture if picture.endswith("pl.jpg") or "/pb_e_" in picture else "",
    }


def look_up(code: str) -> dict | None:
    status, body, address = web.ask(SEARCH, pause=PAUSE, form={"sn": code})
    place = address.partition("/video/")[2]
    if not place:
        if status == 200 and NOTHING in body:
            return None
        raise web.Silent("jav321: a page we do not know")
    found = parse(body) or {}
    if (found and _key(found["code"]) != _key(code)) or (MGS.fullmatch(code) and place != code.lower()):
        return None  # another film
    number = place if NUMBER.fullmatch(place) else ""
    if not found and not number:
        return None
    return {**{k: v for k, v in found.items() if k != "code"}, "url": f"https://www.jav321.com/video/{place}", "number": number}
