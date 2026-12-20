import base64
import os

from clipper.download import explain_error, ytdlp_extra_opts


def test_bot_block_is_explained():
    msg = explain_error(Exception("ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser"))
    assert "blocking this server" in msg and "YTDLP_COOKIES_B64" in msg


def test_other_reasons():
    assert "private" in explain_error(Exception("Private video. Sign in if you've been granted access"))
    assert "unavailable" in explain_error(Exception("Video unavailable"))
    assert "not supported" in explain_error(Exception("Unsupported URL: http://x"))
    assert "403" in explain_error(Exception("HTTP Error 403: Forbidden"))
    assert explain_error(Exception("weird")).startswith("Could not read that link")


def test_cookies_and_proxy_from_env(monkeypatch):
    monkeypatch.setenv("YTDLP_COOKIES_B64", base64.b64encode(b"# Netscape\n.youtube.com\tTRUE\t/\tTRUE\t0\tA\tB\n").decode())
    monkeypatch.setenv("YTDLP_PROXY", "http://p:1")
    opts = ytdlp_extra_opts()
    assert opts["proxy"] == "http://p:1" and open(opts["cookiefile"], "rb").read().startswith(b"# Netscape")
    os.unlink(opts["cookiefile"])
    monkeypatch.delenv("YTDLP_COOKIES_B64"); monkeypatch.delenv("YTDLP_PROXY")
    assert ytdlp_extra_opts() == {}
