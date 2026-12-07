"""Ortak HTTP oturumu: kendini tanıtan User-Agent, otomatik yeniden deneme, kibar bekleme."""

from __future__ import annotations

import os
import time
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

TIMEOUT = (10, 45)  # (bağlanma, okuma) saniye
REQUEST_PAUSE_SECONDS = 0.15  # kaynak sitelere art arda yüklenmemek için
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_RETRY_AFTER_SECONDS = 30
MAX_SESSION_RETRY_AFTER_SECONDS = 60
MAX_REDIRECTS = 3
REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})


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


class _ProviderSession(requests.Session):
    def get_redirect_target(self, response):
        # Requests may otherwise buffer redirect bodies even with allow_redirects=False.
        return None


def _https_host(url: str) -> str:
    if any(ord(char) <= 32 or ord(char) == 127 for char in url):
        raise SourceError("HTTP: geçersiz kaynak adresi")
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username is not None
                or parts.password is not None or parts.port not in (None, 443)):
            raise SourceError("HTTP: yalnız standart HTTPS kaynakları kullanılabilir")
        return parts.hostname
    except ValueError as exc:
        raise SourceError("HTTP: geçersiz kaynak adresi") from exc


def user_agent() -> str:
    repository = os.environ.get("GITHUB_REPOSITORY")
    contact = f"; +https://github.com/{repository}" if repository else ""
    return f"club-calendar/1.0 (fan-made match calendar, one run per day{contact})"


def new_session() -> requests.Session:
    retry = _BoundedRetry(
        total=4,
        backoff_factor=2.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = _ProviderSession()
    session.mount("https://", adapter)
    session.adapters.pop("http://", None)
    session.headers.update(
        {"User-Agent": user_agent(), "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.5"}
    )
    return session


def _get(session: requests.Session, url: str, params: dict[str, Any], accept: str):
    host = _https_host(url)
    destination = url
    try:
        for hop in range(MAX_REDIRECTS + 1):
            time.sleep(REQUEST_PAUSE_SECONDS)
            response = session.get(
                destination, params=params if hop == 0 else {}, timeout=TIMEOUT,
                headers={"Accept": accept}, stream=True, allow_redirects=False,
            )
            try:
                if 300 <= response.status_code < 400:
                    location = response.headers.get("Location")
                    if (response.status_code not in REDIRECT_CODES or not location or hop == MAX_REDIRECTS
                            or any(ord(char) <= 32 or ord(char) == 127 for char in location)):
                        raise SourceError("HTTP: güvenli yönlendirme sınırı aşıldı veya hedef geçersiz")
                    destination = urljoin(response.url or destination, location)
                    if _https_host(destination) != host:
                        raise SourceError("HTTP: farklı bir kaynağa yönlendirme reddedildi")
                    continue
                response.raise_for_status()
                chunks = []
                size = 0
                for chunk in response.iter_content(chunk_size=65536):
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES:
                        raise SourceError(f"{url} yanıtı {MAX_RESPONSE_BYTES} bayt sınırını aştı")
                    chunks.append(chunk)
                response._content = b"".join(chunks)
                return response
            finally:
                response.close()
    except (requests.RequestException, ValueError) as exc:
        raise SourceError(f"{url} alınamadı: {exc}") from exc
    raise SourceError("HTTP: yönlendirme sınırı aşıldı")


def get_json(session: requests.Session, url: str, **params: Any) -> Any:
    response = _get(session, url, params, "application/json")
    try:
        return response.json()
    except ValueError as exc:
        raise SourceError(f"{url} geçerli JSON döndürmedi") from exc


def get_html(session: requests.Session, url: str, *, encoding: str | None = None, **params: Any) -> str:
    response = _get(session, url, params, "text/html,application/xhtml+xml")
    if encoding:
        response.encoding = encoding
    return response.text
