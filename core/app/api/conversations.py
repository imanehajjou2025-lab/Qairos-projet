"""Assistant conversationnel (4E) : dialogues privés, mémoire bornée, routage d'intention, flux SSE.

L'intention et les objets visés sont décidés ICI (règles déterministes), jamais par le modèle. Chaque
réponse est un brouillon `ai_analyses` (source = ai) lié au message ; rien n'est exécuté.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api import ai as ai_api
from app.db import get_sessionmaker
from app.deps import DbSession, require_permission
from app.errors import forbidden
from app.models import AiAnalysis, AiConversation, AiMessage, User
from app.services import ai as ai_svc
from app.services import audit, rbac
from app.services import conversation as conv_svc
from app.services import knowledge as kb

router = APIRouter(prefix="/ai/conversations", tags=["Assistant IA — conversations"])
Asker = Depends(require_permission("ai.use"))


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    intent: str | None
    entity_refs: list[dict[str, Any]]
    analysis_id: uuid.UUID | None
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class MessageIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    entities: list[ai_api.EntityRef] = Field(default_factory=list, max_length=10)


class TurnOut(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
    analysis: ai_api.AnalysisOut | None


@router.post("", response_model=ConversationOut, status_code=201)
def create(request: Request, db: DbSession, user: User = Asker) -> AiConversation:
    conv = AiConversation(org_id=user.org_id, user_id=user.id)
    db.add(conv)
    db.flush()
    audit.record(db, org_id=user.org_id, user_id=user.id, action="ai.conversation.create",
                 entity_type="ai_conversation", entity_id=conv.id,
                 ip=ai_api.client_ip(request))  # fmt: skip
    db.commit()
    return conv


@router.get("", response_model=list[ConversationOut])
def list_mine(db: DbSession, user: User = Asker) -> list[AiConversation]:
    return list(
        db.scalars(
            select(AiConversation)
            .where(AiConversation.org_id == user.org_id, AiConversation.user_id == user.id,
                   AiConversation.archived.is_(False))
            .order_by(AiConversation.updated_at.desc()).limit(100)
        )
    )  # fmt: skip


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_one(conversation_id: uuid.UUID, db: DbSession, user: User = Asker) -> dict[str, Any]:
    conv = conv_svc.get_own(db, user, conversation_id)
    return {**ConversationOut.model_validate(conv).model_dump(),
            "messages": conv_svc.messages_of(db, conv)}  # fmt: skip


@router.delete("/{conversation_id}", status_code=204)
def archive(conversation_id: uuid.UUID, db: DbSession, user: User = Asker) -> None:
    conv_svc.get_own(db, user, conversation_id).archived = True
    db.commit()


# --------------------------------------------------------------------------- un tour de parole
def _prepare(db: Any, user: User, conv: AiConversation, body: MessageIn) -> tuple[
    conv_svc.Route, list[AiMessage], ai_api.Prepared | None
]:  # fmt: skip
    history = conv_svc.messages_of(db, conv)
    explicit = [{"type": e.type, "id": str(e.id)} for e in body.entities]
    route = conv_svc.route(body.question, explicit, history)
    mem = conv_svc.memory(conv, history)
    prepared: ai_api.Prepared | None = None
    if route.intent == "summary":
        # Droits vérifiés par la préparation ; le texte est écrit par le Core, sans appel au modèle.
        bundle_b = ai_api._prep_summary(db, user, ai_api.SummaryIn())[3]
        route.clarification = conv_svc.summary_text(
            {e["name"].removeprefix("dashboard."): e["factors"] for e in bundle_b.engine_results}
        )
    elif route.intent in ("entity", "chat"):
        refs = [ai_api.EntityRef(type=e["type"], id=uuid.UUID(e["id"])) for e in route.entities]
        prepared = ai_api._prep_chat(db, user, ai_api.ChatIn(question=body.question, entities=refs))
    if prepared is not None and mem:
        prepared[2]["context"]["conversation"] = mem
    return route, history, prepared


def _knowledge_query(question: str, history: list[AiMessage]) -> str:
    """Une question courte (« et pour la loi 09-08 ? ») est complétée par la précédente."""
    if len(question.split()) > conv_svc.SHORT_QUESTION_WORDS:
        return question
    previous = next((m.content for m in reversed(history) if m.role == "user"), "")
    return f"{previous} {question}".strip()[:2000]


def _finish(db: Any, user: User, conv: AiConversation, history: list[AiMessage], route: conv_svc.Route,
            question: str, analysis: AiAnalysis | None, text: str) -> AiMessage:  # fmt: skip
    msg = conv_svc.add_message(db, conv, "assistant", text, intent=route.intent,
                               entities=route.entities, analysis_id=analysis.id if analysis else None)  # fmt: skip
    if not history:
        conv.title = conv_svc.title_from(question)
    conv_svc.fold_summary(conv, [*history, msg])
    conv.updated_at = datetime.now(UTC)
    db.commit()
    return msg


@router.post("/{conversation_id}/messages", response_model=TurnOut, status_code=201)
def post_message(
    conversation_id: uuid.UUID, body: MessageIn, db: DbSession, user: User = Asker
) -> dict[str, Any]:
    conv = conv_svc.get_own(db, user, conversation_id)
    route, history, prepared = _prepare(db, user, conv, body)
    mine = conv_svc.add_message(
        db, conv, "user", body.question, intent=route.intent, entities=route.entities
    )
    db.commit()  # la question est conservée même si le service IA est indisponible
    analysis: AiAnalysis | None = None
    if route.intent in ("clarify", "smalltalk", "summary"):
        text = route.clarification or ""
    elif route.intent == "knowledge":
        if "knowledge.read" not in rbac.effective_permissions(db, user):
            raise forbidden()
        analysis = ai_api._run(kb.ask, db, user, _knowledge_query(body.question, history)).analysis
        db.commit()
        text = analysis.answer
    else:
        if (
            prepared is None
        ):  # jamais : seules clarify, smalltalk et knowledge n'ont pas de contexte
            raise HTTPException(500, "Contexte de conversation manquant")
        analysis = ai_api._ask(db, user, prepared)
        text = analysis.answer
    reply = _finish(db, user, conv, history, route, body.question, analysis, text)
    return {"user_message": mine, "assistant_message": reply, "analysis": analysis}


@router.post("/{conversation_id}/messages/stream")
def post_message_stream(
    conversation_id: uuid.UUID, body: MessageIn, db: DbSession, user: User = Asker
) -> StreamingResponse:
    """Même tour de parole en flux SSE : `user` (message enregistré), puis start/delta, puis `result`
    (réponse validée par le Core) ou `error`. Fermer la connexion annule la génération."""
    conv = conv_svc.get_own(db, user, conversation_id)
    route, history, prepared = _prepare(db, user, conv, body)
    mine = conv_svc.add_message(
        db, conv, "user", body.question, intent=route.intent, entities=route.entities
    )
    db.commit()
    user_event = MessageOut.model_validate(mine).model_dump(mode="json")
    conv_id, question = conv.id, body.question
    if route.intent == "knowledge" and "knowledge.read" not in rbac.effective_permissions(db, user):
        raise forbidden()
    knowledge_query = _knowledge_query(question, history)
    db.close()

    def events() -> Iterator[bytes]:
        yield ai_api._sse("user", user_event)
        session = get_sessionmaker()()
        gen = None
        try:
            conv2 = session.get(AiConversation, conv_id)
            hist2 = conv_svc.messages_of(session, conv2)[
                :-1
            ]  # sans la question qu'on vient d'ajouter
            if route.intent in ("clarify", "smalltalk", "summary", "knowledge"):
                if route.intent == "knowledge":
                    analysis = ai_api._run(kb.ask, session, user, knowledge_query).analysis
                    session.commit()
                    text = analysis.answer
                else:
                    analysis, text = None, route.clarification or ""
                reply = _finish(session, user, conv2, hist2, route, question, analysis, text)
                data = (
                    ai_api.AnalysisOut.model_validate(analysis, from_attributes=True).model_dump(
                        mode="json"
                    )
                    if analysis
                    else None
                )
            else:
                if prepared is None:  # jamais : ces intentions sont traitées plus haut
                    raise HTTPException(500, "Contexte de conversation manquant")
                task, path, bundle, b, q, plan = prepared
                gen = ai_svc.stream(
                    session, user, task=task, path=path, bundle=bundle, b=b, question=q, plan=plan
                )
                analysis, reply, data = None, None, None
                for event, payload in gen:
                    if event == "result":
                        analysis = payload
                        data = ai_api.AnalysisOut.model_validate(
                            payload, from_attributes=True
                        ).model_dump(mode="json")
                        reply = _finish(
                            session, user, conv2, hist2, route, question, analysis, analysis.answer
                        )
                        continue
                    yield (
                        ai_api._sse(event, payload)
                        if event != "ping"
                        else b": ping" + ai_api.NL.encode() * 2
                    )
                if reply is None:
                    return
            yield ai_api._sse(
                "result",
                {
                    "assistant_message": MessageOut.model_validate(reply).model_dump(mode="json"),
                    "analysis": data,
                },
            )
        except HTTPException as exc:
            yield ai_api._sse("error", {"status": exc.status_code, "message": str(exc.detail)})
        finally:
            if gen is not None:
                gen.close()  # client parti : le service annule la génération, aucune réponse n'est enregistrée
            session.close()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})  # fmt: skip
