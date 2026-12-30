from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Level = Literal["simple", "very_simple", "detailed"]
Lang = Literal["en", "ne", "en_ne"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextIn(In):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]


class SimplifyIn(TextIn):
    level: Level = "simple"
    language: Lang = "en"
    method: Literal["basic", "ai"] = "basic"
    consent: Annotated[str, StringConstraints(max_length=64)] = ""  # token from /text/preview


class CompareIn(In):
    original: str = Field(min_length=1, max_length=20000)
    simplified: str = Field(min_length=1, max_length=40000)


class UrlIn(In):
    url: str = Field(min_length=8, max_length=600)


class TermExplainIn(In):
    level: Level = "simple"
    language: Lang = "en"
    consent: bool = False


class ResultPatch(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None
    range: Short | None = None
    flag: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    status: Literal["unreviewed", "confirmed", "excluded"] | None = None


class ResultNew(In):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    range: Short = ""
    flag: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] = ""
    page: int | None = Field(default=None, ge=1, le=500)


class MetaPatch(In):
    laboratory: Short | None = None
    collected_date: Annotated[str, StringConstraints(pattern=r"^(\d{4}-\d{2}-\d{2})?$")] | None = None
    reported_date: Annotated[str, StringConstraints(pattern=r"^(\d{4}-\d{2}-\d{2})?$")] | None = None


class ExplainIn(In):
    level: Level = "simple"
    language: Lang = "en"
    method: Literal["basic", "ai"] = "basic"


class AskIn(ExplainIn):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    consent: Annotated[str, StringConstraints(max_length=64)] = ""  # token from the preview of this question


class ConsentIn(In):
    agree: bool
    token: Annotated[str, StringConstraints(max_length=64)] = ""  # token from the preview


class PreviewIn(In):
    language: Lang = "en"
    question: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class SaveIn(In):
    kind: Literal["text", "topic", "term"]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    body: dict[str, object]


class KeyIn(In):
    provider: Literal["anthropic", "openai", "gemini", "compatible"]
    key: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)]
