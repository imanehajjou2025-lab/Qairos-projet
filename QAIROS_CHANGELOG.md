# QAIROS — Journal chronologique des étapes

Les entrées existantes ne sont jamais supprimées. Détail antérieur à la Phase 1 : `docs/AVANCEMENT.md`.
Modèle : date · étape · objectif · modifications · fichiers · tests · résultats · décisions · état de validation.

---

## 2026-12-07 — Phase 1 : analyse et architecture

- **Objectif** : analyser l'existant et le cahier des charges v1.0, intégrer les évolutions (intelligence par module, Q-THREAT, Q-CONTROL, MAROCOMMERCE, ISO 27005, règles de mémoire et de validation), figer l'architecture cible avant toute implémentation.
- **Modifications** : documentation et contrats uniquement ; **aucun code applicatif modifié**.
- **Fichiers créés** : `QAIROS_PROJECT_MEMORY.md`, `QAIROS_CHANGELOG.md`, `docs/PHASE1_ARCHITECTURE.md` (existant, architecture, interactions, modèle de données, Q-THREAT, Q-CONTROL, référentiels, intégration labs et IA, mapping cahier des charges, planning, risques, décisions), `contracts/lab-package.md`, `contracts/ai-service.md`. **Modifié** : le brief initial (pointeur vers la nouvelle mémoire).
- **Tests** : sans objet (aucun code) ; état de la suite existante inchangé : 175 passés.
- **Résultats** : état réel des modules établi (M1–M5 partiels, M7 presque complet, M6, M8–M14, Q-THREAT, Q-CONTROL absents) ; Q-CLOCK séparé en Quantum Risk Engine et Temporal Engine ; rapprochement Q-THREAT spécifié (CPE, plages de version, fiabilité, revue des cas incertains) ; workflow Q-CONTROL à 7 états avec séparation des tâches technique ; format d'échange MAROCOMMERCE défini ; exigences de référentiel typées (source, version, type, identifiant, contrôles) ; planning par phases avec critères d'acceptation.
- **Décisions proposées** : D1–D9 (voir `docs/PHASE1_ARCHITECTURE.md` § 10) ; choix calendrier A / B.
- **Validation** : `COMPLETED_PENDING_VALIDATION`.

---

## 2026-12-02 — P0 à P5 et P14 (antérieur au processus de phases)

Validés étape par étape par l'utilisatrice (« Oui, lance Px »). Détail : `docs/AVANCEMENT.md`.

| Étape | Résumé | Commit |
|---|---|---|
| P0 | squelette FastAPI, SQLAlchemy 2, Alembic (schéma `core`), Celery / Valkey, Docker Compose, `/health` | `7d4b0b7` |
| P1 | organisations, utilisateurs, journal d'audit, JWT, 5 rôles, cloisonnement 404, CLI `create-org` (39 tests) | `869c0e7` |
| P2 | actifs (CSV, historique), services, zones, dépendances, flux, `/graph` (74 tests) | `4d05e25` |
| P3 | propagation de la durée de confidentialité X (CTE récursive, cycles) (82 tests) | `ca622a0` |
| P4 | scopes, observations (déduplication, provenance, rattachement), contrat `observation.schema.json` v1.0 (130 tests) | `a8d7f48` |
| P14 | labs `lab-legacy` (RSA-2048, TLS 1.2) et `lab-pqc` (X25519MLKEM768, SSH hybride) | `b7f18c9` |
| P5 | classification crypto (règle 7.3), connecteurs sslyze / ssh-audit / code, `crypto_assets`, tâche Celery, CBOM CycloneDX 1.6 validé (175 tests) | `b4f24af` |
