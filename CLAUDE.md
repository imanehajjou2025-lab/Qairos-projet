# QAIROS — Brief complet du projet

> « QAIROS — voir le risque d'aujourd'hui, anticiper celui de demain, agir au bon moment. »

Ce fichier est la **référence unique** du projet. Lis-le entièrement avant d'écrire du code.
Langue : documentation et interface en **français** ; code, identifiants, noms de tables et d'API en **anglais**.

**Mémoire du projet — à lire au début de chaque session, à tenir à jour :**
- **Référence actuelle (prioritaire sur le reste de ce fichier)** : [QAIROS_PROJECT_MEMORY.md](QAIROS_PROJECT_MEMORY.md) + [QAIROS_CHANGELOG.md](QAIROS_CHANGELOG.md) ; architecture et plan de phases : [docs/PHASE1_ARCHITECTURE.md](docs/PHASE1_ARCHITECTURE.md). Le cahier des charges v1.0 et les précisions de l'utilisatrice remplacent ce brief là où ils diffèrent (répartition du travail, validateur d'IA, plan P0–P36). À la fin de chaque phase : compte rendu, mise à jour de ces fichiers, **attente de la validation explicite**.
- Historique (partiellement remplacé) : [docs/AVANCEMENT.md](docs/AVANCEMENT.md) : état d'avancement et journal. **Mettre à jour à la fin de chaque étape** (tableau + entrée de journal).
- [docs/SOLUTION.md](docs/SOLUTION.md) : description détaillée, **décisions prises** (§ 10), patterns de code (§ 11), points ouverts (§ 13). Y ajouter toute nouvelle décision.
- [docs/PLAN.md](docs/PLAN.md) : toutes les étapes P0–P36 (P0–P12 = back-end ci-dessous, P13+ = contrats, labs, frontend, IA, intégration).

---

## 1. Vision

QAIROS est une **plateforme GRC** (gouvernance, risque, conformité) qui relie dans un même outil :
les actifs d'une organisation, leur exposition technique, leurs risques, leurs contrôles et leurs obligations
réglementaires (ISO 27001, NIST CSF 2.0, loi marocaine 05-20, loi 09-08).

Elle ajoute une dimension absente des outils GRC : **le temps**, via le module **Q-CLOCK**.
Q-CLOCK inventorie la cryptographie de chaque système, puis calcule, à partir de la sensibilité des données
et de leur durée de confidentialité, la probabilité qu'elles soient un jour déchiffrées par un ordinateur
quantique, et la date limite pour migrer vers la cryptographie post-quantique (PQC).
Les preuves d'audit sont stockées dans un registre infalsifiable signé en **ML-DSA** (FIPS 204).
Un assistant IA local répond avec citations et propose des plans de migration validés par des règles puis par un humain.

Deux questions guident tout le produit :
- **« Où suis-je exposé ? »** → socle GRC
- **« Quand serai-je exposé ? »** → Q-CLOCK

**Nom** : Q (quantique, Q-CLOCK) + AI (intelligence artificielle) + Kairos (le moment juste pour agir).
Inspiration secondaire : Janus, dieu des transitions, qui regarde passé et avenir.

## 2. Problématique (résumé)

- La GRC reste manuelle et cloisonnée : preuves collectées à la main, outils techniques non reliés aux risques métier.
- NIST IR 8547 (final, oct. 2026) : algorithmes à clé publique vulnérables au quantique (RSA, ECC, Ed25519…) **dépréciés après 2030, interdits après 2035**.
- Feuille de route UE : transition à démarrer fin 2026, infrastructures critiques migrées fin 2030.
- Attaques « harvest now, decrypt later » : données capturées aujourd'hui, déchiffrées plus tard.
- Un inventaire cryptographique (CBOM) n'a de valeur que relié à l'impact métier et à la gouvernance.
- Maroc : la loi 05-20 impose classification et protections proportionnées, la 09-08 une sécurité « selon l'état de l'art », le décret 2-08-518 encadre la cryptographie ; aucun outil national ne relie le risque quantique à ces obligations.

## 3. Principes non négociables

