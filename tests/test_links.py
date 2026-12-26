"""What is found in whatever somebody pastes."""
import base64

import pytest

from app import links

A, B, C = "0123456789abcdef0123456789abcdef01234567", "ab" * 20, "fedcba9876543210fedcba9876543210fedcba98"
E = "0f" * 16


def codes(text, known=None):
    return [(link.key, link.code) for link in links.found(text, known)]


def test_a_magnet_is_written_anew():
    [link] = links.found(f"magnet:?xt=urn:btih:{A.upper()}&dn=BLUE-069%20%E4%B8%AD%E6%96%87.mp4&tr=udp%3A%2F%2Ftracker.example%3A80%2Fannounce&tr=javascript%3Aalert(1)&evil=1#x")
    assert (link.key, link.name, link.code) == (A, "BLUE-069 中文.mp4", "BLUE-069")
    assert link.link == f"magnet:?xt=urn:btih:{A}&dn=BLUE-069%20%E4%B8%AD%E6%96%87.mp4&tr=udp%3A%2F%2Ftracker.example%3A80%2Fannounce"
    assert links.found(link.link) == [link]


@pytest.mark.parametrize("written", [f"magnet:?xt=urn:btih:{A}", f"MAGNET:?xt=urn:btih:{A.upper()}", f"magnet:?dn=x&amp;xt=urn:btih:{A}", f"magnet:?xt.1=urn:btih:{A}", f"「magnet:?xt=urn:btih:{A}」。", A, f"特徵碼:{A.upper()},",
                                     f'<a href="magnet:?xt=urn:btih:{A}&amp;dn=x">下載</a>', "magnet:?xt=urn:btih:" + base64.b32encode(bytes.fromhex(A)).decode()])
def test_the_same_torrent_however_it_is_written(written):
    assert [link.key for link in links.found(written)] == [A] and links.found(written)[0].link.startswith(f"magnet:?xt=urn:btih:{A}")


def test_newer_torrents_and_ed2k():
    new = "1220" + "ab" * 32
    assert links.found(f"magnet:?xt=urn:btmh:{new}")[0].link == f"magnet:?xt=urn:btmh:{new}"
    plain = f"ed2k://|file|DUNE-007 中文.mkv|123456|{E.upper()}|h=ABCDEFGHIJKLMNOPQRSTUVWXYZ234567|/"
    coded = f"ed2k://%7Cfile%7CDUNE-007%20%E4%B8%AD%E6%96%87.mkv%7C123456%7C{E}%7C/"
    for text in (plain, coded):
        [link] = links.found(f"看 {text} 這個")
        assert (link.key, link.code, link.link) == (E, "DUNE-007", f"ed2k://|file|DUNE-007%20%E4%B8%AD%E6%96%87.mkv|123456|{E}|/")


@pytest.mark.parametrize("text", ["", "沒有連結", "magnet:?xt=urn:btih:short", "magnet:?dn=ABC-123", "https://example.org/ABC-123.mp4", A + "0", "x" + A, "ed2k://|file|x|12|short|/", "magnet:?xt=urn:btih:" + "1" * 32])
def test_no_link(text):
    assert links.found(text) == []


def test_every_link_once_in_the_order_of_the_text():
    assert [key for key, _ in codes(f"{B}\nmagnet:?xt=urn:btih:{A} {C}\nmagnet:?xt=urn:btih:{B}&dn=CORAL-012")] == [B, A, C]
    assert len(links.found("\n".join(f"{n:040x}" for n in range(500)))) == links.MOST_LINKS


def test_the_text_beside_a_link_names_the_film():
    assert codes(f"BLUE-069 第一部 {A}\nCORAL-012：magnet:?xt=urn:btih:{B}\n{C}") == [(A, "BLUE-069"), (B, "CORAL-012"), (C, "")]  # a line with a link speaks for itself alone
    assert codes(f"[BLUE-069] 標題\n大小：5.2 GB\n日期：2026-01-02\n\nmagnet:?xt=urn:btih:{A}\n{B}") == [(A, "BLUE-069"), (B, "BLUE-069")]  # two versions under one heading
    assert codes("BLUE-069\n" + "\n" * links.NEAR_LINES + A) == [(A, "")]
    assert codes(f"BLUE-069\nmagnet:?xt=urn:btih:{A}&dn=CORAL-012.mp4") == [(A, "CORAL-012")]  # its own name comes first


def test_a_code_without_a_hyphen_counts_when_there_is_such_a_film():
    text = f"magnet:?xt=urn:btih:{A}&dn=blue069"
    assert codes(text) == [(A, "")] and codes(text, lambda code: code == "BLUE-069") == [(A, "BLUE-069")]
