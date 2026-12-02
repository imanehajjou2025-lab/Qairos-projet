# QAIROS — État d'avancement

Journal de bord du projet. **À mettre à jour à la fin de chaque étape** (et à relire au début de
chaque session). Le plan complet est dans [PLAN.md](PLAN.md), les détails de la solution et les
décisions dans [SOLUTION.md](SOLUTION.md).

Démarrage du projet : **J1 = 2026-12-02** (15 jours, fin prévue J15 = 2026-12-16).

---

## 1. Tableau de bord

| Étape | Intitulé | Qui | État | Branche / commit | Date |
|---|---|---|---|---|---|
| P0 | Squelette core | M1 | ✅ Fait | `core/p0-skeleton` · `7d4b0b7` | 2026-12-02 |
| P1 | Auth JWT, rôles, cloisonnement, journal | M1 | ✅ Fait | `core/p1-auth` · `869c0e7` | 2026-12-02 |
| P2 | Actifs, services, zones, dépendances, flux, `/graph` | M1 | ⏭️ Suivante | — | — |
| P3 | Propagation de X | M1 | ⬜ | — | — |
| P4 | Scopes, observations, déduplication, rattachement | M1 | ⬜ | — | — |
| P5 | Crypto, connecteurs, CBOM | M1 | ⬜ | — | — |
| P6 | Horloge quantique | M1 | ⬜ | — | — |
| P7 | Risques | M1 | ⬜ | — | — |
| P8 | Conformité | M1 | ⬜ | — | — |
| P9 | Audit, preuves, plans | M1 | ⬜ | — | — |
| P10 | Registre ML-DSA | M1 | ⬜ | — | — |
| P11 | Tableaux de bord | M1 | ⬜ | — | — |
| P12 | Démo et robustesse (back-end) | M1 | ⬜ | — | — |
| P13 | Contrats partagés + jeu de démo | M1 + M2 | ⚠️ En retard (prévu J1) | — | — |
| P14 | Labs legacy / pqc | M1 | ⬜ (avant P5) | — | — |
| P15 | WireGuard PC-1 ↔ PC-2 | M1 + M2 | ⬜ | — | — |
| P16–P24 | Frontend | M1 | ⬜ | — | — |
| P25–P32 | Service IA | M2 | ❓ État inconnu (à demander au binôme) | — | — |
| P33–P36 | Intégration et livrables | M1 + M2 | ⬜ | — | — |

**Tests core** : 39 passés · **Lint** : ruff OK · **Pile Docker** : postgres, valkey, core, worker OK.

---

## 2. Journal

### 2026-12-02 (J1) — Cadrage, P0, P1

**Cadrage**
- Lecture de le brief initial, du cahier des charges v3.1 et du parcours utilisateur.
- Dépôt git créé dans `C:\Users\DELL\Documents\QAIROS projet` ; documents déplacés dans `docs/`.
- Incohérences relevées (voir SOLUTION.md § 13) : section 13 du cahier absente, « score de
  crypto-agilité » et CBOMkit absents de le brief initial.

**P0 — Squelette** (`core/p0-skeleton`, commit `7d4b0b7`)
- FastAPI (`app/main.py`), configuration (`app/config.py`), moteur SQLAlchemy (`app/db.py`),
  base déclarative avec mixins UUID / horodatages / `org_id` (`app/models/base.py`).
- Alembic piloté par `DATABASE_URL`, crée le schéma `core`.
- Celery sur Valkey (`app/tasks`, tâche `qairos.ping`).
- `infra/docker-compose.yml` : profils core / ai / full ; Dockerfile Python 3.11 non-root.
- Vérifié : pile démarrée, `/health` = 200 (base OK), tâche Celery aller-retour, schéma `core` créé.
- Problème rencontré : port 5432 déjà pris par un PostgreSQL local → PostgreSQL Docker sur **5433**.

**P1 — Authentification et cloisonnement** (`core/p1-auth`, commit `869c0e7`)
- Tables `organizations`, `users`, `audit_logs` (migration `8190e4df30cc`).
- `app/security.py` (Argon2id, JWT), `app/deps.py` (`CurrentUser`, `CurrentOrg`, `require_roles`,
  `get_in_org`, `client_ip`), `app/errors.py` (messages français), `app/services/audit.py`.
- Routes : `/auth/login`, `/auth/me`, `/organizations`, `/users`, `/audit-log`.
- Commande `python -m app.cli create-org` (création d'organisation + admin).
- Tests (39) sur base `qairos_test` : cloisonnement 404, rôles 403, jetons falsifiés / expirés /
  mauvaise organisation, utilisateur désactivé, changement de rôle immédiat, journalisation.
- Bug corrigé : IP client non valide (« testclient ») faisait échouer l'insertion INET.
- Vérifié dans Docker : migration appliquée, organisation de démo `chu-atlas` créée, connexion et
  `/auth/me` OK, `/users` sans jeton → 401.

**Documentation**
- `docs/PLAN.md` : plan complet P0–P36 + calendrier.
- `docs/SOLUTION.md` : description détaillée + décisions + patterns + points ouverts.
- `docs/AVANCEMENT.md` : ce fichier.

**Prochaine action** : P2 (actifs, import CSV, historique, services, zones, dépendances, flux, `/graph`).
**À faire en parallèle** : figer P13 (contrats) avec le binôme ; préparer P14 (labs) avant P5.

---

## 3. Questions en attente

- État d'avancement du binôme (qairos-ai, référentiels JSON) ?
- Dépôt GitHub distant : à créer, puis pousser `main` + branches ; fusionner P0 et P1 dans `main` ?
- Décider : « score de crypto-agilité » (garder et définir, ou retirer du cahier) ; CBOMkit ou regex en P5.

---

## Modèle d'entrée (à copier pour chaque étape)

```
### AAAA-MM-JJ (Jn) — Pn : titre

**Fait** (branche, commit)
- ...
**Vérifié**
- tests : N passés ; démo / Docker : ...
**Décisions** (reportées aussi dans SOLUTION.md § 10)
- ...
**Problèmes / bugs**
- ...
**Prochaine action**
- ...
```
