# qairos-ai — service IA de QAIROS

Service **autonome** (FastAPI) placé devant un LLM local. Il n'a **aucun accès à la base du Core** :
le Core lui envoie un *context bundle* borné et cloisonné, puis valide la réponse (références, plans,
droits, traçabilité). Contrat : [`contracts/ai-service.md`](../contracts/ai-service.md) (v1.1).
Architecture et plan : [`docs/PHASE4_REAL_AI_ARCHITECTURE.md`](../docs/PHASE4_REAL_AI_ARCHITECTURE.md) ·
bilan 4A : [`docs/PHASE4A_BILAN.md`](../docs/PHASE4A_BILAN.md).

```
Core ──Bearer──► qairos_ai.app ──► Pipeline ──► LLMProvider ──► Ollama (qwen2.5:7b par défaut)
                   │                 │  garde-fous · quotas · créneaux (Valkey) · délais · validation
                   └ /v1/{analyze|chat|summary|migration-plan}[/stream]      └► MockProvider (tests)
```

## Installation

Prérequis : Python ≥ 3.11, [Ollama](https://ollama.com) (MIT), Valkey (BSD) pour les quotas partagés.

```powershell
cd ai
python -m venv .venv ; .venv\Scripts\pip install -e ".[dev]"      # ou réutiliser core/.venv
ollama pull qwen2.5:7b                                              # ~4,7 Go (Apache 2.0)
```

## Configuration (variables d'environnement, jamais de secret en dur)

| Variable | Défaut | Rôle |
|---|---|---|
| `ENVIRONMENT` | `dev` | `prod` impose jeton, Valkey et un vrai fournisseur |
| `AI_SERVICE_TOKEN` | *(vide)* | jeton Bearer partagé avec le Core (**obligatoire en prod**) |
| `AI_PROVIDER` / `AI_MODEL` | `ollama` / `qwen2.5:7b` | **moteur et modèle : seuls réglages à changer pour changer de modèle** |
| `OLLAMA_URL` | `http://localhost:11434` | |
| `AI_THINK` | `unset` | `false` pour les modèles à raisonnement (Qwen3) |
| `AI_NUM_CTX` / `AI_MAX_OUTPUT_TOKENS` | `6144` / `1024` | fenêtre et plafond de sortie (RAM, latence) |
| `AI_KNOWLEDGE_MAX_OUTPUT_TOKENS` / `AI_KNOWLEDGE_MAX_PROMPT_TOKENS` | `1536` / `3500` | plafonds de la seule base de connaissances |
| `AI_REQUEST_TIMEOUT_SECONDS` | `840` | délai global ; le Core attend `AI_TIMEOUT_SECONDS` (900) |
| `AI_STREAM_IDLE_TIMEOUT_SECONDS` | `90` | délai sans aucun jeton |
| `AI_QUEUE_WAIT_SECONDS` | `20` | attente d'un créneau avant `busy` |
| `AI_MAX_CONCURRENT_GENERATIONS` | `1` | générations simultanées **sur tout le parc d'instances** |
| `AI_QUOTA_BACKEND` | `valkey` | `memory` = mono-instance, interdit en prod |
| `VALKEY_URL` | `redis://localhost:6379/0` | état partagé des quotas et créneaux |
| `AI_QUOTA_REQUESTS_PER_HOUR_USER` / `_ORG` | `30` / `200` | requêtes par heure |
| `AI_QUOTA_TOKENS_PER_DAY_USER` / `_ORG` | `100000` / `500000` | jetons par jour |

Côté Core (`.env`) : `AI_ENABLED=true`, `AI_URL=http://localhost:8001`, `AI_SERVICE_TOKEN=<même jeton>`,
`AI_TIMEOUT_SECONDS=900`.

## Lancement

```powershell
cd ai
$env:AI_SERVICE_TOKEN = "<jeton>" ; $env:VALKEY_URL = "redis://localhost:6379/0"
..\core\.venv\Scripts\python -m uvicorn qairos_ai.app:app_factory --factory --port 8001
```
Plusieurs instances : lancer plusieurs processus avec le même `VALKEY_URL` ; quotas et créneaux sont communs.
Sans modèle (démo / CI) : `AI_PROVIDER=mock AI_QUOTA_BACKEND=memory`.

## Tests

```powershell
cd ai
..\core\.venv\Scripts\python -m pytest                      # unitaires + intégration (Valkey requis pour -m valkey)
$env:AI_REAL_TESTS = "1" ; ..\core\.venv\Scripts\python -m pytest -m real_model -s   # vrai modèle, lent
..\core\.venv\Scripts\python -m qairos_ai.bench --model qwen2.5:7b --out bench.json  # mesures de performance
```
Le dossier `mock/` contient l'ancien service simulé **complet** (sans pipeline), conservé pour les tests du Core.
