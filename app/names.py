"""Reads the code of a film (ABC-123) out of the name of its file or folder, and says how a tidy name would look.

People name their files in many ways, so a name is read in steps, the surest kind first. `sure` is False where the shape alone
proves little ("ABC 123", "abc123"): such a code counts only when a source knows it, else the file waits for its owner to say.
"""
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import PurePath

SITES = "com|net|org|cc|la|tv|me|xyz|top|vip|club|info|biz|co|jp|cn|io|app|site|online|link|fun|pw|ws|to|us|uk|de|ru|in|gg|cam|one"
CLEANING = (  # in this order
    (re.compile(r"(?:\s*\(\d{1,3}\))+\s*$"), ""),  # ABC-123(1): a second copy, not part 1
    (re.compile(r"(?:https?|ftp)://\S+", re.I), " "),
    (re.compile(rf"[\[(【（][^\])】）]*(?:\.(?:{SITES})\b|www\.)[^\])】）]*[\])】）]", re.I), " "),
    (re.compile(rf"\b(?:[a-z0-9][a-z0-9-]{{0,61}}\.)+(?:{SITES})\b", re.I), " "),
    (re.compile(r"[@\[\]【】（）(){}]"), " "),
)
# In front of a number, but no label of a film
NO_LABEL = frozenset(
    "AVC HEVC AV1 AAC AC3 EAC3 DD DDP DTS FLAC MP3 HDR HDR10 WEB WEBRIP WEBDL BLURAY BDRIP DVDRIP HDTV FHD UHD QHD HD SD VR X264 X265 H264 H265 "
    "MP4 MKV AVI WMV MOV PART PT DISC DISK CD DVD VOL EP NO RAW UNCENSORED LEAK LEAKED SUB SUBS CHS CHT ENG JAV PPV XXX FPS BIT REMUX "
    "KB MB GB TB KBPS MBPS HZ KHZ PX DPI CH MIN SEC VIDEO MOVIE FILM CLIP IMG MVI DSC VID WIN SCREEN RECORD SCENE SEASON PAGE TOP ALL "
    "THE AND NEW OLD SITE COPY FINAL RTX GTX USB ISO COVID LTX".split())
