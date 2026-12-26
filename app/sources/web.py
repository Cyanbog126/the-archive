"""Asks a web site, one question at a time and not too fast. curl does it (part of Windows 10 and later, and of macOS): some sites refuse Python's own client."""
import subprocess
import threading
import time
import urllib.parse

SECONDS = 20
_lock = threading.Lock()
_last: dict[str, float] = {}


class Silent(Exception):
    """No answer we can read: no network, the site refuses or shows something else. It says nothing about the film."""


def ask(url: str, *, pause: float, form: dict[str, str] | None = None) -> tuple[int, str, str]:
    """(http status, body, address it led to). At least `pause` seconds after the last question to the same host."""
    host = urllib.parse.urlsplit(url).hostname or ""
    fields = [part for key, value in (form or {}).items() for part in ("--form-string", f"{key}={value}")]
    with _lock:
        wait = _last.get(host, float("-inf")) + pause - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            r = subprocess.run(["curl", "-s", "-L", "--proto", "=https", "-m", str(SECONDS), *fields, "-w", "\n%{http_code} %{url_effective}", url],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SECONDS + 10, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Silent(f"{host}: {error}") from error
        finally:
            _last[host] = time.monotonic()
    if r.returncode:
        raise Silent(f"{host}: curl stopped ({r.returncode})")
    body, _, answer = r.stdout.rpartition("\n")
    status, _, address = answer.partition(" ")
    if status not in ("200", "404"):
        raise Silent(f"{host}: http {status or 'none'}")
    return int(status), body, address
