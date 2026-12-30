"""Restricted article import (protects against server-side request forgery)."""
from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from sqlalchemy.orm import Session

from ...core.errors import AppError
from ...core.models import now
from .http import USER_AGENT, _throttle, remember_source, require_online
from .medlineplus import blocks, plain

ALLOWED = {
    "medlineplus.gov": "MedlinePlus, National Library of Medicine",
    "www.cdc.gov": "U.S. Centers for Disease Control and Prevention",
    "www.nhlbi.nih.gov": "National Heart, Lung, and Blood Institute",
    "www.niddk.nih.gov": "National Institute of Diabetes and Digestive and Kidney Diseases",
    "www.nia.nih.gov": "National Institute on Aging",
}
MAX_BYTES = 2_000_000


def check_url(url: str) -> tuple[str, str, str]:
    """Return (host, path+query, public IP) or raise."""
    unsupported = AppError("unsupported_url", "We can only open pages from a short list of trusted health websites. You can copy the article text and paste it here instead.")
    try:
        u = urlsplit(url.strip())
        port = u.port
    except ValueError:
        raise unsupported from None
    host = (u.hostname or "").lower()
    if u.scheme != "https" or host not in ALLOWED or port not in (None, 443) or u.username or u.password:
        raise unsupported
    if host == "medlineplus.gov" and re.match(r"/(?:spanish/)?(?:ency|druginfo)/", u.path):
        raise AppError("licensed_content", "This page is licensed to MedlinePlus by another company, so we cannot copy it. You can read it on the MedlinePlus website.")
    try:
        ips = {i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except OSError:
        raise AppError("source_unavailable", "That website could not be reached.", 503) from None
    if not ips or not all(ipaddress.ip_address(str(i).split("%")[0]).is_global for i in ips):
        raise unsupported
    v4 = sorted((str(i) for i in ips), key=lambda i: ":" in i)
    return host, (u.path or "/") + (f"?{u.query}" if u.query else ""), v4[0]


def fetch(db: Session, url: str) -> dict[str, Any]:
    require_online(db)
    for _ in range(4):
        host, path, ip = check_url(url)
        _throttle()
        # Connect to the address that was checked, so DNS cannot change in between.
        target = f"https://[{ip}]{path}" if ":" in ip else f"https://{ip}{path}"
        try:
            with httpx.Client(timeout=12, follow_redirects=False, trust_env=False) as c, c.stream(
                "GET", target, headers={"Host": host, "User-Agent": USER_AGENT, "Accept": "text/html"}, extensions={"sni_hostname": host}) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    url = urljoin(f"https://{host}{path}", r.headers.get("location", ""))
                    continue
                if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
                    raise AppError("source_error", "That page could not be opened as an article.", 502)
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise AppError("too_large", "That page is too large to import.", 413)
        except httpx.HTTPError:
            raise AppError("source_unavailable", "That website could not be reached.", 503) from None
        return _article(db, body.decode("utf-8", "replace"), host, f"https://{host}{path}")
    raise AppError("source_error", "That page redirected too many times.", 502)


def _article(db: Session, page: str, host: str, url: str) -> dict[str, Any]:
    page = re.sub(r"<(script|style|nav|header|footer|form|noscript|aside)\b.*?</\1>", "", page, flags=re.S | re.I)
    m = re.search(r'<div[^>]+id="topic-summary".*?(?=<section|<div[^>]+class="[^"]*section)', page, re.S) or re.search(r"<article\b.*?</article>", page, re.S | re.I) or re.search(r"<main\b.*?</main>", page, re.S | re.I)
    parts = [b["text"] for b in blocks(m.group(0) if m else "") if b["type"] == "heading" or len(b["text"]) > 25]
    text = "\n\n".join(parts)[:20000]
    if len(text) < 80:
        raise AppError("no_article", "We could not find article text on that page. You can paste the text instead.", 422)
    t = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S) or re.search(r"<title>(.*?)</title>", page, re.S)
    title, at = plain(t.group(1)) if t else url, now()
    remember_source(db, ALLOWED[host], title, url, at)
    return {"title": title, "text": text, "source": {"name": ALLOWED[host], "title": title, "url": url, "retrieved_at": at, "stale": False, "section": "Article", "last_updated": None}}
