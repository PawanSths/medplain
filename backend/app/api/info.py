"""Topics, medicines, dictionary, text tools, article import and saved items."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..core import models as m
from ..core import prefs
from ..core.db import get_db
from ..core.errors import AppError, not_found
from ..services.ai import service as ai
from ..services.explain import numbers, simplify
from ..services.medical import article, medlineplus, openfda
from ..services.medical.glossary import Term, glossary, lab_tests
from ..services.text import readability
from ..services.text.jargon import find_jargon
from ..services.text.segment import detect_language
from . import schemas as sc

router = APIRouter(prefix="/api")
CATEGORIES = ["cardiovascular", "respiratory", "digestive", "neurological", "endocrine", "renal", "blood", "musculoskeletal", "laboratory"]


@router.get("/topics")
def topics(q: str = Query(max_length=120), db: Session = Depends(get_db)) -> dict[str, Any]:
    out = medlineplus.search(db, q)
    if prefs.load(db).keep_search_history:
        db.add(m.TopicSearch(query=q.strip()))
        db.commit()
    return out


@router.get("/topics/history")
def history(db: Session = Depends(get_db)) -> list[str]:
    rows = db.scalars(select(m.TopicSearch).order_by(m.TopicSearch.id.desc()).limit(40)).all()
    return list(dict.fromkeys(r.query for r in rows))[:8]


@router.get("/topics/{topic_id}")
def topic(topic_id: str, title: str = Query("", max_length=200), db: Session = Depends(get_db)) -> dict[str, Any]:
    return medlineplus.topic(db, topic_id, title)


@router.get("/medicines")
def medicines(q: str = Query(max_length=80), db: Session = Depends(get_db)) -> dict[str, Any]:
    return openfda.search(db, q)


@router.post("/articles/import")
def import_article(body: sc.UrlIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    return article.fetch(db, body.url)


@router.get("/lab-tests/{test_id}/education")
def education(test_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    test = lab_tests().get(test_id)
    if test is None:
        raise not_found("test")
    if not test.loinc:
        raise AppError("no_code", "There is no matching test code for this test, so it cannot be looked up.", 404)
    return medlineplus.connect_loinc(db, test.loinc)


def _brief(t: Term) -> dict[str, Any]:
    return {"id": t.id, "term": t.term, "aliases": t.aliases, "category": t.category, "simple": t.simple, "ne_term": t.ne.term}


@router.get("/dictionary")
def dictionary(q: str = Query("", max_length=120), category: str = "", letter: str = Query("", max_length=1)) -> dict[str, Any]:
    g = glossary()
    return {"items": [_brief(t) for t in g.search(q, category or None, letter or None)], "total": len(g.terms), "version": g.version, "reviewed": g.reviewed,
            "categories": CATEGORIES, "letters": sorted({t.term[0].upper() for t in g.terms})}


@router.get("/dictionary/{term_id}")
def term(term_id: str) -> dict[str, Any]:
    g = glossary()
    t = g.by_id.get(term_id)
    if t is None:
        raise not_found("term")
    return t.model_dump() | {"related": [_brief(g.by_id[r]) for r in t.related], "reviewed": g.reviewed}


@router.post("/dictionary/{term_id}/explain")
def explain_term(term_id: str, body: sc.TermExplainIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    t = glossary().by_id.get(term_id)
    if t is None:
        raise not_found("term")
    provider = ai.get_provider(db)
    _require_consent(provider, body.consent)
    return ai.explain_term(db, provider, t, body.level, body.language)


@router.post("/text/analyze")
def analyze(body: sc.TextIn) -> dict[str, Any]:
    return readability.analyze(body.text)


@router.post("/text/compare")
def compare(body: sc.CompareIn) -> dict[str, Any]:
    return readability.compare(body.original, body.simplified) | {"numbers": numbers.check(body.original, body.simplified)}


@router.post("/text/preview")
def preview(body: sc.TextIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Exactly what an AI provider would receive for this text."""
    provider = ai.get_provider(db)
    payload, removed = ai.text_payload(body.text)
    return {"provider": provider.name, "model": provider.model, "is_local": provider.is_local, "text": payload["text"], "removed": removed, "token": ai.consent_token(provider, payload), "server": provider.endpoint}