1. **Cloisonnement par organisation** : chaque ligne porte `org_id` ; aucune requête ne renvoie de données d'une autre organisation (y compris via l'IA). Accès hors organisation → **404**.
2. **Humain dans la boucle** : l'IA ne peut ni approuver un audit, ni accepter un risque, ni clôturer une action. Ses sorties sont des **brouillons** (`status=draft`, `source=ai`).
3. **Provenance** : toute observation garde sa source, son horodatage, son périmètre, sa preuve (SHA-256) et son niveau de confiance. On ne supprime jamais la provenance lors de la déduplication.
4. **Périmètre autorisé** : aucun scan hors d'un `Scope` déclaré. Les connecteurs n'exécutent **aucune commande arbitraire** (liste fixe de commandes, `subprocess` sans shell, arguments validés).
5. **Documents importés = données non fiables** : leurs instructions ne modifient ni permissions ni règles.
6. **Les modules GRC fonctionnent sans l'IA.**
7. **Reproductibilité** : Monte Carlo avec graine fixée ; hypothèses affichées.
8. **Tout est gratuit et open source** (sauf GitHub pour le dépôt). Les normes ISO/IEC sont protégées : stocker seulement leurs **identifiants et intitulés courts**, jamais leur texte.

## 4. Architecture

```
frontend (React)  ──REST/JWT──►  qairos-core (FastAPI)  ◄──REST/JWT──  qairos-ai (FastAPI)
                                   │  PostgreSQL (schéma core)            │  PostgreSQL + pgvector (schéma ai)
                                   │  Valkey + Celery                     │  Ollama (LLM local)
                                   │  stockage local des preuves          │
                                   └─ scanners crypto, lab-legacy, lab-pqc
```

| Couche | Technologies |
|---|---|
| Interface | React, TypeScript, Tailwind CSS, React Flow |
| qairos-core | Python 3.11, FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2 ; GRC + Q-CLOCK + registre |
| qairos-ai | Python 3.11, FastAPI ; RAG, assistant, agent de migration, imports OpenVAS/Amass |
| Données | PostgreSQL 16 (+ pgvector pour `ai`) |
| Tâches | Valkey + Celery (imports, scans, Monte Carlo, indexation) |
| Fichiers | Stockage local (volume Docker) + empreinte SHA-256 |
| Crypto | liboqs-python (ML-DSA-65), OpenSSL 3.5+ ou images Open Quantum Safe (TLS hybride ML-KEM) |
| Calcul | NumPy |
| Scanners | sslyze (API Python), ssh-audit (`-j` JSON), analyse simple du code (règles Semgrep ou regex) |
| CBOM | CycloneDX 1.6 (JSON) |
| IA | Ollama, modèle Apache 2.0 (Qwen3-4B ou Mistral 7B), embeddings nomic-embed-text ou bge-m3 |
| Rapports | WeasyPrint |
| Tests / qualité | pytest, httpx, ruff |
| Déploiement | Docker Compose, profils `core`, `ai`, `full` |

### Structure du dépôt

```
qairos/
├── CLAUDE.md                 ← ce fichier
├── contracts/                ← OpenAPI core + ai, schémas JSON partagés, jeu de démo
├── core/                     ← qairos-core (membre 1)
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py, db.py, security.py, deps.py
│   │   ├── models/           ← SQLAlchemy
│   │   ├── schemas/          ← Pydantic
│   │   ├── api/              ← routeurs par module
│   │   ├── services/         ← logique métier (propagation, mosca, ledger, matching…)
│   │   ├── connectors/       ← sslyze, ssh-audit, code scan
│   │   └── tasks/            ← Celery
│   ├── alembic/
│   ├── tests/
│   └── Dockerfile
├── ai/                       ← qairos-ai (membre 2)
├── frontend/
│   └── src/features/{grc,qclock,assistant}
├── infra/
│   ├── docker-compose.yml
│   └── lab/{legacy,pqc}/     ← conteneurs cibles de démo
└── docs/
```

## 5. Modules

| # | Module | Bloc | Service |
|---|---|---|---|
| M1 | Organisations et accès | Socle | core |
| M2 | Actifs | Socle | core |
| M3 | Services métier (+ durée de confidentialité X) | Socle | core |
| M4 | Cartographie (+ calque quantique) | Socle | core |
| — | Pipeline d'observations | Collecte | core |
| M5 | Surface d'attaque (Amass/SpiderFoot) | Collecte | ai (import) → core |
| M6 | Vulnérabilités (Greenbone/OpenVAS XML) | Collecte | ai (import) → core |
| M7 | Cryptographie + CBOM | Collecte / Q-CLOCK | core |
| M8 | Horloge quantique | Analyse / Q-CLOCK | core |
| M9 | Risques (+ risque projeté) | Analyse | core |
| M10 | Conformité | Analyse | core (contenu fourni par ai/membre 2) |
| M11 | Audit et plans de traitement | Analyse | core |
| M12 | Registre de preuves ML-DSA | Analyse / Q-CLOCK | core |
| M13 | IA (RAG, assistant, agent) | Restitution | ai |
| M14 | Tableaux de bord et rapports | Restitution | core (+ PDF côté ai) |

