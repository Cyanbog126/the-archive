"""The folders of the computer, for choosing one, and opening one of them on the desk."""
import os
import string
import subprocess
import sys
import threading
from pathlib import Path

from .config import ROOT, no_right, server
from .diskpaths import disk_path

HIDDEN = frozenset(("$recycle.bin", "system volume information", "$windows.~bt", "windows", "programdata", "recovery"))
USUAL = ("Videos", "Downloads", "Desktop")  # where people keep films, in the folder of the user
HIDDEN_ON_NAS = frozenset(("@eadir", "#recycle", "@recycle", "#snapshot", "@recently-snapshot", "lost+found", "$recycle.bin", "system volume information"))  # scan.py passes them by as well
MEDIA = Path("/media")  # where the container finds the folders of the NAS (compose.yaml)
_window = threading.Lock()  # one at a time


def _starts() -> list[Path]:
    if server():
        return [MEDIA]
    if os.name == "nt":
        drives = os.listdrives() if hasattr(os, "listdrives") else [f"{c}:\\" for c in string.ascii_uppercase if os.path.exists(f"{c}:\\")]
        return [*(p for p in (Path.home() / name for name in USUAL) if p.is_dir()), *(Path(d) for d in drives)]
    disks = [p for p in (Path("/Volumes"), Path("/media"), Path("/mnt")) if p.is_dir()]
    return [Path.home(), *(d for p in disks for d in sorted(p.iterdir()) if d.is_dir())]


def inside(at: str) -> dict:
    """{"at", "up", "folders": [{name, path}]}; without a place the disks. ValueError with words for the user."""
    if not at:
        return {"at": "", "up": "", "folders": [{"name": str(p), "path": str(p)} for p in _starts()]}
    here, hidden, marks = (Path(os.path.normpath(at)), HIDDEN_ON_NAS, ".") if server() else (Path(at), HIDDEN, (".", "$"))
    if server() and not (here.is_relative_to(MEDIA) and Path(os.path.realpath(here)).is_relative_to(os.path.realpath(MEDIA))):
        raise ValueError(f"這裡看得到的只有 {MEDIA} 底下。別的資料夾要先寫進 Docker 設定檔")
    if not here.is_absolute():
        raise ValueError(f"找不到這個資料夾：{at}")
    try:
        with os.scandir(disk_path(here)) as entries:
            names = sorted((e.name for e in entries if not e.name.startswith(marks) and e.name.lower() not in hidden and _is_folder(e)), key=str.lower)
    except (FileNotFoundError, NotADirectoryError) as error:
        raise ValueError(f"找不到這個資料夾：{at}") from error
    except OSError as error:
        if server() and isinstance(error, PermissionError):
            raise ValueError(no_right(f" {at} ")) from error
        raise ValueError(f"打不開這個資料夾：{at}") from error
    return {"at": str(here), "up": "" if here.parent == here or server() and here == MEDIA else str(here.parent), "folders": [{"name": n, "path": str(here / n)} for n in names]}


def _is_folder(entry: os.DirEntry) -> bool:
    try:
        return entry.is_dir()
    except OSError:
        return False


def choose() -> dict:
    """Lets the user choose in the window of Windows. {"window": whether there was one, "path": "" when he closed it}. It takes as long as he does."""
    if os.name != "nt":
        return {"window": False, "path": ""}
    if not _window.acquire(blocking=False):
        raise ValueError("選資料夾的視窗已經開著了，先在那裡選好，或按取消")
    try:
        said = subprocess.run([sys.executable, "-m", "app.chooser"], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return {"window": said.returncode == 0, "path": said.stdout.decode("utf-8", "surrogatepass") if said.returncode == 0 else ""}
    except (OSError, UnicodeDecodeError):
        return {"window": False, "path": ""}
    finally:
        _window.release()


def show(path: Path, play: bool) -> None:
    """Opens the film with the player of the computer, or its folder with the film marked."""
    if os.name == "nt":
        if play:
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(f'explorer /select,"{path}"')  # it knows only this form; the path comes from the scan and Windows allows no " in it
    elif sys.platform == "darwin":
        subprocess.Popen(["open", *([] if play else ["-R"]), str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path if play else path.parent)])
