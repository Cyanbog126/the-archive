"""Where the details of a film come from. Each source answers in the form of app/titles.py.

look_up(code) returns the details, or None when the source does not know the film; it raises web.Silent when it could not say. A new source needs an
entry in ALL and a line in `asked` below; robots.txt of a site has to allow the pages it reads.
"""
from collections.abc import Callable
from dataclasses import dataclass

from . import fc2, jav321, r18, web, weekly

__all__ = ["ALL", "BY_ID", "Source", "r18", "web", "weekly"]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    about: str
    online: bool = False       # asking it tells a web site the code
    on: bool = True            # for a newcomer
    look_up: Callable[[str], dict | None] | None = None  # none: it is about files, not codes (library.py)
    asked: Callable[[str], bool] = lambda code: True     # whether it could know a film with such a code


ALL = (
    Source("nfo", "影片旁邊的 NFO 和封面", "其他整理工具留下的檔案，有就直接用。"),
    Source("r18", "r18.dev 整包資料", "FANZA 作品的片名、女優、標籤、封面和劇照。每週一份，下載後在電腦裡查，不會送出番號。",
           look_up=r18.look_up, asked=lambda code: not code.startswith("FC2")),
    Source("jav321", "Jav321", "補 r18.dev 沒有的：MGS 素人片、剛出的新片。一部約 2 秒。",
           online=True, on=False, look_up=jav321.look_up, asked=lambda code: jav321.CODE.fullmatch(code) is not None),
    Source("fc2", "FC2 官方頁", "FC2 作品的片名、封面、賣家和標籤；已下架的查不到。一部約 3 秒。",
           online=True, on=False, look_up=fc2.look_up, asked=lambda code: code.startswith("FC2")),
)
BY_ID = {s.id: s for s in ALL}
