"""The data of the page and the page itself: one file with everything in it, so it opens at once and needs nothing from anywhere but the pictures."""
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import copies, tags
from .config import NAME, says, server
from .people import name_keys, norm
from .scan import Film, Stray, rank

WEB = Path(__file__).resolve().parent / "web"
HEAD_JS = ("world.js", "comic-art.js", "comic.js", "disguise.js", "outing.js")  # have to run before the first picture is drawn
STYLES = ("base.css", "library.css", "shelf.css", "detail.css", "copies.css", "same.css", "edits.css", "her.css", "player.css", "analysis.css", "settings.css", "start.css", "links.css", "rename.css", "grow.css", "outing.css")
MAIN_JS = ("core.js", "catalog.js", "swipe.js", "playback.js", "watch.js", "player.js", "shelf.js", "library.js", "copies.js", "same.js", "edits.js", "alias.js", "detail.js", "jacket.js", "her.js",
           "overlays.js", "analysis-data.js", "analysis-charts.js", "analysis-events.js", "settings.js", "phones.js", "start.js", "help.js", "links.js", "rename.js", "grow.js", "nav.js", "main.js")
MANY_ACTRESSES = 5    # such a title is a compilation: it counts for none of them
MANY_MINUTES = 480
NOBODY = "extra:"


class _People:
    """One record per actress, however the sources write her name."""

    def __init__(self) -> None:
        self.records: dict[object, dict] = {}
        self.by_key: dict[str, object] = {}
        self.one: dict[object, dict] = {}  # her id -> the record of the name she is shown under, when the user said that several names are one woman

    def add(self, person: dict) -> None:
        if person.get("id") is not None and person["id"] not in self.records:
            self.records[person["id"]] = self._record(person["id"], person)
            if type(person["id"]) is not int:
                return  # a name the user typed for one film: the films of others are not hers
            for key in name_keys(person["name"]) | ({norm(person["romaji"])} if person.get("romaji") else set()):
                self.by_key.setdefault(key, person["id"])

    @staticmethod
    def _record(who: object, person: dict) -> dict:
        return {"id": who, "kanji": person["name"], "kana": person.get("kana", ""), "romaji": person.get("romaji", ""), "photo": person.get("photo", "")}

    def find(self, person: dict) -> dict:
        who = person.get("id") if person.get("id") in self.records else next((self.by_key[k] for k in sorted(name_keys(person["name"])) if k in self.by_key), None)
        if who is None:
            who = NOBODY + norm(person["name"])
            self.records.setdefault(who, self._record(who, person))
            for key in name_keys(person["name"]):
                self.by_key.setdefault(key, who)
        return self.one.get(who, self.records[who])

    def _of(self, person: dict) -> dict | None:
        """Her record. Without her number (a source is off, or there was none yet) her name has to mean one woman alone."""
        if person.get("id") in self.records:
            return self.records[person["id"]]
        keys = name_keys(person["name"])
        found = [r for r in self.records.values() if keys & name_keys(r["kanji"]) and not (type(r["id"]) is int and ("id" in person or person.get("many")))]
        exact = [r for r in found if norm(r["kanji"]) == norm(person["name"])]
        return found[0] if len(found) == 1 else exact[0] if len(exact) == 1 else self.records.get(NOBODY + norm(person["name"]))

    def join(self, groups: list[list[dict]]) -> None:
        """After everybody has been found once: a name may belong to a record that only comes with the last film."""
        women: list[list[tuple[dict, dict | None]]] = []
        for group in groups:  # two of them may turn out to be about one woman, when a source knows more than it did
            rows = [(p, self._of(p)) for p in group]
            same = [w for w in women if any(r is not None and r is mine for _, r in w for _, mine in rows)]
            women = [w for w in women if w not in same] + [[row for w in (*same, rows) for row in w]]
        for rows in women:
            if not any(r for _, r in rows):
                continue
            first, lead = rows[0]
            lead = lead or self.records.setdefault(first.get("id", NOBODY + norm(first["name"])), self._record(first.get("id", NOBODY + norm(first["name"])), first))
            also, seen = [], [lead]
            for person, other in rows[1:]:
                if any(other is r for r in seen):
                    continue
                name = {"name": person["name"], **({"id": person["id"]} if "id" in person else {})}
                if other:
                    seen.append(other)
                    self.one[other["id"]] = lead
                    for key in ("kana", "romaji", "photo"):
                        lead[key] = lead[key] or other[key]
                    name |= {key: other[key] for key in ("kana", "romaji") if other[key]}
                    if other["kanji"] != name["name"]:
                        name["now"] = other["kanji"]  # how the sources write her today
                    if type(other["id"]) is int:
                        name["number"] = other["id"]
                also.append(name)
            lead["also"] = also

