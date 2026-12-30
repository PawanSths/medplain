"""Health, preferences, privacy status and AI configuration."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..core import crypto, prefs
from ..core import models as m
from ..core.config import get_settings
from ..core.db import engine, get_db
from ..core.errors import AppError
from ..services.ai import providers
from ..services.documents import ocr, store
from . import schemas as sc

VERSION = "1.0.0"
router = APIRouter(prefix="/api")


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "version": VERSION}


@router.get("/status")
def status(db: Session = Depends(get_db)) -> dict[str, Any]:
    s, k = get_settings(), crypto.key_state()
    p = prefs.load(db)
    provider = None
    try:
        provider = providers.from_prefs(p)
    except AppError:
        pass
    return {
        "version": VERSION,
        "encryption": {"on": k.key is not None, "source": k.source, "reason": k.reason},
        "ocr": {"engine": ocr.choose(s.ocr_engine, s.tesseract_cmd)},
        "limits": {"max_upload_mb": s.max_upload_mb, "max_pages": s.max_pages},
        "storage": {"folder": str(s.data_dir), "reports": db.scalar(select(func.count()).select_from(m.Document)), "saved": db.scalar(select(func.count()).select_from(m.SavedItem))},
        "ai": {"ready": provider is not None and (provider.is_local or not p.local_only), "configured": provider is not None, "provider": provider.name if provider else None, "model": provider.model if provider else None, "is_local": provider.is_local if provider else None, "blocked_by_local_only": provider is not None and p.local_only and not provider.is_local},
    }


@router.get("/settings")
def get_prefs(db: Session = Depends(get_db)) -> prefs.Prefs:
    return prefs.load(db)


@router.patch("/settings")
def set_prefs(body: dict[str, Any], db: Session = Depends(get_db)) -> prefs.Prefs:
    current = prefs.load(db).model_dump()
    if set(body) - set(current):
        raise AppError("unknown_setting", "That setting does not exist.", 422)
    try:
        new = prefs.Prefs.model_validate(current | body)
    except ValidationError:
        raise AppError("bad_setting", "That setting value is not allowed.", 422) from None
    if new.ai_base_url:
        providers.check_base_url(new.ai_base_url)
    prefs.save(db, new)
    if "retention_days" in body:
        store.purge_expired(db)
    return new


@router.get("/ai/keys")
def key_status() -> dict[str, Any]:
    return {p: {"set": providers.secret_for(p)[0] is not None, "source": providers.secret_for(p)[1]} for p in ("anthropic", "openai", "gemini", "compatible")} | {"store_available": crypto._keyring() is not None and get_settings().key_source != "off"}


@router.put("/ai/keys", status_code=204)
def set_key(body: sc.KeyIn) -> None:
    crypto.set_secret(f"ai-key:{body.provider}", body.key or None)


@router.post("/ai/test")
def test_ai(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Send one fixed, non-personal sentence to check the connection."""
    from ..services.ai import service

    provider = service.get_provider(db)
    out = service.simplify(db, provider, "Hypertension is persistently elevated arterial blood pressure.", "simple", "en")
    return {"ok": True, "sample": out["simplified"], "model": provider.model}


@router.delete("/data", status_code=204)
def delete_everything(db: Session = Depends(get_db)) -> None:
    """Remove all reports, saved items, history and AI records. Settings are kept."""
    for i in list(db.scalars(select(m.Document.id))):
        store.delete(db, i)
    store.remove_orphans(db)
    for table in ("saved_items", "topic_searches", "api_cache", "medical_sources", "ai_records"):
        db.execute(text(f"DELETE FROM {table}"))  # fixed names, no user input
    db.commit()
    with engine().connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.exec_driver_sql("VACUUM")
