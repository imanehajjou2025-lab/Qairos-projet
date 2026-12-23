"""Schémas : entrée (context bundle) et sorties attendues du modèle, validées avant tout renvoi."""

import re
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: str) -> str:
    return _CONTROL.sub("", text)


class _In(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Entity(_In):
    type: str = Field(min_length=1, max_length=40)
    id: str = Field(min_length=1, max_length=64)
    data: dict[str, Any] = Field(default_factory=dict)


class EngineResult(_In):
    name: str = Field(min_length=1, max_length=100)
    entity: dict[str, Any] | None = None
    value: Any = None
    factors: dict[str, Any] | None = None


class Document(_In):
    doc_id: str = Field(max_length=64)
    title: str = Field(default="", max_length=300)
    page: int | None = None
    excerpt: str = Field(default="", max_length=4000)


class Turn(_In):
    role: Literal["user", "assistant"]
    text: str = Field(default="", max_length=800)


class Conversation(_In):
    """Mémoire bornée d'un dialogue : résumé des anciens échanges + derniers tours.
    Sert uniquement à comprendre les références (« cet actif ») ; ce n'est pas une source de faits."""

    summary: str = Field(default="", max_length=1600)
    turns: list[Turn] = Field(default_factory=list, max_length=8)


class Context(_In):
    conversation: Conversation | None = None
    entities: list[Entity] = Field(default_factory=list, max_length=500)
    engine_results: list[EngineResult] = Field(default_factory=list, max_length=500)
    documents: list[Document] = Field(default_factory=list, max_length=100)


class Bundle(_In):
    request_id: str = Field(min_length=1, max_length=64)
    organization_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(
        min_length=1, max_length=64
    )  # contrat v1.1 : identifie l'utilisateur (quotas)
    user_role: str = Field(default="", max_length=30)
    language: str = Field(default="fr", max_length=8)
    task: str = Field(default="", max_length=60)
    question: str | None = None
    context: Context = Field(default_factory=Context)


# ---- Sorties du modèle (ce que l'on demande au LLM) --------------------------------------------
class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Ref(_Out):
    type: str = Field(max_length=40)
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


class AnswerOut(_Out):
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


class StepOut(_Out):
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


class PlanOut(_Out):
    steps: list[StepOut] = Field(max_length=50)
    missing_info: list[str] = Field(default_factory=list, max_length=20)
    confidence: Literal["low", "medium", "high"] = "low"


def llm_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Schéma transmis au moteur de décodage contraint.

    - `$ref`/`$defs` sont **dépliés** : Ollama n'applique pas `required` aux objets imbriqués référencés
      (constaté avec Qwen2.5-7B : recommandations sans `title`), le dépliage corrige cela ;
    - les bornes de taille sont retirées (grammaire plus simple) : elles restent vérifiées par Pydantic.
    """
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})
    drop = {"maxLength", "minLength", "maxItems", "minItems", "title", "maximum", "minimum", "format",
            "default"}  # fmt: skip

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].rsplit("/", 1)[-1]])
            out: dict[str, Any] = {}
            for k, v in node.items():
                if k in drop and not isinstance(v, dict):  # annotation, pas un nom de propriété
                    continue
                # `properties` associe des NOMS de champs (dont « title ») à des schémas : on garde les noms
                out[k] = {n: walk(sub) for n, sub in v.items()} if k == "properties" else walk(v)
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)  # type: ignore[no-any-return]
