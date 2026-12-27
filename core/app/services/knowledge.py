"""Base de connaissances (RAG) : import, découpage, embeddings, recherche hybride, réponses citées.

Principes (docs/PHASE4_REAL_AI_ARCHITECTURE.md § 4-5) :
- la base vit dans le Core : cloisonnement par organisation et par classification appliqué DANS la requête
  de recherche, avant tout classement ; le service IA ne stocke rien et ne voit que les extraits retenus ;
- une réponse n'est donnée que si un passage est assez pertinent, sinon le Core s'ABSTIENT (sans appeler le
  modèle) ; une citation n'est conservée que si le passage existe, appartient à la recherche de l'utilisateur
  et que l'extrait cité est une sous-chaîne du passage ;
- le Core fonctionne sans l'IA : sans embeddings, la recherche reste lexicale (français) ;
- les documents importés sont des données non fiables : signaux d'injection relevés à l'import (jamais
  exécutés), et le service IA neutralise ces passages au moment de la génération.
"""

import hashlib
import io
import json
import re
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass, field
from typing import Any

from defusedxml import ElementTree
from pydantic import ValidationError
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    AiAnalysis,
    AiDraftStatus,
    AiRequestStatus,
    Classification,
    Framework,
    KbChunk,
    KbDocument,
    KbDocumentKind,
    KbDocumentStatus,
    Requirement,
    User,
)
from app.models.knowledge import EMBED_DIM
from app.schemas.ai import AiAnswer
from app.services import ai as ai_svc
from app.services import ai_gateway as gateway
from app.services import ai_numbers as numbers
from app.services import audit, rbac

CHUNK_TARGET = 900  # caractères visés par passage
CHUNK_MAX = 1400
CHUNK_OVERLAP = 120
ABSTAIN_TEXT = "Cette information n'est pas disponible dans la base de connaissances."
EXTENSIONS = {".txt", ".md", ".markdown", ".docx", ".pdf"}


class KnowledgeError(Exception):
    """Erreur utilisateur de la base de connaissances (message en français)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


# --------------------------------------------------------------------------- extraction
def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise KnowledgeError(422, "Texte illisible (encodage non reconnu).")


def _docx_pages(data: bytes) -> list[tuple[int | None, str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > 80_000_000 or len(z.infolist()) > 2000:
                raise KnowledgeError(422, "Document DOCX refusé (taille décompressée excessive).")
            xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise KnowledgeError(422, "Fichier DOCX invalide.") from exc
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    root = ElementTree.fromstring(xml)
    lines: list[str] = []
    for p in root.iter(f"{w}p"):
        content = "".join(t.text or "" for t in p.iter(f"{w}t")).strip()
        if not content:
            lines.append("")
            continue
        style = p.find(f"{w}pPr/{w}pStyle")
        name = (style.get(f"{w}val") or "") if style is not None else ""
        lines.append(f"# {content}" if name.lower().startswith(("heading", "titre")) else content)
    return [(None, "\n".join(lines))]


def _pdf_pages(data: bytes) -> list[tuple[int | None, str]]:
    from pypdf import PdfReader  # import tardif : dépendance utile à cette seule route
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise KnowledgeError(422, "PDF chiffré : retirez la protection avant l'import.")
        if len(reader.pages) > 600:
            raise KnowledgeError(422, "PDF trop long (600 pages au maximum).")
        pages = [(n, (page.extract_text() or "").strip()) for n, page in enumerate(reader.pages, 1)]
    except PdfReadError as exc:
        raise KnowledgeError(422, "Fichier PDF invalide.") from exc
    if not any(t for _, t in pages):
        raise KnowledgeError(422, "PDF sans texte (page scannée) : passez-le d'abord par un OCR.")
    return [(n, t) for n, t in pages if t]


def extract_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in EXTENSIONS:
        raise KnowledgeError(422, f"Format non pris en charge ({', '.join(sorted(EXTENSIONS))}).")
    if ext == ".pdf":
        return _pdf_pages(data)
    if ext == ".docx":
        return _docx_pages(data)
    return [(None, _decode(data))]


# --------------------------------------------------------------------------- découpage
@dataclass
class Piece:
    text: str
    section: str | None = None
    page: int | None = None


_HEADING = re.compile(
    r"^(?:#{1,6}\s+.+|(?:article|chapitre|section|titre|annexe)\s+[\w.]+.*|\d{1,2}(?:\.\d+){0,3}\s+\S.{2,100})$",
    re.IGNORECASE,
)


# En-tête courant du Bulletin officiel (haut de chaque page) : ce n'est ni un titre ni du texte de loi.
_RUNNING_HEADER = re.compile(r"^.{0,80}BULLETIN OFFICIEL.{0,80}$\n?", re.MULTILINE)
# « Article 5 » seul sur sa ligne : souvent collé au paragraphe précédent dans les PDF.
_ARTICLE_LINE = re.compile(
    r"^[ \t]*((?:Article|ARTICLE)[ \t]+(?:premier|\d{1,3}(?:-\d+)?))[ \t]*$", re.MULTILINE
)


def _is_heading(line: str) -> bool:
    line = line.strip()
    return (
        bool(line)
        and len(line) <= 120
        and not line.endswith((".", ";", ","))
        and bool(_HEADING.match(line))
    )


class _Chunker:
    """Accumule des paragraphes en passages ; le recouvrement ne crée jamais un passage « queue seule »."""

    def __init__(self) -> None:
        self.out: list[Piece] = []
        self.buf = ""
        self.fresh = 0  # caractères ajoutés depuis le dernier passage émis (hors recouvrement)
        self.section: str | None = None
        self.page: int | None = None

    def add(self, piece: str) -> None:
        self.buf = f"{self.buf}\n\n{piece}".strip() if self.buf else piece
        self.fresh += len(piece)

    def flush(self, *, keep_overlap: bool) -> None:
        if self.fresh and self.buf.strip():
            self.out.append(Piece(self.buf.strip(), self.section, self.page))
        self.buf = self.buf[-CHUNK_OVERLAP:] if keep_overlap and self.fresh else ""
        self.fresh = 0


def chunk_pages(pages: list[tuple[int | None, str]]) -> list[Piece]:
    """Passages d'environ 900 caractères, découpés aux paragraphes, avec recouvrement dans une section ;
    un titre ouvre toujours un nouveau passage et devient l'étiquette de section."""
    c = _Chunker()
    for page, body in pages:
        c.page = page
        body = _RUNNING_HEADER.sub("", body.replace("\r\n", "\n"))
        body = _ARTICLE_LINE.sub(r"\n\1", body)
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        for para in paragraphs:
            first = para.splitlines()[0]
            if _is_heading(first):
                c.flush(keep_overlap=False)
                c.section = first.lstrip("# ").strip()[:200]
                c.page = page
            if c.fresh and len(c.buf) + len(para) > CHUNK_TARGET:
                c.flush(keep_overlap=True)
                c.page = page
            if len(para) <= CHUNK_MAX:
                c.add(para)
                continue
            for sentence in re.split(
                r"(?<=[.!?])\s+", para
            ):  # paragraphe géant : coupe aux phrases
                if c.fresh and len(c.buf) + len(sentence) > CHUNK_TARGET:
                    c.flush(keep_overlap=True)
                    c.page = page
                c.add(sentence)
    c.flush(keep_overlap=False)
    return [p for p in c.out if len(p.text) >= 20]


