"""Strict shapes for model output. Unknown fields and missing fields are rejected."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

Safety = Literal["informational", "unsafe"]
Lang = Literal["en", "ne", "en_ne"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TermNote(Strict):
    term: str
    meaning: str


class SimplifyOut(Strict):
    simplified: str
    terms: list[TermNote]
    uncertain: list[str]
    language: Lang
    safety_class: Safety


class TermOut(Strict):
    explanation: str
    language: Lang
    safety_class: Safety


class ReportItem(Strict):
    result_id: str
    text: str


class ReportOut(Strict):
    summary: str
    items: list[ReportItem]
    language: Lang
    safety_class: Safety


class AnswerOut(Strict):
    answer: str
    basis: Literal["report", "general", "both", "not_available"]
    result_ids: list[str]
    source_ids: list[str]
    language: Lang
    safety_class: Safety
