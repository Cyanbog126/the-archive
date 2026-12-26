"""Makes the zip for people who have no Python: python tools/pack.py <new folder>

It holds the program and the portable Python of python.org for Windows (64 bit), as it is there but for one line that says where the program is.
"""
import hashlib
import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION, SHA256 = "3.14.11", "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
SOURCE = f"https://www.python.org/ftp/python/{VERSION}/python-{VERSION}-embed-amd64.zip"
TAKEN = ("app", "docs", "LICENSE", "licenses", "README.md", "給AI看的說明.txt", "THIRD_PARTY.md", "start.bat")
FOLDER = "the-archive"
FIRST = "先看我.txt"  # beside the folder, so that it is seen before anything is unpacked


def python(to: Path) -> None:
    with urllib.request.urlopen(SOURCE, timeout=60) as answer:  # noqa: S310  a fixed address
        data = answer.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit(f"{SOURCE} is not the file it was")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(to)
    paths = next(to.glob("python*._pth"))  # this Python looks only where the file says, not in the folder it is started in
    paths.write_text(paths.read_text(encoding="ascii") + "\n..\n", encoding="ascii")


def program(to: Path) -> None:
    to.mkdir(parents=True)
    for name in TAKEN:
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, to / name, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        else:
            shutil.copy(ROOT / name, to / name)
    python(to / "python")


def pack(folder: Path, to: Path) -> None:
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "tools" / FIRST, FIRST)
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                z.write(file, file.relative_to(folder.parent))


if __name__ == "__main__":
    out = Path(sys.argv[1])
    program(out / FOLDER)
    pack(out / FOLDER, out / f"{FOLDER}.zip")
    archive = out / f"{FOLDER}.zip"
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive, digest)
