"""Outbound requests to medical sources: allowlist, limits, cache, stale fallback."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.request import getproxies

import httpx
from sqlalchemy.orm import Session

from ...core import prefs
from ...core.config import get_settings
from ...core.errors import AppError
from ...core.models import ApiCache, MedicalSource, now

USER_AGENT = "Mozilla/5.0 (compatible; local patient-education reader)"
_lock = threading.Lock()
_recent: deque[float] = deque()
_LIMIT = 60  # per minute, below the documented NLM limit of 85


@dataclass(frozen=True)
class Fetched:
    text: str
    retrieved_at: str
    stale: bool = False


def _throttle() -> None:
    with _lock:
        t = time.monotonic()
        while _recent and t - _recent[0] > 60:
            _recent.popleft()
        if len(_recent) >= _LIMIT:
            raise AppError("rate_limited", "Too many lookups in a short time. Please wait a minute and try again.", 429)
        _recent.append(t)


def require_online(db: Session) -> None:
    if not prefs.load(db).online_sources:
        raise AppError("online_off", "Online medical sources are turned off in your privacy settings.", 409)


def http_get(url: str, params: dict[str, str]) -> httpx.Response:
    """GET over IPv4 first: where IPv6 is announced but does not work, each IPv6 address would cost a full time-out."""
    timeout, headers = get_settings().http_timeout_s, {"User-Agent": USER_AGENT}
    if not getproxies():  # a custom transport would bypass the system proxy
        try:
            with httpx.Client(transport=httpx.HTTPTransport(local_address="0.0.0.0"), timeout=timeout) as c:  # noqa: S104
                return c.get(url, params=params, headers=headers)
        except httpx.ConnectError:
            pass  # no IPv4 route: use whatever the system offers
    return httpx.get(url, params=params, timeout=timeout, headers=headers, follow_redirects=False)


def get_cached(db: Session, url: str, params: dict[str, str], cache_params: dict[str, str] | None = None) -> Fetched:
    """GET with a 24-hour cache. If the source is down, an older copy is returned and marked."""
    s = get_settings()
    key = hashlib.sha256(json.dumps([url, sorted((cache_params or params).items())]).encode()).hexdigest()
    row = db.get(ApiCache, key)
    if row and datetime.fromisoformat(row.fetched_at) > datetime.now(UTC) - timedelta(hours=s.cache_hours):
        return Fetched(row.body, row.fetched_at)
    require_online(db)
    try:
        _throttle()
        r = http_get(url, params)
        if r.status_code == 404:
            text = ""  # openFDA answers 404 for "no matches"
        elif r.status_code != 200 or len(r.content) > 6_000_000:
            raise AppError("source_error", "The medical information source gave an unexpected answer.", 502)
        else:
            text = r.text
    except (httpx.HTTPError, AppError) as e:
        if row:
            return Fetched(row.body, row.fetched_at, stale=True)
        if isinstance(e, AppError):
            raise
        raise AppError("source_unavailable", "The medical information source could not be reached. Check your internet connection. The dictionary and report tools still work.", 503) from None
    stamp = now()
    db.merge(ApiCache(key=key, body=text, fetched_at=stamp))
    db.commit()
    return Fetched(text, stamp)


def remember_source(db: Session, name: str, title: str, url: str, retrieved_at: str) -> None:
    if not prefs.load(db).keep_search_history:
        return
    row = db.query(MedicalSource).filter_by(url=url).one_or_none()
    if row:
        row.title, row.retrieved_at = title[:300], retrieved_at
    else:
        db.add(MedicalSource(name=name, title=title[:300], url=url[:600], retrieved_at=retrieved_at))
    db.commit()
