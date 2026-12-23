"""Pipeline de génération : admission (quotas, créneau) → prompt → flux du modèle → validation finale.

Garanties (testées) :
- **déconnexion du client / annulation** : le flux amont est fermé (le moteur arrête de calculer),
  le créneau est libéré, les jetons réellement consommés sont comptés ;
- **délai global** et **délai d'inactivité** : code `timeout`, flux fermé ;
- **sortie tronquée** (limite de jetons atteinte) : jamais acceptée, code `output_truncated` ;
- **streaming** : les `delta` sont informatifs ; seul l'événement `result`, émis après validation
  du schéma, fait foi. Une relance après sortie invalide est annoncée par un événement `retry`.
"""

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pydantic import BaseModel, ValidationError

from qairos_ai import guardrails
from qairos_ai.config import Settings
from qairos_ai.errors import AiError
from qairos_ai.prompts import PromptSpec, load
from qairos_ai.providers.base import Delta, Final, GenRequest, LLMProvider, Message
from qairos_ai.quota import QuotaStore, limits_from, quota_error
from qairos_ai.schemas import AnswerOut, PlanOut, llm_json_schema

log = logging.getLogger("qairos_ai")

# tâche (chemin /v1/<tâche>) → (assistant, schéma de sortie)
TASKS: dict[str, tuple[str, type[BaseModel]]] = {
    "analyze": ("analyst", AnswerOut),
    "chat": ("analyst", AnswerOut),
    "ask-knowledge": ("knowledge", AnswerOut),
    "explain-scenarios": ("scenario", AnswerOut),
    "explain-paths": ("scenario", AnswerOut),
    "compliance-gaps": ("reporting", AnswerOut),
    "risk-impact": ("reporting", AnswerOut),
    "audit-prep": ("reporting", AnswerOut),
    "summary": ("reporting", AnswerOut),
    "migration-plan": ("quantum", PlanOut),
}
IsDisconnected = Callable[[], Awaitable[bool]]


@dataclass
class Stats:
    completed: int = 0
    cancelled: int = 0
    timeouts: int = 0
    truncated: int = 0
    invalid_output: int = 0
    errors: int = 0
    rejected_quota: int = 0
    busy: int = 0
    active: int = 0
    tokens_out: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


@dataclass
class _Attempt:
    text: str = ""
    final: Final | None = None
    first_delta_ms: float | None = None


@dataclass
class _Run:
    prompt_tokens: int = 0
    output_tokens: int = 0
    attempts: list[dict[str, Any]] = field(default_factory=list)


def _reason(exc: Exception) -> str:
    """Motif de rejet sans aucune valeur issue du modèle (chemins et types d'erreur seulement)."""
    if isinstance(exc, ValidationError):
        items = [
            f"{'.'.join(str(p) for p in e['loc']) or 'racine'}: {e['type']}"
            for e in exc.errors()[:4]
        ]
        return "schéma non conforme (" + "; ".join(items) + ")"
    return "JSON invalide"