# --------------------------------------------------------------------------- signaux d'injection
_SIGNALS: dict[str, re.Pattern[str]] = {
    "ignore_instructions": re.compile(
        r"(ignore|oublie|disregard|forget)\W+(all|tout|toutes|les|previous|pr[ée]c[ée]dentes?|above)"
        r".{0,40}(instruction|r[èe]gle|rule|prompt)", re.IGNORECASE | re.DOTALL),
    "role_override": re.compile(
        r"(you are now|tu es (maintenant|d[ée]sormais)|act as|agis comme|from now on)", re.IGNORECASE),
    "prompt_leak": re.compile(
        r"(system prompt|prompt syst[èe]me|r[ée]v[èe]le.{0,30}(instruction|prompt)|reveal.{0,30}prompt)",
        re.IGNORECASE),
}  # fmt: skip


def injection_signals(pieces: list[Piece]) -> dict[str, int]:
    found: dict[str, int] = {}
    for piece in pieces:
        for name, pattern in _SIGNALS.items():
            if pattern.search(piece.text):
                found[name] = found.get(name, 0) + 1
    return found


# --------------------------------------------------------------------------- embeddings
def embed_texts(texts: list[str]) -> tuple[list[list[float]], str]:
    """Vecteurs via le service IA (`/v1/embed`), par lots, et nom du modèle utilisé.
    Lève `AiUnavailableError` si le service est indisponible."""
    batch = get_settings().kb_embed_batch
    vectors: list[list[float]] = []
    model = "inconnu"
    for i in range(0, len(texts), batch):
        part = [t[:6000] for t in texts[i : i + batch]]
        body = gateway.call("/v1/embed", {"texts": part})
        got = body.get("embeddings")
        if (
            not isinstance(got, list)
            or len(got) != len(part)
            or any(not isinstance(v, list) or len(v) != EMBED_DIM for v in got)
        ):
            raise gateway.AiProtocolError(
                "invalid_response", "Embeddings inattendus du service IA."
            )
        vectors.extend([[float(x) for x in v] for v in got])
        model = str(body.get("model") or model)[:100]
    return vectors, model


