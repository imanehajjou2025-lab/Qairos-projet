# QAIROS

> « QAIROS — voir le risque d'aujourd'hui, anticiper celui de demain, agir au bon moment. »

Plateforme GRC avec module Q-CLOCK (risque quantique) et registre de preuves signé ML-DSA.
La référence du projet est le brief initial ; le cahier des charges et le parcours
utilisateur sont dans [docs/](docs/).

## Structure

| Dossier | Contenu |
|---|---|
| `core/` | qairos-core (FastAPI) : GRC, Q-CLOCK, registre |
| `ai/` | qairos-ai : RAG, assistant, agent de migration |
| `frontend/` | interface React |
| `contracts/` | OpenAPI, schémas JSON partagés, jeu de démo |
| `infra/` | Docker Compose, conteneurs de laboratoire |
| `docs/` | documentation |

## Démarrage (profil core)

```powershell
Copy-Item .env.example .env   # puis remplacer POSTGRES_PASSWORD et JWT_SECRET
docker compose -f infra/docker-compose.yml --env-file .env --profile core up --build
```

Vérification : <http://localhost:8000/health> renvoie `{"status": "ok", ...}`.
Documentation de l'API : <http://localhost:8000/docs>.

## Laboratoires de démonstration (P14)

```powershell
docker compose -f infra/docker-compose.yml --env-file .env --profile core --profile lab up -d --build
docker compose -f infra/docker-compose.yml --env-file .env exec lab-pqc lab-check lab-legacy
```

| Cible | HTTPS | SSH | Cryptographie |
|---|---|---|---|
| `lab-legacy` | 127.0.0.1:8443 | 127.0.0.1:2222 | RSA-2048, TLS 1.1/1.2, échanges classiques, OpenSSH ancien |
| `lab-pqc` | 127.0.0.1:9443 | 127.0.0.1:2223 | TLS 1.3 X25519MLKEM768, SSH mlkem768x25519 |

Migration de démonstration : `$env:LAB_LEGACY_MODE="pqc"` puis relancer `up -d lab-legacy`.

## Développement de core sans Docker

```powershell
cd core
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
.venv\Scripts\python -m ruff check .
```

## Avancement (plan back-end, section 12 de le brief initial)

- [x] P0 — Squelette : FastAPI, config, SQLAlchemy, Alembic, Docker Compose, `/health`, ruff, pytest
- [x] P1 — Auth JWT, rôles, `current_org`, journal d'audit
- [x] P2 — Actifs (+ import CSV, historique), services, zones, dépendances, flux, `/graph`
- [x] P3 — Propagation de la durée de confidentialité X (+ explication par actif)
- [x] P4 — Périmètres, ingestion d'observations, déduplication, provenance, rattachement
- [x] P14 — Laboratoires `lab-legacy` / `lab-pqc`
- [x] P5 — Connecteurs crypto (sslyze, ssh-audit, code), `crypto_assets`, CBOM CycloneDX 1.6
- [ ] P6 — Horloge quantique (Mosca + Monte Carlo)

## Créer une organisation (amorçage)

Aucun rôle ne couvre plusieurs organisations : la création se fait en ligne de commande.

```powershell
docker compose -f infra/docker-compose.yml --env-file .env --profile core exec core python -m app.cli create-org --name "CHU Atlas" --slug chu-atlas --admin-email admin@chu-atlas.ma --admin-name "Admin CHU"
```

Le mot de passe est demandé au clavier (ou lu dans `QAIROS_ADMIN_PASSWORD`, 12 caractères minimum).
Les tests utilisent une base séparée `qairos_test`, créée et migrée automatiquement.
