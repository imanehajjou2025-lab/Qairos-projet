# Bilan 4B (base de connaissances / RAG) et 4C (analyste cybersécurité et quantique)

Statut : `COMPLETED_PENDING_VALIDATION` (2026-12-24). Rien n'est validé tant que l'utilisatrice ne l'a pas dit.

## 4B — Base de connaissances

| Pièce | Fichier | Rôle |
|---|---|---|
| Modèles + migration `p4b1` | `core/app/models/knowledge.py`, `core/alembic/versions/20261224_p4b1_knowledge_base.py` | `kb_documents`, `kb_chunks` (vecteur pgvector 1024, `tsvector` français), extension `vector`, permissions des organisations existantes |
| Service | `core/app/services/knowledge.py` | extraction txt/md/docx/pdf, découpage ~900 caractères avec recouvrement, signaux d'injection, embeddings par lots, recherche hybride (cosinus + lexical, fusion RRF), abstention, vérification des citations, ingestion des référentiels |
| API | `core/app/api/knowledge.py` | `/knowledge/{status,documents,search,ask,ingest-frameworks,reindex}` |
| Service IA | `ai/qairos_ai/app.py`, `providers/*`, `prompts/knowledge.v1.md` | `POST /v1/embed`, tâche `ask-knowledge` |
| Permissions | `core/app/permissions.py`, `docs/PERMISSIONS_MATRIX.md` | `knowledge.read`, `knowledge.read.confidential`, `knowledge.write`, `knowledge.manage` |

Règles tenues : org + classification filtrées **dans la requête**, avant le classement ; abstention **sans appeler le
modèle** ; citation conservée seulement si le passage existe et si l'extrait en est une sous-chaîne ; les
référentiels ne sont ingérés que sous forme d'identifiants + intitulés courts (jamais le texte des normes) ;
un document importé exige la confirmation des droits ; ses instructions sont signalées, jamais suivies.

**Mesures avec les vrais modèles** (bge-m3 + Qwen2.5-7B, `test_p4b_knowledge_real.py`) :

| Question | Similarité cosinus | Résultat |
|---|---|---|
| En sujet (sauvegardes, document importé) | 0,63 | réponse, citation vérifiée |
| Sur un référentiel (cryptographie, ISO 27002) | 0,48 | trouvé |
| Hors sujet (capitale du Pérou) | 0,20 | abstention, modèle non appelé |

Seuil `kb_min_cosine` : **0,40** au départ (entre 0,20 et 0,48, sur un corpus presque vide), **recalibré à 0,53** en 4F
sur le corpus réel (2 520 passages) : questions du corpus ≥ 0,57, questions hors corpus ≤ 0,49 ; à 0,40, 7 questions
hors sujet sur 12 n'auraient pas provoqué d'abstention (recette de tajine, bitcoin, relativité…). Il se règle par
variable d'environnement et se remesure avec `scripts/ai_quality.py` quand le corpus change beaucoup.

## 4C — Analyste cybersécurité et quantique

Déjà fait en 4A (non refait) : analyse d'un actif, d'un constat, d'un risque (`/ai/analyze`), chat, plan de migration
validé par règles. Ajouts de 4C :

- `POST /ai/explain-scenarios` : le Core exécute les scénarios « et si » Q-CLOCK (moteur existant, scénario « Référence »
  ajouté), l'IA les compare sans rien recalculer.
- `POST /ai/explain-paths` : chemins entre deux actifs + effet d'un isolement (moteurs du graphe), rattachés aux constats.
- **Contrôle des nombres** (`core/app/services/ai_numbers.py`) sur **toutes** les analyses : un nombre absent des
  données est signalé, la confiance passe à « faible » (conversions 0,82 ↔ 82 %, arrondis et dates tolérés).
- Prompt `scenario.v1.md` ; tâches `explain-scenarios` et `explain-paths` dans le service IA.

Test réel (Qwen2.5-7B, 3 min 14) : réponse correcte (« hybride d'abord » réduit l'exposition, 46,8 % → 42,4 %), tous les
chiffres issus du moteur, `unsupported_numbers = []`.

## Tests

| Ensemble | Résultat |
|---|---|
| `core/tests/test_p4b_knowledge.py` (simulé, service IA réel en processus) | 21 réussis |
| `core/tests/test_p4c_ai_analysts.py` | 9 réussis |
| `ai/tests` | 80 réussis, 18 ignorés (vrais modèles) |
| `test_p4b_knowledge_real.py`, `test_p4c_ai_real.py` (`AI_REAL_TESTS=1`) | 1 + 1 réussis |

## Limites connues

- L'embeddeur du mode simulé est un sac de mots : il valide la plomberie, pas la qualité sémantique (mesurée avec bge-m3).
- PDF : seul le texte natif est lu ; un PDF scanné est refusé avec une consigne d'OCR.
- Recherche vectorielle exacte (pas d'index ANN) : suffisant jusqu'à ~50 000 passages.
- Aucune ingestion du texte intégral des documents de `knowledge_sources/` : `INVENTORY.csv` reste à « non », en attente de l'accord de l'utilisatrice.
- Les interfaces (écrans) viennent après 4E.