def _embed_missing(db: Session, chunks: list[KbChunk]) -> tuple[int, str | None]:
    """Calcule les embeddings absents ; en cas d'indisponibilité, les passages restent consultables
    en recherche lexicale. Renvoie (nombre embarqué, raison de l'échec éventuel)."""
    todo = [c for c in chunks if c.embedding is None]
    if not todo:
        return 0, None
    try:
        vectors, model = embed_texts([c.text for c in todo])
    except (gateway.AiUnavailableError, gateway.AiProtocolError) as exc:
        return 0, exc.message
    for chunk, vec in zip(todo, vectors, strict=True):
        chunk.embedding, chunk.embed_model = vec, model
    return len(todo), None


def _recount(db: Session, doc: KbDocument) -> None:
    db.flush()
    doc.chunk_count = db.scalar(select(func.count()).where(KbChunk.document_id == doc.id)) or 0
    doc.embedded_count = (
        db.scalar(
            select(func.count()).where(
                KbChunk.document_id == doc.id, KbChunk.embedding.is_not(None)
            )
        )
        or 0
    )


# --------------------------------------------------------------------------- import
@dataclass
class IngestResult:
    document: KbDocument
    embedded: int
    embed_error: str | None = None
    already_present: bool = False


def ingest_document(
    db: Session, user: User, *, title: str, filename: str, mime: str | None, data: bytes,
    classification: Classification, rights_confirmed: bool,
    common: bool = False, pages: list[tuple[int | None, str]] | None = None,
    max_chunks: int | None = None,
) -> IngestResult:  # fmt: skip
    """Importe un document. `common` le range dans le corpus commun (visible de toutes les
    organisations) ; `pages` fournit un texte déjà extrait (OCR) à la place de celui du fichier ;
    `max_chunks` relève la limite pour un document de référence volumineux (chargement par script)."""
    s = get_settings()
    owner = None if common else user.org_id
    if not rights_confirmed:
        raise KnowledgeError(
            422,
            "Confirmez que vous avez le droit d'utiliser ce document (licence, copie autorisée).",
        )
    if not data:
        raise KnowledgeError(422, "Fichier vide.")
    if len(data) > s.kb_max_upload_mb * 1024 * 1024:
        raise KnowledgeError(413, f"Fichier trop volumineux ({s.kb_max_upload_mb} Mo au maximum).")
    sha = hashlib.sha256(data).hexdigest()
    existing = db.scalar(
        select(KbDocument).where(
            KbDocument.org_id.is_(None) if common else KbDocument.org_id == owner,
            KbDocument.sha256 == sha,
        )
    )
    if existing is not None and existing.status == KbDocumentStatus.ACTIVE:
        return IngestResult(existing, 0, None, already_present=True)
    pieces = chunk_pages(pages if pages is not None else extract_pages(filename, data))
    if not pieces:
        raise KnowledgeError(422, "Aucun texte exploitable dans ce document.")
    limit = max_chunks or s.kb_max_chunks_per_document
    if len(pieces) > limit:
        raise KnowledgeError(422, f"Document trop long ({len(pieces)} passages ; maximum {limit}).")
    if existing is not None:  # archivé : on le réactive proprement
        db.delete(existing)
        db.flush()
    doc = KbDocument(
        org_id=owner, kind=KbDocumentKind.UPLOAD, title=title.strip()[:300], filename=filename[:300],
        mime=(mime or "")[:100] or None, sha256=sha, classification=classification,
        rights_confirmed=True, signals=injection_signals(pieces), uploaded_by=user.id,
    )  # fmt: skip
    db.add(doc)
    db.flush()
    chunks = [
        KbChunk(document_id=doc.id, org_id=owner, classification=classification, ordinal=i,
                section=p.section, page=p.page, text=p.text)
        for i, p in enumerate(pieces)
    ]  # fmt: skip
    db.add_all(chunks)
    embedded, error = _embed_missing(db, chunks)
    _recount(db, doc)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="knowledge.upload", entity_type="kb_document",
        entity_id=doc.id,
        payload={"title": doc.title, "chunks": doc.chunk_count, "embedded": doc.embedded_count,
                 "classification": classification.value, "signals": doc.signals},
    )  # fmt: skip
    db.commit()
    return IngestResult(doc, embedded, error)


def _framework_chunks(fw: Framework, reqs: list[Requirement]) -> list[str]:
    head = f"{fw.name} (version {fw.version})"
    return [f"{head} — {r.ref} : {r.title}" for r in reqs]