MONTHS = frozenset("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())  # JUL-123 is a film, JUL-2024 a date

TYPED = re.compile(r"([A-Z][A-Z0-9]*)[-_ ]([A-Z][A-Z0-9]*)[-_ ]([0-9]{2,6})")  # two words in front of the number
KNOWN = (  # numberings of their own: they say who they are
    (re.compile(r"(?<![A-Za-z])FC2[\s_-]*(?:PPV)?[\s_-]*(\d{5,8})(?!\d)", re.I), "FC2-PPV-{0}"),
    (re.compile(r"(?<![A-Za-z])HEYZO[\s_-]*(?:HD)?[\s_-]*(\d{3,4})(?!\d)", re.I), "HEYZO-{0:0>4}"),
    (re.compile(r"(?<![A-Za-z0-9])1PON(?:DO)?[\s_-]*(\d{6})[\s_-](\d{3})(?!\d)", re.I), "1PONDO-{0}-{1}"),
    (re.compile(r"(?<![A-Za-z])CARIB(?:BEAN)?(?:COM)?PR[\s_-]*(\d{6})[\s_-](\d{3})(?!\d)", re.I), "CARIBPR-{0}-{1}"),
    (re.compile(r"(?<![A-Za-z])CARIB(?:BEAN)?(?:COM)?[\s_-]*(\d{6})[\s_-](\d{3})(?!\d)", re.I), "CARIB-{0}-{1}"),
    (re.compile(r"(?<![A-Za-z0-9])10MU(?:SUME)?[\s_-]*(\d{6})[\s_-](\d{2})(?!\d)", re.I), "10MUSUME-{0}-{1}"),
    (re.compile(r"(?<![A-Za-z])PACO(?:PACOMAMA)?[\s_-]*(\d{6})[\s_-](\d{3})(?!\d)", re.I), "PACOPACOMAMA-{0}-{1}"),
    (re.compile(r"(?<![A-Za-z0-9])3DSVR[\s_-]*(\d{4})(?!\d)", re.I), "3DSVR-{0}"),
    (re.compile(r"(?<![A-Za-z])TOKYO[\s_-]*HOT[\s_-]*(N|K|CZ|GEDO|SE)?[\s_-]*(\d{3,4})(?!\d)", re.I), "TOKYO-HOT-{0}{1:0>4}"),
)
BEHIND = (  # the same sites, named after the number: 010120-001-CARIB
    (re.compile(r"(?<!\d)(\d{6})[_-](\d{3})[\s_-]*CARIB(?:BEAN)?(?:COM)?PR(?![A-Za-z])", re.I), "CARIBPR-{0}-{1}"),
    (re.compile(r"(?<!\d)(\d{6})[_-](\d{3})[\s_-]*CARIB(?:BEAN)?(?:COM)?(?![A-Za-z])", re.I), "CARIB-{0}-{1}"),
    (re.compile(r"(?<!\d)(\d{6})[_-](\d{3})[\s_-]*1PON(?:DO)?(?![A-Za-z])", re.I), "1PONDO-{0}-{1}"),
    (re.compile(r"(?<!\d)(\d{6})[_-](\d{2})[\s_-]*10MU(?:SUME)?(?![A-Za-z])", re.I), "10MUSUME-{0}-{1}"),
    (re.compile(r"(?<!\d)(\d{6})[_-](\d{3})[\s_-]*PACO(?:PACOMAMA)?(?![A-Za-z])", re.I), "PACOPACOMAMA-{0}-{1}"),
)
NUMBER_ONLY = (  # no site at all: only the way of writing tells them apart
    (re.compile(r"(?<![\dA-Za-z_-])(\d{6})-(\d{3})(?![\d])"), "CARIB-{0}-{1}"),
    (re.compile(r"(?<![\dA-Za-z_-])(\d{6})_(\d{3})(?![\d])"), "1PONDO-{0}-{1}"),
    (re.compile(r"(?<![\dA-Za-z_-])(\d{6})_(\d{2})(?![\d])"), "10MUSUME-{0}-{1}"),
)
_END = r"(?!\d)(?!\s*[pi]\b)"  # not 1080p; \d also means full-width digits: a number is never cut in two
COMPOUND = re.compile(  # XXX-AV-22802. Not [XXX-AV] 1080p, 010120-001 (a number of Caribbeancom) or 2024 ABC-123: there it only says where the file is from
    r"(?<![A-Za-z0-9])XXX[-_ ]+AV[-_ ]+(?!(?:19|20)[0-9]{2}(?![0-9]).*(?<![A-Za-z])[A-Za-z]{2,6}[-_][0-9]{3,5}(?![0-9]))([0-9]{4,6})" + _END + r"(?!(?<=[0-9]{6})[-_][0-9]{3}(?![0-9pi]))", re.I)
SHAPES = (  # (pattern, sure)
    (re.compile(r"(?<![A-Za-z0-9])([0-9]{3}[A-Za-z]{2,6})[-_]([0-9]{3,5})" + _END, re.I), True),  # 300MIUM-852: the digits belong to the label
    (re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,6})-([0-9]{3,5})" + _END, re.I), True),
    (re.compile(r"(?<![A-Za-z0-9])(?!3DSVR|(?:1080|2160)p|[0-9]{2}fps)(?:[0-9]{1,2}|[0-9]{4,})([A-Za-z]{2,6})-([0-9]{3,5})" + _END, re.I), True),  # 0912ABC-123: a date in front; 9SONE-123: SONE-123 for renting
    (re.compile(r"(?<![A-Za-z0-9])([0-9]?[A-Za-z][A-Za-z0-9]{1,6})-([0-9]{3,5})" + _END, re.I), True),  # T28-567, 3DSVR-0123
    (re.compile(r"(?<![A-Za-z])([A-Za-z]{2,6})-([0-9]{2})" + _END, re.I), True),
    (re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,6})_([0-9]{3,5})" + _END, re.I), False),
    (re.compile(r"(?<![A-Za-z0-9])(?:[hn]_)?[0-9]{0,4}([A-Za-z]{2,6})(0[0-9]{4})" + _END, re.I), True),  # 118abp00123: how the shop numbers its files
    (re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,6})([0-9]{3,5})" + _END, re.I), False),
    (re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,6}) ([0-9]{3,5})" + _END, re.I), False),
)
PART = re.compile(r"^\s*[-_. ]?\s*(?:(?:cd|part|pt|disc|disk|第)[\s_-]*0?([1-9][0-9]?)(?![0-9])|0?([1-9][0-9]?)(?=$|[-_. ](?!\d)))", re.I)
PART_GAP = re.compile(r"^\s*[-_. ]|^\s*(?:cd|part|pt|disc|disk|第)", re.I)
MARK_BEFORE = re.compile(r"^(?:\s*[-_ ]?(?:U?C|U|CH|[48]K|LTX)(?=[-_. ]))+", re.I)  # ABC-123-C-2, ABC-123-LTX-C-2
PART_LATER = re.compile(r"(?<=[-_. ])(?:cd|disc|disk)[\s_-]?0?([1-9][0-9]?)(?=$|[-_. ])", re.I)  # ABC-123 title CD1. "part 2" may belong to the title there
PART_WORD = re.compile(r"(?:cd|part|pt|disc|disk|第)[\s_-]*0?([1-9][0-9]?)(?![0-9])", re.I)  # in a name without a code
PART_LAST = re.compile(r"[-_. ]0?([1-9])$")
LETTER = re.compile(r"^\s*[-_ ]?([A-H])(?=$|[-_. ])", re.I)
BURNED = re.compile(r"^\s*[-_ ]?(?:U?C|CH)(?![A-Za-z0-9])", re.I)  # ABC-123-C: Chinese subtitles are in the picture
BURNED_LAST = re.compile(r"[-_]U?C$", re.I)
BURNED_WORDS = re.compile(r"中文字幕|中字|字幕版")
UNCENSORED = re.compile(r"^\s*[-_ ]?UC?(?![A-Za-z0-9])", re.I)  # ABC-123-U, ABC-123-UC
# Words that say which copy of a film this is. They count when they stand alone: a title may speak of 流出 too
SIZE = re.compile(r"([48]k)(?:\d+fps)?", re.I)
UNCUT = re.compile(r"[a-z0-9]*((?:(?:無碼|无码|模型)?(?:破解|流出)|無碼|无码)版?)|(uncensored|leak(?:ed)?)", re.I)  # also with the name of a group in front
LTX, RESTORED = "LTX", "restored"  # the mosaic was filled in by a program: Jasna writes _restored behind the name, people write LTX (its better model) themselves
IS_LTX = re.compile(r"ltx(?![a-z])", re.I)  # LTX, LTX模型破解, LTX最新技术无码破解版
OWN_NUMBERS = ("FC2-PPV-", "HEYZO-", "1PONDO-", "CARIB-", "CARIBPR-", "10MUSUME-", "PACOPACOMAMA-", "TOKYO-HOT-")  # sites that number their films themselves; all of them are uncut
MOST_PARTS = 20  # FIX-180 60 fps is no part 60


