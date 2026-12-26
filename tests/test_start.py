"""python -m app, from the command line to the first answers."""
import json
import random
import socket
import threading

from app import __main__ as start
from app.desk import serve
from test_phones import scan
from test_server import asker


def two_free_ports() -> int:
    """-> the first of two that follow each other. Below the ports a system gives to outgoing connections: one of those could take the second at any time."""
    while True:
        port = random.randrange(20_000, 32_000)
        with socket.socket() as one, socket.socket() as two:
            try:
                one.bind(("127.0.0.1", port))
                two.bind(("127.0.0.1", port + 1))
                return port
            except OSError:
                continue


def run(monkeypatch, capsys, data, port: int, meanwhile) -> str:
    """Starts the program, does something, ends it. -> what stood in its window"""
    made = []
    monkeypatch.setenv("SHELF_DATA", str(data))
    monkeypatch.setattr("sys.argv", ["app", "--no-browser", "--port", str(port)])
    ready = threading.Event()
    monkeypatch.setattr(start, "serve", lambda *things: made.append((serve(*things), things[3])) or ready.set() or made[0][0])
    thread = threading.Thread(target=start.main)
    thread.start()
    assert ready.wait(5)
    try:
        meanwhile(asker(port))
    finally:
        server, door = made[0]
        if door.server:
            door.server.shutdown()
            door.server.server_close()
        server.shutdown()
        server.server_close()
        thread.join(5)
    return capsys.readouterr().out


def test_a_phone_comes_in_again_after_a_restart(monkeypatch, capsys, data):
    port, kept = two_free_ports(), {}

    def first(ask):
        assert json.loads(ask("GET", "/api/phones")[1])["on"] is False
        said = ask.post("/api/phones", {"act": "connect"})[1]
        assert said["links"][0]["address"] == f"127.0.0.1:{port + 1}"
        kept.update(scan(asker(port + 1), said["number"]))

    def second(ask):
        assert json.loads(ask("GET", "/api/phones")[1])["on"] is True
        assert asker(port + 1)("GET", "/api/watch", headers=kept)[0] == 200
        ask.post("/api/phones", {"act": "shut"})

    assert "手機可以連線" not in run(monkeypatch, capsys, data, port, first)
    assert "手機可以連線" in run(monkeypatch, capsys, data, port, second)
    assert "手機可以連線" not in run(monkeypatch, capsys, data, port, lambda ask: None)  # shut stays shut