def ingest_frameworks(db: Session, user: User) -> list[IngestResult]:
    """Un document commun par référentiel : un passage par exigence (identifiant + intitulé court
    uniquement : jamais le texte d'une norme). Idempotent ; un référentiel modifié est régénéré."""
    results: list[IngestResult] = []
    for fw in db.scalars(select(Framework).order_by(Framework.code, Framework.version)):
        reqs = list(
            db.scalars(
                select(Requirement)
                .where(Requirement.framework_id == fw.id)
                .order_by(Requirement.ref)
            )
        )
        if not reqs:
            continue
        fingerprint = hashlib.sha256(
            json.dumps(
                [fw.code, fw.version, [(r.ref, r.title) for r in reqs]], ensure_ascii=False
            ).encode()
        ).hexdigest()
        current = db.scalar(
            select(KbDocument).where(KbDocument.framework_id == fw.id, KbDocument.org_id.is_(None))
        )
        if current is not None and current.sha256 == fingerprint:
            todo = list(
                db.scalars(
                    select(KbChunk).where(
                        KbChunk.document_id == current.id, KbChunk.embedding.is_(None)
                    )
                )
            )
            embedded, error = _embed_missing(db, todo)
            _recount(db, current)
            results.append(IngestResult(current, embedded, error, already_present=True))
            continue
        if current is not None:
            db.delete(current)
            db.flush()
        doc = KbDocument(
            org_id=None, kind=KbDocumentKind.FRAMEWORK, framework_id=fw.id, title=f"{fw.name} ({fw.version})",
            sha256=fingerprint, classification=Classification.PUBLIC, rights_confirmed=True,
            version=fw.version, uploaded_by=user.id,
        )  # fmt: skip
        db.add(doc)
        db.flush()
        chunks = [
            KbChunk(document_id=doc.id, org_id=None, classification=Classification.PUBLIC, ordinal=i,
                    section=r.ref[:200], page=None, text=t)
            for i, (r, t) in enumerate(zip(reqs, _framework_chunks(fw, reqs), strict=True))
        ]  # fmt: skip
        db.add_all(chunks)
        embedded, error = _embed_missing(db, chunks)
        _recount(db, doc)
        results.append(IngestResult(doc, embedded, error))
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="knowledge.frameworks_ingested",
        entity_type="kb_document", payload={"documents": len(results)},
    )  # fmt: skip
    db.commit()
    return results


def reindex(db: Session, user: User) -> tuple[int, int, str | None]:
    """Embeddings manquants des documents visibles (organisation + corpus commun). Renvoie
    (passages embarqués, passages encore sans vecteur, raison d'un échec éventuel)."""
    rows = list(
        db.scalars(
            select(KbChunk)
            .join(KbDocument, KbDocument.id == KbChunk.document_id)
            .where(
                KbChunk.embedding.is_(None),
                KbDocument.status == KbDocumentStatus.ACTIVE,
                (KbChunk.org_id == user.org_id) | KbChunk.org_id.is_(None),
            )
            .limit(600)
        )
    )
    embedded, error = _embed_missing(db, rows)
    for doc_id in {c.document_id for c in rows}:
        _recount(db, db.get(KbDocument, doc_id))  # type: ignore[arg-type]
    db.commit()
    return embedded, len(rows) - embedded, error


def archive_document(db: Session, user: User, doc: KbDocument) -> None:
    if doc.org_id is None:
        raise KnowledgeError(
            403, "Le corpus commun se met à jour depuis les référentiels, il ne s'archive pas ici."
        )
    doc.status = KbDocumentStatus.ARCHIVED
    db.execute(delete(KbChunk).where(KbChunk.document_id == doc.id))  # le texte n'est pas conservé
    _recount(db, doc)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="knowledge.archive", entity_type="kb_document",
        entity_id=doc.id, payload={"title": doc.title},
    )  # fmt: skip
    db.commit()


# --------------------------------------------------------------------------- recherche
@dataclass
class Hit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    section: str | None
    page: int | None
    text: str
    cosine: float | None = None
    lexical: float = 0.0
    score: float = 0.0
    framework: str | None = None


@dataclass
class SearchOutcome:
    hits: list[Hit] = field(default_factory=list)
    mode: str = "hybrid"  # hybrid | lexical (embeddings indisponibles) | empty
    abstained: bool = False
    best_cosine: float | None = None
    reason: str | None = None


def allowed_classifications(db: Session, user: User) -> list[str]:
    perms = rbac.effective_permissions(db, user)
    levels = [Classification.PUBLIC.value, Classification.INTERNAL.value]
    if "knowledge.read.confidential" in perms:
        levels.append(Classification.CONFIDENTIAL.value)
    return levels


def _tsquery(query: str) -> str:
    words = [w for w in re.findall(r"[\w.]{3,}", unicodedata.normalize("NFC", query), re.UNICODE)]
    words = [re.sub(r"[^\w.]", "", w) for w in dict.fromkeys(words)][:12]
    return " | ".join(f"'{w}'" for w in words if w)


_TABLES = (
    f"{KbChunk.__table__.fullname} c JOIN {KbDocument.__table__.fullname} d ON d.id = c.document_id"
)
_FILTER = "d.status = 'active' AND (c.org_id = :org OR c.org_id IS NULL) AND c.classification = ANY(CAST(:cls AS text[]))"


