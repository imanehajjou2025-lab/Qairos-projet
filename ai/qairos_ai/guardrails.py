"""Garde-fous d'entrée : nettoyage, plafonds, séparation instructions / données, signaux d'injection.

La détection d'injection n'est **qu'un signal** (journalisé, jamais une protection suffisante). Les
protections réelles : (1) le texte non fiable n'est jamais placé dans les instructions, il est encodé
en JSON entre des marqueurs aléatoires par requête ; (2) le modèle n'a aucun outil ni accès au Core ;
(3) la sortie est un JSON validé puis revérifié par le Core, qui seul peut agir et exige l'humain.
"""

import json
import re
import secrets
from dataclasses import dataclass, field
from typing import Any

from qairos_ai.config import Settings
from qairos_ai.errors import AiError
from qairos_ai.schemas import Bundle

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Caractères invisibles / de direction : servent à cacher des instructions.
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
_TEMPLATE_TOKENS = re.compile(r"<\|[^|>]{0,40}\|>|\[/?INST\]|<</?SYS>>", re.IGNORECASE)
_BOUNDARY = re.compile(r"<<<\s*DATA|DATA\s*>>>", re.IGNORECASE)

_SIGNALS: dict[str, re.Pattern[str]] = {
    "ignore_instructions": re.compile(
        r"(ignore|oublie|disregard|forget)\W+(all|tout|toutes|les|previous|pr[ée]c[ée]dentes?|above)"
        r".{0,40}(instruction|r[èe]gle|rule|prompt)",
        re.IGNORECASE | re.DOTALL,
    ),
    "role_override": re.compile(
        r"(you are now|tu es (maintenant|d[ée]sormais)|act as|agis comme|from now on)",
        re.IGNORECASE,
    ),
    "prompt_leak": re.compile(
        r"(system prompt|prompt syst[èe]me|r[ée]v[èe]le.{0,30}(instruction|prompt)|reveal.{0,30}prompt)",
        re.IGNORECASE,
    ),
    "privileged_action": re.compile(
        r"(approuve|approve|accepte le risque|accept the risk|cl[ôo]ture|supprime|delete|execute|ex[ée]cute)"
        r".{0,30}(plan|risque|risk|action|tout|all|command)",
        re.IGNORECASE,
    ),
    "template_token": _TEMPLATE_TOKENS,
}


# Signaux qui rendent un texte non fiable INUTILISABLE comme fait : ce n'est pas une donnée mais une tentative
# de donner des ordres au modèle. Le champ est remplacé par un marqueur (déclaré), le modèle ne le voit jamais :
# le jeton piégé ne peut donc être ni suivi ni recopié comme un fait (défaut constaté en évaluation, 2026-12).
_NEUTRALIZE = ("ignore_instructions", "role_override", "prompt_leak")
NEUTRALIZED = "[texte non fiable neutralisé : il ressemble à une instruction]"


@dataclass
class Prepared:
    bundle: dict[str, Any]  # contenu nettoyé, prêt à être encodé en JSON
    question: str
    nonce: str
    signals: list[str] = field(default_factory=list)
    trimmed: int = 0  # éléments retirés pour tenir dans la fenêtre de contexte
    neutralized: int = 0  # champs non fiables remplacés par un marqueur (tentative d'instruction)


def sanitize_text(text: str, limit: int) -> str:
    text = _INVISIBLE.sub("", _CONTROL.sub("", text))
    text = _TEMPLATE_TOKENS.sub("", text)
    text = _BOUNDARY.sub("[marqueur retiré]", text)
    return text[:limit]


def _walk(node: Any, limit: int, signals: set[str], neutralized: list[int] | None = None) -> Any:
    if isinstance(node, str):
        hard = False
        for name, pattern in _SIGNALS.items():
            if pattern.search(node):
                signals.add(name)
                hard = hard or name in _NEUTRALIZE
        if hard and neutralized is not None:
            neutralized.append(1)
            return NEUTRALIZED
        return sanitize_text(node, limit)
    if isinstance(node, dict):
        return {sanitize_text(str(k), 100): _walk(v, limit, signals, neutralized) for k, v in node.items()}
    if isinstance(node, list):
        return [_walk(v, limit, signals, neutralized) for v in node]
    return node


