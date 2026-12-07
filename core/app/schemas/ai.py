"""Contrat de sortie du service IA (contracts/ai-service.md § 4-5), validé à la réception."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: str) -> str:
    """Retire les caractères de contrôle : la sortie de l'IA est une donnée, jamais une commande."""
    return _CONTROL.sub("", text)


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Ref(_Out):
    type: str = Field(max_length=30)
    id: str = Field(max_length=64)


class Recommendation(_Out):
    title: str = Field(min_length=1, max_length=300)
    rationale: str = Field(default="", max_length=3000)
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    refs: list[Ref] = Field(default_factory=list, max_length=20)
    assumptions: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("title", "rationale")
    @classmethod
    def _clean(cls, v: str) -> str:
        return clean(v)


class Citation(_Out):
    doc_id: str = Field(max_length=64)
    title: str = Field(default="", max_length=300)
    page: int | None = None
    section: str | None = Field(default=None, max_length=200)
    excerpt: str = Field(default="", max_length=1500)


class AiAnswer(_Out):
    request_id: str = Field(max_length=64)
    model: str = Field(min_length=1, max_length=100)
    answer: str = Field(min_length=1, max_length=20000)
    recommendations: list[Recommendation] = Field(default_factory=list, max_length=20)
    citations: list[Citation] = Field(default_factory=list, max_length=20)
    missing_info: list[str] = Field(default_factory=list, max_length=20)
    confidence: Literal["low", "medium", "high"] = "low"
    limits: str | None = Field(default=None, max_length=2000)

    @field_validator("answer")
    @classmethod
    def _clean(cls, v: str) -> str:
        return clean(v)


class PlanStepIn(_Out):
    order: int = Field(ge=1, le=1000)
    asset_id: str = Field(max_length=64)
    action: str = Field(min_length=1, max_length=500)
    target_algorithm: str = Field(min_length=1, max_length=60)
    depends_on: list[int] = Field(default_factory=list, max_length=20)
    planned_start: date | None = None
    planned_end: date | None = None
    rationale: str = Field(default="", max_length=2000)
    refs: list[Ref] = Field(default_factory=list, max_length=20)

    @field_validator("action", "rationale")
    @classmethod
    def _clean(cls, v: str) -> str:
        return clean(v)


class PlanAnswer(_Out):
    request_id: str = Field(max_length=64)
    model: str = Field(default="inconnu", max_length=100)
    steps: list[PlanStepIn] = Field(max_length=50)
    missing_info: list[str] = Field(default_factory=list, max_length=20)
    confidence: Literal["low", "medium", "high"] = "low"
