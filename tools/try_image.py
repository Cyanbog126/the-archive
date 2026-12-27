"""Set the image up the way docs/nas.md says, with our own compose.yaml, and use it: python3 tools/try_image.py <image>
Needs Docker and a free port 8770. Everything lies in a temporary folder and is removed. Fetches FFmpeg (about 55 MB) as the button in the settings does."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASSWORD, NAME, VIEWER = "only-for-trying", "the-archive", "0123abcd"
KEYS = {}  # what the log-in gave us


def ask(path: str, body: dict | None = None):
    request = urllib.request.Request("http://127.0.0.1:8770" + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Shelf": "1", "Content-Type": "application/json", **KEYS})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return answer.read(), answer.headers


def state(path: str) -> dict:
    return json.loads(ask(path)[0])


def until(what: str, done, seconds: float):
    limit = time.monotonic() + seconds
    while not (answer := done()):
        assert time.monotonic() < limit, f"{what}: not after {seconds} seconds"
        time.sleep(.5)
    print("ok", what, flush=True)
    return answer


def answers() -> bool:
    try:
        return "輸入管理密碼" in ask("/")[0].decode()
    except OSError:
        return False


def idle() -> dict | None:
    now = state("/api/status")
    return now if now["state"] == "idle" else None


def compose_for(image: str, films: Path) -> str:
    text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    for old, new in (("ghcr.io/cyanbog126/the-archive:latest", image), ('"1000:1000"', f'"{os.getuid()}:{os.getgid()}"'),
                     ('SHELF_PASSWORD: ""', f'SHELF_PASSWORD: "{PASSWORD}"'), ("- /volume1/影片:/media/影片:ro", f"- {films}:/media/影片:ro")):
        assert text.count(old) == 1, f"compose.yaml has changed: {old}"
        text = text.replace(old, new)
    return text


def use(films: Path, data: Path) -> None:
    until("it starts and asks for the password", answers, 60)
    try:
        ask("/api/status")
        raise AssertionError("it talks to strangers")
    except urllib.error.HTTPError as error:
        assert error.code == 401, error
    body, headers = ask("/api/login", {"password": PASSWORD})
    KEYS.update({"X-Shelf-Key": json.loads(body)["key"], "Cookie": headers["Set-Cookie"].partition(";")[0]})
    print("ok log in", flush=True)

    ask("/api/component", {"act": "fetch"})
    fetched = until("FFmpeg is fetched and runs here", lambda: (now := state("/api/component"))["busy"] == "" and now, 240)
    assert fetched["here"], fetched["said"]
    # 12 seconds in the kinds that most MKV have, made by that same FFmpeg
    subprocess.run(["docker", "exec", NAME, "/data/ffmpeg/ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24", "-f", "lavfi", "-i", "sine",
                    "-t", "12", "-c:v", "libopenh264", "-b:v", "18M", "-minrate", "18M", "-g", "48", "-pix_fmt", "yuv420p", "-c:a", "aac", "/data/made.mkv"], check=True)
    made = films / "RAIN-123.mkv"
    shutil.move(data / "made.mkv", made)
    with made.open("ab") as file:
        file.truncate(max(made.stat().st_size, 22 << 20))  # anything smaller is not taken for a film
    (films / "@Recycle").mkdir()
    shutil.copy(made, films / "@Recycle/RAIN-124.mkv")

    ask("/api/settings", {"folders": ["/media/影片"], "on": ["nfo"]})
    now = until("the scan ends", idle, 60)
    page = ask("/")[0].decode()
    assert now["films"] == 1 and not now["error"] and "RAIN-123" in page and "RAIN-124" not in page, now
    where = f"/stream/RAIN-123/1/{VIEWER}/"
    pieces = [line for line in ask(where + "list.m3u8")[0].decode().splitlines() if line.endswith(".m4s")]
    assert len(pieces) > 1 and ask(where + "front.mp4")[0][4:8] == b"ftyp"
    assert all(len(ask(where + piece)[0]) > 1000 for piece in pieces)
    print("ok an MKV plays,", len(pieces), "pieces", flush=True)


def main(image: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        films, data = home / "films", home / "data"
        films.mkdir(), data.mkdir()
        (home / "compose.yaml").write_text(compose_for(image, films), encoding="utf-8")
        compose = ["docker", "compose", "--project-directory", tmp, "-f", str(home / "compose.yaml")]
        subprocess.run([*compose, "up", "-d", "--pull", "never"], check=True)
        try:
            use(films, data)
            began = time.monotonic()
            subprocess.run([*compose, "stop"], check=True)
            assert time.monotonic() - began < 8, "it does not stop by itself"
            print("OK", image, os.uname().machine)
        except BaseException:
            subprocess.run([*compose, "logs"], check=False)
            raise
        finally:
            subprocess.run([*compose, "down"], check=False)


if __name__ == "__main__":
    main(sys.argv[1])
