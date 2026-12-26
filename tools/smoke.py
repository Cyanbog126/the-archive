"""Run from inside an unpacked the-archive folder. Every file and listener is private to this check."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path


def main():
    root = Path.cwd().resolve()
    assert (root / "python/python.exe").is_file() and (root / "給AI看的說明.txt").is_file()
    if os.name == "nt":
        assert Path(sys.executable).resolve() == root / "python/python.exe"
    else:  # local check on a different OS
        sys.path.insert(0, str(root))
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        os.environ["SHELF_DATA"] = str(data)
        from app import config, desk, phones
        from app.downloads import Downloads
        from app.library import Library
        from app.watch import Watch
        assert config.ROOT == root
        phones.ADDRESS = "127.0.0.1"
        films = Path(tmp) / "films"
        films.mkdir()
        path = films / "RAIN-123.mp4"
        with path.open("wb") as file:
            file.truncate(22 << 20)
        (films / "RAIN-123.nfo").write_bytes(b"<movie><title>Paper Moon</title><num>RAIN-123</num></movie>")
        lib = Library(config.data_folder())
        watch = Watch(data / "watch.json")
        downloads = Downloads(lib)
        door = phones.Door(lib, watch, downloads, 0)
        with desk.serve(lib, watch, downloads, door, 0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

                def get(path, body=None):
                    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None,
                                                 headers={"X-Shelf": "1", "Content-Type": "application/json"})
                    with client.open(req, timeout=5) as response:
                        return response.read()

                get("/api/settings", {"folders": [str(films)], "on": ["nfo"]})
                limit = time.monotonic() + 15
                while (state := json.loads(get("/api/status")))["state"] != "idle":
                    assert time.monotonic() < limit, state
                    time.sleep(.05)
                assert not state["error"] and state["films"] == 1, state
                body = get("/")
                assert b"RAIN-123" in body and b"Paper Moon" in body
                assert path.stat().st_size == 22 << 20
                print("OK", config.VERSION, sys.version.split()[0], "one local film, NFO, HTTP")
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