@dataclass(frozen=True)
class Name:
    code: str
    sure: bool
    part: int = 0         # 0: says nothing about parts
    letter: str = ""      # A, B ... may be a part. The files beside it decide (scan.py)
    burned: bool = False  # Chinese subtitles in the picture
    tail: str = ""        # what stands behind the code besides the part: tells two versions of a film apart
    marks: tuple[str, ...] = ()  # which copy it is, in the words of the name: U, 4K, 流出 ...


def written(label: str, number: str) -> str:
    """ABC-7 -> ABC-007, abp00123 -> ABP-123. Four digits stay as they are written: SERO-0011 has its zeros for real."""
    digits = str(int(number)) if len(number) > 4 else number
    return f"{label.upper()}-{digits:0>3}"


def clean(text: str) -> str:
    for pattern, instead in CLEANING:
        text = pattern.sub(instead, text)
    return text.strip()


def _is_label(label: str, number: str) -> bool:
    label = label.upper()
    return label not in NO_LABEL and not (label in MONTHS and len(number) == 4 and number[:2] in ("19", "20"))


def _details(rest: str, whole: str, code: str) -> dict:
    begin = m.end() if (m := MARK_BEFORE.match(rest)) else 0
    behind, part = rest[begin:], 0
    found = (PART.match(behind) if PART_GAP.match(behind) else None) or PART_LATER.search(behind)
    if explicit := re.match(r"^[-_. ]*part[-_. ]*([A-H])(?=$|[-_. ])", behind, re.I):
        part = ord(explicit[1].upper()) - ord("A") + 1
        rest = rest[:begin] + behind[explicit.end():]
    elif found and (number := int(next(filter(None, found.groups())))) <= MOST_PARTS:
        part, rest = number, (rest[:begin] + behind[:found.start()]).rstrip("-_. ") + behind[found.end():]
    letter = "" if part else (m[1].upper() if (m := LETTER.match(behind) or LETTER.match(rest)) else "")  # ABC-123-C-A: the A
    return {"part": part, "letter": letter, "burned": bool(BURNED.match(rest) or BURNED_LAST.search(rest) or BURNED_WORDS.search(whole)),
            "tail": words(rest), "marks": _marks(rest, whole, code)}