def _title(code: str, d: dict, people: _People) -> dict:
    cast = list({a["id"]: a for a in map(people.find, d.get("cast") or [])}.values())
    many = len(cast) >= MANY_ACTRESSES or (d.get("runtime") or 0) >= MANY_MINUTES
    found = bool(d.get("title") or cast)
    kept = {key: d[key] for key in ("title_zh", "release", "runtime", "maker", "label", "series", "directors", "cover", "thumb", "gallery", "url", "own_tags") if d.get(key)}
    return {"code": code, "found": found, "title": d.get("title", ""), "actresses": cast, "genres": d.get("genres") or [],
            **kept, **({"compilation": True} if many else {})}


def _copies(film: Film, namesakes: int) -> dict:
    """What there is to compare when a film is here more than once. In an order that stays when another one is chosen."""
    if len(film.copies) < 2:
        return {}
    order = sorted(film.copies, key=lambda c: (rank(c), c.files[0].path), reverse=True)
    on = order.index(film.copies[0])
    rows = [{"files": [f.path for f in c.files], "bytes": c.bytes, "width": c.width, "height": c.height, "seconds": c.seconds, "codec": c.codec, "uncut": c.uncut, "made": c.made,
             "subs": "burned-in" if c.burned else "external" if any(c.subs) else "none"} for c in order]
    return {"others": len(order) - 1, "copies": {"rows": rows, "on": on, **copies.advice(order, on, namesakes)}}


def row(film: Film, at: int, same: dict | None = None) -> dict:
    """same: the films that have this code, when there are several (library.py)."""
    parts = film.copies[0].parts
    missing = [i for i in range(1, min(max(parts, default=0), 100)) if i not in parts]
    kind = "external" if any(film.subs) else "burned-in" if film.burned else "none"
    return {"code": film.code, "folder": str(Path(film.files[0].path).parent), "file": Path(film.files[0].path).name, "subtitle_type": kind, "date": film.added,
            **({"parts": list(parts), "missing": missing} if missing else {}),
            "seq": at, "bytes": film.bytes, **_copies(film, len(same["films"]) if same else 0), **({"same": same} if same else {})}


def _actresses(titles: list[dict]) -> list[dict]:
    codes, per_tag, records = defaultdict(list), defaultdict(Counter), {}
    for t in titles:
        for a in t["actresses"]:
            records[a["id"]] = a
            codes[a["id"]].append(t["code"])
            per_tag[a["id"]].update(g for g in t["genres"] if g in tags.TRAITS)
    order = list(tags.TRAITS)
    found = [{**a, "codes": codes[who], "person_tags": [tags.TRAITS[g] for g, n in sorted(per_tag[who].items(), key=lambda kv: (-kv[1], order.index(kv[0])))
                                                       if n / len(codes[who]) >= tags.TRAIT_SHARE]} for who, a in records.items()]
    return sorted(found, key=lambda a: (-len(a["codes"]), a["kanji"]))


