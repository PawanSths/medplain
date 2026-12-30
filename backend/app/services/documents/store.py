"""Document lifecycle: validated upload, background processing, retention, deletion."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ...core import models as m
from ...core import prefs
from ...core.config import get_settings
from ...core.crypto import decrypt, encrypt
from ...core.db import session_factory
from ...core.errors import AppError, not_found
from ...core.logs import log, log_exception
from .checks import match_test
from .runner import run_worker

ERRORS = {
    "ocr_unavailable": "This document is a picture, and no text-reading (OCR) engine is available. See the installation guide to add one, or enter the results by hand.",
    "corrupt_file": "This file seems to be damaged, or it is not a real PDF or picture.",
    "password_protected": "This PDF is protected by a password. Please save a copy without a password and try again.",
    "too_many_pages": "This document has too many pages.",
    "page_too_large": "A page in this document is too large to read safely.",
    "image_too_large": "This picture is too large to read safely.",
    "image_too_small": "This picture is too small to read.",
    "too_complex": "This document is too complex to read.",
    "timeout": "Reading this document took too long, so we stopped.",
    "interrupted": "MedPlain was closed while reading this document. Please upload it again.",
    "processing_failed": "Something went wrong while reading this document.",
}


def sniff(data: bytes) -> str | None:
    if data[:1024].lstrip().startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def folder(doc_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", doc_id):
        raise not_found("document")
    return get_settings().files_dir / doc_id


def create(db: Session, filename: str, data: bytes) -> m.Document:
    s = get_settings()
    name = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "", re.split(r"[\\/]", filename or "")[-1]).strip()[:120] or "report"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if not data:
        raise AppError("empty_file", "This file is empty.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise AppError("too_large", f"This file is larger than {s.max_upload_mb} MB.", 413)
    kind = sniff(data)
    if ext not in {"pdf", "jpg", "jpeg", "png"} or kind is None:
        raise AppError("unsupported_type", "Please choose a PDF, JPG or PNG file.", 415)
    if (kind == "pdf") != (ext == "pdf"):
        raise AppError("type_mismatch", "The file name does not match what is inside the file.", 415)
    doc = m.Document(id=m.uid(), filename=name, kind=kind, size=len(data), sha256=hashlib.sha256(data).hexdigest())
    d = folder(doc.id)
    d.mkdir(parents=True)
    (d / "original.bin").write_bytes(encrypt(data))
    db.add(doc)
    db.commit()
    return doc


def start(doc_id: str) -> None:
    threading.Thread(target=process, args=(doc_id,), daemon=True, name="document").start()


def process(doc_id: str) -> None:
    def set_stage(name: str) -> None:
        with session_factory()() as db:
            doc = db.get(m.Document, doc_id)
            if doc:
                doc.stage = name
                db.commit()

    try:
        with session_factory()() as db:
            doc = db.get(m.Document, doc_id)
            if doc is None:
                return
            kind = "pdf" if doc.kind == "pdf" else "image"
        out = run_worker(decrypt((folder(doc_id) / "original.bin").read_bytes()), kind, set_stage)
        with session_factory()() as db:
            doc = db.get(m.Document, doc_id)
            if doc is None:  # deleted while it was being read
                return
            if "error" in out:
                doc.status, doc.stage = "failed", "done"
                doc.error_code = out["error"] if out["error"] in ERRORS else "processing_failed"
                log.warning("document_failed id=%s code=%s", doc_id, doc.error_code)
            else:
                _store(db, doc, out)
            db.commit()
    except Exception as e:
        log_exception("document_error", e, id=doc_id)
        with session_factory()() as db:
            doc = db.get(m.Document, doc_id)
            if doc:
                doc.status, doc.stage, doc.error_code = "failed", "done", "processing_failed"
                db.commit()


def _store(db: Session, doc: m.Document, out: dict[str, Any]) -> None:
    from ..medical.glossary import lab_tests

    pos = 0
    panels: dict[str, int] = {}
    for p in out["pages"]:
        page = m.Page(document_id=doc.id, number=p["number"], method=p["method"], mean_confidence=p["mean_confidence"], width=p["width"], height=p["height"], text=p["text"])
        page.sections = [m.Section(title=s["title"], y=s["y"]) for s in p["sections"]]
        db.add(page)
        (folder(doc.id) / f"page{int(p['number'])}.bin").write_bytes(encrypt(base64.b64decode(p["image"])))
        for r in p["results"]:
            db.add(m.LabResult(
                document_id=doc.id, position=pos, page_number=r["page"], bbox=",".join(map(str, r["bbox"])), section=r["section"], method=r["method"], confidence=r["confidence"],
                raw_row=r["raw_row"], raw_name=r["name"], raw_value=r["value"], raw_unit=r["unit"], raw_flag=r["flag"], test_id=r["test_id"],
                name=r["name"], value=r["value"], unit=r["unit"], flag=r["flag"], review_reasons=json.dumps(r["reasons"]),
                range=m.ReferenceRange(raw=r["range"], text=r["range"])))
            pos += 1
            if r["test_id"]:
                panel = lab_tests()[r["test_id"]].panel
                panels[panel] = panels.get(panel, 0) + 1
    md = out["metadata"]
    c, rep = md.get("collected") or {}, md.get("reported") or {}
    top = max(panels, key=lambda k: panels[k]) if panels else "general"
    doc.meta = m.DocumentMetadata(
        laboratory=md.get("laboratory"), collected_raw=c.get("raw"), collected_date=c.get("iso"), reported_raw=rep.get("raw"), reported_date=rep.get("iso"),
        report_type=top if panels and panels[top] >= 0.6 * sum(panels.values()) else "general", warnings=json.dumps(out["warnings"]))
    doc.status, doc.stage = "needs_review", "done"
    log.info("document_ready id=%s pages=%d results=%d", doc.id, len(out["pages"]), pos)


def page_image(doc_id: str, number: int) -> bytes:
    path = folder(doc_id) / f"page{int(number)}.bin"
    if not path.exists():
        raise not_found("page")
    return decrypt(path.read_bytes())


def original(doc_id: str) -> bytes:
    path = folder(doc_id) / "original.bin"
    if not path.exists():
        raise not_found("document")
    return decrypt(path.read_bytes())


def delete(db: Session, doc_id: str) -> None:
    doc = db.get(m.Document, doc_id)
    d = folder(doc_id)
    if doc is None and not d.exists():
        raise not_found("document")
    # Files first: if one is locked, the report stays listed and the user can try again.
    remove_folder(d)
    if doc is not None:
        db.execute(text("DELETE FROM documents WHERE id = :i"), {"i": doc_id})  # children cascade
        db.commit()


def remove_folder(d: Path) -> None:
    """Delete only the files MedPlain writes, then the folder itself."""
    for wait in (0.1, 0.3, 0.8, None):
        try:
            if d.exists():
                for f in d.glob("*.bin"):
                    f.unlink(missing_ok=True)
                d.rmdir()
            return
        except OSError:  # Windows refuses while another program, such as a virus scanner, has it open
            if wait is None:
                raise AppError("delete_failed", "Some files could not be deleted because another program is using them. Please try again in a moment.", 503) from None
            time.sleep(wait)


def remove_orphans(db: Session) -> None:
    known = set(db.scalars(select(m.Document.id)))
    for d in get_settings().files_dir.iterdir():
        if d.is_dir() and re.fullmatch(r"[0-9a-f]{32}", d.name) and d.name not in known:
            remove_folder(d)


def startup_cleanup(db: Session) -> None:
    for doc in db.scalars(select(m.Document).where(m.Document.status == "processing")):
        doc.status, doc.stage, doc.error_code = "failed", "done", "interrupted"
    db.commit()
    try:
        remove_orphans(db)
    except AppError as e:
        log.warning("cleanup_incomplete code=%s", e.code)
    purge_expired(db)


def purge_expired(db: Session) -> int:
    days = prefs.load(db).retention_days
    cache_limit = (datetime.now(UTC) - timedelta(days=14)).isoformat()
    db.execute(text("DELETE FROM api_cache WHERE fetched_at < :t"), {"t": cache_limit})
    db.commit()
    if days == 0:
        return 0
    limit = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
    old = list(db.scalars(select(m.Document.id).where(m.Document.created_at < limit, m.Document.status != "processing")))
    done = 0
    for i in old:
        try:
            delete(db, i)
            done += 1
        except AppError as e:  # a locked file must not stop MedPlain; the next run tries again
            log.warning("retention_incomplete id=%s code=%s", i, e.code)
    if done:
        log.info("retention_purge count=%d", done)
    return done


def rematch(name: str) -> tuple[str | None, bool]:
    return match_test(name)
