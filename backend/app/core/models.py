"""Database tables. Columns typed EncText hold health information and are encrypted."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, EncText


def uid() -> str:
    return uuid.uuid4().hex


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("status in ('processing','failed','needs_review','confirmed')", name="ck_documents_status"),
        Index("ix_documents_created", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    filename: Mapped[str] = mapped_column(EncText)
    kind: Mapped[str] = mapped_column(String(8))
    size: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(EncText)
    status: Mapped[str] = mapped_column(String(16), default="processing")
    stage: Mapped[str] = mapped_column(String(24), default="queued")
    error_code: Mapped[str | None] = mapped_column(String(40))
    confirmed_at: Mapped[str | None] = mapped_column(String(32))
    ai_consent: Mapped[str | None] = mapped_column(String(160))  # fingerprint of the service and results the user agreed to send
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    updated_at: Mapped[str] = mapped_column(String(32), default=now, onupdate=now)

    meta: Mapped[DocumentMetadata | None] = relationship(back_populates="document", cascade="all, delete-orphan", passive_deletes=True)
    pages: Mapped[list[Page]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="Page.number")
    results: Mapped[list[LabResult]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="LabResult.position")


class DocumentMetadata(Base):
    __tablename__ = "document_metadata"
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    laboratory: Mapped[str | None] = mapped_column(EncText)
    collected_raw: Mapped[str | None] = mapped_column(EncText)
    collected_date: Mapped[str | None] = mapped_column(EncText)
    reported_raw: Mapped[str | None] = mapped_column(EncText)
    reported_date: Mapped[str | None] = mapped_column(EncText)
    report_type: Mapped[str] = mapped_column(String(24), default="general")
    warnings: Mapped[str] = mapped_column(Text, default="[]")  # JSON list of codes, no content
    document: Mapped[Document] = relationship(back_populates="meta")


class Page(Base):
    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("document_id", "number"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(24))
    mean_confidence: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(EncText)
    sections: Mapped[list[Section]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class Section(Base):
    __tablename__ = "sections"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    page_id: Mapped[str] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(EncText)
    y: Mapped[float] = mapped_column(Float)


class LabResult(Base):
    """`raw_*` columns are written once at extraction and never updated."""

    __tablename__ = "lab_results"
    __table_args__ = (
        CheckConstraint("status in ('unreviewed','confirmed','corrected','excluded')", name="ck_results_status"),
        CheckConstraint("origin in ('extracted','manual')", name="ck_results_origin"),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    origin: Mapped[str] = mapped_column(String(12), default="extracted")
    page_number: Mapped[int | None] = mapped_column(Integer)
    bbox: Mapped[str | None] = mapped_column(String(80))  # x0,y0,x1,y1 as fractions of the page
    section: Mapped[str | None] = mapped_column(EncText)
    method: Mapped[str] = mapped_column(String(24))
    confidence: Mapped[float | None] = mapped_column(Float)
    raw_row: Mapped[str] = mapped_column(EncText)
    raw_name: Mapped[str] = mapped_column(EncText)
    raw_value: Mapped[str] = mapped_column(EncText)
    raw_unit: Mapped[str] = mapped_column(EncText)
    raw_flag: Mapped[str] = mapped_column(EncText)
    # Working copy. Starts equal to the raw text; only the user changes it.
    test_id: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(EncText)
    value: Mapped[str] = mapped_column(EncText)
    unit: Mapped[str] = mapped_column(EncText)
    flag: Mapped[str] = mapped_column(EncText)
    review_reasons: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(12), default="unreviewed")
    created_at: Mapped[str] = mapped_column(String(32), default=now)
    updated_at: Mapped[str] = mapped_column(String(32), default=now, onupdate=now)

    range: Mapped[ReferenceRange] = relationship(cascade="all, delete-orphan", passive_deletes=True, uselist=False)
    corrections: Mapped[list[Correction]] = relationship(cascade="all, delete-orphan", passive_deletes=True, order_by="Correction.id")


class ReferenceRange(Base):
    __tablename__ = "reference_ranges"
    result_id: Mapped[str] = mapped_column(ForeignKey("lab_results.id", ondelete="CASCADE"), primary_key=True)
    raw: Mapped[str] = mapped_column(EncText)
    text: Mapped[str] = mapped_column(EncText)


class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    result_id: Mapped[str] = mapped_column(ForeignKey("lab_results.id", ondelete="CASCADE"), index=True)
    field: Mapped[str] = mapped_column(String(24))
    old: Mapped[str] = mapped_column(EncText)
    new: Mapped[str] = mapped_column(EncText)
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class Explanation(Base):
    __tablename__ = "explanations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(8))
    level: Mapped[str] = mapped_column(String(12))
    generator: Mapped[str] = mapped_column(String(80))
    body: Mapped[str] = mapped_column(EncText)
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class ReportQuestion(Base):
    __tablename__ = "report_questions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(EncText)
    answer: Mapped[str] = mapped_column(EncText)
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class MedicalSource(Base):
    """Provenance of every externally retrieved item."""

    __tablename__ = "medical_sources"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    url: Mapped[str] = mapped_column(String(600), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(300))
    retrieved_at: Mapped[str] = mapped_column(String(32))


class ApiCache(Base):
    __tablename__ = "api_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    body: Mapped[str] = mapped_column(EncText)
    fetched_at: Mapped[str] = mapped_column(String(32), index=True)


class TopicSearch(Base):
    __tablename__ = "topic_searches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query: Mapped[str] = mapped_column(EncText)
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class SavedItem(Base):
    __tablename__ = "saved_items"
    __table_args__ = (CheckConstraint("kind in ('text','topic','term')", name="ck_saved_kind"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    kind: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(EncText)
    body: Mapped[str] = mapped_column(EncText)
    created_at: Mapped[str] = mapped_column(String(32), default=now, index=True)


class AiRecord(Base):
    """Audit trail of AI calls. Metadata only: no prompts and no answers."""

    __tablename__ = "ai_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), index=True)
    task: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(24))
    model: Mapped[str] = mapped_column(String(120))
    prompt_version: Mapped[str] = mapped_column(String(24))
    outcome: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[str] = mapped_column(String(32), default=now)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
