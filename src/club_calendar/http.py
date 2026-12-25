"""Ortak HTTP oturumu: kendini tanıtan User-Agent, otomatik yeniden deneme, kibar bekleme."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from copy import deepcopy
from typing import Any, TypeVar

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import __version__

TIMEOUT = (10, 45)  # (bağlanma, okuma) saniye
REQUEST_PAUSE_SECONDS = 0.15  # kaynak sitelere art arda yüklenmemek için
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_RETRY_AFTER_SECONDS = 30
MAX_SESSION_RETRY_AFTER_SECONDS = 60
MAX_SHARED_RESPONSE_BYTES = 64 * 1024 * 1024
_T = TypeVar("_T")


class SourceError(RuntimeError):
    """Bir veri kaynağı yanıt vermedi ya da beklenmedik bir biçimde yanıt verdi."""


class _BoundedRetry(Retry):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._retry_after_budget = [MAX_SESSION_RETRY_AFTER_SECONDS]

    def new(self, **kwargs):
        retry = super().new(**kwargs)
        retry._retry_after_budget = self._retry_after_budget
        return retry

    def get_retry_after(self, response):
        delay = super().get_retry_after(response)
        return min(delay, MAX_RETRY_AFTER_SECONDS) if delay is not None else None

    def sleep_for_retry(self, response):
        delay = self.get_retry_after(response)
        if not delay:
            return False
        if delay > self._retry_after_budget[0]:
            raise SourceError("HTTP: yeniden deneme bekleme sınırı aşıldı")
        self._retry_after_budget[0] -= delay
        time.sleep(delay)
        return True


def user_agent() -> str:
    repository = os.environ.get("GITHUB_REPOSITORY")
    contact = f"; +https://github.com/{repository}" if repository else ""
    return f"club-calendar/{__version__} (fan-made match calendar, one run per day{contact})"


class SharedFetchSession(requests.Session):
    """Reuse successful, decoded responses during one group collection."""

    def __init__(self) -> None:
        super().__init__()
        self.responses: dict[tuple[str | None, str, str | None], Any] = {}
        self.response_bytes = 0
        self.requests_made = 0
        self.cache_hits = 0


def new_session(*, share_responses: bool = False) -> requests.Session:
    retry = _BoundedRetry(
        total=4,
        backoff_factor=2.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = SharedFetchSession() if share_responses else requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(
        {"User-Agent": user_agent(), "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5"}
    )
    return session


def _get(session: requests.Session, url: str, params: dict[str, Any], accept: str):
    time.sleep(REQUEST_PAUSE_SECONDS)
    try:
        response = session.get(url, params=params, timeout=TIMEOUT, headers={"Accept": accept}, stream=True)
        try:
            response.raise_for_status()
            chunks = []
            size = 0
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES:
                    raise SourceError(f"{url} yanıtı {MAX_RESPONSE_BYTES} bayt sınırını aştı")
                chunks.append(chunk)
            response._content = b"".join(chunks)
        finally:
            response.close()
    except requests.RequestException as exc:
        raise SourceError(f"{url} alınamadı: {exc}") from exc
    return response


def _read(
    session: requests.Session, url: str, params: dict[str, Any], accept: str,
    decode: Callable[[requests.Response], _T], encoding: str | None = None,
) -> _T:
    if not isinstance(session, SharedFetchSession):
        return decode(_get(session, url, params, accept))

    prepared_url = requests.Request("GET", url, params=params).prepare().url
    key = (prepared_url, accept, encoding)
    if key in session.responses:
        session.cache_hits += 1
        return deepcopy(session.responses[key])

    session.requests_made += 1
    response = _get(session, url, params, accept)
    value = decode(response)
    size = len(response.content)
    if session.response_bytes + size <= MAX_SHARED_RESPONSE_BYTES:
        session.responses[key] = deepcopy(value)
        session.response_bytes += size
    return value


def get_json(session: requests.Session, url: str, **params: Any) -> Any:
    def decode(response: requests.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise SourceError(f"{url} geçerli JSON döndürmedi") from exc

    return _read(session, url, params, "application/json", decode)


def get_html(session: requests.Session, url: str, *, encoding: str | None = None, **params: Any) -> str:
    def decode(response: requests.Response) -> str:
        if encoding:
            response.encoding = encoding
        return response.text

    return _read(session, url, params, "text/html,application/xhtml+xml", decode, encoding)
