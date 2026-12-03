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

    monkeypatch.setattr(checker, "generate_all_usernames", lambda length: limited())
    monkeypatch.setattr(checker, "is_username_available",
                        lambda name: name == "user0")

    assert checker.find_shortest_available_username(
        max_length=1, workers=1, delay=0, max_requests=0) == "user0"
    assert consumed < 5000