def _marks(rest: str, whole: str, code: str) -> tuple[str, ...]:
    words = re.split(r"[\s_.-]+", whole)
    sizes = [m[1].upper() for word in words if (m := SIZE.fullmatch(word))]
    uncut = [] if code.startswith(OWN_NUMBERS) else [*(["U"] if UNCENSORED.match(rest) else []), *(m[1] or m[2] for word in words if (m := UNCUT.fullmatch(word)))]
    if any(IS_LTX.match(word) for word in words):
        uncut = [*(mark for mark in uncut if "破解" not in mark), LTX]  # it says that already
    elif RESTORED in (word.lower() for word in words):
        uncut.append(RESTORED)
    return tuple(dict.fromkeys([*uncut, *sizes]))


def words(text: str) -> str:
    """In small letters, one space between them."""
    return " ".join(re.split(r"[\s_.-]+", text.lower())).strip()


def tidy(name: Name, stem: str) -> str:
    """What the file would be called if its name said only what counts: ABC-123-UC-4K-CD1. A name that says no more than that stays, in whatever order."""
    who = ("U" if "U" in name.marks else "") + ("C" if name.burned else "")
    words = [name.code, *([who] if who else []), *(m for m in name.marks if m != "U"), *([f"CD{name.part}"] if name.part else [])]
    best = "-".join(words)
    return stem if stem.startswith(name.code) and sorted(stem.lower().split("-")) == sorted(best.lower().split("-")) else best


