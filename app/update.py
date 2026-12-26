"""Manual downloads on the desktop. Never unpack, execute, or replace the running program."""
import hashlib
import http.client
import json
import re
import threading
import urllib.parse
import urllib.request

from . import config

PROJECT = "Cyanbog126/the-archive"
LATEST = f"https://api.github.com/repos/{PROJECT}/releases/latest"
MAX_ZIP = 100 << 20
_lock = threading.Lock()


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urllib.parse.urlsplit(newurl)
        if dest.scheme != "https" or dest.netloc != "release-assets.githubusercontent.com":
            raise ValueError("下載位置不符，已停止更新")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read(url: str, limit: int) -> bytes:
    client = urllib.request.build_opener(ReleaseRedirect())
    request = urllib.request.Request(url, headers={"User-Agent": "The-ArchiVe"})
    with client.open(request, timeout=30) as response:
        data = response.read(limit + 1)
        if response.status != 200 or len(data) > limit:
            raise ValueError("下載大小或回應不符，已停止更新")
        return data


def _version(tag: str) -> tuple[int, ...]:
    if not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}-\d{1,6}", tag, re.ASCII):
        raise ValueError("看不懂這個版本號，已停止更新")
    return tuple(map(int, re.split("[.-]", tag)))


def _latest() -> tuple[str, dict]:
    try:
        release = json.loads(_read(LATEST, 1 << 20))
        if release.get("draft") or release.get("prerelease"):
            raise KeyError
        asset, = (a for a in release["assets"] if a["name"] == "the-archive.zip")
        return release["tag_name"], asset
    except (ValueError, AttributeError, KeyError, TypeError) as error:
        raise ValueError("無法確認 GitHub 的正式版本，請稍後再試") from error


def request(act: str, version: str = "") -> dict:
    if act not in ("check", "download"):
        raise ValueError("更新操作不正確")
    if not _lock.acquire(blocking=False):
        raise ValueError("正在查詢或下載，請稍候")
    try:
        tag, asset = _latest()
        newer = _version(tag) > _version(config.VERSION)
        if act == "check":
            return {"version": tag, "newer": newer}
        if not newer or tag != version:
            raise ValueError("版本已變動，請重新檢查更新")
        size, digest = asset.get("size"), asset.get("digest")
        if type(size) is not int or not 0 < size <= MAX_ZIP or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest or ""):
            raise ValueError("GitHub 沒有提供完整的檔案大小與 SHA-256，已停止下載")
        target = config.ROOT / f"the-archive-{tag}.zip"
        data = _read(f"https://github.com/{PROJECT}/releases/download/{tag}/the-archive.zip", size)
        if len(data) != size or "sha256:" + hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("檔案不完整或 SHA-256 不符，請繼續使用原版")
        with target.open("xb") as output:
            try:
                output.write(data)
                output.flush()
            except OSError:
                output.close()
                target.unlink(missing_ok=True)
                raise
        return {"version": tag, "path": str(target)}
    except FileExistsError as error:
        raise ValueError("程式資料夾已有同名檔案，請先確認並移開，舊檔未變更") from error
    except (OSError, http.client.HTTPException, TypeError) as error:
        raise ValueError("更新未完成，請檢查 GitHub 連線與程式資料夾的可用空間和寫入權限") from error
    finally:
        _lock.release()