## 6. Modèle de données (qairos-core)

Toutes les tables : `id UUID PK`, `org_id UUID FK` (sauf `organizations`), `created_at`, `updated_at`.

**M1**
- `organizations(name, slug)`
- `users(email UNIQUE, password_hash, full_name, role, is_active)` — rôles : `admin`, `rssi`, `analyst`, `auditor`, `executive`
- `audit_logs(user_id, action, entity_type, entity_id, payload JSONB, ip)`

**M2–M4**
- `assets(name, type[it|cloud|ot|iot|app|network], hostname, ip, fqdn, owner, location, criticality[1-4], dgssi_level[1-4], internet_exposed BOOL, archived BOOL)`
- `asset_history(asset_id, changed_by, diff JSONB)`
- `business_services(name, description, dgssi_level[1-4], confidentiality_years INT, justification)`
- `service_assets(service_id, asset_id)`
- `zones(name, trust_level)` ; `assets.zone_id FK`
- `dependencies(source_asset_id, target_asset_id, kind)` — « source dépend de target »
- `flows(source_asset_id, target_asset_id, protocol, port, service_id NULL, crypto_asset_id NULL)`

**Collecte**
- `scopes(name, targets JSONB, exclusions JSONB, rate_limit, active)`
- `observations(source_tool, connector_version, type[vulnerability|exposure|crypto|alert], dedup_key UNIQUE per org, target, severity, status, normalized JSONB, raw_ref, sha256, confidence[low|medium|high], verification[unverified|confirmed|rejected], first_seen, last_seen, ingested_at, scope_id)`
- `observation_matches(observation_id, asset_id, match_type[confirmed|uncertain], reason)`

**M7–M8 (Q-CLOCK)**
- `crypto_assets(asset_id, observation_id, protocol, algorithm, key_size, curve, usage[key_exchange|signature|encryption|hash], certificate JSONB, quantum_vulnerable BOOL, pqc_status[vulnerable|hybrid|pqc|not_applicable])`
- `migration_estimates(asset_id, years, blocking_dependencies JSONB, source[default|manual])`
- `quantum_parameters(z_cdf JSONB, threshold FLOAT, runs INT, seed INT, version)` — une version active par organisation
- `quantum_assessments(asset_id, x_years, y_years, p_exposure, deadline_date NULL, late BOOL, priority_score, parameters_version, computed_at)`

**M9–M10**
- `risk_scenarios(name, description, ebios_ref)` — inclut « Collecte maintenant, déchiffrement plus tard »
- `risks(title, scenario_id, likelihood[1-5], impact[1-5], level, residual_likelihood, residual_impact, residual_level, projected JSONB, status[open|treated|accepted|closed], owner)`
- `risk_links(risk_id, asset_id NULL, service_id NULL, observation_id NULL, control_id NULL)`
- `frameworks(code, name, version, license_note)` ; `requirements(framework_id, ref, title, short_text)`
- `controls(code, name, description, owner)` ; `mappings(control_id, requirement_id, relation[equal|subset|superset|intersect])`
- `control_assessments(control_id, status[compliant|partial|non_compliant|na], assessed_by, evidence_id NULL, notes)`

**M11–M12**
- `audit_missions(name, template[standard|pqc_readiness], status, lead_auditor_id)`
- `audit_tests(mission_id, control_id, criterion, result)`
- `findings(mission_id, title, severity, description, status)`
- `evidence(title, file_path, mime, size, sha256, uploaded_by, ledger_entry_id NULL)`
- `action_plans(title, risk_id NULL, finding_id NULL, items JSONB, owner, due_date, status[draft|approved|in_progress|done|rejected], source[human|ai], approved_by NULL, approved_at NULL)`
- `ledger_blocks(index, prev_hash, merkle_root, block_hash, signature BYTEA, public_key_id, algorithm='ML-DSA-65', created_at)`
- `ledger_entries(block_id NULL, evidence_sha256, entity_type, entity_id, added_at)`

