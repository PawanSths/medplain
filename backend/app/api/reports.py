"""Report upload, verification, explanation, questions, export and deletion."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..core import models as m
from ..core.config import get_settings
from ..core.db import get_db
from ..core.errors import AppError, not_found
from ..services.ai import service as ai
from ..services.documents import checks, store
from ..services.documents.values import position
from ..services.explain import export, qa, report
from ..services.medical.glossary import glossary, lab_tests
from . import schemas as sc

router = APIRouter(prefix="/api/reports")


def _doc(db: Session, doc_id: str) -> m.Document:
    doc = db.get(m.Document, doc_id)
    if doc is None:
        raise not_found("report")
    return doc


def _result_view(r: m.LabResult) -> dict[str, Any]:
    pos, why = position(r.value, r.range.text)
    reasons = json.loads(r.review_reasons)
    return {
        "id": r.id, "origin": r.origin, "page": r.page_number, "bbox": [float(x) for x in r.bbox.split(",")] if r.bbox else None, "section": r.section,
        "method": r.method, "confidence": r.confidence, "test_id": r.test_id, "known_name": lab_tests()[r.test_id].name if r.test_id else None,
        "raw": {"row": r.raw_row, "name": r.raw_name, "value": r.raw_value, "unit": r.raw_unit, "range": r.range.raw, "flag": r.raw_flag},
        "name": r.name, "value": r.value, "unit": r.unit, "range": r.range.text, "flag": r.flag, "status": r.status,
        "reasons": reasons, "must_check": bool(set(reasons) & checks.MUST_CHECK), "position": pos, "position_reason": why,
        "corrections": [{"field": c.field, "old": c.old, "new": c.new, "at": c.created_at} for c in r.corrections],
    }


def _meta_view(doc: m.Document) -> dict[str, Any] | None:
    x = doc.meta
    return None if x is None else {"laboratory": x.laboratory, "collected_raw": x.collected_raw, "collected_date": x.collected_date, "reported_raw": x.reported_raw, "reported_date": x.reported_date, "report_type": x.report_type, "warnings": json.loads(x.warnings)}


def _brief(doc: m.Document) -> dict[str, Any]:
    return {"id": doc.id, "filename": doc.filename, "kind": doc.kind, "size": doc.size, "status": doc.status, "stage": doc.stage, "error_code": doc.error_code,
            "error": store.ERRORS.get(doc.error_code) if doc.error_code else None, "created_at": doc.created_at, "confirmed_at": doc.confirmed_at}


@router.get("")
def list_reports(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [_brief(d) for d in db.scalars(select(m.Document).order_by(m.Document.created_at.desc()))]


@router.post("", status_code=202)
async def upload(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    limit = get_settings().max_upload_mb * 1024 * 1024
    too_large = AppError("too_large", f"This file is larger than {get_settings().max_upload_mb} MB.", 413)
    if int(request.headers.get("content-length") or 0) > limit + 10_000:
        raise too_large
    # The raw body is read with a running limit, so an oversized upload never fills the disk.
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise too_large
    from urllib.parse import unquote

    doc = await run_in_threadpool(store.create, db, unquote(request.headers.get("x-file-name", "")), bytes(data))
    store.start(doc.id)
    return _brief(doc)


@router.get("/{doc_id}")
def get_report(doc_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    return _brief(doc) | {
        "meta": _meta_view(doc), "ai_consent": doc.ai_consent,
        "pages": [{"number": p.number, "method": p.method, "mean_confidence": p.mean_confidence, "width": p.width, "height": p.height} for p in doc.pages],
        "results": [_result_view(r) for r in doc.results],
    }


@router.get("/{doc_id}/pages/{number}/image")
def page_image(doc_id: str, number: int, db: Session = Depends(get_db)) -> Response:
    _doc(db, doc_id)
    return Response(store.page_image(doc_id, number), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{doc_id}/original")
def original(doc_id: str, db: Session = Depends(get_db)) -> Response:
    doc = _doc(db, doc_id)
    types = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
    return Response(store.original(doc_id), media_type=types[doc.kind], headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="original.{doc.kind}"'})


def _editable(doc: m.Document) -> None:
    if doc.status not in ("needs_review", "confirmed"):
        raise AppError("not_ready", "This report is not ready to be checked yet.", 409)


def _reopen(db: Session, doc: m.Document) -> None:
    """Any change after confirmation needs a fresh confirmation and explanation."""
    doc.status, doc.confirmed_at = "needs_review", None
    for e in db.scalars(select(m.Explanation).where(m.Explanation.document_id == doc.id)):
        db.delete(e)


def _recheck(r: m.LabResult) -> None:
    test_id, exact = checks.match_test(r.name)
    if r.name == r.raw_name and r.test_id is None:
        test_id, exact = None, False  # keep "unsupported sample" decisions made at extraction
    r.test_id = test_id
    edited_numbers = any(c.field in ("value", "range") for c in r.corrections) or r.origin == "manual"
    found = checks.reasons(test_id=test_id, exact_name=exact, value=r.value, unit=r.unit, range_text=r.range.text, flag=r.flag, confidence=None if edited_numbers else r.confidence)
    r.review_reasons = json.dumps(found)


@router.patch("/{doc_id}/results/{result_id}")
def patch_result(doc_id: str, result_id: str, body: sc.ResultPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    _editable(doc)
    r = db.get(m.LabResult, result_id)
    if r is None or r.document_id != doc.id:
        raise not_found("result")
    changed = False
    for field in ("name", "value", "unit", "flag", "range"):
        new = getattr(body, field)
        if new is None:
            continue
        old = r.range.text if field == "range" else getattr(r, field)
        if new == old:
            continue
        r.corrections.append(m.Correction(field=field, old=old, new=new))
        if field == "range":
            r.range.text = new
        else:
            setattr(r, field, new)
        changed = True
    if changed:
        _recheck(r)
        r.status = "corrected" if r.value.strip() else "unreviewed"
    if body.status == "confirmed" and not r.value.strip():
        raise AppError("value_missing", "The value on this line could not be read. Please type it in, or leave the line out.", 409)
    if body.status and body.status != r.status and not (changed and body.status == "confirmed"):
        was_corrected = bool(r.corrections)
        r.status = "corrected" if body.status == "confirmed" and was_corrected else body.status
        changed = True
    if changed and doc.status == "confirmed":
        _reopen(db, doc)
    db.commit()
    return _result_view(r)


@router.post("/{doc_id}/results", status_code=201)
def add_result(doc_id: str, body: sc.ResultNew, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    _editable(doc)
    if len(doc.results) >= 300:
        raise AppError("too_many", "This report already has the largest number of results we support.", 409)
    r = m.LabResult(document_id=doc.id, position=max((x.position for x in doc.results), default=-1) + 1, origin="manual", page_number=body.page, method="typed_by_user",
                    raw_row="", raw_name="", raw_value="", raw_unit="", raw_flag="", name=body.name, value=body.value, unit=body.unit, flag=body.flag,
                    range=m.ReferenceRange(raw="", text=body.range), status="corrected", test_id=None)
    _recheck(r)
    db.add(r)
    if doc.status == "confirmed":
        _reopen(db, doc)
    db.commit()
    return _result_view(r)


@router.patch("/{doc_id}/meta")
def patch_meta(doc_id: str, body: sc.MetaPatch, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    _editable(doc)
    if doc.meta is None:
        raise AppError("not_ready", "This report is not ready to be checked yet.", 409)
    for field in ("laboratory", "collected_date", "reported_date"):
        v = getattr(body, field)
        if v is not None:
            setattr(doc.meta, field, v or None)
    db.commit()
    return _meta_view(doc) or {}


@router.post("/{doc_id}/confirm")
def confirm(doc_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    _editable(doc)
    pending = [r for r in doc.results if r.status != "excluded" and (not r.value.strip() or r.status == "unreviewed" and set(json.loads(r.review_reasons)) & checks.MUST_CHECK)]
    if pending:
        raise AppError("needs_check", f"Please check {len(pending)} uncertain result(s) before confirming.", 409)
    if not any(r.status != "excluded" for r in doc.results):
        raise AppError("no_results", "There are no results to explain. You can add them by hand.", 409)
    for r in doc.results:
        if r.status == "unreviewed":
            r.status = "confirmed"
    doc.status, doc.confirmed_at = "confirmed", m.now()
    db.commit()
    return _brief(doc)


def verified(doc: m.Document) -> list[report.Verified]:
    """The only path from stored results to explanations and answers."""
    if doc.status != "confirmed":
        raise AppError("not_confirmed", "Please check and confirm the results first.", 409)
    return [report.Verified(id=r.id, test_id=r.test_id, name=r.name, value=r.value, unit=r.unit, range=r.range.text, flag=r.flag, page=r.page_number, status=r.status, review_reasons=tuple(json.loads(r.review_reasons)))
            for r in doc.results if r.status in ("confirmed", "corrected")]


def _token(provider: Any, doc: m.Document) -> str:
    return ai.consent_token(provider, ai.report_payload(verified(doc), "en"))


def _ai_for(db: Session, doc: m.Document) -> Any:
    provider = ai.get_provider(db)
    if not provider.is_local and doc.ai_consent != _token(provider, doc):
        raise AppError("consent_needed", "Please review and agree before anything is sent to an online AI service.", 403)
    return provider


@router.post("/{doc_id}/ai-preview")
def ai_preview(doc_id: str, body: sc.PreviewIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Exactly what would leave this computer if the user agrees."""
    doc = _doc(db, doc_id)
    provider = ai.get_provider(db)
    rows = verified(doc)
    payload = ai.question_payload(body.question, rows, qa.find_terms(body.question), body.language)[0] if body.question else ai.report_payload(rows, body.language)
    token = ai.consent_token(provider, payload) if body.question else _token(provider, doc)
    return {"provider": provider.name, "model": provider.model, "is_local": provider.is_local, "agreed": doc.ai_consent == token, "payload": payload, "token": token, "server": provider.endpoint}


