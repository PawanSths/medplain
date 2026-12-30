"""MedlinePlus health topics and MedlinePlus Connect.

Only NLM's own topic summaries (public domain) are shown. Licensed encyclopedia
and drug monograph text on the same site is never copied.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any

import defusedxml.ElementTree as ET
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.errors import AppError, not_found
from .http import get_cached, remember_source

NAME = "MedlinePlus, National Library of Medicine"
_JOINED = re.compile(r"[a-z)][A-Z]|[a-z]\d|\d[a-z]")
_QUESTION = re.compile(r"(?<=[a-z0-9)])(?:How|What|Why|When|Who|Where|Can|Is|Are|Do|Does|Should)\b[^?]*\?$")
TABLE_NOTICE = "The source shows a table here that cannot be displayed correctly in MedPlain. Open the page on MedlinePlus to read it."
LOINC = "2.16.840.1.113883.6.1"


def plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", fragment))).strip()


def blocks(summary_html: str) -> list[dict[str, str]]:
    """Reduce source HTML to typed plain-text blocks so no markup reaches the browser."""
    s = re.sub(r"<(script|style).*?</\1>", "", summary_html, flags=re.S | re.I)
    s = re.sub(r"</?(?:span|a|strong|b|em|i|abbr)\b[^>]*>", "", s, flags=re.I)
    s = re.sub(r"<h\d[^>]*>(.*?)</h\d>", "\n\x01h \\1\n", s, flags=re.S | re.I)
    s = re.sub(r"<li[^>]*>", "\n\x01l ", s, flags=re.I)
    s = re.sub(r"<p[^>]*>", "\n\x01p ", s, flags=re.I)
    s = re.sub(r"</(?:td|th)>", " | ", s, flags=re.I)
    s = re.sub(r"</?(?:ul|ol|li|p|div|br|table|tbody|thead|tr|td|th|caption)\b[^>]*>", "\n", s, flags=re.I)
    out: list[dict[str, str]] = []
    for line in s.split("\n"):
        kind = {"\x01h": "heading", "\x01l": "item", "\x01p": "text"}.get(line[:2], "")
        text = plain(line[2:] if kind else line)
        if not text or text == "|":
            continue
        # The search service removes table markup, which joins the cells ("Stage 1130 - 139or80").
        # The boundaries cannot be recovered safely, so the reader is sent to the original.
        if not kind and len(_JOINED.findall(text)) >= 3:
            out.append({"type": "notice", "text": TABLE_NOTICE})
            if tail := _QUESTION.search(text):  # the next heading is joined to the last cell
                out.append({"type": "heading", "text": tail.group()})
            continue
        # In the search service, headings arrive as bare text before a paragraph.
        kind = kind or ("heading" if text.endswith("?") and len(text) < 140 else "text")
        out.append({"type": kind, "text": text})
    return out


def _topics(xml: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml)
    except Exception:
        raise AppError("source_error", "The medical information source gave an unreadable answer.", 502) from None
    out = []
    for d in root.iter("document"):
        fields: dict[str, list[str]] = {}
        for c in d.iter("content"):
            fields.setdefault(c.get("name", ""), []).append("".join(c.itertext()))
        url = d.get("url", "")
        if not url.startswith("https://medlineplus.gov/"):
            continue
        body = blocks(fields.get("FullSummary", [""])[0])
        lead = next((b["text"] for b in body if b["type"] == "text"), "")
        out.append({
            "id": url.removeprefix("https://medlineplus.gov/").removesuffix(".html"),
            "title": plain(fields.get("title", [""])[0]),
            "also_called": sorted({plain(a) for a in fields.get("altTitle", [])}),
            "groups": sorted({plain(g) for g in fields.get("groupName", [])}),
            "short": lead[:260] + ("…" if len(lead) > 260 else ""),
            "blocks": body, "url": url,
        })
    return out


def _query(db: Session, term: str, limit: int) -> tuple[list[dict[str, Any]], str, bool]:
    f = get_cached(db, get_settings().medlineplus_url, {"db": "healthTopics", "term": term, "retmax": str(limit)})
    return _topics(f.text), f.retrieved_at, f.stale


def source_of(topic: dict[str, Any], retrieved: str, stale: bool) -> dict[str, Any]:
    # The search service does not include a "last updated" date, so none is shown.
    return {"name": NAME, "title": topic["title"], "url": topic["url"], "retrieved_at": retrieved, "stale": stale, "section": "Health topic summary", "last_updated": None}


def search(db: Session, query: str) -> dict[str, Any]:
    q = re.sub(r"[^\w\s'-]", " ", query).strip()
    if not q:
        raise AppError("empty_query", "Please type a word or topic to search for.")
    topics, at, stale = _query(db, q, 12)
    return {"query": query, "retrieved_at": at, "stale": stale,
            "results": [{k: t[k] for k in ("id", "title", "also_called", "short", "url")} | {"source": source_of(t, at, stale)} for t in topics]}


def topic(db: Session, topic_id: str, title: str = "") -> dict[str, Any]:
    if not re.fullmatch(r"[a-z0-9]{2,80}", topic_id):
        raise not_found("topic")
    url = f"https://medlineplus.gov/{topic_id}.html"
    # The service has no lookup by page, so search for the title and check the address.
    title = re.sub(r"[^\w\s'-]", " ", title).strip() or topic_id
    for term in (f'title:"{title}"', title):
        found, at, stale = _query(db, term, 20)
        hit = next((t for t in found if t["url"] == url), None)
        if hit:
            remember_source(db, NAME, hit["title"], url, at)
            groups = {g for g in hit["groups"]}
            related = [{"id": t["id"], "title": t["title"]} for t in found if t["url"] != url and groups & set(t["groups"])][:6]
            return {**hit, "source": source_of(hit, at, stale), "related": related}
    raise not_found("topic")


def connect_loinc(db: Session, code: str) -> dict[str, Any]:
    """Patient education for one laboratory code. Only the code is sent, never a result."""
    f = get_cached(db, get_settings().connect_url, {"mainSearchCriteria.v.cs": LOINC, "mainSearchCriteria.v.c": code, "knowledgeResponseType": "application/json", "informationRecipient.languageCode.c": "en"})
    try:
        entries = json.loads(f.text)["feed"].get("entry", [])
    except (ValueError, KeyError):
        raise AppError("source_error", "The medical information source gave an unreadable answer.", 502) from None
    out = []
    for e in entries:
        url = e["link"][0]["href"].split("?")[0]
        if url.startswith("https://medlineplus.gov/"):
            title = plain(e["title"]["_value"])
            remember_source(db, NAME, title, url, f.retrieved_at)
            out.append({"title": title, "url": url, "name": NAME, "retrieved_at": f.retrieved_at, "stale": f.stale})
    return {"code": code, "items": out}