## 7. Règles métier clés

### 7.1. Ingestion et rattachement des observations
- `dedup_key = sha256(source_tool | type | target | identifiant normalisé (ex. CVE, algorithme+port))`. Si la clé existe : mettre à jour `last_seen`, ne pas dupliquer.
- Rattachement : correspondance exacte IP, hostname ou FQDN → `confirmed` ; correspondance partielle (sous-domaine, même /24) → `uncertain` (file d'attente pour l'analyste) ; aucune → observation non rattachée.

### 7.2. Propagation de la durée de confidentialité X
- X(actif) = **max** des `confidentiality_years` des services qu'il supporte, directement (`service_assets`) ou **transitivement** : si A dépend de B, B hérite des services de A.
- X(flux) = max des X de ses deux extrémités et de son `service_id` éventuel.
- Implémentation : requête récursive (CTE) PostgreSQL, gestion des cycles.

### 7.3. Classification cryptographique
| Algorithmes | `quantum_vulnerable` | `pqc_status` |
|---|---|---|
| RSA, DSA, DH, ECDH, ECDSA, Ed25519, X25519 seuls | true | vulnerable |
| Hybride X25519MLKEM768 (ou équivalent) | false | hybrid |
| ML-KEM, ML-DSA, SLH-DSA | false | pqc |
| AES-256, SHA-256/384 | false | not_applicable |
| AES-128, 3DES, SHA-1, TLS < 1.2 | signaler comme faiblesse classique | not_applicable |

### 7.4. Moteur Mosca + Monte Carlo
- **Exposé si (d + Y) + X > Z**, où d = délai avant le début de la migration (années).
- Z (années avant un ordinateur quantique capable) : tiré d'une **CDF par morceaux paramétrable** (`quantum_parameters.z_cdf`), par transformée inverse.
  Valeurs par défaut de démo (hypothèses affichées, modifiables) : `{5: 0.10, 10: 0.38, 15: 0.60, 20: 0.75, 30: 0.90}` (au-delà de 30 ans, le reste de la probabilité).
- Y : `migration_estimates` ; défaut selon le type d'actif (app 1 an, network 2 ans, ot 4 ans, cloud 1 an…).
- `p_exposure` = proportion de tirages exposés avec d = 0 (N = `runs`, défaut 10 000, `seed` fixe).
- `deadline_date` = aujourd'hui + d*, où d* est le plus grand d ≥ 0 tel que P(exposition) ≤ `threshold` (défaut 0,2). Si aucun d ne convient → `late = true` (« en retard »).
- `priority_score = p_exposure × poids_criticité × (1,5 si internet_exposed sinon 1)`.
- Seuls les actifs ayant au moins un `crypto_asset` vulnérable sont évalués ; les autres → p_exposure = 0.
- Risque projeté (M9) : série annuelle sur 10 ans de `level × P(Z ≤ t)` pour les risques liés à des actifs vulnérables.

### 7.5. CBOM
- Export CycloneDX 1.6 JSON par organisation ou par actif : composants `cryptographic-asset` (algorithmes, protocoles, certificats) liés aux actifs.

### 7.6. Registre de preuves
- Chaque nouvelle preuve → `ledger_entries` (SHA-256 du fichier).
- Scellement (`POST /ledger/seal`, ou tâche périodique) : les entrées en attente forment un bloc ;
  `merkle_root` des empreintes ; `block_hash = sha256(index | prev_hash | merkle_root | created_at)` ;
  `signature = ML-DSA-65(block_hash)` via `oqs.Signature("ML-DSA-65")`.
- Clé privée dans un fichier local hors dépôt (volume), clé publique exposée par `/ledger/public-key`.
- `GET /ledger/verify` : recalcule empreintes, racines, chaînage et signatures ; renvoie le premier élément invalide le cas échéant.

### 7.7. IA (service qairos-ai)
- RAG : import → extraction (titre, version, page, section) → découpage → embeddings → pgvector → recherche **filtrée par org et permissions** → réponse `{answer, citations[], missing_info[], confidence}`.
- Assistant : combine RAG + appels à core (`/graph`, `/quantum/assessments`).
- Agent de migration : propose un plan → **validateur déterministe** (algorithme cible standardisé FIPS 203/204/205 ou hybride, cohérent avec `dgssi_level`, échéance ≤ deadline) → `POST core /action-plans` avec `status=draft, source=ai`.
- Si Ollama est indisponible : erreur claire, le reste de la plateforme fonctionne.

