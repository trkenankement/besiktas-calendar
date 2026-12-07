import io

import pytest
import requests
from requests.adapters import BaseAdapter
from urllib3.response import HTTPResponse

from helpers import FakeSession
from club_calendar import http


@pytest.mark.parametrize("header,expected", [("1200", 30), ("5", 5), ("Wed, 21 Oct 2099 07:28:00 GMT", 30)])
def test_retry_after_is_bounded_and_short_delays_are_preserved(header, expected):
    retry = http.new_session().get_adapter("https://example.test").max_retries
    response = HTTPResponse(headers={"Retry-After": header})
    assert retry.get_retry_after(response) == expected


def test_retry_after_has_a_shared_session_budget(monkeypatch):
    slept = []
    monkeypatch.setattr(http.time, "sleep", slept.append)
    base = http.new_session().get_adapter("https://example.test").max_retries
    retry = base
    response = HTTPResponse(status=503, headers={"Retry-After": "1200"})
    for _ in range(2):
        retry = retry.increment(method="GET", url="https://example.test", response=response)
        assert retry.sleep_for_retry(response)
    assert slept == [30, 30]
    # A fresh request reuses the adapter's budget, rather than resetting it.
    fresh = base.new()
    with pytest.raises(http.SourceError, match="bekleme sınırı"):
        fresh.sleep_for_retry(response)


def test_response_limit_rejects_large_body_and_keeps_small_json(monkeypatch):
    monkeypatch.setattr(http, "MAX_RESPONSE_BYTES", 12)
    session = FakeSession(lambda url, params: {"ok": True})
    assert http.get_json(session, "https://example.test") == {"ok": True}

    with pytest.raises(http.SourceError, match="bayt sınırını aştı"):
        http.get_html(FakeSession(lambda url, params: "x" * 13), "https://example.test")


class _MockAdapter(BaseAdapter):
    def __init__(self, *replies):
        self.replies = iter(replies)
        self.requests = []
        self.redirect_bodies = []

    def send(self, request, **kwargs):
        self.requests.append(request.url)
        status, location = next(self.replies)
        response = requests.Response()
        response.status_code = status
        response.request = request
        response.url = request.url
        if location is not None:
            response.headers["Location"] = location
            raw = _UnreadableRedirect()
            self.redirect_bodies.append(raw)
        else:
            raw = io.BytesIO(b'{"ok": true}')
        response.raw = raw
        return response

    def close(self):
        pass


class _UnreadableRedirect(io.BytesIO):
    def read(self, *args, **kwargs):
        raise AssertionError("redirect body must not be read")


def _mock_session(*replies):
    session = http.new_session()
    adapter = _MockAdapter(*replies)
    session.mount("https://", adapter)
    return session, adapter


def test_same_origin_redirect_is_not_buffered_and_keeps_its_own_query(monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda _: None)
    session, adapter = _mock_session((302, "/fixture?round=2"), (200, None))
    assert http.get_json(session, "https://example.test/fixture", round=1) == {"ok": True}
    assert adapter.requests == [
        "https://example.test/fixture?round=1", "https://example.test/fixture?round=2",
    ]
    assert all(body.closed for body in adapter.redirect_bodies)


@pytest.mark.parametrize(
    "location", ["https://another.example/fixture", "http://example.test/fixture", "https://example.test:444/fixture"],
)
def test_redirects_only_follow_the_original_standard_https_host(monkeypatch, location):
    monkeypatch.setattr(http.time, "sleep", lambda _: None)
    session, adapter = _mock_session((302, location))
    with pytest.raises(http.SourceError):
        http.get_json(session, "https://example.test/fixture")
    assert adapter.requests == ["https://example.test/fixture"]
    assert all(body.closed for body in adapter.redirect_bodies)


def test_redirect_limit_stops_repeating_hops(monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda _: None)
    session, adapter = _mock_session(*([(302, "/fixture")] * (http.MAX_REDIRECTS + 1)))
    with pytest.raises(http.SourceError, match="yönlendirme sınırı"):
        http.get_json(session, "https://example.test/fixture")
    assert len(adapter.requests) == http.MAX_REDIRECTS + 1
    assert all(body.closed for body in adapter.redirect_bodies)


def test_plain_http_initial_url_is_rejected_before_transport():
    session, adapter = _mock_session()
    with pytest.raises(http.SourceError, match="standart HTTPS"):
        http.get_json(session, "http://example.test/fixture")
    assert not adapter.requests
