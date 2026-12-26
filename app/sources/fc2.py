"""FC2's own page of a title (https://adult.contents.fc2.com/article/<number>/, which its robots.txt allows): title, picture, seller and the seller's tags.
Those tags are free words, no categories of FANZA, so they stay apart (own_tags)."""
import html
import re

from . import web

PAGE = "https://adult.contents.fc2.com/article/{}/"
PAUSE = 3.0
MOST_TAGS = 12
TITLE = re.compile(r"<title>(?:FC2-PPV-\d+\s*)?(.*?)\s*\|\s*FC2コンテンツマーケット</title>", re.S)
PICTURE = re.compile(r'<meta property="og:image" content="([^"]+)"')
TAG = re.compile(r'data-article-tag [^>]*data-tag="([^"]+)"')
SELLER = re.compile(r'<a href="https://adult\.contents\.fc2\.com/users/[^"]+"[^>]*>([^<]+)</a>')
GONE = "見つかりません"


def look_up(code: str) -> dict | None:
    address = PAGE.format(code.rpartition("-")[2])
    status, body, _ = web.ask(address, pause=PAUSE)
    title = TITLE.search(body)
    if status == 404 or title and GONE in title[1]:
        return None
    if not title:
        raise web.Silent("fc2: a page we do not know")
    picture, seller = PICTURE.search(body), SELLER.search(body)
    return {"title": html.unescape(title[1]).strip(), "thumb": html.unescape(picture[1]) if picture else "", "maker": html.unescape(seller[1]).strip() if seller else "",
            "own_tags": list(dict.fromkeys(map(html.unescape, TAG.findall(body))))[:MOST_TAGS], "url": address}