## 8. API de qairos-core (préfixe `/api/v1`)

| Module | Endpoints |
|---|---|
| Auth | `POST /auth/login`, `GET /auth/me` |
| M1 | `/organizations`, `/users`, `GET /audit-log` |
| M2 | `/assets`, `/assets/{id}`, `POST /assets/import` (CSV), `/assets/{id}/history` |
| M3 | `/services`, `/services/{id}/assets` |
| M4 | `/zones`, `/flows`, `/dependencies`, `GET /graph` (nœuds + arêtes + couleur quantique) |
| Collecte | `/scopes`, `POST /observations` (lot), `GET /observations`, `GET /observations/uncertain`, `POST /observations/{id}/match` |
| M7 | `POST /crypto/scan` (scope_id), `GET /crypto/assets`, `GET /crypto/cbom` |
| M8 | `POST /quantum/assess`, `GET /quantum/assessments`, `GET /quantum/clock/{asset_id}`, `GET/PUT /quantum/parameters` |
| M9 | `/risk-scenarios`, `/risks`, `/risks/{id}/links`, `POST /risks/{id}/accept` (rssi/executive) |
| M10 | `/frameworks`, `/requirements`, `/controls`, `/mappings`, `/control-assessments`, `GET /compliance/summary` |
| M11 | `/audits`, `/audits/{id}/tests`, `/findings`, `POST /evidence` (upload), `/action-plans`, `POST /action-plans/{id}/approve` |
| M12 | `POST /ledger/seal`, `GET /ledger/blocks`, `GET /ledger/verify`, `GET /ledger/public-key` |
| M14 | `GET /dashboard/{role}` |
| Santé | `GET /health` |

Les tâches longues (scan, assess, import) renvoient `202 + task_id` ; `GET /tasks/{id}` donne le statut.

### Contrats partagés (`contracts/`)
- `observation.schema.json` : format envoyé par qairos-ai à `POST /observations`.
- `ai_answer.schema.json` : `{answer, citations[{doc_id, title, page, section, excerpt}], missing_info[], confidence}`.
- `openapi-core.yaml` (généré par FastAPI) et `openapi-ai.yaml`.
- `demo/` : 2 organisations, ~15 actifs, 3 services (dont « Dossier patient », niveau 4, 25 ans), flux, 20 exigences, 15 contrôles, comptes par rôle.

## 9. Rôles et permissions

| Action | admin | rssi | analyst | auditor | executive |
|---|---|---|---|---|---|
| Gérer utilisateurs, scopes | ✅ | | | | |
| Actifs, services, cartographie | ✅ | ✅ | ✅ | lecture | lecture |
| Lancer scans / imports | ✅ | ✅ | ✅ | | |
| Confirmer les observations | | ✅ | ✅ | | |
| Risques (créer, modifier) | | ✅ | ✅ | lecture | lecture |
| Accepter un risque | | ✅ | | | ✅ |
| Audits, constats | | lecture | | ✅ | lecture |
| Approuver un plan de traitement | | ✅ | | | ✅ |
| Sceller / vérifier le registre | ✅ | ✅ | | ✅ | |
| Paramètres quantiques | | ✅ | | | |

## 10. Environnement

- **PC-1 (16 Go)** : core, frontend, Ollama, conteneurs `lab-legacy` (nginx RSA-2048/TLS 1.2, ancien OpenSSH) et `lab-pqc` (nginx TLS hybride ML-KEM), Greenbone sur Kali (allumé seulement pour les scans). Démo finale ici (`--profile full`).
- **PC-2 (8 Go)** : qairos-ai ; utilise l'Ollama de PC-1 via WireGuard.
- `.env` (jamais commité) : `DATABASE_URL`, `VALKEY_URL`, `JWT_SECRET`, `CORE_URL`, `AI_URL`, `OLLAMA_URL`, `EVIDENCE_DIR`, `LEDGER_KEY_PATH`. Fournir `.env.example`.
- liboqs-python nécessite la bibliothèque C liboqs : la compiler dans le Dockerfile de core.

