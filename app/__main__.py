"""python -m app [--port N] [--no-browser]"""
import argparse
import os
import signal
import sys
import webbrowser

from . import config, remote
from .desk import serve
from .downloads import Downloads
from .library import Library
from .phones import Door
from .watch import Watch

CLOSE_SECONDS = 8  # Docker ends it after ten


def main() -> int:
    parser = argparse.ArgumentParser(prog="app", description=config.NAME)
    parser.add_argument("--port", type=int, default=config.PORT, help="phones use the next one")
    parser.add_argument("--no-browser", action="store_true", help="do not open the page")
    wish = parser.parse_args()
    address = f"http://127.0.0.1:{wish.port}/"
    if config.server():
        wish.no_browser = True
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # how Docker says that it is over
    data = config.data_folder()
    try:
        data.mkdir(parents=True, exist_ok=True)
        if config.server():  # better now than when he has typed the password
            (data / ".try").write_text("", encoding="utf-8")
            (data / ".try").unlink()
        gate = remote.Gate(data, os.environ.get("SHELF_PASSWORD", "")) if config.server() else None
    except ValueError as error:  # no password
        print(error, file=sys.stderr, flush=True)
        return 2
    except OSError as error:
        if not config.server():
            raise
        print(f"{data} 不能寫入（{error}）。請檢查 Docker 設定檔裡的 user，和 data 資料夾的權限。", file=sys.stderr, flush=True)
        return 2
    library, watch = Library(data), Watch(data / "watch.json")
    downloads = Downloads(library)
    door = Door(library, watch, downloads, wish.port + 1)
    try:
        server = remote.serve(library, watch, downloads, door, wish.port, gate) if gate else serve(library, watch, downloads, door, wish.port)
    except OSError as error:
        print(f"{f'連接埠 {wish.port}' if gate else address} 已經有人在用了（{error}）。這個程式可能已經開著。", file=sys.stderr)
        if not wish.no_browser:
            webbrowser.open(address)
        return 1
    if library.settings.folders:
        library.start()
    downloads.watch()  # something may have been under way when the program was closed
    if door.wanted:
        door.open()
    phones = door.error or ("手機可以連線。" if door.server else "")
    print(f"{config.NAME} {config.VERSION}：用瀏覽器打開 http://這台的 IP 位址:{wish.port}，輸入設定檔裡的密碼。{phones}" if gate else
          f"{config.NAME}：{address}\n這個視窗開著，網頁才能用；關掉視窗就會停。{phones}", flush=True)
    if not wish.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        door.streams.stop()
        library.close(CLOSE_SECONDS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
