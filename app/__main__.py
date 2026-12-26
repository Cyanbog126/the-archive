"""python -m app [--port N] [--no-browser]"""
import argparse
import sys
import webbrowser

from . import config
from .desk import serve
from .downloads import Downloads
from .library import Library
from .phones import Door
from .watch import Watch


def main() -> int:
    parser = argparse.ArgumentParser(prog="app", description=config.NAME)
    parser.add_argument("--port", type=int, default=config.PORT, help="phones use the next one")
    parser.add_argument("--no-browser", action="store_true", help="do not open the page")
    wish = parser.parse_args()
    address = f"http://127.0.0.1:{wish.port}/"
    data = config.data_folder()
    data.mkdir(parents=True, exist_ok=True)
    library, watch = Library(data), Watch(data / "watch.json")
    downloads = Downloads(library)
    door = Door(library, watch, downloads, wish.port + 1)
    try:
        server = serve(library, watch, downloads, door, wish.port)
    except OSError as error:
        print(f"{address} 已經有人在用了（{error}）。這個程式可能已經開著。", file=sys.stderr)
        if not wish.no_browser:
            webbrowser.open(address)
        return 1
    if library.settings.folders:
        library.start()
    downloads.watch()  # something may have been under way when the program was closed
    if door.wanted:
        door.open()
    phones = door.error or ("手機可以連線。" if door.server else "")
    print(f"{config.NAME}：{address}\n這個視窗開著，網頁才能用；關掉視窗就會停。{phones}", flush=True)
    if not wish.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        door.streams.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