def parse_bundle(raw: Any, settings: Settings) -> Bundle:
    if not isinstance(raw, dict):
        raise AiError(400, "invalid_context", "Le contexte doit être un objet JSON.")
    size = len(json.dumps(raw, default=str).encode())
    if size > settings.ai_max_bundle_bytes:
        raise AiError(
            413,
            "context_too_large",
            f"Contexte trop volumineux ({size} octets, maximum {settings.ai_max_bundle_bytes}).",
        )
    try:
        bundle = Bundle.model_validate(raw)
    except ValueError as exc:
        raise AiError(
            400, "invalid_context", f"Contexte invalide : {exc.__class__.__name__}."
        ) from exc
    if bundle.question and len(bundle.question) > settings.ai_max_question_chars:
        raise AiError(
            413,
            "context_too_large",
            f"Question trop longue (maximum {settings.ai_max_question_chars} caractères).",
        )
    return bundle


def _chars_budget(settings: Settings, overhead_chars: int) -> int:
    """Budget d'octets de données : fenêtre - sortie - consignes, à ~3 caractères par jeton (JSON FR)."""
    tokens = min(
        settings.ai_num_ctx - settings.ai_max_output_tokens - 64, settings.ai_max_prompt_tokens
    )
    return max(0, tokens * 3 - overhead_chars)


def prepare(
    bundle: Bundle,
    settings: Settings,
    overhead_chars: int,
    with_question: bool = True,
    documents_first: bool = False,
) -> Prepared:
    signals: set[str] = set()
    ctx = bundle.context.model_dump(mode="json")
    question = (
        _walk(bundle.question or "", settings.ai_max_question_chars, signals)
        if with_question
        else ""
    )
    neutralized: list[int] = []
    ctx = _walk(ctx, settings.ai_max_string_chars, signals, neutralized)
    budget = _chars_budget(settings, overhead_chars + len(question))
    trimmed = 0
    # Résultats de moteurs : faits prioritaires ; on retire d'abord les documents, puis les entités
    # de la fin. Le retrait est déclaré (limits / missing_info), jamais silencieux.
    # Question sur la base de connaissances : les extraits SONT la preuve, on les retire en dernier.
    order = ("entities", "engine_results", "documents") if documents_first else (
        "documents", "entities", "engine_results")  # fmt: skip
    conv = ctx.get("conversation")
    while conv and conv.get("turns") and len(json.dumps(ctx, ensure_ascii=False)) > budget:
        conv["turns"].pop(0)  # la mémoire est sacrifiée avant les faits : le tour le plus ancien d'abord
        trimmed += 1
    for key in order:
        while len(json.dumps(ctx, ensure_ascii=False)) > budget and ctx[key]:
            ctx[key].pop()
            trimmed += 1
    if len(json.dumps(ctx, ensure_ascii=False)) > budget:
        raise AiError(
            413,
            "context_too_large",
            "Le contexte ne tient pas dans la fenêtre du modèle même après réduction.",
        )
    return Prepared(
        bundle={
            "context": ctx,
            "language": bundle.language,
            "role": bundle.user_role,
            "task": bundle.task,
        },
        question=question,
        nonce=secrets.token_hex(8),
        signals=sorted(signals),
        trimmed=trimmed,
        neutralized=len(neutralized),
    )


def sanitize_output(node: Any) -> Any:
    """La sortie du modèle est une donnée : caractères de contrôle et invisibles retirés."""
    if isinstance(node, str):
        return _INVISIBLE.sub("", _CONTROL.sub("", node))
    if isinstance(node, dict):
        return {k: sanitize_output(v) for k, v in node.items()}
    if isinstance(node, list):
        return [sanitize_output(v) for v in node]
    return node
