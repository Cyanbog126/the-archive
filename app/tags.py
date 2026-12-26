"""Tags. Every page counts and filters by the Japanese name FANZA uses; people read the Chinese one next to it (data/genres_zh.tsv)."""
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
# What says something about her and not about the theme of one title
TRAITS = {"巨乳": "巨乳", "超乳": "超乳", "美乳": "美乳", "貧乳・微乳": "貧乳", "スレンダー": "纖瘦", "ミニ系": "小隻馬", "長身": "高挑", "ぽっちゃり": "肉肉",
          "巨尻": "翹臀", "美脚": "美腿", "パイパン": "白虎", "色白": "白皙", "美少女": "美少女", "ギャル": "辣妹", "黒ギャル": "黑辣妹", "お姉さん": "姊姊系", "熟女": "熟女"}
TRAIT_SHARE = 0.4  # of the titles we have of her
# Formats and sales, no content
NO_CONTENT = frozenset((
    "サンプル動画", "単体作品", "ハイビジョン", "独占配信", "4K", "デジモ", "16時間以上作品", "ベスト・総集編", "アウトレット", "期間限定セール", "FANZA配信限定",
    "VR専用", "高画質VR", "8KVR", "ハイクオリティVR", "セット商品", "AI生成作品", "その他フェチ", "配信専用", "単品", "DVDくじクーポン対象", "スマホ推奨縦動画",
    "Blu-ray（ブルーレイ）", "特典付き・セット商品", "高画質", "復刻", "独占レンタル", "AV女優", "フルハイビジョン(FHD)", "DMM獨家", "DMM独家", "高畫質", "高画质"))
SALES = ("セール", "キャンペーン", "感謝祭", "OFF", "円", "クーポン", "企画祭り", "AV OPEN", "AVグランプリ", "（DOD）", "Blu-ray", "総集編", "セット商品")


def _rows(name: str) -> list[list[str]]:
    lines = (DATA / name).read_text(encoding="utf-8").splitlines()
    return [line.split("\t") for line in lines if line and not line.startswith("#")]


@lru_cache(maxsize=1)
def chinese() -> dict[str, str]:
    return {r[0]: r[1] for r in _rows("genres_zh.tsv")[1:] if len(r) > 1 and r[0] and r[1]}


@lru_cache(maxsize=1)
def aliases() -> dict[str, list[str]]:
    """Other words people search for, never shown."""
    found = {r[0]: [a for a in dict.fromkeys(r[2].split("|")) if a and a not in (r[0], r[1])] for r in _rows("genres_zh.tsv")[1:] if len(r) > 2}
    return {ja: words for ja, words in found.items() if words}


@lru_cache(maxsize=1)
def fold_groups() -> list[str]:
    """Characters that are the same one in Japanese, traditional and simplified Chinese."""
    return [r[0] for r in _rows("kanji_fold.txt")]


@lru_cache(maxsize=1)
def _first() -> dict[int, str]:
    return {ord(c): group[0] for group in fold_groups() for c in group[1:]}


def fold(text: str) -> str:
    return text.translate(_first()).lower()


@lru_cache(maxsize=1)
def _no_content() -> frozenset[str]:
    return frozenset(map(fold, NO_CONTENT))


def is_content(tag: str) -> bool:
    return bool(tag) and fold(tag) not in _no_content() and not any(word in tag for word in SALES)


@lru_cache(maxsize=1)
def _japanese() -> dict[str, str]:
    known = {fold(zh): ja for ja, zh in reversed(chinese().items())}
    return {**known, **{fold(ja): ja for ja in chinese()}}


def canonical(tag: str) -> str:
    """The tag as FANZA writes it, when we know a tag of an NFO in Chinese; else as it is."""
    return _japanese().get(fold(tag.strip()), tag.strip())


def folds_of(page: object) -> str:
    """The groups of characters that occur on the page, for its search box."""
    used: set[str] = set()

    def collect(value: object) -> None:
        if isinstance(value, str):
            used.update(c for c in value if c > "\x7f")
        elif isinstance(value, dict):
            for v in value.values():
                collect(v)
        elif isinstance(value, (list, tuple)):
            for v in value:
                collect(v)
    collect(page)
    return " ".join(group for group in fold_groups() if not used.isdisjoint(group))
