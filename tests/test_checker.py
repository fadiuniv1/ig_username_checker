import pytest
import requests

import ig_username_checker as checker


class _Response:
    def __init__(self, status_code):
        self.status_code = status_code


def test_404_is_available(monkeypatch):
    monkeypatch.setattr(checker.requests, "get",
                        lambda *a, **kw: _Response(404))
    assert checker.is_username_available("abc") is True


def test_200_is_taken(monkeypatch):
    monkeypatch.setattr(checker.requests, "get",
                        lambda *a, **kw: _Response(200))
    assert checker.is_username_available("abc") is False


def test_rate_limit_stops_the_search(monkeypatch):
    monkeypatch.setattr(checker.requests, "get",
                        lambda *a, **kw: _Response(429))
    with pytest.raises(checker.RateLimited):
        checker.is_username_available("abc")


def test_timeout_is_not_available(monkeypatch):
    def timeout(*args, **kwargs):
        raise requests.Timeout("too slow")
    monkeypatch.setattr(checker.requests, "get", timeout)
    assert checker.is_username_available("abc") is False


def test_request_cap_is_honoured(monkeypatch):
    calls = []

    def fake(username):
        calls.append(username)
        return False

    monkeypatch.setattr(checker, "is_username_available", fake)
    assert checker.find_shortest_available_username(
        max_length=2, workers=2, delay=0, max_requests=3) is None
    assert len(calls) == 6  # 3 usernames per length, two lengths


def test_first_available_is_returned(monkeypatch):
    def fake(username):
        return username == "ab"

    monkeypatch.setattr(checker, "is_username_available", fake)
    assert checker.find_shortest_available_username(
        max_length=2, workers=2, delay=0, max_requests=100) == "ab"


def test_unlimited_search_streams_candidates(monkeypatch):
    consumed = 0

    def limited():
        nonlocal consumed
        for i in range(5000):
            consumed += 1
            yield f"user{i}"

    monkeypatch.setattr(checker, "generate_all_usernames", lambda length, *a, **kw: limited())
    monkeypatch.setattr(checker, "is_username_available",
                        lambda name: name == "user0")

    assert checker.find_shortest_available_username(
        max_length=1, workers=1, delay=0, max_requests=0) == "user0"
    assert consumed < 5000


def test_prefix_suffix_are_applied(monkeypatch):
    from itertools import islice

    names = list(islice(checker.generate_all_usernames(1, "pre_", "_suf"), 2))
    assert names[0].startswith("pre_")
    assert names[0].endswith("_suf")

    def fake(username):
        return username == "pre_a_suf"

    monkeypatch.setattr(checker, "is_username_available", fake)
    found = checker.find_shortest_available_username(
        max_length=1, workers=1, delay=0, max_requests=100, prefix="pre_", suffix="_suf")
    assert found == "pre_a_suf"


def test_too_long_affixes_are_rejected():
    with pytest.raises(ValueError, match="30-character"):
        checker.validate_affixes("x" * 25, "y" * 10, 4)
    with pytest.raises(ValueError, match="30-character"):
        checker.find_shortest_available_username(
            max_length=4, workers=1, delay=0, max_requests=1, prefix="x" * 28)


def test_parser_prefix_suffix_defaults():
    args = checker.build_parser().parse_args([])
    assert args.prefix is None and args.suffix is None
    args = checker.build_parser().parse_args(["--prefix", "ab", "--suffix", "cd"])
    assert (args.prefix, args.suffix) == ("ab", "cd")


def test_delay_only_between_lengths(monkeypatch):
    sleeps = []
    monkeypatch.setattr(checker.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(checker, "is_username_available", lambda name: False)
    assert checker.find_shortest_available_username(
        max_length=3, workers=1, delay=0.5, max_requests=1) is None
    assert sleeps == [0.5, 0.5]


def _fake_instagram(monkeypatch, respond):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            calls.append(self.path)
            username = self.path.strip("/").split("?")[0]
            status = respond(username)
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv("IG_USERNAME_CHECKER_BASE_URL", f"http://127.0.0.1:{port}/{{}}/")
    return server, calls


def test_fake_server_available_name(monkeypatch):
    server, calls = _fake_instagram(monkeypatch, lambda name: 404 if name == "a" else 200)
    try:
        found = checker.find_shortest_available_username(max_length=1, workers=1, delay=0, max_requests=100)
    finally:
        server.shutdown()
    assert found == "a"
    assert calls  # real requests were made


def test_fake_server_all_taken(monkeypatch):
    server, _calls = _fake_instagram(monkeypatch, lambda name: 200)
    try:
        assert checker.find_shortest_available_username(max_length=1, workers=1, delay=0, max_requests=100) is None
    finally:
        server.shutdown()


def test_cli_subprocess_against_fake_server(monkeypatch):
    import os
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parent.parent / "ig_username_checker.py"
    server, _calls = _fake_instagram(monkeypatch, lambda name: 404 if name == "a" else 200)
    try:
        env = dict(os.environ)
        port = server.server_address[1]
        env["IG_USERNAME_CHECKER_BASE_URL"] = f"http://127.0.0.1:{port}/{{}}/"
        proc = subprocess.run(
            [sys.executable, str(script), "--max-length", "1", "--workers", "1",
             "--delay", "0", "--max-requests", "100"],
            capture_output=True, text=True, timeout=60, env=env, check=False,
        )
    finally:
        server.shutdown()
    assert proc.returncode == 0, proc.stderr
    assert "Available username found: a" in proc.stderr


def test_fake_server_rate_limit_stops(monkeypatch):
    server, calls = _fake_instagram(monkeypatch, lambda name: 429)
    try:
        assert checker.find_shortest_available_username(max_length=1, workers=1, delay=0, max_requests=100) is None
    finally:
        server.shutdown()
    assert len(calls) < 36  # stopped early, did not exhaust the length
