"""Assistant conversationnel (4E) : mémoire bornée, résolution des références, routage d'intention.

Tout est déterministe côté Core : l'IA ne décide ni du module interrogé ni de l'objet visé. Une
conversation est PRIVÉE à son auteur (même organisation, autre utilisateur : introuvable).
"""

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import not_found
from app.models import AiConversation, AiMessage, User

WINDOW = 6  # derniers messages transmis tels quels au modèle
FOLD_AT = 6  # messages hors fenêtre accumulés avant de les replier dans le résumé
TURN_CHARS = 600
SUMMARY_CHARS = 1500
TITLE_CHARS = 80

# Libellé courant → type d'entité connu du Core (le même vocabulaire que /ai/analyze).
NOUNS: dict[str, str] = {
    "actif": "asset", "serveur": "asset", "equipement": "asset", "machine": "asset",
    "service": "service", "risque": "risk", "constat": "technical_finding",
    "vulnerabilite": "technical_finding", "faille": "technical_finding",
    "evaluation": "quantum_assessment", "evaluation quantique": "quantum_assessment",
    "cryptographie": "crypto_asset", "certificat": "crypto_asset",
}  # fmt: skip
_REFERENCE = re.compile(
    r"\b(?:cet|cette|ce|ces|l'|le|la)\s*("
    + "|".join(sorted(map(re.escape, NOUNS), key=len, reverse=True))
    + r")s?\b"
)
_KNOWLEDGE = re.compile(
    r"\b(iso|nist|norme|loi|decret|article|exigence|referentiel|fips|ml-?kem|ml-?dsa|slh-?dsa|"
    r"cndp|dgssi|dnssi|clause|csf|rgpd|cybersecurite)\b|\b05-20\b|\b09-08\b"
)
_SUMMARY = re.compile(
    r"\b(synthese|resume global|tableau de bord|vue d'ensemble|bilan|ou en (est|sommes))\b"
)
SHORT_QUESTION_WORDS = 6


def _fold(text: str) -> str:
    """Minuscules sans accents : le routage ne dépend ni de la casse ni des accents."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("’", "'")


@dataclass
class Route:
    intent: str  # knowledge | summary | entity | chat | clarify
    entities: list[dict[str, str]] = field(default_factory=list)
    clarification: str | None = None


def referenced_types(question: str) -> list[str]:
    seen: list[str] = []
    for m in _REFERENCE.finditer(_fold(question)):
        t = NOUNS[m.group(1)]
        if t not in seen:
            seen.append(t)
    return seen


def last_entities(messages: list[AiMessage]) -> dict[str, dict[str, str]]:
    """Dernière entité citée de chaque type, des plus récents aux plus anciens messages."""
    out: dict[str, dict[str, str]] = {}
    for m in reversed(messages):
        for e in m.entity_refs or []:
            out.setdefault(e["type"], e)
    return out


def route(question: str, explicit: list[dict[str, str]], history: list[AiMessage]) -> Route:
    """Choisit le module : base de connaissances, synthèse, objet précis, ou conversation libre."""
    folded = _fold(question)
    if _KNOWLEDGE.search(folded):
        return Route("knowledge")
    if _SUMMARY.search(folded) and not explicit:
        return Route("summary")
    entities = list(explicit)
    have = {e["type"] for e in entities}
    memory = last_entities(history)
    for t in referenced_types(question):
        if t in have:
            continue
        if t in memory:
            entities.append(memory[t])
            have.add(t)
        elif not explicit:
            label = next(k for k, v in NOUNS.items() if v == t)
            return Route(
                "clarify",
                clarification=(
                    f"Je ne sais pas de quel {label} vous parlez : aucun n'a été évoqué dans cette "
                    "conversation. Sélectionnez-le dans l'interface ou nommez-le."
                ),
            )
    return Route("entity" if entities else "chat", entities=entities)


# --------------------------------------------------------------------------- mémoire bornée
def _clip(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def memory(conv: AiConversation, history: list[AiMessage]) -> dict[str, Any] | None:
    """Résumé des anciens échanges + derniers messages. Texte non fiable : transmis comme donnée."""
    recent = history[-WINDOW:]
    if not recent and not conv.summary:
        return None
    return {
        "summary": conv.summary,
        "turns": [{"role": m.role, "text": _clip(m.content, TURN_CHARS)} for m in recent[-8:]],
    }


def fold_summary(conv: AiConversation, history: list[AiMessage]) -> None:
    """Replie les messages sortis de la fenêtre dans un résumé extractif (sans appel au modèle)."""
    outside = history[:-WINDOW] if len(history) > WINDOW else []
    todo = outside[conv.summarized_count :]
    if len(todo) < FOLD_AT:
        return
    lines = [f"{'Q' if m.role == 'user' else 'R'} : {_clip(m.content, 110)}" for m in todo]
    conv.summary = _clip(
        " | ".join(filter(None, [conv.summary, *lines]))[-SUMMARY_CHARS * 2 :], SUMMARY_CHARS
    )
    conv.summarized_count += len(todo)


# --------------------------------------------------------------------------- accès
def get_own(db: Session, user: User, conversation_id: uuid.UUID) -> AiConversation:
    conv = db.scalar(
        select(AiConversation).where(
            AiConversation.id == conversation_id,
            AiConversation.org_id == user.org_id,
            AiConversation.user_id == user.id,
            AiConversation.archived.is_(False),
        )
    )
    if conv is None:
        raise not_found()
    return conv


def messages_of(db: Session, conv: AiConversation) -> list[AiMessage]:
    return list(
        db.scalars(
            select(AiMessage)
            .where(AiMessage.conversation_id == conv.id, AiMessage.org_id == conv.org_id)
            .order_by(AiMessage.created_at, AiMessage.id)
        )
    )


def add_message(
    db: Session, conv: AiConversation, role: str, content: str, *, intent: str | None = None,
    entities: list[dict[str, str]] | None = None, analysis_id: uuid.UUID | None = None,
) -> AiMessage:  # fmt: skip
    m = AiMessage(
        org_id=conv.org_id, conversation_id=conv.id, role=role, content=content, intent=intent,
        entity_refs=entities or [], analysis_id=analysis_id,
    )  # fmt: skip
    db.add(m)
    db.flush()
    return m


def title_from(question: str) -> str:
    return _clip(question, TITLE_CHARS) or "Nouvelle conversation"
