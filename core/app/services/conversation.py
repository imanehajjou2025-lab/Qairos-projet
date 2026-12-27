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
# « cet actif » désigne un objet précis ; « le risque », « la cryptographie » sont aussi des mots courants.
_DEMONSTRATIVE = re.compile(r"\b(?:cet|cette|ce|ces)\s")
# Question générale sur le post-quantique, sans objet visé : les textes chargés y répondent avec sources.
_PQC = re.compile(r"\b(post[- ]?quantique|pqc)\b")
_SUMMARY = re.compile(
    r"\b(synthese|resume global|tableau de bord|vue d'ensemble|bilan|ou en (est|sommes))\b"
)
SHORT_QUESTION_WORDS = 6

# Messages de politesse : réponse fixe du Core, sans modèle (sinon il recopie la réponse précédente).
# Le message ENTIER doit correspondre : « bonsoir, quels sont mes risques ? » suit le routage normal.
_HELP = (
    "Je peux expliquer un risque, un actif ou une échéance quantique, résumer la situation de "
    "votre organisation, ou chercher dans les lois et normes chargées (réponse avec sources). "
    "Que souhaitez-vous savoir ?"
)
_SMALLTALK: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(bonjour|bonsoir|salut|coucou|hello|hi|salam( (alaykoum|aleykoum|alikom))?)"
                r"( qairos)?( (comment )?(ca va|allez vous|vas tu))?"),
     "Bonjour, je suis l'assistant QAIROS. " + _HELP),
    (re.compile(r"(comment )?(ca va|allez vous|vas tu)"), "Je suis prêt à vous aider. " + _HELP),
    (re.compile(r"(ok |super |parfait |d'accord )?merci( beaucoup| bien| pour (ta|votre) reponse)?"
                r"|ok|d'accord|super|parfait"),
     "Avec plaisir. Avez-vous une autre question ?"),
    (re.compile(r"au revoir|a bientot|a plus|bonne (nuit|soiree|journee)"),
     "Au revoir. Votre conversation reste enregistrée."),
    (re.compile(r"(qui es tu|qui etes vous|que (sais|peux) tu faire|que pouvez vous faire|aide|help)"), _HELP),
)  # fmt: skip


def smalltalk(question: str) -> str | None:
    """Réponse fixe si le message n'est qu'une salutation, un remerciement ou une demande d'aide."""
    words = " ".join(re.sub(r"[^a-z' ]+", " ", _fold(question).replace("-", " ")).split())
    if not words or re.search(r"\d", question):
        return None
    return next((reply for pattern, reply in _SMALLTALK if pattern.fullmatch(words)), None)


def _fold(text: str) -> str:
    """Minuscules sans accents : le routage ne dépend ni de la casse ni des accents."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c)).replace("’", "'")


@dataclass
class Route:
    intent: str  # smalltalk | knowledge | summary | entity | chat | clarify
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
    if reply := smalltalk(question):
        return Route("smalltalk", clarification=reply)
    if _KNOWLEDGE.search(folded):
        return Route("knowledge")
    if _SUMMARY.search(folded) and not explicit:
        return Route("summary")
    entities = list(explicit)
    have = {e["type"] for e in entities}
    memory = last_entities(history)
    pointed = {
        NOUNS[m.group(1)] for m in _REFERENCE.finditer(folded) if _DEMONSTRATIVE.match(m.group(0))
    }
    for t in referenced_types(question):
        if t in have:
            continue
        if t in memory:
            entities.append(memory[t])
            have.add(t)
        elif not explicit and t in pointed:
            label = next(k for k, v in NOUNS.items() if v == t)
            return Route(
                "clarify",
                clarification=(
                    f"Je ne sais pas de quel {label} vous parlez : aucun n'a été évoqué dans cette "
                    "conversation. Sélectionnez-le dans l'interface ou nommez-le."
                ),
            )
    if not entities and _PQC.search(folded):
        return Route("knowledge")
    return Route("entity" if entities else "chat", entities=entities)


# --------------------------------------------------------------------------- synthèse sans modèle
_BANDS = {"4": "critique", "3": "élevé", "2": "moyen", "1": "faible"}


def _bands(by_band: dict[str, int]) -> str:
    return ", ".join(f"{n} de niveau {_BANDS.get(str(k), k)}" for k, n in by_band.items() if n)


def summary_text(sections: dict[str, Any]) -> str:
    """Synthèse écrite par le Core à partir des tableaux de bord : le modèle confondait les chiffres."""
    lines = ["Situation de votre organisation :"]
    if s := sections.get("inventory"):
        lines.append(f"• Actifs : {s['assets']}, dont {s['internet_exposed']} exposés à Internet "
                     f"et {s['critical_assets']} critiques.")  # fmt: skip
    if s := sections.get("findings"):
        detail = f" ({_bands(s['by_band'])})" if _bands(s["by_band"]) else ""
        lines.append(f"• Vulnérabilités ouvertes : {s['open']}{detail} ; "
                     f"exploitées connues (KEV) : {s['open_kev']}.")  # fmt: skip
    if s := sections.get("risks"):
        detail = f" ({_bands(s['by_band'])})" if _bands(s["by_band"]) else ""
        lines.append(f"• Risques : {s['total']}, dont {s['open']} ouverts{detail} ; "
                     f"acceptés : {s['accepted']} ; niveau maximal : {s['max_level']}.")  # fmt: skip
    if s := sections.get("quantum"):
        line = (f"• Quantique : {s['assessed_assets']} actif(s) évalué(s), {s['vulnerable_assets']} "
                f"vulnérable(s), {s['late_assets']} en retard.")  # fmt: skip
        top = s.get("top_priority")
        if top and top.get("deadline_date"):
            line += f" Prochaine échéance de migration : {top['deadline_date']}."
        lines.append(line)
    if s := sections.get("remediations"):
        lines.append(f"• Actions correctives : {s['total']}, dont {s['overdue']} en retard et "
                     f"{s['awaiting_validation']} à valider.")  # fmt: skip
    if s := sections.get("audits"):
        lines.append(f"• Audits : {sum(s['missions'].values())} mission(s), "
                     f"{s['open_findings']} constat(s) ouvert(s).")  # fmt: skip
    if s := sections.get("compliance"):
        for f in s["frameworks"]:
            lines.append(f"• {f['name']} : conformité {f['compliance_rate']:.0%}, "
                         f"évaluation couverte {f['coverage_rate']:.0%}.")  # fmt: skip
    if s := sections.get("ledger"):
        lines.append(f"• Registre de preuves : {s['blocks']} bloc(s), "
                     f"{s['pending_entries']} preuve(s) à sceller.")  # fmt: skip
    return "\n".join(lines)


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