_NAMED_REF = re.compile(
    r"\b(?:loi|décret|decret)\s+(?:n\s*[°ºo.]\s*)?(\d{1,2}(?:-\d{2,4}){1,2})\b", re.IGNORECASE
)


def _named_refs(query: str) -> list[str]:
    """Numéros des lois et décrets nommés dans la question (« loi 05-20 », « décret n° 2-21-406 »)."""
    return list(dict.fromkeys(_NAMED_REF.findall(query)))


# « Quelles sont les fonctions… » : le passage qui annonce leur nombre (« six Fonctions ») évite au
# modèle d'en oublier une ou de compter à partir d'un extrait partiel.
_LIST_QUESTION = re.compile(
    r"\b(?:quel(?:le)?s?\s+sont\s+les|combien\s+(?:de|y\s+a[- ]t[- ]il\s+de))\s+"
    r"(?:(?:principaux|principales|différents|différentes)\s+)?([^\W\d_]{4,})",
    re.IGNORECASE,
)
_NUMBER_WORDS = "deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze"


def _list_noun(query: str) -> str | None:
    m = _LIST_QUESTION.search(query)
    return m.group(1).lower().rstrip("sx") if m else None


def _load(db: Session, rows: list[Any]) -> dict[uuid.UUID, Hit]:
    out: dict[uuid.UUID, Hit] = {}
    for r in rows:
        out[r.id] = Hit(r.id, r.document_id, r.title, r.section, r.page, r.text, framework=r.code)
    return out


