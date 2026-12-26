"""Makes a made-up library to look at the page with: python tests/demo.py <new folder> [number of films]

Films, codes, titles and names are invented; the covers are painted here. Most films are holes in the disk (a size, no content). With ffmpeg on the
computer some of them can be played: a test picture without sound.
"""
import colorsys
import os
import random
import shutil
import struct
import subprocess
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path

from holes import hole

WIDTH, HEIGHT = 800, 538
SPINE = (379 / WIDTH, 421 / WIDTH)
LABELS = ("AAX", "BLUE", "CORAL", "DUNE", "EMBER", "FJORD", "GROVE", "HARBOR")
PLACES = ("海邊", "山間", "車站", "圖書館", "屋頂", "溫室", "河堤", "舊書店", "燈塔", "市場")
THINGS = ("午後", "約定", "來信", "雨天", "晚餐", "散步", "地圖", "唱片", "望遠鏡", "便當")
NAMES = ("青木はるか", "白石みなと", "森野こずえ", "水谷ひなた", "星川かえで", "花村しずく", "橘つむぎ", "小鳥遊りん")
TAGS = ("ドラマ", "コスプレ", "OL", "制服", "メガネ", "温泉", "旅行", "4K", "ハイビジョン")
MAKERS = ("北風映像", "南星社", "東雲フィルム")


def paint(seed: int) -> bytes:
    """A jacket: back, spine and front in colours of their own, with a few shapes."""
    dice = random.Random(seed)
    hue = dice.random()
    colours = [tuple(int(255 * v) for v in colorsys.hsv_to_rgb((hue + shift) % 1, s, v)) for shift, s, v in ((0, .35, .85), (.05, .6, .45), (.5, .45, .8))]
    discs = [(dice.uniform(.55, .98) * WIDTH, dice.uniform(.1, .9) * HEIGHT, dice.randint(20, 110),
              tuple(int(255 * v) for v in colorsys.hsv_to_rgb((hue + dice.random() * .3) % 1, .5, dice.uniform(.5, 1)))) for _ in range(6)]
    rows = []
    for y in range(HEIGHT):
        row = bytearray()
        row += bytes(colours[0]) * int(SPINE[0] * WIDTH) + bytes(colours[1]) * (int(SPINE[1] * WIDTH) - int(SPINE[0] * WIDTH))
        row += bytes(colours[2]) * (WIDTH - len(row) // 3)
        for cx, cy, r, colour in discs:
            half = r * r - (y - cy) ** 2
            if half > 0:
                a, b = max(int(SPINE[1] * WIDTH), int(cx - half ** .5)), min(WIDTH, int(cx + half ** .5))
                if b > a:
                    row[a * 3:b * 3] = bytes(colour) * (b - a)
        rows.append(b"\0" + bytes(row))
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b"")


def clip(path: Path, seconds: int) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=24:duration={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(path)], check=False)
    return r.returncode == 0


def nfo(code: str, title: str, dice: random.Random, day: date) -> str:
    cast = "".join(f"<actor><name>{n}</name></actor>" for n in dice.sample(NAMES, dice.choice((1, 1, 1, 2))))
    tags = "".join(f"<genre>{t}</genre>" for t in dice.sample(TAGS, 3))
    return (f'<?xml version="1.0" encoding="utf-8"?><movie><title>{code} {title}</title><num>{code}</num><premiered>{day}</premiered>'
            f"<runtime>{dice.randint(60, 180)}</runtime><studio>{dice.choice(MAKERS)}</studio>{tags}{cast}</movie>")


def stem_of(i: int, code: str, title: str, part: int) -> str:
    """Most names say only what counts, some are as they came, for the page 改名. part 0: a film in one file."""
    label, number = code.split("-")
    behind = f"-CD{part}" if part else ""
    if i % 23 == 9:
        return f"{code}_180_LR"  # a player for goggles reads that, so it stays
    if i % 23 == 14:
        return f"{code} {LABELS[(i + 3) % len(LABELS)]}-456{behind}"  # which of the two is it?
    return {1: f"[example.com]{code.lower()} {title}{behind}", 2: f"{label.lower()}{int(number):05d}hhb{part or ''}", 4: f"{code} {title} 中文字幕{behind}",
            6: f"example.com@{code}-UC 4K{behind}"}.get(i % 9, f"{code}{behind or ('-C' if i % 7 == 3 else '')}")


def make(root: Path, films: int) -> None:
    root.mkdir(parents=True)  # a new folder, so that nobody's files are touched
    small = root / "clip.mp4"
    playable = clip(small, 60)
    for i in range(films):
        dice = random.Random(i)
        code = f"{LABELS[i % len(LABELS)]}-{100 + i:03d}"
        folder = root / LABELS[i % len(LABELS)] / code
        folder.mkdir(parents=True)
        title = f"{dice.choice(PLACES)}的{dice.choice(THINGS)}"
        stems = [stem_of(i, code, title, part) for part in ((1, 2) if i % 11 == 5 else (0,))]
        for stem in stems:
            film = folder / f"{stem}{'.mkv' if i % 13 == 4 else '.mp4'}"
            if playable and i < 8 and film.suffix == ".mp4":
                shutil.copy(small, film)
                with film.open("r+b") as f:  # the scan leaves tiny files out; a box of nothing makes it big enough
                    f.seek(0, 2)
                    f.write(struct.pack(">I4s", 30 << 20, b"free"))
                    hole(f, f.tell() - 8 + (30 << 20))
            else:
                with film.open("wb") as f:
                    hole(f, dice.randint(1, 6) << 30)
            day = time.time() - 86400 * (i % 200 + 1)
            os.utime(film, (day, day))  # not written to just now
            if i % 3 == 0:
                film.with_name(f"{stem}.zh-TW.srt").write_text("1\n00:00:02,000 --> 00:00:06,000\n這是測試字幕\n\n2\n00:00:07,000 --> 00:00:12,000\n第二句\n", encoding="utf-8")
        beside = stems[0] if len(stems) == 1 else code
        if i % 9 != 8:
            (folder / f"{beside}.nfo").write_text(nfo(code, title, dice, date(2020, 1, 1) + timedelta(days=i * 37 % 2300)), encoding="utf-8")
        if i % 10 != 9:
            (folder / f"{beside}-fanart.png").write_bytes(paint(i))
    with (root / "holiday video.mp4").open("wb") as f:
        hole(f, 500 << 20)
    small.unlink(missing_ok=True)


if __name__ == "__main__":
    make(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 60)
