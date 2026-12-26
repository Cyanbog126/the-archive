"""Several copies of one film: what each has that the others have not, and which one would do alone. It only advises; the program deletes nothing."""
from collections import Counter
from collections.abc import Callable, Sequence

from .names import LTX, RESTORED
from .scan import Copy

SAME_SECONDS = 90     # another logo in front, or another way of cutting off the end
SAME_PICTURE = .97    # 1920 x 1072 is 1080p too
SAME_BYTES = .9       # with the same codec: less of a difference nobody sees
MOST_REASONS = 3
SHORT = .9            # less than this of the longest: something may be missing
NEW_CODECS = frozenset(("H.265", "AV1", "VP9"))  # they need less room for the same picture, about half of it


def _pixels(copy: Copy) -> int:
    return copy.width * copy.height


def _room(one: Copy, other: Copy) -> float:
    """How large `one` has to be, as a share of `other`, so that its picture is surely as good. Between codecs that is a guess, so it stays on the safe side."""
    if one.codec == other.codec:
        return SAME_BYTES
    return 2.0 if other.codec in NEW_CODECS and one.codec not in NEW_CODECS else 1.0


def as_good(one: Copy, other: Copy) -> bool:
    """Whether nothing is lost when only `one` stays, as far as anybody can tell. What is not known speaks against it."""
    if one.plays < other.plays or one.chinese < other.chinese or one.uncut != other.uncut or one.made != other.made:
        return False
    if len(one.files) != len(other.files) or abs(one.seconds - other.seconds) > SAME_SECONDS:
        return False
    for mine, theirs in ((one.subs, other.subs), (one.ja_subs, other.ja_subs)):
        if any(path and (i >= len(mine) or not mine[i]) for i, path in enumerate(theirs)):
            return False
    if not (_pixels(one) and _pixels(other) and one.seconds and other.seconds):
        return False
    return _pixels(one) >= SAME_PICTURE * _pixels(other) and one.bytes >= _room(one, other) * other.bytes


HAS: tuple[tuple[str, Callable[[Copy], bool]], ...] = (("瀏覽器可以播", lambda c: c.plays), ("有中文字幕", lambda c: c.chinese), ("是無碼版", lambda c: c.uncut and not c.made), ("是 LTX 版", lambda c: c.made == LTX),
                                                        ("是還原過的", lambda c: c.made == RESTORED))
MORE: tuple[tuple[str, Callable[[Copy], float], Callable[[float], float]], ...] = (  # (words, how much, from where on it counts as much as the most)
    ("畫面比較清楚", _pixels, lambda most: SAME_PICTURE * most), ("片長比較長", lambda c: c.seconds, lambda most: most - SAME_SECONDS), ("檔案比較大", lambda c: c.bytes, lambda most: SAME_BYTES * most))


def strengths(copies: Sequence[Copy]) -> list[list[str]]:
    """What each has that not all of them have."""
    rows = [(words, [has(c) for c in copies]) for words, has in HAS]
    for words, much, enough in MORE:
        found = [much(c) for c in copies]
        if all(found):  # not known of one: nobody can say who has more
            rows.append((words, [value >= enough(max(found)) for value in found]))
    return [[words for words, wins in rows if wins[i] and not all(wins)] for i in range(len(copies))]


def advice(copies: Sequence[Copy], on: int, namesakes: int = 0) -> dict:
    """on: the one that plays. namesakes: so many films have this code, so the files may not be the same film. -> {"keep": which one would do alone or None, "say": words for the user}. They are counted from 1 in the words, from 0 elsewhere."""
    if any(c.parts for c in copies):
        return {"keep": None, "say": "有版本缺段，請先核對檔案。"}
    if namesakes > 1:
        return {"keep": None, "say": f"這個番號有 {namesakes} 部不同的片，這幾個檔案可能不是同一部，刪之前先打開看。"}
    enough = [i for i, one in enumerate(copies) if all(as_good(one, other) for other in copies if other is not one)]
    strong = strengths(copies)
    if enough:
        keep = on if on in enough else enough[0]
        shared = Counter(words for mine in strong for words in mine)
        why = "、".join(sorted(strong[keep], key=shared.__getitem__)[:MOST_REASONS]) or "看不出差別"
        return {"keep": keep, "say": f"可先試播第 {keep + 1} 個，{why}。刪除前請自行核對內容。"}
    said = [f"第 {i + 1} 個{'、'.join(words)}" for i, words in enumerate(strong) if words]
    longest = max(c.seconds for c in copies)
    short = [f"第 {i + 1} 個短了 {round((longest - c.seconds) / 60)} 分鐘，可能不完整。" for i, c in enumerate(copies) if 0 < c.seconds < SHORT * longest]
    unknown = [str(i + 1) for i, c in enumerate(copies) if not (_pixels(c) and c.seconds)]
    parts = [f"各有長處：{'；'.join(said)}。" if said else "", *short, f"第 {'、'.join(unknown)} 個讀不出畫面大小或片長，要自己打開看。" if unknown else ""]
    return {"keep": None, "say": "".join(parts) or "看不出哪一個比較好。"}
