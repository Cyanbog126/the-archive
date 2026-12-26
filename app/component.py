"""FFmpeg, a program of its own that phones need for MKV (stream.py). It is not part of this one: it is fetched when the user presses, from the people who
build it for Windows, one certain build with a checksum written down here, and lies in data/ffmpeg."""
import hashlib
import http.client
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from .files import WAITS

# The LGPL build (no x264, no x265: nothing here needs them) of the last day of a month: those stay for two years, the daily ones for two weeks.
BUILD = "autobuild-2026-11-30-12-45/ffmpeg-n9.1-7-gb19b76de55-win64-lgpl-shared-9.1.zip"
SOURCE = f"https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/{BUILD}"
SHA256, SIZE = "6a8af335105d39a89a4314b03d913e5e2d37a54301ba3c88e9d4a02b04fdced7", 82_792_900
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
        self.folder, self._new, self._zip = data / "ffmpeg", data / "ffmpeg.new", data / "ffmpeg.zip.part"
        self._lock = threading.Lock()
        self._busy, self._done, self._said = "", 0, ""

    def program(self) -> str:
        """Where it is, "" when it is not here. Elsewhere than on Windows it is the one the user has installed."""
        if os.name != "nt":
            return shutil.which("ffmpeg") or ""
        ours = self.folder / "ffmpeg.exe"
        return str(ours) if ours.is_file() else ""

    def state(self) -> dict:
        with self._lock:
            return {"here": bool(self.program()), "own": os.name == "nt", "busy": self._busy, "done": self._done, "total": SIZE, "said": self._said}

    def fetch(self) -> None:
        if os.name != "nt":
            raise ValueError("這個按鈕只有 Windows 版有。請自己安裝 FFmpeg")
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
        except (OSError, http.client.HTTPException, zipfile.BadZipFile, subprocess.SubprocessError) as error:
            print(f"[component] {error!r}", file=sys.stderr, flush=True)
            said = "沒有裝好，請檢查網路和硬碟空間，再按一次"
        finally:
            self._zip.unlink(missing_ok=True)
            _clear(self._new)
            with self._lock:
                self._busy, self._said = "", said

    def _fetch(self) -> None:
        self._zip.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self._zip.parent).free < ROOM:
            raise ValueError("程式所在的硬碟空間不夠，需要約 400 MB")
        client, digest, done = urllib.request.build_opener(_Redirect()), hashlib.sha256(), 0
        request = urllib.request.Request(SOURCE, headers={"User-Agent": "The-ArchiVe"})
        with client.open(request, timeout=30) as answer, self._zip.open("wb") as out:
            while piece := answer.read(PIECE):
                done += len(piece)
                if done > SIZE:
                    break
                digest.update(piece)
                out.write(piece)
                with self._lock:
                    self._done = done
        if done != SIZE or digest.hexdigest() != SHA256:
            raise ValueError("檔案不完整或 SHA-256 不符，沒有裝。請再按一次")

    def _unpack(self) -> None:
        _clear(self._new)
        self._new.mkdir(parents=True)
        with zipfile.ZipFile(self._zip) as z:
            wanted = [i for i in z.infolist() if i.filename.endswith(("/bin/ffmpeg.exe", ".dll", "/LICENSE.txt")) and i.filename.count("/") <= 2]
            if sum(i.file_size for i in wanted) > MOST_UNPACKED:
                raise ValueError("檔案內容不符，沒有裝")
            for info in wanted:
                with z.open(info) as piece, (self._new / info.filename.rpartition("/")[2]).open("wb") as out:
                    shutil.copyfileobj(piece, out)
        try:
            subprocess.run([str(self._new / "ffmpeg.exe"), "-version"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET, timeout=60, check=True)
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("下載好了，但 Windows 不讓它執行，可能被防毒軟體擋下來") from error
        _clear(self.folder)
        for wait in WAITS:  # a virus scanner may still be looking at it
            time.sleep(wait)
            try:
                return os.replace(self._new, self.folder)
            except PermissionError:
                if wait == WAITS[-1]:
                    raise


def _clear(folder: Path) -> None:
    for wait in WAITS:
        time.sleep(wait)
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