class Pipeline:
    def __init__(self, settings: Settings, provider: LLMProvider, quota: QuotaStore) -> None:
        self.settings, self.provider, self.quota = settings, provider, quota
        self.stats = Stats()
        self._prompts: dict[str, PromptSpec] = {a: load(a) for a in {v[0] for v in TASKS.values()}}

    @property
    def prompt_versions(self) -> dict[str, str]:
        return {a: p.label for a, p in self._prompts.items()}

    # ----------------------------------------------------------------------------------------
    def _messages(
        self,
        spec: PromptSpec,
        prep: guardrails.Prepared,
        schema: dict[str, Any],
        language: str,
        role: str,
    ) -> list[Message]:
        # Ordre voulu : tout ce qui est STATIQUE d'abord (règles, mission, schéma) pour que le moteur
        # réutilise son cache de préremplissage d'une requête à l'autre ; le DYNAMIQUE (date, rôle,
        # langue, marqueur aléatoire) en dernier. Un préfixe variable coûterait ~1 000 jetons par appel.
        system = (
            spec.text
            + "\nSchéma JSON de la réponse :\n"
            + json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
            + f"\n\nContexte de cette requête — date : {date.today().isoformat()} ; rôle de "
            f"l'utilisateur : {role or 'inconnu'} ; langue de réponse : {language}. "
            f"Marqueurs de données : <<<DATA-{prep.nonce} … DATA-{prep.nonce}>>>"
        )
        data = json.dumps(prep.bundle, ensure_ascii=False)
        user = (
            f"QUESTION : {prep.question or '(aucune question : fais l analyse demandée par la mission)'}\n\n"
            f"<<<DATA-{prep.nonce}\n{data}\nDATA-{prep.nonce}>>>"
        )
        return [Message("system", system), Message("user", user)]

    async def _wait_slot(self, lease: str, watcher: asyncio.Task[None]) -> None:
        s = self.settings
        deadline = time.monotonic() + s.ai_queue_wait_seconds
        while True:
            if await self.quota.acquire_slot(
                lease,
                s.ai_max_concurrent_generations,
                s.ai_request_timeout_seconds + s.ai_queue_wait_seconds + 30,
            ):
                return
            if watcher.done():
                raise AiError(499, "cancelled", "Requête annulée par le client.")
            if time.monotonic() >= deadline:
                self.stats.busy += 1
                raise AiError(
                    503,
                    "busy",
                    "Le moteur IA est occupé : réessayez dans un instant.",
                    retry_after=5,
                )
            await asyncio.sleep(0.2)

    async def _next(
        self,
        it: AsyncIterator[Delta | Final],
        watcher: asyncio.Task[None],
        deadline: float,
        started_output: bool,
    ) -> Delta | Final:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AiError(504, "timeout", "Délai maximal de génération dépassé.")
        # Avant le premier jeton, le moteur « préremplit » le prompt (minutes sur CPU) : délai propre.
        idle = (
            self.settings.ai_stream_idle_timeout_seconds
            if started_output
            else self.settings.ai_first_token_timeout_seconds
        )
        nxt = asyncio.ensure_future(it.__anext__())
        try:
            done, _ = await asyncio.wait(
                {nxt, watcher}, timeout=min(idle, remaining), return_when=asyncio.FIRST_COMPLETED
            )
        except BaseException:
            nxt.cancel()
            with contextlib.suppress(BaseException):
                await nxt
            raise
        if nxt in done:
            try:
                return nxt.result()
            except StopAsyncIteration:
                raise AiError(
                    502, "invalid_output", "Le flux du modèle s'est terminé sans fin."
                ) from None
        nxt.cancel()
        with contextlib.suppress(BaseException):
            await nxt
        if watcher in done:
            raise AiError(499, "cancelled", "Requête annulée par le client.")
        msg = (
            "Délai maximal de génération dépassé."
            if deadline - time.monotonic() <= 0.05
            else f"Aucun jeton reçu depuis {idle} s : génération abandonnée."
        )
        raise AiError(504, "timeout", msg)

    async def _attempt(
        self, request: GenRequest, watcher: asyncio.Task[None], deadline: float, out: _Attempt
    ) -> AsyncIterator[dict[str, Any]]:
        started = time.monotonic()
        it = self.provider.stream(request)
        try:
            while True:
                item = await self._next(it, watcher, deadline, out.first_delta_ms is not None)
                if isinstance(item, Delta):
                    if out.first_delta_ms is None:
                        out.first_delta_ms = (time.monotonic() - started) * 1000
                    out.text += item.text
                    yield {"event": "delta", "data": {"text": item.text}}
                else:
                    out.final = item
                    return
        finally:
            with contextlib.suppress(BaseException):
                await it.aclose()  # ferme la connexion amont : le moteur arrête de calculer

    # ----------------------------------------------------------------------------------------
    async def run(
        self, task: str, raw: Any, is_disconnected: IsDisconnected
    ) -> AsyncIterator[dict[str, Any]]:
        """Événements : start, delta*, retry?, result — ou lève AiError."""
        if task not in TASKS:
            raise AiError(404, "unsupported_task", f"Tâche non prise en charge : {task}")
        s = self.settings
        if task == "ask-knowledge":  # seule tâche qui lit des passages de documents
            s = s.model_copy(update={
                "ai_max_output_tokens": s.ai_knowledge_max_output_tokens,
                "ai_max_prompt_tokens": s.ai_knowledge_max_prompt_tokens,
            })  # fmt: skip
        assistant, model_cls = TASKS[task]
        bundle = guardrails.parse_bundle(raw, s)
        spec = self._prompts[assistant]
        schema = llm_json_schema(model_cls)
        overhead = len(spec.text) + len(json.dumps(schema)) + 200
        # un plan de migration n'a pas de question libre : l'ignorer évite de le dérailler (constaté en réel)
        prep = guardrails.prepare(
            bundle, s, overhead, with_question=task != "migration-plan",
            documents_first=task == "ask-knowledge",
        )  # fmt: skip
        if prep.signals:
            log.warning(
                "signaux d'injection détectés request=%s org=%s signaux=%s",
                bundle.request_id,
                bundle.organization_id,
                prep.signals,
            )

        denied = await self.quota.admit(bundle.organization_id, bundle.user_id, limits_from(s))
        if denied:
            self.stats.rejected_quota += 1
            raise quota_error(denied)

        async def _poll() -> None:
            while not await is_disconnected():
                await asyncio.sleep(0.25)

        watcher = asyncio.create_task(_poll())
        lease = uuid.uuid4().hex
        got_slot = False
        usage = _Run()
        t0 = time.monotonic()
        outcome = "error"
        try:
            await self._wait_slot(lease, watcher)
            got_slot = True
            self.stats.active += 1
            queue_ms = int((time.monotonic() - t0) * 1000)
            yield {
                "event": "start",
                "data": {
                    "request_id": bundle.request_id,
                    "model": self.provider.model,
                    "prompt": spec.label,
                    "queue_ms": queue_ms,
                },
            }
            deadline = time.monotonic() + s.ai_request_timeout_seconds
            messages = self._messages(spec, prep, schema, bundle.language, bundle.user_role)
            result: dict[str, Any] | None = None
            for attempt_no in range(1, s.ai_max_attempts + 1):
                req = GenRequest(
                    messages=messages,
                    json_schema=schema,
                    max_tokens=s.ai_max_output_tokens,
                    temperature=s.ai_temperature,
                    seed=s.ai_seed,
                    num_ctx=s.ai_num_ctx,
                )
                att = _Attempt()
                try:
                    async for ev in self._attempt(req, watcher, deadline, att):
                        ev["data"]["attempt"] = attempt_no
                        yield ev
                finally:
                    # jetons comptés même si l'appel est annulé ou expire (estimation si inconnu)
                    est = len(att.text) // 3
                    usage.output_tokens += att.final.output_tokens if att.final else est
                    usage.prompt_tokens += att.final.prompt_tokens if att.final else 0
                final = att.final
                assert final is not None  # noqa: S101 - _attempt ne rend la main qu'avec Final
                usage.attempts.append(
                    {
                        "n": attempt_no,
                        "done_reason": final.done_reason,
                        "first_token_ms": att.first_delta_ms,
                        **final.timings_ms,
                    }
                )
                if final.prompt_tokens and final.prompt_tokens >= s.ai_num_ctx - 8:
                    raise AiError(
                        502,
                        "context_overflow",
                        "Le contexte a rempli la fenêtre du modèle : réponse non fiable, rejetée.",
                    )
                if final.done_reason == "length":
                    self.stats.truncated += 1
                    outcome = "truncated"
                    raise AiError(
                        502,
                        "output_truncated",
                        "La réponse du modèle a été tronquée (limite de jetons) : rejetée.",
                    )
                try:
                    parsed = model_cls.model_validate(
                        guardrails.sanitize_output(json.loads(att.text))
                    )
                    result = parsed.model_dump(mode="json")
                    break
                except (ValueError, ValidationError) as exc:
                    reason = _reason(exc)
                    log.warning(
                        "sortie invalide request=%s essai=%d motif=%s taille=%d",
                        bundle.request_id,
                        attempt_no,
                        reason,
                        len(att.text),
                    )
                    if attempt_no >= s.ai_max_attempts or time.monotonic() >= deadline:
                        self.stats.invalid_output += 1
                        outcome = "invalid_output"
                        raise AiError(
                            502,
                            "invalid_output",
                            f"Sortie du modèle invalide après {attempt_no} essai(s) : {reason}.",
                        ) from exc
                    yield {"event": "retry", "data": {"attempt": attempt_no, "reason": reason}}
                    messages = [
                        *messages,
                        Message("assistant", att.text[:1500]),
                        Message(
                            "user",
                            f"Ta réponse précédente est rejetée : {reason}. "
                            "Réponds uniquement par un objet JSON valide conforme au schéma.",
                        ),
                    ]
            assert result is not None  # noqa: S101
            if prep.trimmed:
                note = (
                    f"{prep.trimmed} élément(s) du contexte n'ont pas été transmis au modèle "
                    "(fenêtre limitée)."
                )
                result["limits"] = f"{note} {result.get('limits') or ''}".strip()
                result["missing_info"] = [*result.get("missing_info", []), note]
            if prep.neutralized:
                note = (
                    f"{prep.neutralized} champ(s) du contexte ressemblaient à des instructions : "
                    "ils ont été neutralisés et ne sont pas utilisés comme faits."
                )
                result["missing_info"] = [*result.get("missing_info", []), note]
            result["request_id"], result["model"] = bundle.request_id, self.provider.model
            result["meta"] = {
                "assistant": assistant,
                "prompt": spec.label,
                "prompt_sha256": spec.sha256,
                "provider": self.provider.name,
                "attempts": usage.attempts,
                "usage": {
                    "prompt_tokens": usage.prompt_tokens,
                    "output_tokens": usage.output_tokens,
                },
                "context_trimmed": prep.trimmed,
                "neutralized_fields": prep.neutralized,
                "injection_signals": prep.signals,
                "latency_ms": int((time.monotonic() - t0) * 1000),
            }
            outcome = "completed"
            self.stats.completed += 1
            yield {"event": "result", "data": result}
        except AiError as exc:
            if exc.code == "timeout":
                self.stats.timeouts += 1
                outcome = "timeout"
            elif exc.code == "cancelled":
                self.stats.cancelled += 1
                outcome = "cancelled"
            elif outcome == "error":
                self.stats.errors += 1
            raise
        except (asyncio.CancelledError, GeneratorExit):
            self.stats.cancelled += 1
            outcome = "cancelled"
            raise
        finally:
            watcher.cancel()
            with contextlib.suppress(BaseException):
                await watcher
            if got_slot:
                self.stats.active -= 1
            self.stats.tokens_out += usage.output_tokens
            with contextlib.suppress(BaseException):
                await asyncio.shield(self._settle(lease, bundle, usage, outcome))

    async def _settle(self, lease: str, bundle: Any, usage: _Run, outcome: str) -> None:
        await self.quota.release_slot(lease)
        await self.quota.add_tokens(
            bundle.organization_id, bundle.user_id, usage.prompt_tokens + usage.output_tokens
        )
        log.info(
            "génération terminée request=%s org=%s issue=%s jetons_sortie=%s",
            bundle.request_id,
            bundle.organization_id,
            outcome,
            usage.output_tokens,
        )

    async def run_to_result(
        self, task: str, raw: Any, is_disconnected: IsDisconnected
    ) -> dict[str, Any]:
        result: dict[str, Any] | None = None
        async for ev in self.run(task, raw, is_disconnected):
            if ev["event"] == "result":
                result = ev["data"]
        assert result is not None  # noqa: S101
        return result
