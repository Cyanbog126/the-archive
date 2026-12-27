"""FFmpeg, a program of its own that phones need for MKV (stream.py). It is not part of this one: it is fetched when the user presses, from the people who
build it for Windows and Linux, one certain build with a checksum written down here, and lies in data/ffmpeg. On a Mac or a Linux computer with a screen it is the one the user has."""
import hashlib
import http.client
import lzma
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from .config import server
from .files import WAITS

# The LGPL build (no x264, no x265: nothing here needs them) of the last day of a month: those stay for two years, the daily ones for two weeks.
SOURCE = "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/ffmpeg-n9.1-7-gb19b76de55-"


@dataclass(frozen=True)
class Build:
    name: str
    sha256: str
    size: int
    program: str = "ffmpeg"

    @property
    def source(self) -> str:
        return SOURCE + self.name


WINDOWS = Build("win64-lgpl-shared-9.1.zip", "6a8af335105d39a89a4314b03d913e5e2d37a54301ba3c88e9d4a02b04fdced7", 82_792_900, "ffmpeg.exe")
# For a NAS the one in a single file: it finds its libraries wherever it lies
LINUX = {"x86_64": Build("linux64-lgpl-9.1.tar.xz", "bf268ec74d429d326b1aabcce78012d463f383ada0a2d1c438f9343a753cb1d6", 58_722_972),
         "aarch64": Build("linuxarm64-lgpl-9.1.tar.xz", "73e935cda863b75a3b6d7ff9e4ce69c6a07620de345f6bca4d4a1052ae011f34", 50_407_252)}


def build() -> Build | None:
    """The one for this computer, None when it is not fetched there."""
    return WINDOWS if os.name == "nt" else LINUX.get(platform.machine()) if server() else None


HOSTS = frozenset(("github.com", "release-assets.githubusercontent.com"))
ROOM = 400 << 20  # the zip and what comes out of it, for a moment both
MOST_UNPACKED = 600 << 20
PIECE = 1 << 18
QUIET = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no black window of its own on Windows


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        to = urllib.parse.urlsplit(newurl)
        if to.scheme != "https" or to.netloc not in HOSTS:
            raise ValueError("下載位置不符，已停止下載")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Component:
    def __init__(self, data: Path) -> None:
        self.build = build()
        self.folder, self._new, self._zip = data / "ffmpeg", data / "ffmpeg.new", data / "ffmpeg.zip.part"
        self._lock = threading.Lock()
        self._busy, self._done, self._said = "", 0, ""

    def program(self) -> str:
        """Where it is, "" when it is not here."""
        if not self.build:
            return shutil.which("ffmpeg") or ""
        ours = self.folder / self.build.program
        return str(ours) if ours.is_file() else ""

    def state(self) -> dict:
        with self._lock:
            return {"here": bool(self.program()), "own": bool(self.build), "busy": self._busy, "done": self._done, "total": self.build.size if self.build else 0, "said": self._said}

    def fetch(self) -> None:
        if not self.build:
            raise ValueError("這種處理器沒有現成的播放元件" if server() else "這個按鈕在這裡不能用。請自己安裝 FFmpeg")
        with self._lock:
            if self._busy:
                raise ValueError("正在下載，請稍候")
            if self.program():
                return
            self._busy, self._done, self._said = "fetch", 0, ""
        threading.Thread(target=self._work, name="ffmpeg", daemon=True).start()

    def remove(self) -> None:
        """Whoever calls this has stopped the ones that run: Windows removes no program in use."""
        with self._lock:
            if self._busy:
                raise ValueError("正在下載，請稍候")
            self._said = ""
            _clear(self.folder)
            if self.folder.exists():
                raise ValueError("還有檔案在使用中，刪不掉。請關掉這個程式、重新打開後再試一次")

    def _work(self) -> None:
        said = ""
        try:
            self._fetch()
            with self._lock:
                self._busy = "unpack"
            self._unpack()
        except ValueError as error:
            said = str(error)
        except (OSError, http.client.HTTPException, zipfile.BadZipFile, tarfile.TarError, lzma.LZMAError, subprocess.SubprocessError) as error:
            print(f"[component] {error!r}", file=sys.stderr, flush=True)
            said = "沒有裝好，請檢查網路和硬碟空間，再按一次"
        finally:
            self._sweep()
            with self._lock:
                self._busy, self._said = "", said

    def _sweep(self) -> None:
        try:
            self._zip.unlink(missing_ok=True)
        except OSError as error:
            print(f"[component] {error!r}", file=sys.stderr, flush=True)
        _clear(self._new)

    def _fetch(self) -> None:
        self._zip.parent.mkdir(parents=True, exist_ok=True)
        self._sweep()  # the program may have been stopped in the middle of the last time
        if shutil.disk_usage(self._zip.parent).free < ROOM:
            raise ValueError("程式所在的硬碟空間不夠，需要約 400 MB")
        client, digest, done = urllib.request.build_opener(_Redirect()), hashlib.sha256(), 0
        request = urllib.request.Request(self.build.source, headers={"User-Agent": "The-ArchiVe"})
        with client.open(request, timeout=30) as answer, self._zip.open("wb") as out:
            while piece := answer.read(PIECE):
                done += len(piece)
                if done > self.build.size:
                    break
                digest.update(piece)
                out.write(piece)
                with self._lock:
                    self._done = done
        if done != self.build.size or digest.hexdigest() != self.build.sha256:
            raise ValueError("檔案不完整或 SHA-256 不符，沒有裝。請再按一次")

    def _unpack(self) -> None:
        _clear(self._new)
        self._new.mkdir(parents=True)
        with closing(_wanted(self._zip, self.build)) as wanted:
            room = MOST_UNPACKED
            for name, size, piece in wanted:
                room -= size
                if room < 0:
                    raise ValueError("檔案內容不符，沒有裝")
                with (self._new / name).open("wb") as out:
                    shutil.copyfileobj(piece, out)
        program = self._new / self.build.program
        if os.name != "nt" and program.is_file():
            program.chmod(0o755)
        try:
            subprocess.run([str(program), "-version"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET, timeout=60, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("下載好了，但這台 NAS 跑不動它，系統可能太舊" if server() else "下載好了，但 Windows 不讓它執行，可能被防毒軟體擋下來") from error
        _clear(self.folder)
        for wait in WAITS:  # a virus scanner may still be looking at it
            time.sleep(wait)
            try:
                return os.replace(self._new, self.folder)
            except PermissionError:
                if wait == WAITS[-1]:
                    raise


def _wanted(archive: Path, wanted: Build) -> Iterator[tuple[str, int, BinaryIO]]:
    """The program, its libraries and its licence: (name without folders, size, what is in it) each."""
    ends = (f"/bin/{wanted.program}", "/LICENSE.txt", ".dll")
    if wanted.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                if info.filename.endswith(ends) and info.filename.count("/") <= 2:
                    with z.open(info) as piece:
                        yield info.filename.rpartition("/")[2], info.file_size, piece
    else:
        with tarfile.open(archive, "r|xz") as t:
            for member in t:
                if member.isreg() and member.name.endswith(ends) and member.name.count("/") <= 2:
                    yield member.name.rpartition("/")[2], member.size, t.extractfile(member)


def _clear(folder: Path) -> None:
    for wait in WAITS:
        time.sleep(wait)
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