def _require_consent(provider: Any, agreed: bool) -> None:
    if not provider.is_local and not agreed:
        raise AppError("consent_needed", "Please review and agree before anything is sent to an online AI service.", 403)


@router.post("/text/simplify")
def simplify_text(body: sc.SimplifyIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    if body.method == "ai":
        provider = ai.get_provider(db)
        _require_consent(provider, body.consent == ai.consent_token(provider, ai.text_payload(body.text)[0]))
        out = ai.simplify(db, provider, body.text, body.level, body.language)
        checked_against = out.pop("source_text")
    else:
        if detect_language(body.text) != "en":
            raise AppError("language_not_supported", "The basic tool works only with English text.", 422)
        out = {"simplified": simplify.basic(body.text, body.level, body.language), "terms": [], "uncertain": [], "removed_identifiers": 0, "generator": "basic", "prompt_version": None}
        checked_against = body.text
    found = [h for h in find_jargon(body.text)]
    ids = list(dict.fromkeys(h["term_id"] for h in found if h["term_id"]))
    g = glossary()
    sources = {s.url: s.model_dump() for i in ids for s in g.by_id[i].sources}
    return out | {"original": body.text, "level": body.level, "language": body.language,
                  "glossary": [_brief(g.by_id[i]) for i in ids], "sources": list(sources.values()),
                  "numbers": numbers.check(checked_against, out["simplified"]), "readability": readability.compare(body.text, out["simplified"])}


@router.get("/sources")
def sources(db: Session = Depends(get_db)) -> dict[str, Any]:
    g = glossary()
    built_in: dict[str, dict[str, Any]] = {}
    for t in g.terms:
        for s in t.sources:
            built_in.setdefault(s.url, s.model_dump() | {"used_for": []})["used_for"].append(t.term)
    rows = db.scalars(select(m.MedicalSource).order_by(m.MedicalSource.retrieved_at.desc()).limit(200))
    return {"dictionary": sorted(built_in.values(), key=lambda s: s["title"]), "dictionary_checked": g.reviewed,
            "retrieved": [{"name": r.name, "title": r.title, "url": r.url, "retrieved_at": r.retrieved_at} for r in rows]}


@router.get("/saved")
def saved(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [{"id": s.id, "kind": s.kind, "title": s.title, "created_at": s.created_at} for s in db.scalars(select(m.SavedItem).order_by(m.SavedItem.created_at.desc()))]


@router.post("/saved", status_code=201)
def save(body: sc.SaveIn, db: Session = Depends(get_db)) -> dict[str, str]:
    raw = json.dumps(body.body, ensure_ascii=False)
    if len(raw) > 300_000:
        raise AppError("too_large", "This item is too large to save.", 413)
    item = m.SavedItem(kind=body.kind, title=body.title, body=raw)
    db.add(item)
    db.commit()
    return {"id": item.id}


@router.get("/saved/{item_id}")
def saved_item(item_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    s = db.get(m.SavedItem, item_id)
    if s is None:
        raise not_found("saved item")
    return {"id": s.id, "kind": s.kind, "title": s.title, "created_at": s.created_at, "body": json.loads(s.body)}


@router.delete("/saved/{item_id}", status_code=204)
def delete_saved(item_id: str, db: Session = Depends(get_db)) -> None:
    s = db.get(m.SavedItem, item_id)
    if s is None:
        raise not_found("saved item")
    db.delete(s)
    db.commit()


@router.delete("/lookup-history", status_code=204)
def clear_history(db: Session = Depends(get_db)) -> None:
    for table in ("topic_searches", "api_cache", "medical_sources"):
        db.execute(text(f"DELETE FROM {table}"))  # fixed names, no user input
    db.commit()