def data(films: list[Film], details: dict[str, dict], strays: list[Stray], about: dict, groups: list[list[dict]] = ()) -> dict:
    """What the scripts of the page read (window D). about: what the settings page shows. groups: the names that are one woman (aliases.py)."""
    people = _People()
    for film in films:
        for person in details.get(film.code, {}).get("cast") or []:
            people.add(person)
    if groups:
        for film in films:
            for person in details.get(film.code, {}).get("cast") or []:
                people.find(person)
        people.join(groups)
    titles = [_title(film.code, details.get(film.code, {}), people) for film in films]
    single = [t for t in titles if not t.get("compilation")]
    page = {
        "stats": {"films": len(films), "found": sum(t["found"] for t in titles), "strays": len(strays)},
        "titles": single, "library": [row(film, at, details.get(film.code, {}).get("same")) for at, film in enumerate(films)][::-1],
        "library_meta": {t["code"]: t for t in titles if t.get("compilation")},
        "actresses": _actresses(single), "person_tag_labels": tags.TRAITS, "genre_zh": tags.chinese(), "genre_aliases": tags.aliases(),
        "strays": [{"path": s.file.path, "bytes": s.file.bytes, "guess": s.guess, **({"conflict": s.conflict} if s.conflict else {})} for s in strays], "about": about,
    }
    return {**page, "kanji_fold": tags.folds_of(page)}


def _known(shown: dict, more: list[dict], groups: list[list[dict]]) -> _People:
    people = _People()
    for person in [*({**a, "name": a["kanji"]} for a in shown["actresses"]), *more]:
        people.add(person)
    for person in more:
        people.find(person)
    people.join(groups)
    return people


def elsewhere(code: str, details: dict, shown: dict, groups: list[list[dict]] = ()) -> dict:
    """A film that is not in the library, written like those that are. shown: the data of the page, for the names of the actresses."""
    return _title(code, details, _known(shown, details.get("cast") or [], groups))


def names_of(person: dict, shown: dict, groups: list[list[dict]]) -> list[dict]:
    """Everybody the user said she is, herself first: {"name", "id"?} each."""
    her = _known(shown, [person], groups).find(person)
    if not her.get("also"):
        return [person]
    return [{"name": her["kanji"], **({"id": her["id"]} if type(her["id"]) is int else {})}, *({"name": b["name"], **({"id": n} if (n := b.get("number", b.get("id"))) else {})} for b in her["also"])]


def for_phone(shown: dict) -> dict:
    """The same without what a phone need not know: where the films lie, how their copies compare, what else has their code, the files nobody could name, the settings."""
    return {**shown, "stats": {**shown["stats"], "strays": 0}, "library": [{k: v for k, v in row.items() if k not in ("folder", "copies", "same")} for row in shown["library"]],
            "strays": [], "about": {"phone": True, **({"server": True} if shown["about"].get("server") else {})}}


def pairing() -> str:
    """What a phone sees that has not scanned the code."""
    html = (WEB / "pair.html").read_text(encoding="utf-8").replace("__NAME__", NAME)
    return says(html.replace("連不到電腦", "連不到 NAS") if server() else html)


def login() -> str:
    """What the owner sees before the password, when the program runs on a NAS."""
    return (WEB / "login.html").read_text(encoding="utf-8").replace("__NAME__", NAME)


def template() -> str:
    """template.html with the styles and scripts put in. Fails when one is missing or could end its element early."""
    html = (WEB / "template.html").read_text(encoding="utf-8")
    for marker, names in {"__HEAD_JS__": HEAD_JS, "__STYLES__": STYLES, "__MAIN_JS__": MAIN_JS}.items():
        parts = []
        for name in names:
            text = (WEB / name).read_text(encoding="utf-8")
            if not text.strip() or ("</style" if name.endswith(".css") else "</script") in text.lower():
                raise ValueError(f"cannot put {name} into the page")
            parts.append(text.rstrip("\n"))
        if html.count(marker) != 1:
            raise ValueError(f"template.html needs exactly one {marker}")
        html = html.replace(marker, "\n".join(parts))
    return html


def html(page: dict) -> str:
    """Every "<" of the data is written as \\u003c, so that no title can end the element it stands in."""
    return template().replace("__NAME__", NAME).replace("__DATA__", json.dumps(page, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))
