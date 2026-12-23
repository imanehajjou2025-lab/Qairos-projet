# QAIROS — Mémoire permanente du projet

Référence centrale, à **lire au début de chaque session** puis à mettre à jour à la fin de chaque étape principale.
Historique chronologique : [QAIROS_CHANGELOG.md](QAIROS_CHANGELOG.md). Détail de la Phase 1 : [docs/PHASE1_ARCHITECTURE.md](docs/PHASE1_ARCHITECTURE.md).
Anciens documents (historique, partiellement remplacés) : le brief initial (brief initial), `docs/PLAN.md`, `docs/AVANCEMENT.md`, `docs/SOLUTION.md`.
Règle : cette mémoire décrit **ce qui existe réellement** ; une fonctionnalité prévue n'y figure jamais comme faite.

## 1. Projet

- **QAIROS** : plateforme GRC intelligente (gouvernance, risques, conformité) avec **Q-CLOCK** (risque quantique et temps) et un registre de preuves signé ML-DSA-65.
- Deux questions : « où suis-je exposé ? » (socle GRC) et « quand le serai-je ? » (Q-CLOCK).
- Cas d'étude : entreprise fictive **MAROCOMMERCE** (DC01 Windows Server 2022, CLIENT01 Windows 10, WEB01 Ubuntu 22.04 avec Nginx, application e-commerce, PostgreSQL, Lynis, OpenSCAP). Données fictives.
- Langue : interface et documentation en français ; code, identifiants, tables et API en anglais.
- Délai souhaité : 10 jours **mais la qualité prime** (décision de l'utilisatrice, 2026-12-07).

## 2. Principes non négociables

1. Cloisonnement par organisation : tout objet porte `org_id` ; accès hors organisation → **404**.
2. Humain dans la boucle : l'IA ne valide, n'approuve, ne vérifie, ne clôt, n'accepte rien ; ses sorties sont des brouillons (`draft`, `source=ai`).
3. Moteurs métier **déterministes** pour tout résultat vérifiable (risque, criticité, applicabilité, conformité, échéance quantique) ; l'IA explique et recommande.
4. Provenance de toute observation (source, version du connecteur, horodatage, périmètre, SHA-256, confiance, vérification) ; jamais supprimée à la déduplication.
5. Aucun scan hors `scope` autorisé ; connecteurs sans commande arbitraire (`subprocess` sans shell).
6. Rapports et documents importés = données non fiables ; les secrets détectés ne sont jamais stockés.
7. Le Core fonctionne sans le service IA.
8. Reproductibilité (Monte Carlo : graine) et hypothèses affichées.
9. Tout est gratuit / open source ; normes ISO protégées : identifiants et intitulés courts seulement.
10. Une conformité n'est jamais présentée comme acquise sans preuve ; le score de couverture n'est pas une certification.

## 3. Architecture et stack

```
frontend (React) → qairos-core (FastAPI) ⇄ qairos-ai (FastAPI)
                    PostgreSQL (core) · Valkey+Celery · stockage preuves · clé ML-DSA     PostgreSQL+pgvector (ai) · Ollama
Kali VM : Nmap, OpenVAS, ZAP · Trivy, Gitleaks, Checkov   |   PC 2 : MAROCOMMERCE (VirtualBox) + prototype IA autonome
```
Python 3.11, FastAPI, SQLAlchemy 2 (sync, psycopg3), Alembic (schéma `core`), Pydantic v2, Celery/Valkey, PostgreSQL 16 (pgvector), liboqs-python (à venir), sslyze 7, ssh-audit, CycloneDX 1.6, WeasyPrint, Docker Compose (profils `core`, `lab`, `ai`, `full`), React/TypeScript/Tailwind/React Flow (phase frontend ; le design visuel viendra des ressources de l'ancienne plateforme, **design seulement**).
Structure `core/app/` : `api/`, `models/`, `schemas/`, `services/<domaine>/`, `connectors/`, `tasks/`, et **`engines/`** (moteurs purs, nouveau). Q-CLOCK = `engines/quantum/risk_engine` + `engines/quantum/temporal_engine`, sans dépendance entre eux.

## 4. Répartition du travail

| | Moi (responsable QAIROS) | Camarade |
|---|---|---|
| Livre | QAIROS (core, frontend, base, imports, intégration IA, démo) | **prototype IA** autonome (ZIP, doc, cas de test) + **MAROCOMMERCE** (VM, snapshots, rapports Lynis / OpenSCAP, scénarios, corrections) |
| Interdit | — | modifier le dépôt principal |
| Contrats | [contracts/lab-package.md](contracts/lab-package.md), [contracts/ai-service.md](contracts/ai-service.md) (v0.1, à valider) | s'y conformer |

Éléments livrés par la camarade : **aucun à ce jour** (prototype IA et MAROCOMMERCE : état inconnu).

## 5. Décisions architecturales

Détail et justifications : `docs/PHASE1_ARCHITECTURE.md` § 2, 5, 10.
- D1 validateur déterministe d'IA dans `core` · D2 tables de référence globales sans `org_id` (CVE, KEV, EPSS, référentiels, bibliothèque de contrôles) · D3 `org_id` conservé (= `organization_id` du cahier) · D4 types d'observation `configuration`, `software`, `secret` (contrat v1.1, ajout seul) · D5 `overdue` = état dérivé · D6 un rôle principal par utilisateur, SoD contrôlée par action · D7 référentiels rédigés en JSON versionné, lois marocaines `source_verified=false` tant que non vérifiées · D8 cette mémoire remplace PLAN / AVANCEMENT · D9 Phase 3 découpée en 3A–3F validées une à une.
**Statut : D1–D9 proposées, en attente de validation (Phase 1).**
Décisions antérieures conservées (P0–P5, voir `docs/SOLUTION.md` § 10) : JWT HS256 + rôle relu en base ; 404 hors organisation ; X calculée à la demande par CTE ; `dedup_key` calculée par core ; provenance dans `observation_sightings` ; inventaire crypto avec `retired_at` (jamais supprimé) ; connecteurs sans shell ; port Postgres hôte 5433.

## 6. Modèle de données

Existant (migrations `8190e4df30cc`, `995393a83e76`, `cf4df0946e71`, `72d76f0f2984`) : `organizations`, `users`, `audit_logs`, `assets`, `asset_history`, `zones`, `business_services`, `service_assets`, `dependencies`, `flows`, `scopes`, `observations`, `observation_sightings`, `observation_matches`, `crypto_assets`, `tasks`.
Cible (≈ 60 tables, par domaine) : voir `docs/PHASE1_ARCHITECTURE.md` § 4.

## 7. API existante (préfixe `/api/v1`)

`/health` · `/auth/login`, `/auth/me` · `/organizations` · `/users` · `/audit-log` · `/assets` (+ `/{id}/history`, `/{id}/confidentiality`, `/import`) · `/services` (+ `/{id}/assets`) · `/zones` · `/dependencies` · `/flows` · `/graph` · `/scopes` (+ `/check`) · `/observations` (+ `/uncertain`, `/{id}/match`) · `/crypto/scan` (202), `/crypto/assets`, `/crypto/cbom`, `/crypto/code-scan` · `/tasks/{id}` · Phase 2 : `/roles` (+ `/matrix`), `/permissions`, `/sod-rules`, `/users/{id}/roles|permissions|activity|revoke-sessions|service-token`, `/auth/logout|sessions`, `/access-analysis`, `/access-reviews`, `/events`, `/evidence` (+ `/download`, `/verify`, `/links`), `/imports/packages`, `/imports`, `/reference-imports`.
Routes cibles : `docs/PHASE1_ARCHITECTURE.md` (spec des modules) ; les routes existantes ne sont pas renommées.

## 8. État d'avancement

Statuts : `NOT_STARTED` · `IN_PROGRESS` · `COMPLETED_PENDING_VALIDATION` · `VALIDATED` · `BLOCKED`.

| Phase | Contenu | Statut |
|---|---|---|
| Travaux antérieurs P0–P5, P14 | squelette, auth, actifs / services / graphe, propagation X, observations, labs, crypto / CBOM (175 tests) | `VALIDATED` (étape par étape par l'utilisatrice ; à reconfirmer à la validation de la Phase 1) |
| **1** Analyse et architecture | livrables du 2026-12-07 | `VALIDATED` (2026-12-22, explicitement par l'utilisatrice) |
| 2 Fondations (compléments, M1 complet) | RBAC en données, sessions révocables, comptes de service IA, SoD, analyse et revues d'accès, événements, preuves, noyau d'import, référentiels tracés, moteur `overdue`, contrat v1.1 | `VALIDATED` (2026-12-07, avec réserves traitées en Phase 3 ter) |
| 3A Inventaire et collecte | importeurs nmap / trivy / lynis / OpenVAS, exposition, candidats d'actifs, chemins et what-if | `COMPLETED_PENDING_VALIDATION` |
| 3B Vulnérabilités et Q-THREAT | catalogues CVE/KEV/EPSS, applicabilité, priorisation, constats | `COMPLETED_PENDING_VALIDATION` |
| 3C M7 et Q-CLOCK | Mosca / Monte Carlo, moteur temporel, horloge, calque du graphe, préparation PQC | `COMPLETED_PENDING_VALIDATION` |
| 3D Risques et conformité | risques ISO 27005, projection quantique, référentiels, contrôles, synthèse | `COMPLETED_PENDING_VALIDATION` |
| 3E Audit, Q-CONTROL, preuves | registre ML-DSA-65 (Merkle, chaînage, vérification), remédiations à 7 états avec SoD, missions d'audit | `COMPLETED_PENDING_VALIDATION` |
| 3F Reporting | tableaux de bord par rôle, rapport de synthèse JSON | `COMPLETED_PENDING_VALIDATION` |

**Écarts et limites Phase 3 (à valider)** : pas de numpy (Monte Carlo en `random.Random` à graine) ; valeur d'enum `regulatory` (limite 20 caractères) ; chargement des référentiels et catalogues par CLI uniquement ; importeurs testés sur échantillons, pas encore sur de vrais rapports MAROCOMMERCE ; référentiel NIST CSF `source_verified=false` ; signature ML-DSA : liboqs si disponible, sinon repli `dilithium-py` (extra `pqc-fallback`) ; **non réalisés (phases complémentaires)** : proposition de criticité, détection de changements, instantanés avant/après, export PDF (WeasyPrint). **Phase 3 bis** : importeurs ZAP / Gitleaks / Checkov / OpenSCAP ajoutés (échantillons seulement, à valider sur vrais rapports : `docs/LAB_MAROCOMMERCE_VALIDATION.md`) ; registre et Monte Carlo vérifiés (`docs/VERIFICATION_PQC_MONTECARLO.md`) — registre **pas prêt pour la production** (liboqs non testé, ancrage externe et protection de la clé à faire) ; build Docker et migrations vérifiés.
| 4 IA | passerelle, contexte, validateur déterministe de plans, brouillons tracés, mock `ai/mock/` (détail : `docs/PHASE4_AI_INTEGRATION.md`) | `COMPLETED_PENDING_VALIDATION` (aucun test avec un vrai modèle) |
| 4A Moteur IA réel | service `ai/qairos_ai/` (Ollama + Mock, prompts versionnés, JSON contraint, quotas Valkey partagés, flux SSE, annulation, délais, garde-fous), passerelle Core adaptée, testé avec Qwen2.5-7B (détail : `docs/PHASE4A_BILAN.md`) | `VALIDATED (2026-12-23, d'après l'utilisatrice ; défaut d'injection restant à corriger)` |
| 4B Base de connaissances (RAG) | pgvector, import, recherche hybride filtrée, abstention, citations vérifiées, bge-m3 (détail : `docs/PHASE4B_4C_BILAN.md`) | `VALIDATED` (2026-12-24) (mesuré avec bge-m3 + Qwen2.5-7B) |
| 4C Analyste cybersécurité + Quantique | explication de scénarios « et si » et de chemins d'attaque, contrôle des nombres sur toutes les analyses | `VALIDATED` (2026-12-24) |
| 4D Analyste GRC / reporting | écarts de conformité, impact des risques, préparation d'audit par rôle, recommandation → remédiation `source=ai` (détail : `docs/PHASE4D_4F_BILAN.md`) | `VALIDATED` (2026-12-24) (test réel Qwen2.5-7B réussi) |
| 4E Assistant conversationnel | dialogues privés, mémoire bornée, routage déterministe, clarification sans modèle, flux SSE (`p4e1`) | `VALIDATED` (2026-12-24) (tests simulés verts ; test réel Qwen2.5-7B réussi) |
| 4F Qualité, charge, limites | banc `scripts/ai_quality.py`, 73 questions, corpus de 3 149 passages (NIST IR 8547 finale, CSF 2.0 EN, SP 800-30 ajoutés) ; seuil recalibré 0,53 ; défaut « extraits retirés » corrigé ; citations réparées/déduites par le Core | `VALIDATED` (2026-12-24) (limites assumées : 4-5 min par réponse sur CPU, ISO 27002 non chargé, citations « déduites » à relire) |
| 5A Preuves vérifiables | ancrage OpenTimestamps (Bitcoin), certificat de conformité signé ML-DSA, vérificateur autonome, matrice routes × rôles, OpenAPI : `docs/PHASE5_PREUVES_VERIFIABLES.md` | `COMPLETED_PENDING_VALIDATION` (ancrage réel envoyé le 2026-12-24, en attente de bloc Bitcoin : exécuter `scripts/ots_check.py validation/ots/5a-validation.ots validation/ots/5a-validation.json` quelques heures plus tard) |
| 5B Stabilisation finale | suite complète (772/83 verts), scénario de bout en bout sur base vide, revue secrets et dépendances : `docs/PHASE5B_BILAN.md` | `COMPLETED_PENDING_VALIDATION` |
| 6–8 Frontend, validation globale | 17 écrans branchés sur le Core, cartographie React Flow, mode nuit, palette QAIROS | `IN_PROGRESS` (manquent : Q-THREAT, Q-CONTROL, Reporting, assistants IA, chemins d'attaque et « et si », tests navigateur) |

État réel par module (✅ / 🟡 / ⬜) : `docs/PHASE1_ARCHITECTURE.md` § 1.1. En résumé : M1–M5 partiels, M7 presque complet, M6 et M8–M14, Q-THREAT, Q-CONTROL absents.

## 9. Points ouverts

- Validation de D1–D9 et de l'option calendrier A (10 jours, frontend réduit) ou B (≈ 14 jours).
- Prototype IA de la camarade : **optionnel** (fournisseur éventuel, jamais bloquant) ; MAROCOMMERCE (date inconnue) ; vrais rapports Lynis / OpenSCAP à obtenir.
- Dépôt distant GitHub à créer ; fusion des branches empilées dans `main`.
- Textes officiels des lois 05-20 / 09-08 / décret 2-08-518 à confronter avant `source_verified=true`.
- NIST IR 8547 : statut de publication à vérifier.

## 10. Problèmes rencontrés et solutions (mémoire technique)

- IA réelle (4A) : le CPU de la machine donne 3,5–5,5 min par analyse Qwen2.5-7B (RAM disponible ~1–1,6 Go) ; délais Core 600 s / service 540 s ; premier jeton 420 s. Ollama n'applique pas `required` aux objets `$ref` : déplier le schéma ; ne jamais retirer une propriété nommée `title` en nettoyant un schéma. Quotas : Valkey (Lua atomique), jamais en mémoire en prod. Inventaire des sources : `source_verified` ≠ `rights_verified` ≠ `ingestion_approved`.

- Windows : écrire les fichiers avec les outils Write/Edit ; les scripts shell du lab doivent rester en LF (Dockerfile du lab force `sed 's/\r$//'`). Éviter les séquences d'échappement dans les heredocs.
- Port 5432 occupé par un PostgreSQL local → Postgres Docker sur 5433.
- sslyze 7 : option `--supported_groups` (ex-`--elliptic_curves`) ; erreurs DNS à encapsuler (`ScanError`).
- `curl` sous Git Bash mal encodé pour le JSON accentué → tests manuels en Python (httpx).
- Les tests utilisent la base `<db>_test` dérivée de `.env`, TRUNCATE après chaque test.


### Mise à jour 2026-12-08
Compléments S1–S9 réalisés (détail : `docs/STABILISATION_PLAN.md` § État d'exécution). Variables d'exploitation : `ANCHOR_*`, `LEDGER_KEY_PASSPHRASE` (obligatoire en production), `CELERY_VISIBILITY`, worker lancé avec `--beat`. Pièges : fichiers CRLF (`str.replace` silencieux), échappement `
` en heredoc. BGE-M3 téléchargé avec l'accord de l'utilisatrice (2026-12-24). Toujours interdit sans accord : ingestion du texte intégral des documents de `knowledge_sources/`.

**Décision 2026-12-22** : OpenVAS/GVM hors périmètre (désactivé, non validé en réel, code conservé). Kali en mode pont ; outils validés visés : Nmap, Lynis, OpenSCAP.