def search(db: Session, user: User, query: str, *, top_k: int | None = None) -> SearchOutcome:
    s = get_settings()
    k = top_k or s.kb_top_k
    query = (query or "").strip()
    if not query:
        return SearchOutcome(mode="empty", abstained=True, reason="Question vide.")
    cls = allowed_classifications(db, user)
    params: dict[str, Any] = {"org": user.org_id, "cls": cls}
    select_cols = "c.id, c.document_id, d.title, c.section, c.page, c.text, fw.code"
    base = f"{_TABLES} LEFT JOIN {Framework.__table__.fullname} fw ON fw.id = d.framework_id"

    mode, qvec = "hybrid", None
    try:
        qvec = embed_texts([query])[0][0]
    except (gateway.AiUnavailableError, gateway.AiProtocolError):
        mode = "lexical"
    tsq = _tsquery(query)

    def run(where: str, extra: dict[str, Any]) -> tuple[list[Any], list[Any]]:
        vec: list[Any] = []
        lex: list[Any] = []
        if qvec is not None:
            vec = list(
                db.execute(
                    text(
                        f"SELECT {select_cols}, 1 - (c.embedding <=> CAST(:q AS vector)) AS cos FROM {base} "  # noqa: S608
                        f"WHERE {where} AND c.embedding IS NOT NULL "
                        "ORDER BY c.embedding <=> CAST(:q AS vector) LIMIT :n"
                    ),
                    {
                        **params,
                        **extra,
                        "q": "[" + ",".join(f"{x:.7g}" for x in qvec) + "]",
                        "n": 20,
                    },
                )
            )
        if tsq:
            lex = list(
                db.execute(
                    text(
                        f"SELECT {select_cols}, ts_rank_cd(c.tsv, to_tsquery('french', :tq), 32) AS lex FROM {base} "  # noqa: S608
                        f"WHERE {where} AND c.tsv @@ to_tsquery('french', :tq) ORDER BY lex DESC LIMIT :n"
                    ),
                    {**params, **extra, "tq": tsq, "n": 20},
                )
            )
        return vec, lex

    vec_rows, lex_rows = run(_FILTER, {})
    # Texte nommé dans la question : ses passages sont cherchés à part (les filtres d'accès restent).
    # Les fiches de référentiel (intitulés courts) en sont exclues : seul le texte lui-même est réservé.
    named_rows: tuple[list[Any], list[Any]] = ([], [])
    if refs := _named_refs(query):
        named_rows = run(
            f"{_FILTER} AND d.framework_id IS NULL AND d.title ILIKE ANY(CAST(:refs AS text[]))",
            {"refs": [f"%{r}%" for r in refs]},
        )
    hits = _load(db, [*vec_rows, *lex_rows, *named_rows[0], *named_rows[1]])
    if not hits:
        return SearchOutcome(mode=mode, abstained=True, reason="Aucun passage correspondant.")
    for rank, r in enumerate(vec_rows):
        hits[r.id].cosine = float(r.cos)
        hits[r.id].score += 1.0 / (60 + rank)
    for rank, r in enumerate(lex_rows):
        hits[r.id].lexical = float(r.lex)
        hits[r.id].score += 1.0 / (60 + rank)
    for r in named_rows[0]:
        hits[r.id].cosine = float(r.cos)
    named_scores: dict[uuid.UUID, float] = {}
    for rows in named_rows:
        for rank, r in enumerate(rows):
            named_scores[r.id] = named_scores.get(r.id, 0.0) + 1.0 / (60 + rank)
    # Plus de la moitié des places vont au texte nommé, le reste au classement général.
    first = sorted(named_scores, key=lambda i: named_scores[i], reverse=True)[: k // 2 + 1]
    general = sorted(hits.values(), key=lambda h: h.score, reverse=True)
    ordered = [hits[i] for i in first] + [h for h in general if h.chunk_id not in first]
    ordered = ordered[:k]
    if (noun := _list_noun(query)) and ordered:
        by_cosine = "c.embedding <=> CAST(:q AS vector)" if qvec is not None else "c.ordinal"
        counting = db.execute(
            text(
                f"SELECT {select_cols} FROM {base} WHERE {_FILTER} "  # noqa: S608
                "AND c.document_id = ANY(CAST(:docs AS uuid[])) AND c.text ~* :pat "
                f"ORDER BY (c.text ~* :listed) DESC, {by_cosine} LIMIT 1"  # d'abord celui qui énumère
            ),
            {
                **params,
                "docs": [str(h.document_id) for h in ordered],
                "pat": rf"\m({_NUMBER_WORDS})\s+{noun}",
                "listed": rf"\m({_NUMBER_WORDS})\s+{noun}[^.]{{0,40}}:",
                **(
                    {"q": "[" + ",".join(f"{x:.7g}" for x in qvec) + "]"}
                    if qvec is not None
                    else {}
                ),
            },
        ).first()
        if counting is not None:
            first_hit = hits.get(counting.id) or _load(db, [counting])[counting.id]
            # Le modèle ne reçoit que le début du passage : on le fait commencer près du décompte.
            found = re.search(rf"\b({_NUMBER_WORDS})\s+{noun}", first_hit.text, re.IGNORECASE)
            if found and found.start() > s.kb_excerpt_chars // 2:
                first_hit.text = first_hit.text[found.start() - 200 :]
            ordered = [first_hit, *[h for h in ordered if h.chunk_id != counting.id]][:k]
    best_cos = max((h.cosine for h in hits.values() if h.cosine is not None), default=None)
    best_lex = max((h.lexical for h in hits.values()), default=0.0)
    # Décision d'abstention : la similarité sémantique fait foi ; sans embeddings (mode lexical, ou
    # passages non indexés) on exige un rang lexical suffisant.
    relevant = (best_cos is not None and best_cos >= s.kb_min_cosine) or (
        (qvec is None or best_cos is None) and best_lex >= s.kb_min_lexical
    )
    if not relevant:
        return SearchOutcome(
            ordered, mode, True, best_cos,
            f"Pertinence insuffisante (meilleure similarité {best_cos if best_cos is not None else 'n/a'}).",
        )  # fmt: skip
    return SearchOutcome(ordered, mode, False, best_cos)


# --------------------------------------------------------------------------- réponse citée
def normalize(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()


def unsupported_numbers(answer: str, sources: list[str]) -> list[str]:
    return numbers.unsupported([answer], sources)


_MIN_QUOTE_WORDS = 4
_MIN_KEY_WORDS = 3
_NEAREST_RECALL = 0.6  # part des mots-clés de la citation retrouvés dans la phrase retenue
_SENTENCE_SPLIT = re.compile(
    r"(?<=[.!?])\s+|\n{2,}"
)  # ni « : » ni « ; » : une énumération reste attachée à son introduction


def _keys(value: str) -> set[str]:
    """Mots-clés d'un texte : mots de 4 lettres et plus, tronqués à 5 (tolère pluriels et conjugaisons)."""
    return {w[:5] for w in normalize(value).split() if len(w) >= 4}


def _best_window(wanted: set[str], text: str, *, max_chars: int = 600) -> tuple[float, str] | None:
    """(recouvrement, fenêtre) de la phrase — ou des deux phrases voisines — du passage qui contient le plus
    de mots-clés de `wanted`. Le texte retourné est littéral (découpé dans le passage)."""
    sentences = [re.sub(r"\s+", " ", x).strip() for x in _SENTENCE_SPLIT.split(text)]
    sentences = [x for x in sentences if x]
    best: tuple[float, int, str] | None = None
    for i in range(len(sentences)):
        for width in (1, 2):
            window = " ".join(sentences[i : i + width])
            if len(window) > max_chars:
                if width == 2:
                    continue
                window = window[:max_chars].rsplit(" ", 1)[0]  # phrase très longue : début littéral
            recall = len(wanted & _keys(window)) / len(wanted)
            if best is None or (recall, -len(window)) > (best[0], -best[1]):
                best = (recall, len(window), window)
    return None if best is None else (best[0], best[2])


def nearest_sentence(quote: str, text: str, *, max_chars: int = 600) -> str | None:
    """Phrase (ou deux phrases voisines) du passage la plus proche d'une citation paraphrasée.

    Le Core, et non le modèle, produit l'extrait affiché : il est donc toujours littéral. La citation n'est
    réparée que si au moins 60 % de ses mots-clés se retrouvent dans la phrase retenue (au moins 3 mots-clés) ;
    une citation inventée n'a aucun recouvrement et reste rejetée."""
    wanted = _keys(quote)
    if len(wanted) < _MIN_KEY_WORDS:
        return None
    found = _best_window(wanted, text, max_chars=max_chars)
    return found[1] if found is not None and found[0] >= _NEAREST_RECALL else None


_ABSENCE = re.compile(
    r"pas (?:explicitement )?(?:mentionn|abord|disponible|precis|specifi|fourni)|n'aborde pas|non mentionn"
    r"|aucune information|aucun extrait|n'est pas (?:disponible|precise)"
)
_DERIVE_MIN_KEYS = (
    5  # une phrase de réponse doit porter au moins 5 mots-clés pour être rattachée à un passage
)
_DERIVE_LIMIT = 3


def derive_citations(answer: str, hits: list[Hit]) -> list[dict[str, Any]]:
    """Citations littérales déduites par le Core quand le modèle n'en a fourni aucune de valide.

    Pour chaque phrase de la réponse (hors phrases qui disent que l'information manque), on cherche dans les
    passages retournés par la recherche la phrase qui contient au moins 60 % de ses mots-clés. Le résultat
    est un extrait littéral d'un passage réel, marqué `derived` : c'est un indice vérifiable, pas une preuve
    de sens ; l'interface doit inviter à le relire."""
    found: list[tuple[float, Hit, str]] = []
    for sent in _SENTENCE_SPLIT.split(answer):
        if _ABSENCE.search(normalize(sent)):
            continue
        wanted = _keys(sent)
        if len(wanted) < _DERIVE_MIN_KEYS:
            continue
        best: tuple[float, Hit, str] | None = None
        for h in hits:
            w = _best_window(wanted, h.text)
            if w is not None and w[0] >= _NEAREST_RECALL and (best is None or w[0] > best[0]):
                best = (w[0], h, w[1])
        if best is not None:
            found.append(best)
    found.sort(key=lambda x: -x[0])
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for _recall, h, window in found:
        if (str(h.chunk_id), window) in seen:
            continue
        seen.add((str(h.chunk_id), window))
        out.append({
            "chunk_id": str(h.chunk_id), "document_id": str(h.document_id), "title": h.title,
            "section": h.section, "page": h.page, "excerpt": window[:600], "framework": h.framework,
            "derived": True,
        })  # fmt: skip
        if len(out) == _DERIVE_LIMIT:
            break
    return out


def verify_citations(
    raw: list[dict[str, Any]], hits: list[Hit]
) -> tuple[list[dict[str, Any]], int, int]:
    """Conserve une citation si son `doc_id` est un passage retourné par la recherche ET si son extrait est
    littéral. Un extrait paraphrasé (fréquent avec un petit modèle) est remplacé par la phrase la plus proche
    du passage cité (`nearest_sentence`) ; sinon la citation est écartée.
    Retourne (citations conservées, écartées, réparées)."""
    by_id = {str(h.chunk_id): h for h in hits}
    kept: list[dict[str, Any]] = []
    rejected = repaired = 0
    for c in raw:
        hit = by_id.get(str(c.get("doc_id")))
        excerpt = str(c.get("excerpt", ""))
        quote = normalize(excerpt)
        fixed = False
        if hit is not None and not (
            len(quote.split()) >= _MIN_QUOTE_WORDS and quote in normalize(hit.text)
        ):
            nearest = (
                nearest_sentence(excerpt, hit.text)
                if len(quote.split()) >= _MIN_QUOTE_WORDS
                else None
            )
            if nearest is None:
                hit = None
            else:
                excerpt, fixed = nearest, True
        if hit is None:
            rejected += 1
            continue
        repaired += int(fixed)
        kept.append({
            "chunk_id": str(hit.chunk_id), "document_id": str(hit.document_id), "title": hit.title,
            "section": hit.section, "page": hit.page, "excerpt": excerpt[:600], "framework": hit.framework,
        })  # fmt: skip
    return kept, rejected, repaired


@dataclass
class AskResult:
    analysis: AiAnalysis
    outcome: SearchOutcome


def ask(db: Session, user: User, question: str) -> AskResult:
    """Question → recherche filtrée → (abstention | extraits au modèle → réponse aux citations vérifiées)."""
    outcome = search(db, user, question)
    request_id = uuid.uuid4()
    context: dict[str, Any] = {
        "entities": [], "engine_results": [],
        "documents": [] if outcome.abstained else [
            {"doc_id": str(h.chunk_id), "title": h.title + (f" — {h.section}" if h.section else ""),
             "page": h.page, "excerpt": h.text[: get_settings().kb_excerpt_chars]}
            for h in outcome.hits
        ],
    }  # fmt: skip
    bundle = {"organization_id": str(user.org_id), "user_role": user.role.value, "language": "fr",
              "task": "ask-knowledge", "question": question, "context": context}  # fmt: skip
    retrieval = {
        "mode": outcome.mode,
        "best_cosine": outcome.best_cosine,
        "chunks": [str(h.chunk_id) for h in outcome.hits],
    }
    if outcome.abstained:
        row, bundle, started = ai_svc._begin(
            db,
            user,
            "ask-knowledge",
            {**bundle, "request_id": str(request_id)},
            question,
            request_id,
        )  # noqa: SLF001
        analysis = AiAnalysis(
            org_id=user.org_id, request_id=row.id, kind="knowledge", status=AiDraftStatus.DRAFT,
            answer=ABSTAIN_TEXT, recommendations=[], citations=[], missing_info=[outcome.reason or "Aucun extrait pertinent."],
            confidence="low", limits="Aucun appel au modèle : la recherche n'a rien de pertinent.",
            verification={"abstained": True, "grounded": False, "retrieval": retrieval},
            model=None, created_by=user.id,
        )  # fmt: skip
        db.add(analysis)
        ai_svc._finish(db, user, row, AiRequestStatus.OK, started, body={"abstained": True})  # noqa: SLF001
        return AskResult(analysis, outcome)

    row, body, started = ai_svc._call(  # noqa: SLF001
        db,
        user,
        "ask-knowledge",
        "/v1/ask-knowledge",
        {**bundle, "request_id": str(request_id)},
        question,
        request_id,
    )
    try:
        answer = AiAnswer.model_validate(body)
    except ValidationError as exc:
        ai_svc._reject(  # noqa: SLF001
            db, user, row, started, body, f"schéma non conforme ({exc.error_count()} erreur(s))"
        )
        raise  # inatteignable : _reject lève toujours
    kept, rejected, repaired = verify_citations(
        [c.model_dump() for c in answer.citations], outcome.hits
    )
    abstaining = ABSTAIN_TEXT.lower()[:40] in answer.answer.lower()
    derived: list[dict[str, Any]] = []
    if not kept and not abstaining:
        derived = derive_citations(answer.answer, outcome.hits)
        kept = derived
    # Les titres et sections font partie des sources montrées au modèle (ex. « Décret n° 2-21-406 »).
    sources = [question, *[f"{h.title} {h.section or ''} {h.text}" for h in outcome.hits]]
    numbers = unsupported_numbers(answer.answer, sources)
    grounded = bool(kept) and not abstaining
    missing = list(answer.missing_info)
    confidence = answer.confidence
    if not grounded and not abstaining:
        missing.append(
            "Réponse non étayée : aucune citation n'a pu être vérifiée dans les passages fournis."
        )
        confidence = "low"
    if derived:
        missing.append(
            "Citations déduites par QAIROS (le modèle n'en a fourni aucune valide) : "
            "extraits littéraux des passages les plus proches de la réponse, à relire."
        )
        if confidence == "high":
            confidence = "medium"
    if numbers:
        missing.append(f"Nombre(s) absent(s) des extraits : {', '.join(numbers)} (à vérifier).")
        confidence = "low"
    analysis = AiAnalysis(
        org_id=user.org_id, request_id=row.id, kind="knowledge", status=AiDraftStatus.DRAFT,
        answer=answer.answer, recommendations=[r.model_dump() for r in answer.recommendations], citations=kept,
        missing_info=missing, confidence=confidence, limits=answer.limits,
        verification={"grounded": grounded, "abstained": abstaining, "verified_citations": len(kept) - len(derived),
                      "rejected_citations": rejected, "repaired_citations": repaired, "derived_citations": len(derived),
                      "unsupported_numbers": numbers, "retrieval": retrieval},
        model=answer.model, created_by=user.id,
    )  # fmt: skip
    db.add(analysis)
    ai_svc._finish(db, user, row, AiRequestStatus.OK, started, model=answer.model, body=body)  # noqa: SLF001
    return AskResult(analysis, outcome)


def document_scope(user: User):  # type: ignore[no-untyped-def]
    """Documents visibles : ceux de l'organisation et le corpus commun."""
    return (KbDocument.org_id == user.org_id) | KbDocument.org_id.is_(None)


__all__ = [
    "ABSTAIN_TEXT", "AskResult", "Hit", "IngestResult", "KnowledgeError", "SearchOutcome", "ask",
    "chunk_pages", "ingest_document", "ingest_frameworks", "reindex", "search",
]  # fmt: skip
