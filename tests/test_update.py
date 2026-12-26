import hashlib
import json

import pytest

from app import config, update


def release(blob=b"new package"):
    return {"tag_name": "2026.12.27-11", "assets": [{"name": "the-archive.zip", "size": len(blob),
            "digest": "sha256:" + hashlib.sha256(blob).hexdigest()}]}


def remote(monkeypatch, record, blob):
    urls = []

    def get(url, limit):
        urls.append(url)
        return json.dumps(record).encode() if url == update.LATEST else blob
    monkeypatch.setattr(update, "_read", get)
    return urls


def test_update_is_explicit_verified_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "VERSION", "2026.12.27-9")
    old = tmp_path / "start.bat"
    old.write_bytes(b"original")
    urls = remote(monkeypatch, release(), b"new package")
    assert update.request("check") == {"version": "2026.12.27-11", "newer": True}
    assert urls == [update.LATEST] and list(tmp_path.iterdir()) == [old]
    got = update.request("download", "2026.12.27-11")
    from pathlib import Path
    target = Path(got["path"])
    assert target.parent == tmp_path and target.read_bytes() == b"new package"
    assert urls[-1] == "https://github.com/Cyanbog126/the-archive/releases/download/2026.12.27-11/the-archive.zip"
    target.write_bytes(b"mine")
    with pytest.raises(ValueError):
        update.request("download", "2026.12.27-11")
    assert target.read_bytes() == b"mine" and old.read_bytes() == b"original"


@pytest.mark.parametrize("bad", ["tampered", "missing", "truncated", "old", "path", "changed", "malformed"])
def test_failure_leaves_the_folder_untouched(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "VERSION", "2026.12.26-7")
    row = release()
    if bad == "missing":
        del row["assets"][0]["digest"]
    if bad in ("old", "path", "changed"):
        row["tag_name"] = {"old": "2026.12.26-5", "path": "../foo", "changed": "2026.12.27-12"}[bad]
    urls = remote(monkeypatch, [] if bad == "malformed" else row, b"new packagE" if bad == "tampered" else b"short")
    with pytest.raises(ValueError):
        update.request("download", "2026.12.27-11" if bad == "changed" else row["tag_name"])
    assert not list(tmp_path.iterdir())
    if bad not in ("truncated", "tampered"):
        assert urls == [update.LATEST]


@pytest.mark.parametrize("url", ["http://github.com/a", "https://example.invalid/file", "https://release-assets.githubusercontent.com.evil.invalid/b", "https://github.com@other.invalid/"])
def test_redirects_never_leave_release_hosts(url):
    with pytest.raises(ValueError):
        update.ReleaseRedirect().redirect_request(None, None, 302, "", {}, url)