## 11. Organisation du binôme

- **Membre 1 (plateforme + quantique)** : core complet (M1–M4, pipeline, M7, M8, M9, M10 fonctions, M11, M12, tableaux de bord), frontend, infra et labs.
- **Membre 2 (IA, intégrations, contenu)** : qairos-ai (RAG, assistant, agent + validateur), imports OpenVAS et Amass/SpiderFoot, référentiels en JSON, page assistant, rapports PDF, jeu de questions de référence, rapport technique.
- Chacun travaille avec un **mock** de l'autre jusqu'à l'intégration. Toute modification de `contracts/` passe par une PR relue par les deux.

## 12. Plan de développement du back-end core (ordre à suivre)

Chaque étape se termine par des tests verts et un commit.

| Étape | Contenu | Critère d'acceptation |
|---|---|---|
| P0 | Squelette : FastAPI, config, SQLAlchemy, Alembic, Docker Compose (postgres, valkey, core, worker), `/health`, ruff, pytest | `docker compose --profile core up` démarre ; `/health` = 200 |
| P1 | Auth JWT, rôles, dépendance `current_org`, journal d'audit | Accès inter-organisation → 404 ; rôles respectés |
| P2 | Actifs (+ import CSV, historique), services, zones, dépendances, flux, `/graph` | CRUD testé ; graphe cohérent |
| P3 | Propagation de X (CTE récursive) | Jeu connu → valeurs attendues, cycles gérés |
| P4 | Scopes, ingestion d'observations, déduplication, rattachement | Doublon non créé ; confirmé/incertain correct |
| P5 | Connecteurs sslyze et ssh-audit, analyse simple du code, `crypto_assets`, CBOM | Sur `lab-legacy` : RSA-2048 détecté vulnérable ; sur `lab-pqc` : hybride ; CBOM valide CycloneDX |
| P6 | Moteur Mosca + Monte Carlo (tâche Celery), paramètres, horloge, priorité, couleur des flux | Résultats reproductibles (seed) ; « en retard » correctement signalé |
| P7 | Scénarios, risques, liens, risque projeté, acceptation | Risque relié à actifs/services/contrôles ; courbe projetée générée |
| P8 | Référentiels, exigences, contrôles, mappings, évaluations, synthèse de conformité | Import du JSON de référentiels ; taux par référentiel |
| P9 | Audits, tests, constats, preuves (upload + SHA-256), plans de traitement, approbation humaine | Un plan `source=ai` ne peut pas être approuvé par l'IA ; seul rssi/executive approuve |
| P10 | Registre : entrées, scellement Merkle, signature ML-DSA-65, vérification | Modifier une preuve ou un bloc → `verify` échoue et localise l'erreur |
| P11 | Tableaux de bord par rôle | Données agrégées correctes par organisation |
| P12 | Jeu de démo, tests de robustesse (import mal formé, doublon, tâche interrompue, source indisponible) | Scénario de démo complet exécutable |

## 13. Scénario de démonstration (cible finale)

1. Deux organisations ; l'utilisateur de A ne voit jamais les données de B.
2. Service « Dossier patient » (niveau 4, 25 ans) ; la cartographie affiche ses actifs et flux.
3. Import OpenVAS, surface d'attaque, scan cryptographique → observations rattachées.
4. Calque quantique sur la carte ; horloge : « VPN : 2,1 ans pour commencer la migration » ; risque projeté.
5. Question à l'assistant avec citations et informations manquantes.
6. L'agent propose un plan ; le validateur rejette une option non conforme ; le RSSI approuve le reste.
7. Migration de `lab-legacy` vers TLS hybride, nouveau scan, risque en baisse, nouvelle preuve scellée en ML-DSA.
8. Vérification d'intégrité du registre, export du rapport.

## 14. Conventions

- Python : typage complet, Pydantic v2, SQLAlchemy 2.x (style `Mapped[]`), async si simple sinon sync cohérent.
- Une migration Alembic par changement de schéma ; jamais de modification manuelle de la base.
- Toute route vérifie rôle **et** `org_id`. Tests de cloisonnement pour chaque module.
- Secrets uniquement via variables d'environnement.
- Messages d'erreur et libellés utilisateur en français.
- Pas de dépendance non libre (Redis → Valkey ; pas de MinIO ; pas d'API LLM propriétaire).
