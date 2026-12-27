"""What the page says and offers when the program runs on a NAS."""
import errno
import re

from app import rename
from test_first_start import data
from test_outing import needs_node, run_page


def look(js: str, shown: dict, key: str = "abc"):
    """key: what logging in has left in the browser"""
    return run_page(f"job = {{ state: 'idle', version: 1 }}; console.log(JSON.stringify({js}));", shown, {"shelf-key": key} if key else {})


def on_a_nas(films: int = 3) -> dict:
    page = data(films)
    page["about"]["server"] = True
    return page


@needs_node
def test_nothing_is_opened_on_a_screen_it_does_not_have():
    row = "{ code: 'A-1', file: 'A-1.avi', folder: '/media/x' }"
    look_at = f"[playButton({row}, 'x'), folderButton({row}, 'x'), playButton({{ code: 'A-1', file: 'A-1.mp4' }}, 'x')]"
    avi, folder, mp4 = look(look_at, on_a_nas())
    assert "瀏覽器播不了" in avi and "data-open-lib" not in avi and folder == "" and "data-play-lib" in mp4
    avi, folder, _ = look(look_at, data(3))
    assert "data-open-lib" in avi and "打開資料夾" in folder


@needs_node
def test_the_settings_and_the_help():
    settings, texts = look("[R.settings(), HELP.flatMap(([, topics]) => topics.map(([id, name, html]) => [id, name, html()]))]", on_a_nas())
    assert "data-logout" in settings and "SHELF_PASSWORD" in settings
    said = {topic: name + html for topic, name, html in texts}
    assert "undefined" not in "".join(said.values()) and not {"blue", "long-path"} & set(said) and {"nopass", "safe2", "shut", "update"} <= set(said)
    for topic, text in said.items():
        assert not re.search(r"start\.bat|黑色視窗|打開資料夾|這台電腦", text), topic
    assert "docker compose pull" in said["update"] and "8771" in said["scan"]
    settings, texts = look("[R.settings(), HELP.flatMap(([, topics]) => topics.map(([id]) => id))]", data(3))
    assert "data-logout" not in settings and {"blue", "long-path"} <= set(texts) and not {"nopass", "safe2"} & set(texts)


@needs_node
def test_the_code_for_a_phone_is_for_the_address_in_use():
    link = "{ address: '%s', away: %s, size: 21, path: '' }"
    links = f"{{ number: '123456', links: [{link % ('100.99.1.2:8771', 'true')}, {link % ('192.168.1.50:8771', 'false')}] }}"
    at = lambda html: re.search(r"http://([\d.:]+)", html)[1]  # noqa: E731
    nas, pc = look(f"phoneCodeHtml({links})", on_a_nas()), look(f"phoneCodeHtml({links})", data(3))
    assert at(nas) == "100.99.1.2:8771" and "Tailscale 要開著" in nas and "Windows" not in nas
    assert at(pc) == "192.168.1.50:8771"


def test_a_folder_that_is_only_for_reading(monkeypatch):
    move = rename.Move("/media", "a.mp4", "ABC-123.mp4", (0, 0))
    error = OSError(errno.EROFS, "Read-only file system")
    assert "唯讀" in rename._says(error, move) and "Docker" not in rename._says(error, move)
    monkeypatch.setenv("SHELF_SERVER", "1")
    assert ":ro" in rename._says(error, move)


@needs_node
def test_the_page_shows_its_key_and_a_phone_has_none():
    send = "(() => { const at = {}; for (const [k, v] of Object.entries(HEADERS)) at[k] = v; return at; })()"
    assert look(send, on_a_nas())["X-Shelf-Key"] == "abc" and "X-Shelf-Key" not in look(send, data(3))
    assert look("[location.gone || '']", on_a_nas(), "") == ["/login"] and look("[location.gone || '']", on_a_nas()) == look("[location.gone || '']", data(3), "") == [""]
    phone = data(3)
    phone["about"] = {"phone": True, "server": True}
    headers, links, words = look(f"[{send}, R.links ? (linksOn = false, R.links()) : '', DESK]", phone)
    assert "X-Shelf-Key" not in headers and words == "管理頁" and "電腦" not in links