def readings(text: str) -> Iterator[Name]:
    """Every code the text may mean, the most likely first."""
    whole = clean(text)
    seen: set[str] = set()

    def name(code: str, sure: bool, end: int) -> Name | None:
        if code in seen:
            return None
        seen.add(code)
        return Name(code, sure, **_details(whole[end:], whole, code))

    for group, sure in ((KNOWN, True), (BEHIND, True)):
        for pattern, form in group:
            for m in pattern.finditer(whole):
                if found := name(form.format(*(g.upper() if g else "" for g in m.groups())), sure, m.end()):
                    yield found
    # Do not offer the AV suffix to a catalogue as a different, shorter code.
    ordinary = whole
    for m in COMPOUND.finditer(whole):
        if found := name("XXX-AV-" + m[1], True, m.end()):
            yield found
        ordinary = ordinary[:m.start()] + " " * len(m[0]) + ordinary[m.end():]
    for pattern, sure in SHAPES:
        for m in pattern.finditer(ordinary):
            if _is_label(m[1], m[2]) and (found := name(written(m[1], m[2]), sure, m.end())):
                yield found
    if m := re.fullmatch(r"[NK]\d{4}", whole, re.I):
        yield Name("TOKYO-HOT-" + whole.upper(), False)
    for pattern, form in NUMBER_ONLY:
        for m in pattern.finditer(whole):
            if found := name(form.format(*m.groups()), False, m.end()):
                yield found


def read(text: str, known: Callable[[str], bool] | None = None) -> Name | None:
    """The code in the text. `known` says whether a source has a film under a code: it settles what the shape leaves open."""
    found = list(readings(text))
    if known and not re.fullmatch(r"[NK]\d{4}", clean(text), re.I):
        for one in found:
            if known(one.code):
                return replace(one, sure=True)
    return found[0] if found else None


def typed(code: str) -> str:
    """A code somebody typed, the way it is written here; "" when it is none.
    ABC-DE-123 stays whole: in the name of a file the first word may be anything, here it was meant."""
    whole = TYPED.fullmatch(code.strip().upper())
    if whole and len(whole[0]) <= 40 and (whole[1] == "XXX" or whole[1] not in NO_LABEL) and not any(pattern.search(code) for pattern, _ in KNOWN):
        return "-".join(whole.groups())
    found = read(code)
    if found:
        return found.code
    plain = re.sub(r"\s+", "-", code.strip().upper())
    return plain if re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)+", plain) and len(plain) <= 40 and re.search(r"\d", plain) else ""


def noted(text: str) -> Name | None:
    """The code an NFO gives. There too both words in front of the number are meant."""
    found = read(text)
    return replace(found, code=typed(text)) if found and TYPED.fullmatch(text.strip().upper()) else found


def named(code: str, path: PurePath, *, last: bool = True) -> Name:
    """The file has this code, whatever its name says; the name still tells which part it is. last: also by a mere number at its end."""
    own = read(path.stem)
    if own:
        return replace(own, code=code, sure=True)
    whole = clean(path.stem)
    last = last and whole.upper() != code
    found = PART_WORD.search(whole) or (PART_LAST.search(whole) if last else None)
    rest = whole[:found.start()] + whole[found.end():] if found else whole
    return Name(code, True, part=int(found[1]) if found else 0, burned=bool(BURNED_WORDS.search(whole)), tail=words(rest), marks=_marks("", whole, code))


def _both(one: Name, other: Name) -> tuple[str, ...]:
    return tuple({mark.lower(): mark for mark in (*other.marks, *one.marks)}.values())


def read_path(path: PurePath, known: Callable[[str], bool] | None = None, depth: int = 2) -> Name | None:
    """The code of a film file: from its own name, else from the folders it lies in. A sure one further up beats a guess."""
    own = read(path.stem, known)
    for folder in list(path.parents)[:depth]:
        above = read(folder.name, known) if folder.name else None
        if not above or not above.sure or (own and own.sure and own.code != above.code):
            continue
        if own and own.code == above.code:  # ABC-123-C/ABC-123.mp4: the folder may say more
            return replace(own, sure=True, burned=own.burned or above.burned, marks=_both(own, above))
        file = clean(path.stem)  # ABC-123/cd1.mp4
        inside = replace(above, **_details(" " + file, file, above.code))
        return replace(inside, burned=above.burned or bool(BURNED_WORDS.search(file)), marks=_both(inside, above))
    return own
