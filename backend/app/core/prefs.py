"""User preferences stored in app_settings."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .models import AppSetting


class Prefs(BaseModel):
    onboarded: bool = False
    language: Literal["en", "ne", "en_ne"] = "en"
    ui_language: Literal["en", "ne"] = "en"
    level: Literal["simple", "very_simple", "detailed"] = "simple"
    text_size: Literal["normal", "large"] = "normal"
    local_only: bool = True  # blocks every cloud AI call
    online_sources: bool = True  # MedlinePlus / openFDA lookups the user asks for
    keep_search_history: bool = False
    retention_days: int = Field(default=30, ge=0, le=3650)  # 0 = keep until deleted
    ai_provider: Literal["none", "anthropic", "openai", "gemini", "compatible"] = "none"
    ai_model: str = Field(default="", max_length=120)
    ai_base_url: str = Field(default="", max_length=300)


def load(db: Session) -> Prefs:
    row = db.get(AppSetting, "prefs")
    return Prefs.model_validate(json.loads(row.value)) if row else Prefs()


def save(db: Session, prefs: Prefs) -> None:
    db.merge(AppSetting(key="prefs", value=prefs.model_dump_json()))
    db.commit()