@router.post("/{doc_id}/ai-consent")
def ai_consent(doc_id: str, body: sc.ConsentIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    if body.agree and body.token != _token(ai.get_provider(db), doc):
        raise AppError("preview_changed", "The results or the AI settings changed after you saw the preview. Please look at it again.", 409)
    doc.ai_consent = body.token if body.agree else None
    db.commit()
    return {"agreed": body.agree}


def _build(doc: m.Document, body: sc.ExplainIn) -> dict[str, Any]:
    rows = verified(doc)
    return report.build(rows, doc.meta.report_type if doc.meta else "general", sum(r.status == "excluded" for r in doc.results), body.language, body.level)


@router.post("/{doc_id}/explain")
def explain(doc_id: str, body: sc.ExplainIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    out = _build(doc, body)
    if body.method == "ai":
        written = ai.explain_report(db, _ai_for(db, doc), verified(doc), body.level, body.language, doc.id)
        out["ai_summary"], out["generator"], out["prompt_version"] = written["summary"], written["generator"], written["prompt_version"]
        for r in out["results"]:
            r["ai_text"] = written["items"].get(r["id"])
    old = db.scalars(select(m.Explanation).where(m.Explanation.document_id == doc.id)).all()
    for e in old:
        db.delete(e)
    db.add(m.Explanation(document_id=doc.id, language=body.language, level=body.level, generator=out["generator"], body=json.dumps(out, ensure_ascii=False)))
    db.commit()
    return out


def _latest(db: Session, doc: m.Document) -> dict[str, Any] | None:
    verified(doc)
    e = db.scalars(select(m.Explanation).where(m.Explanation.document_id == doc.id).order_by(m.Explanation.created_at.desc())).first()
    return json.loads(e.body) if e else None


@router.get("/{doc_id}/explanation")
def explanation(doc_id: str, db: Session = Depends(get_db)) -> dict[str, Any] | None:
    return _latest(db, _doc(db, doc_id))


@router.get("/{doc_id}/export")
def export_report(doc_id: str, format: str = "pdf", db: Session = Depends(get_db)) -> Response:
    doc = _doc(db, doc_id)
    body = _latest(db, doc)
    if body is None:
        raise AppError("no_explanation", "Please create the simplified report first.", 409)
    info = {"filename": doc.filename, "laboratory": doc.meta.laboratory if doc.meta else None, "collected": (doc.meta.collected_date or doc.meta.collected_raw) if doc.meta else None, "date": m.now()[:10]}
    head = {"Cache-Control": "no-store"}
    if format == "html":
        return Response(export.to_html(body, info), media_type="text/html; charset=utf-8", headers=head | {"Content-Disposition": 'attachment; filename="medplain-report.html"'})
    return Response(export.to_pdf(body, info), media_type="application/pdf", headers=head | {"Content-Disposition": 'attachment; filename="medplain-report.pdf"'})


@router.get("/{doc_id}/questions")
def questions(doc_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    _doc(db, doc_id)
    rows = db.scalars(select(m.ReportQuestion).where(m.ReportQuestion.document_id == doc_id).order_by(m.ReportQuestion.created_at, m.ReportQuestion.id))
    return [{"id": q.id, "question": q.question, "answer": json.loads(q.answer), "created_at": q.created_at} for q in rows]


@router.post("/{doc_id}/questions", status_code=201)
def ask(doc_id: str, body: sc.AskIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    doc = _doc(db, doc_id)
    rows = verified(doc)
    answer = qa.answer(body.question, rows, body.language, body.level)
    # Diagnosis and treatment questions always get the fixed answer, never a generated one.
    from ..services.explain.safety import question_kind

    if body.method == "ai" and question_kind(body.question) is None:
        provider = ai.get_provider(db)
        shown = ai.question_payload(body.question, rows, qa.find_terms(body.question), body.language)[0]
        # Each question may hold new personal details, so each one is previewed and agreed to.
        if body.language != "ne" and not provider.is_local and body.consent != ai.consent_token(provider, shown):
            raise AppError("consent_needed", "Please review and agree before anything is sent to an online AI service.", 403)
        try:
            answer = ai.ask(db, provider, body.question, rows, qa.find_terms(body.question), body.level, body.language, doc.id)
        except AppError as e:
            if e.code not in ("ai_rejected", "ai_language"):
                raise
            answer["notice"] = e.code
    q = m.ReportQuestion(document_id=doc.id, question=body.question, answer=json.dumps(answer, ensure_ascii=False))
    db.add(q)
    db.commit()
    return {"id": q.id, "question": q.question, "answer": answer, "created_at": q.created_at}


@router.delete("/{doc_id}", status_code=204)
def delete_report(doc_id: str, db: Session = Depends(get_db)) -> None:
    store.delete(db, doc_id)


@router.get("/known-tests/list")
def known_tests() -> list[dict[str, str]]:
    return [{"id": t.id, "name": t.name, "panel": t.panel, "units": ", ".join(t.units), "term": glossary().by_id[t.glossary_id].term} for t in lab_tests().values()]
