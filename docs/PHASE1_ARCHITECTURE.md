# QAIROS — Phase 1 : analyse et architecture

Statut : `COMPLETED_PENDING_VALIDATION` · rédigé le 2026-12-07 · aucun code métier modifié.
Mémoire permanente : [QAIROS_PROJECT_MEMORY.md](../QAIROS_PROJECT_MEMORY.md) · historique : [QAIROS_CHANGELOG.md](../QAIROS_CHANGELOG.md).
Contrats pour la camarade : [lab-package](../contracts/lab-package.md) · [ai-service](../contracts/ai-service.md).

Sommaire : 1 existant · 2 architecture · 3 interactions · 4 modèle de données · 5 Q-THREAT, Q-CONTROL, référentiels · 6 labs et IA · 7 mapping cahier des charges · 8 planning · 9 risques · 10 décisions à valider.

---

## 1. Analyse de l'existant

Dépôt : branche `core/p5-crypto` (branches empilées P0→P5, pas encore fusionnées dans `main`, pas de dépôt distant). 175 tests verts, ruff propre, pile Docker (postgres, valkey, core, worker, lab-legacy, lab-pqc) validée.

### 1.1 État réel par module

Légende : ✅ fonctionnel et testé · 🟡 partiel · ⬜ absent.

| Module | État | Ce qui existe réellement | Ce qui manque (écart avec la spec) |
|---|---|---|---|
| M1 Organisations et accès | 🟡 | `organizations`, `users`, `audit_logs` ; 5 rôles en dur (enum) ; JWT HS256, Argon2id ; rôle et état relus en base à chaque requête ; cloisonnement 404 ; CLI `create-org` | tables `roles`/`permissions` (matrice en données), profil d'organisation (secteur, pays, taille), sessions révocables, revues d'accès, analyse des privilèges, conflits de rôles (SoD), `last_login` |
| M2 Actifs | 🟡 | CRUD, archivage, historique (diff), import CSV tout-ou-rien, criticité 1–4, niveau DGSSI, exposition Internet | OS / version / environnement / propriétaire structuré, **inventaire logiciel versionné** (indispensable à Q-THREAT), candidats découverts (shadow IT), rapprochement avec confiance, score de criticité expliqué, proposition de classification |
| M3 Services métier | 🟡 | CRUD, `service_assets`, durée X, **propagation X par CTE récursive** (cycles gérés), explication « pourquoi X ? » | propriétaire, catégorie, dépendances entre services, analyse d'impact, cohérence de classification |
| M4 Cartographie | 🟡 | zones, dépendances, flux, `GET /graph` (filtre par service, `x_years`, champ `quantum` réservé) | chemins d'attaque, nœuds critiques, simulations what-if, calque quantique (couleurs à remplir) |
| M5 Surface d'attaque | 🟡 | `scopes` (IP, CIDR, domaines, exclusions), pipeline d'observations (déduplication, provenance, rattachement confirmé / incertain) | entités d'exposition (`exposed_services`), détection de changements, exposition inattendue, import Nmap / Amass |
| M6 Vulnérabilités | ⬜ | seules des observations de type `vulnerability` (couche brute) | cycle de vie (faux positif, vérifié corrigé), CVE de référence, applicabilité, priorisation contextuelle, tendances |
| M7 Cryptographie / CBOM | ✅/🟡 | classification (règle 7.3, 29 cas), sslyze 7, ssh-audit, analyse de code, `crypto_assets`, CBOM CycloneDX 1.6 validé, tâche Celery | endpoints faiblesses / préparation PQC / agilité / dépendances, qualité et import CBOM |
| M8 Q-CLOCK | ⬜ | rien (champ `quantum` du graphe vide) | moteur quantique (Mosca, Monte Carlo, échéances, scénarios) **et** moteur temporel |
| M9 Risques | ⬜ | rien | tout (méthodologie ISO 27005 paramétrable, scénarios, corrélation, résiduel, projeté) |
| M10 Conformité | ⬜ | rien | tout (référentiels versionnés, exigences typées, applicabilité, contrôles, évaluations, écarts) |
| M11 Audit et constats | ⬜ | rien | missions, tests, constats, campagnes initiale / finale, comparaison |
| M12 Registre de preuves | ⬜ | `raw_ref` sur les observations (non alimenté) ; liboqs non compilé | `evidence`, SHA-256, Merkle, signature ML-DSA-65, vérification |
| M13 IA | ⬜ | aucun (dossier `ai/` vide) | contrat, passerelle, stockage des recommandations, validateur déterministe |
| M14 Reporting | ⬜ | rien | moteur d'indicateurs, rapports, comparaison avant / après |
| Q-THREAT | ⬜ | rien | catalogue CVE / KEV / EPSS, rapprochement avec versions |
| Q-CONTROL | ⬜ | rien | applicabilité, remédiation à 7 états, vérification indépendante, SoD technique |
| Transverse | 🟡 | tâches asynchrones (`tasks` + Celery), erreurs en français (422 structuré), journal d'audit sur chaque écriture | noyau d'import (lot, preuve brute), bus d'événements, registre d'échéances, données de référence globales, compte de service IA |

### 1.2 Ce que l'existant fournit de solide (à ne pas refaire)

- Cloisonnement : `get_in_org` / `require_roles` / tests d'isolation sur chaque route.
- Pipeline d'observations : `dedup_key`, provenance (`observation_sightings`), rattachement, décisions humaines jamais écrasées, réouverture d'une observation résolue qui réapparaît.
- Propagation de X, graphe, import CSV, historique d'actifs.
- Crypto : classification, connecteurs sans shell, inventaire courant / retiré, CBOM validé.
- Contrat `observation.schema.json` v1.0.

### 1.3 Écarts entre les documents et le code

1. le brief initial § 11 attribue à « membre 2 » l'IA, les imports OpenVAS / Amass et les référentiels. Le cahier des charges v1.0 et vos précisions les remplacent : **la camarade ne livre que le prototype IA et l'environnement MAROCOMMERCE** ; imports et référentiels sont dans `core` (mon périmètre).
2. `docs/PLAN.md` (P0–P36) est remplacé par les phases 1–8 ci-dessous. Il reste comme historique.
3. Le cahier des charges nomme `organization_id` ; le code utilise `org_id` partout. Alias documenté, pas de renommage (voir décision D3).
4. le brief initial place le validateur déterministe de l'agent dans `qairos-ai` ; je propose de le placer dans `core` (décision D1).
5. Le « score de crypto-agilité » (cahier + spec M7) était resté ouvert ; il est retenu, avec critères explicites (§ 4, M7).

---

## 2. Architecture cible

### 2.1 Vue d'ensemble

```
                     PC 1 (QAIROS)                                   PC 2 (camarade)
┌───────────────────────────────────────────────────────────┐   ┌──────────────────────────┐
│ frontend (React)                                          │   │ VirtualBox               │
│     │ REST/JWT                                            │   │  DC01  · CLIENT01 · WEB01│
│     ▼                                                     │   │  Lynis · OpenSCAP (WEB01)│
│ qairos-core (FastAPI)  ──REST/JWT──►  qairos-ai (FastAPI) │   │  prototype IA (autonome) │
│  ├ api/  services/  engines/  connectors/  tasks/         │   └───────────┬──────────────┘
│  ├ PostgreSQL (schéma core)   ├ PostgreSQL+pgvector (ai)  │               │ archive ZIP
│  ├ Valkey + Celery            └ Ollama                    │               │ (lab-package)
│  └ stockage de preuves (volume) + clé ML-DSA (volume)     │◄──────────────┘
│ Kali VM : Nmap · OpenVAS · ZAP   Trivy · Gitleaks · Checkov│  réseau local : audits autorisés
└───────────────────────────────────────────────────────────┘
```

### 2.2 Découpage interne de `core` (monolithe modulaire)

Je conserve la structure actuelle (`api/`, `models/`, `schemas/`, `services/`, `connectors/`, `tasks/`) et le précédent `services/crypto/` : **un fichier de modèles + un routeur + un sous-paquet de services par domaine**. Nouveauté : un paquet `engines/` pour l'intelligence métier déterministe.

```
core/app/
  engines/                      # fonctions pures, sans accès base ni HTTP → testables, reproductibles
    applicability/              # CPE / version / fiabilité (CVE) ; règles d'applicabilité (exigences)
    scoring/                    # criticité d'actif, priorité contextuelle, niveau de risque, couverture
    correlation/                # regroupement constats → scénarios de risque
    graph/                      # propagation d'impact, chemins d'attaque, nœuds critiques, what-if
    evidence/                   # fraîcheur, cohérence, complétude
    quantum/                    # ◄ Q-CLOCK, deux sous-moteurs séparés (§ 2.3)
      risk_engine/
      temporal_engine/
  services/<domaine>/           # orchestration : lit la base, appelle les moteurs, écrit, journalise
  connectors/importers/         # un module par outil (nmap, openvas, zap, trivy, gitleaks, checkov, lynis, openscap, amass)
  api/<domaine>.py
```

Règles :
- Un **moteur** ne connaît ni SQLAlchemy ni FastAPI : entrées → sorties + explication. Un **service** orchestre.
- Les moteurs sont **versionnés** (`engine_version` stocké avec chaque résultat) pour que les résultats restent explicables après évolution des règles.
- Pas de dépendance circulaire entre domaines : un domaine appelle un autre par son service public, jamais par ses tables.

### 2.3 Q-CLOCK : deux moteurs séparés

| | **Quantum Risk Engine** | **Temporal Engine** |
|---|---|---|
| Question | « Quand ce chiffrement sera-t-il cassable, et quand dois-je migrer ? » | « Qu'est-ce qui est dû, en retard, périmé ou à réévaluer ? » |
| Contenu | Mosca (X + Y > Z), tirage de Z par CDF par morceaux, Monte Carlo (graine, N), `p_exposure`, date limite, classement, scénarios (prudent / intermédiaire / optimiste), what-if (Y réduit, algorithme changé) | registre d'échéances, SLA, preuves expirées, risques acceptés à expiration, réévaluations demandées, instantanés de scores, tendances |
| Entrées | X (propagée), Y (`migration_estimates`), `crypto_assets`, scénario actif | événements de domaine de **tous** les modules |
| Sorties | `quantum_assessments`, `monte_carlo_runs`, échéances de migration | `time_events`, `reassessment_requests`, `score_snapshots`, indicateurs temporels |
| Dépendances | **aucune** vers le moteur temporel | **aucune** vers le moteur quantique |

Liaison : l'orchestrateur `services/quantum/` (pas les moteurs) enregistre chaque échéance de migration calculée comme un `time_event` de type `migration_deadline`. Le moteur temporel traite ensuite cette échéance comme n'importe quelle autre. Q-CLOCK reste ainsi un mécanisme transversal (spec M8 du prompt) tout en gardant le calcul quantique isolé et reproductible.

### 2.4 Mécanisme de réévaluation dynamique

Table `domain_events` (modèle « outbox ») : un service qui modifie une donnée significative (actif, observation, constat, preuve, contrôle) y écrit un événement dans la même transaction. Une tâche Celery les consomme : recalculs (criticité, risques liés, priorité de constats, couverture), création de `reassessment_requests`, `score_snapshots`. Avantages : recalcul fiable, journal des causes, pas de couplage direct entre modules, et le Core reste utilisable si Celery est arrêté (les événements attendent).

### 2.5 Séparation moteurs métier / IA

| Décision | Qui | Garantie |
|---|---|---|
| Score de risque, criticité, priorité de CVE, applicabilité, conformité d'un contrôle, date limite quantique | **Moteurs du Core** (déterministes, explicables) | reproductible, testable |
| Explication, synthèse, recommandation, plan de migration, rapport rédigé | **QAIROS AI** | sortie stockée en `draft` (`source=ai`), références vérifiées, jamais d'écriture directe |
| Validation d'un plan, approbation, acceptation de risque, clôture | **Humain** | rôle + séparation des tâches contrôlés par le Core |

### 2.6 Sécurité transverse (inchangée, étendue)

Cloisonnement 404 sur tout nouvel objet ; rôle **et** `org_id` sur toute route ; secrets par variables d'environnement ; scans limités aux `scopes` ; connecteurs sans commande arbitraire ; documents et rapports importés = données non fiables (jamais d'instruction) ; secrets détectés par Gitleaks **jamais stockés** (empreinte, fichier, ligne, règle seulement) ; compte de service IA limité (§ 6.2).

---

## 3. Interactions entre modules

### 3.1 Diagramme

```mermaid
flowchart LR
  subgraph SRC[Sources]
    LAB[MAROCOMMERCE<br/>Lynis · OpenSCAP · export AD · inventaire]
    KALI[Kali<br/>Nmap · OpenVAS · ZAP]
    ART[Trivy · Gitleaks · Checkov]
    FEED[NVD · CISA KEV · EPSS]
    REF[Référentiels versionnés]
  end
  IMP[Noyau d'import<br/>manifeste · SHA-256 · preuve brute · observations]
  LAB --> IMP
  KALI --> IMP
  ART --> IMP
  IMP --> M12
  IMP --> M2
  IMP --> M5
  IMP --> M6
  IMP --> M7
  subgraph GOV[Gouvernance]
    M1[M1 Accès]
    M2[M2 Actifs]
    M3[M3 Services]
    M4[M4 Graphe]
  end
  subgraph CYB[Cybersécurité]
    M5[M5 Exposition]
    M6[M6 Vulnérabilités]
    QT[Q-THREAT]
    M7[M7 Crypto / CBOM]
  end
  subgraph QC[Q-CLOCK]
    QR[Quantum Risk Engine]
    TE[Temporal Engine]
  end
  subgraph GRC[GRC]
    M9[M9 Risques]
    M10[M10 Conformité]
    M11[M11 Audit]
    QK[Q-CONTROL<br/>remédiation · SoD]
    M12[M12 Preuves / registre ML-DSA]
  end
  FEED --> QT
  REF --> M10
  M2 --> M3 --> M4
  M2 --> M5
  M2 --> QT
  QT --> M6
  M5 --> M6
  M6 --> M9
  M4 --> M9
  M7 --> QR
  M3 -- durée X --> QR
  QR --> M9
  QR --> M4
  M9 --> M10
  M10 --> M11
  M6 --> QK
  M9 --> QK
  M10 --> QK
  M11 --> QK
  QK --> M12
  M11 --> M12
  M10 --> M12
  M1 -. rôles / SoD .-> QK
  TE -. échéances, réévaluations .-> M9
  TE -. preuves expirées .-> M12
  TE -. retards .-> QK
  M9 & M10 & M11 & QK & QR & M12 --> TE
  AI[QAIROS AI]
  GOV & CYB & QC & GRC -. contexte autorisé .-> AI
  AI -. brouillons validés .-> QK
  M14[M14 Indicateurs / rapports]
  GOV & CYB & QC & GRC --> M14
```

### 3.2 Propriétaire unique de chaque notion (pas de doublons)

| Notion | Propriétaire (table / moteur) | Vue filtrée dans |
|---|---|---|
| Observation brute et provenance | pipeline d'observations (existant) | M2, M5, M6, M7 |
| Fichier de preuve / rapport brut | `evidence` (M12) | observations (`raw_ref`), M10, M11, Q-CONTROL |
| Logiciel et version d'un actif | `software_inventory` (M2) | Q-THREAT, M6, M7 |
| CVE, KEV, EPSS | catalogue global (Q-THREAT) | M6 |
| Problème technique (vulnérabilité, mauvaise configuration, secret) | `technical_findings` (M6) | M9, M11, Q-CONTROL |
| Constat d'audit (humain) | `audit_findings` (M11) | M9, M10, Q-CONTROL |
| Action corrective / traitement | `remediations` (Q-CONTROL) | M6, M9, M11 |
| Applicabilité d'une CVE | `technical_findings.applicability_*` (moteur `applicability`) | Q-CONTROL « Applicability Center » |
| Applicabilité d'une exigence | `requirement_applicability` (même moteur) | M10 |
| Exposition | `exposed_services` (M5) | M4, M6, M9 |
| Chemins, impact, what-if | moteur `graph` (M4) | M3 (impact), M9 |
| Crypto-agilité | `crypto_agility` (M7) | Q-CLOCK |
| Échéances, retards | `time_events` (Temporal Engine) | tous les modules, M14 |
| Indicateurs | moteur de KPI (M14) | les « Overview » de module n'affichent que leurs propres KPI |

### 3.3 Chaîne de bout en bout (scénario « vulnérabilité critique »)

| # | Événement | Module | Donnée créée |
|---|---|---|---|
| 1 | Import Nmap : WEB01 expose nginx 1.18 sur 443 | import → M5 | `exposed_services`, `software_inventory` (confiance `banner`) |
| 2 | Rapprochement avec l'inventaire déclaré | M2 | rattachement confirmé (IP exacte) |
| 3 | Import OpenVAS : CVE détectée sur WEB01 | import → M6 | `technical_findings` (`detected`) |
| 4 | Catalogues CVE / KEV / EPSS | Q-THREAT | rapprochement version → `applicable` + fiabilité |
| 5 | Priorité contextuelle (exposition, criticité, X, KEV) | M6 | `priority_score` + explication |
| 6 | Corrélation : plusieurs constats sur WEB01 | M9 | `risk_candidates` → risque unique |
| 7 | Exigences et contrôles concernés | M10 | écart `compliance_gaps` |
| 8 | Action affectée, échéance | Q-CONTROL | `remediations` (`applicable` → `in_treatment`) |
| 9 | Échéance enregistrée | Temporal Engine | `time_events` |
| 10 | Correction appliquée + nouveau scan | import | observation `resolved` + preuve |
| 11 | Vérification indépendante (≠ responsable, ≠ déposant) | Q-CONTROL | `verified` puis `closed` |
| 12 | Preuve scellée | M12 | bloc signé ML-DSA-65 |
| 13 | Explication et synthèse | M13 | `ai_analyses` (brouillon) |
| 14 | Indicateurs mis à jour | M14 + Temporal | `score_snapshots` |

---

## 4. Modèle de données global

Conventions : `org_id` + `id UUID` + `created_at/updated_at` sur toute table d'organisation (existant). **Nouvelles tables** : mixin supplémentaire `created_by`, `metadata JSONB`. Données de référence **globales** (sans `org_id`, lecture seule via API, écrites par tâche système) : `cves`, `cve_kev`, `cve_epss`, `frameworks`, `requirements`, `control_library`, `requirement_controls`, `requirement_rules`, `reference_imports`. Les types énumérés sont stockés en texte + CHECK (convention existante).

Légende : **E** = existe · **N** = nouveau · **+** = colonnes ajoutées à l'existant.

### Noyau transverse
| Table | État | Contenu / relations |
|---|---|---|
| `tasks`, `audit_logs` | E | tâches asynchrones ; journal des écritures |
| `domain_events` | N | `kind`, `entity_type`, `entity_id`, `payload`, `processed_at` (outbox) |
| `import_batches` | N | `tool`, `campaign_id?`, `manifest_sha256`, `status`, compteurs, `errors JSONB`, `evidence_id` du paquet |
| `time_events` | N | `kind` (migration_deadline, remediation_due, evidence_expiry, risk_acceptance_expiry, review_due), `entity_*`, `due_at`, `status` (open, done, overdue, cancelled) |
| `reassessment_requests` | N | `entity_*`, `reason`, `triggered_by_event`, `status` |
| `score_snapshots` | N | `scope` (asset, service, org), `metric` (risk, compliance, quantum, vuln, criticality), `value`, `factors JSONB`, `engine_version`, `taken_at` |
| `reference_imports` | N | catalogue chargé (source, version, sha256, date) — traçabilité des données globales |

### M1
| Table | État | Contenu |
|---|---|---|
| `organizations` | E+ | + `sector`, `country`, `size_band`, `scope_description`, `profile JSONB` (alimente l'applicabilité) |
| `users` | E+ | + `last_login_at`, `status` (active/suspended/invited) ; `role` conservé |
| `roles`, `permissions`, `role_permissions` | N | matrice RBAC en données, amorcée depuis les 5 rôles existants ; `require_roles` continue de fonctionner |
| `user_sessions` | N | `jti`, `user_id`, `issued_at`, `expires_at`, `revoked_at`, `ip`, `user_agent` |
| `sod_rules` | N | paires d'actions incompatibles (ex. `remediation.assign` × `remediation.verify`) — **utilisées à l'exécution par Q-CONTROL** et pour l'analyse des rôles |
| `access_reviews`, `access_review_items` | N | campagne de revue, droits examinés, décision |
| `access_findings` | N | anomalie (compte inactif, privilège excessif, conflit SoD), `confidence`, `justification`, `status` |

### M2 / M3 / M4 / M5
| Table | État | Contenu |
|---|---|---|
| `assets` | E+ | + `os_name`, `os_version`, `environment` (prod/test/dev), `owner_user_id`, `criticality_score`, `criticality_factors JSONB` |
| `asset_history` | E | diff par champ |
| `software_inventory` | N | `asset_id`, `vendor`, `product`, `version`, `cpe`, `source`, `confidence` (confirmed/package/banner/declared), `observation_id`, `first_seen`, `last_seen`, `retired_at` |
| `asset_candidates` | N | découverts non rattachés : `ip/hostname/mac`, `sources[]`, `status` (new/promoted/dismissed/duplicate), `proposed_asset_id`, `match_confidence` |
| `asset_classification_proposals` | N | niveau DGSSI proposé + justification + décision humaine (jamais appliqué seul) |
| `business_services` | E+ | + `owner_user_id`, `category`, `criticality` |
| `service_assets` | E | N–N |
| `service_dependencies` | N | service → service |
| `zones`, `dependencies`, `flows` | E | existants |
| `graph_simulations` | N | `kind` (unavailable, isolate, compromise, remove_dependency, fix_finding), cible, paramètres, résultat |
| `scopes` | E | périmètres autorisés (M5 les réutilise) |
| `exposed_services` | N | `asset_id?`, `candidate_id?`, `ip`, `port`, `protocol`, `service_name`, `product`, `version`, `state`, `internet_exposed`, `expected` (déclaré attendu ?), `first_seen`, `last_seen`, `observation_id` |
| `exposure_changes` | N | `kind` (new, disappeared, port_opened, service_changed), `exposed_service_id`, `batch_id`, `detected_at` |

### Collecte
| Table | État | Contenu |
|---|---|---|
| `observations`, `observation_sightings`, `observation_matches` | E+ | + types `configuration`, `software`, `secret` (contrat v1.1, ajout seul) ; `raw_ref` → `evidence.id` |

### M6 / Q-THREAT
| Table | État | Contenu |
|---|---|---|
| `cves` | N (global) | `cve_id`, `description`, `cvss_score/vector`, `cwe[]`, `published`, `modified`, `cpe_criteria JSONB` (plages de versions normalisées), `import_id` |
| `cve_kev` | N (global) | `cve_id`, `date_added`, `due_date`, `ransomware_use` |
| `cve_epss` | N (global) | `cve_id`, `score`, `percentile`, `scored_on` |
| `technical_findings` | N | `kind` (vulnerability, misconfiguration, secret, web_alert), `origin` (scanner, threat_match), `detection_state` (detected, potential), `asset_id`, `software_id?`, `cve_id?`, `observation_ids[]`, `applicability_state` (applicable, uncertain, not_applicable, unknown), `reliability` 0–1, `match_evidence JSONB`, `priority_score`, `priority_factors JSONB`, `status` (open, false_positive, accepted, remediating, verified_fixed, reopened), `decided_by/at` |
| `finding_status_history` | N | transitions horodatées, acteur, motif |

### M7 / M8 (Q-CLOCK)
| Table | État | Contenu |
|---|---|---|
| `crypto_assets` | E | inventaire courant / retiré |
| `crypto_components` | N | bibliothèque, version, usage (depuis Trivy / SBOM / code) |
| `cbom_documents` | N | CBOM généré ou importé : `source`, `sha256`, `valid`, `quality_issues JSONB` |
| `crypto_agility` | N | `asset_id`, `score`, `factors JSONB` (inventaire complet, dépendances identifiées, remplaçable, version compatible, complexité) |
| `quantum_scenarios` | N | `name` (prudent/intermédiaire/optimiste), `z_cdf`, `threshold`, `runs`, `seed`, `version`, `active`, `justification` |
| `migration_estimates` | N | `asset_id`, `years` (Y), `blocking_dependencies`, `source` (default/manual) |
| `quantum_assessments` | N | `asset_id`, `scenario_id`, `x_years`, `y_years`, `p_exposure`, `deadline_date`, `late`, `priority_score`, `run_id`, `engine_version` |
| `monte_carlo_runs` | N | paramètres figés, graine, histogramme, durée |

### M9 (ISO/IEC 27005)
| Table | État | Contenu |
|---|---|---|
| `risk_methodologies` | N | échelles de vraisemblance / impact, matrice, **critères d'acceptation**, version — méthode **paramétrable** par organisation |
| `risk_scenarios` | N | catalogue (EBIOS RM `ebios_ref`, source de menace, événement, conséquence) dont « collecte maintenant, déchiffrement plus tard » |
| `risks` | N | titre, scénario, méthodologie (version), propriétaire, `status` (open, treated, accepted, closed) |
| `risk_assessments` | N | historique : phase (`inherent`, `residual`, `projected`), vraisemblance, impact, niveau, facteurs, date |
| `risk_links` | N | risque ↔ actif / service / `technical_finding` / `crypto_asset` / `quantum_assessment` / contrôle / exigence |
| `risk_candidates` | N | regroupements proposés par le moteur de corrélation (clé de groupe, justification), à promouvoir par un analyste |
| `risk_treatments` | N | stratégie (mitigate, avoid, transfer, accept), responsable, échéance, lien vers `remediations` |
| `risk_acceptances` | N | acceptant (RSSI / direction), justification, **expiration** (→ `time_events`) |

### M10 (conformité)
| Table | État | Contenu |
|---|---|---|
| `frameworks` | N (global) | `code`, `name`, `version`, `publisher`, `kind` (standard, method, regulation, guideline), `jurisdiction`, `published_on`, `source_ref`, `source_verified` ; unique (`code`, `version`) |
| `requirements` | N (global) | `framework_id`, `ref_id`, `title` (court), `summary` (formulation propre, jamais le texte normatif), `req_type` (**normative**, **recommendation**, **regulatory_obligation**), `domain`, `source_citation` (clause / article), `source_version`, `effective_date`, `mandatory` ; unique (`framework_id`, `ref_id`) |
| `control_library` | N (global) | contrôles génériques QAIROS (identifiant, objectif, formulation propre) |
| `requirement_controls` | N (global) | exigence ↔ contrôle ; `relation` (equal, subset, superset, intersect), `mapping_version`, `validated` |
| `requirement_rules` | N (global) | conditions d'applicabilité (secteur, juridiction, types de données, types d'actifs) |
| `organization_frameworks` | N | référentiels retenus par l'organisation, périmètre |
| `requirement_applicability` | N | résultat du moteur + décision humaine + justification |
| `controls` | N | contrôle de l'organisation (instance de `control_library`), responsable |
| `control_assessments` | N | `status` (compliant, partial, non_compliant, na, not_assessed), `effectiveness` (**declared**, **implemented**, **verified**), justification, évaluateur ; **« compliant » sans preuve valide = non démontré** |
| `compliance_gaps` | N | exigence non couverte / contrôle sans preuve / preuve expirée ; statut ; lien `remediation` |

### M11 / Q-CONTROL / M12
| Table | État | Contenu |
|---|---|---|
| `audit_campaigns` | N | `kind` (initial, final, periodic), snapshot VirtualBox, période, lots d'import rattachés |
| `audit_missions`, `audit_tests` | N | modèle `standard` / `pqc_readiness` ; test : contrôle, procédure, attendu, observé, résultat |
| `audit_findings` | N | constat humain : gravité, cause, impact, statut ; **récurrence** détectée |
| `finding_links` | N | constat ↔ actif / risque / exigence / contrôle / `technical_finding` |
| `campaign_comparisons` | N | instantané des indicateurs avant / après (cahier § 7.7) |
| `remediations` | N | **table unique des actions** : `origin_type/id` (technical_finding, audit_finding, risk_treatment, compliance_gap, crypto_migration), `assignee_id`, `due_date`, `priority`, `status`, `recommended_by` (human, engine, ai), `applied_at`, `verification_method` (manual, rescan), `verified_by`, `closed_by`, `reopen_count` |
| `remediation_events` | N | journal **append-only** : acteur, transition, motif, preuves (base de contrôle de la SoD) |
| `evidence` | N | `kind` (tool_report, document, export, attestation), fichier, `sha256`, `uploaded_by`, `expires_at`, `ledger_entry_id` |
| `evidence_links` | N | preuve ↔ n'importe quelle entité (actif, risque, contrôle, constat, remédiation, import) |
| `evidence_verifications` | N | résultat, date, détail |
| `ledger_blocks`, `ledger_entries`, `ledger_keys` | N | Merkle, chaînage, signature ML-DSA-65 ; clé publique référencée |

### M13 (côté Core) / M14
| Table | État | Contenu |
|---|---|---|
| `ai_requests` | N | trace de chaque appel (utilisateur, haché du contexte envoyé, durée, résultat) |
| `ai_analyses`, `ai_recommendations` | N | `status` (draft…), `source=ai`, `refs JSONB` (vérifiées), `confidence`, `assumptions` |
| `migration_plans`, `migration_plan_steps`, `ai_validations` | N | plan, étapes ordonnées avec dépendances, **résultat du validateur par règle**, décision humaine |
| `kpi_definitions` | N | code, moteur, seuils |
| `reports`, `report_schedules` | N | type, période, périmètre, fichier (preuve), version |
| Côté `qairos-ai` (schéma `ai`) | — | documents, chunks, embeddings, conversations, messages |

Relations clés (cahier du prompt, § 6) : actif → N vulnérabilités (`technical_findings`) ; vulnérabilité → N scénarios (`risk_links`) ; risque → N exigences ; exigence → N contrôles ; audit → N constats ; constat → N preuves (`evidence_links`) ; remédiation → évolution du risque (`risk_assessments` résiduel) ; Q-CLOCK conserve les évolutions (`score_snapshots`, `time_events`).

---

## 5. Précisions fonctionnelles détaillées

### 5.1 Q-THREAT : rapprochement CVE ↔ actifs

**Sources** (importées hors ligne ou téléchargées à la demande ; chaque chargement = `reference_imports` avec SHA-256) : NVD (CVE JSON 2.0 avec configurations CPE), CISA KEV (JSON), EPSS (CSV).

**Données côté actif** : `software_inventory` alimenté par Nmap `-sV` (confiance `banner`), Trivy / paquets / Lynis / OpenSCAP (`package`), OpenVAS (`banner`/`confirmed` selon la détection), saisie (`declared`). Chaque ligne garde provenance et horodatage.

**Algorithme (moteur `engines/applicability`, versionné)**
1. *Produit* : correspondance CPE 2.3 exacte (vendor:product) = 1,0 ; alias connu (table d'équivalences) = 0,7 ; correspondance approximative du nom = 0,4 → classée `uncertain` quel que soit le reste.
2. *Version* : la version détectée est testée contre chaque plage (`versionStartIncluding` / `versionEndExcluding`…). Dans la plage = oui ; hors plage = non ; version absente ou illisible = inconnue.
3. *Preuve de version* : `confirmed` 1,0 · `package` 0,9 · `banner` 0,5 · `declared` 0,6 · absente 0. Les rétroportages de correctifs des distributions (Debian / Ubuntu) rendent une bannière peu fiable : une CVE déclarée par bannière seule ne dépasse pas `uncertain`/`likely`.
4. *Fiabilité du rapprochement actif* : héritée de `observation_matches` (confirmé 1,0 · incertain 0,6).
5. `reliability = produit × preuve de version × rapprochement actif` (poids dans la configuration, détail stocké dans `match_evidence`).
6. *État* : `applicable` (produit exact + version dans la plage + fiabilité ≥ seuil) · `uncertain` (fiabilité < seuil, version inconnue ou produit approximatif → **file de revue analyste**) · `not_applicable` (version hors plage ou produit absent d'un inventaire marqué complet) · `unknown`.
7. *Priorité contextuelle* (`engines/scoring`) = f(CVSS, EPSS, KEV, exposition réelle, criticité, X, dépendances, mesures compensatoires déclarées) ; **KEV impose une priorité plancher haute** ; chaque facteur est restitué.

**Règles** : une CVE ne crée une alerte que si un produit présent est concerné ; la décision humaine (confirmer / rejeter) n'est jamais écrasée par un recalcul ; un changement de version d'un logiciel déclenche un recalcul (événement) ; le détecté (`detected`), l'applicable et le « vérifié corrigé » sont trois états distincts.

### 5.2 Q-CONTROL : workflow de remédiation

Table unique `remediations`, journal `remediation_events` append-only.

```
                    ┌──────── not_applicable (décision motivée, relue) ───────┐
détecté ──► applicable ──assign──► in_treatment ──submit──► awaiting_validation
                  │                    ▲   ▲                   │      │
                  │                    │   └── reject / more ──┘      └─verify─► verified ──close──► closed
                  └──accept_risk──► risk_accepted (justification + expiration)        │              │
                                                         ▲                             └── reopen ◄───┘
                                       reopen / recurrence détectée ────────────────────► in_treatment
`overdue` = état dérivé (échéance dépassée) calculé par le Temporal Engine, exposé dans `effective_status`
```

**Contrôles techniques (séparation des tâches)** — appliqués par le service, avec contraintes en base lorsque possible, et testés :
1. Le **vérificateur ≠ responsable** (CHECK en base) et ≠ **déposant des preuves** utilisées (contrôle dans la transaction).
2. `verified` exige ≥ 1 preuve valide (`evidence_links`, non expirée, SHA-256 présent) **ou** une vérification `rescan` (nouvelle observation du même outil / périmètre postérieure, qui ne rapporte plus le problème).
3. La **clôture** est faite par un utilisateur ≠ responsable ; rôles autorisés : `auditor`, `rssi`.
4. L'**acceptation de risque** : `rssi` / `executive`, ≠ responsable, motif et date d'expiration obligatoires (→ `time_events`) ; à l'expiration le dossier repasse `applicable`.
5. Règles `sod_rules` (M1) : le service rejette (403 « séparation des tâches ») toute combinaison interdite sur la **même** remédiation d'après `remediation_events`.
6. **Réouverture** manuelle (auditeur) ou automatique (réapparition de l'observation : réutilise la logique P4) ; `reopen_count` incrémenté ; détection des constats récurrents.
7. L'IA ne peut ni vérifier, ni clore, ni accepter : le compte de service n'a pas ces permissions.
8. Une recommandation (`recommended_by`) reste distincte d'une correction **appliquée** (`applied_at` + vérification) — exigence du cahier § 7.7.

### 5.3 Référentiels

Chaque exigence est **rejetée à l'import** si l'un de ces champs manque : source (`framework` + `source_citation`), version (`source_version`), type (`normative` | `recommendation` | `regulatory_obligation`), identifiant (`ref_id`), ≥ 1 contrôle associé (`requirement_controls`). Un contrôle de référence `GET /compliance/reference-integrity` liste les anomalies.

| Référentiel | Type attribué | Remarque |
|---|---|---|
| ISO/IEC 27001:2022 (clauses 4–10) | `normative` | identifiants et intitulés courts seulement |
| ISO/IEC 27001 Annexe A / 27002:2022 | `normative` (Annexe A de 27001) / `recommendation` (27002) | un identifiant par mesure, résumé en formulation propre |
| ISO/IEC 27005:2022, ISO 31000, EBIOS RM | `recommendation` (lignes directrices méthodologiques) | pilotent `risk_methodologies`, pas des contrôles |
| NIST CSF 2.0 | `recommendation` | |
| FIPS 203 / 204 / 205 | `normative` (standards techniques) | |
| NIST IR 8547 | `recommendation` | statut de publication à vérifier avant usage |
| Loi 05-20, loi 09-08, décret 2-08-518 | `regulatory_obligation` | **`source_verified=false` tant que les articles ne sont pas confrontés aux textes officiels** ; affiché comme tel |

Les contenus (identifiants, résumés, mappings) sont rédigés par moi en JSON versionné (`contracts/frameworks/`), validés par un schéma, jamais générés à la volée par l'IA. Les normes ISO étant protégées, aucune reproduction de texte.

Couverture (`engines/scoring`) : un contrôle compte comme couvert seulement s'il est `implemented`/`verified` **avec** preuve valide ; sinon « déclaré, non démontré ». Le score affiché est une couverture interne, **jamais une certification** (mention imposée dans l'API et les rapports).

---

## 6. Stratégie d'intégration

### 6.1 Laboratoire MAROCOMMERCE

Spécification complète pour la camarade : [contracts/lab-package.md](../contracts/lab-package.md). Résumé :

- **Livraison** : une archive ZIP par campagne (`initial`, `final`) contenant `manifest.json` (campagne, snapshot VirtualBox, outils et versions, commandes, cibles, SHA-256 de chaque fichier), `environment.json` (inventaire déclaré : actifs, IP, OS, rôles, services métier, zones, flux, durées de confidentialité), `ad-export.json` (utilisateurs, groupes, privilégiés, politique de mots de passe, liste GPO — script PowerShell fourni), et un dossier de rapports par outil.
- **Import** : `POST /imports/packages` (rôles `admin`/`rssi`/`analyst`) vérifie le manifeste et les SHA-256, vérifie que les cibles appartiennent à un `scope`, stocke chaque fichier comme `evidence` (preuve brute), appelle le connecteur de l'outil, crée les observations avec provenance, puis déclenche les événements de recalcul. Un fichier non conforme est rejeté avec le motif ; le reste du paquet est conservé (rapport d'import par fichier).
- **Connecteurs** (dans `core/app/connectors/importers/`) : Nmap XML, OpenVAS XML, ZAP JSON, Trivy JSON, Gitleaks JSON (valeurs secrètes écartées), Checkov JSON, `lynis-report.dat`, OpenSCAP XCCDF/ARF. SARIF accepté pour Trivy / Gitleaks / Checkov. **Chaque connecteur est écrit à partir de vraies sorties**, jamais de formats supposés (cahier § 5.2).
- **Ce que le laboratoire alimente concrètement**

| Donnée du laboratoire | Alimente | Résultat GRC |
|---|---|---|
| `environment.json` | M2, M3, M4 | actifs, services, flux, durée X propagée |
| Nmap | M5, M2 | exposition, candidats, shadow IT, versions logicielles |
| OpenVAS / Trivy / ZAP | M6, Q-THREAT | constats applicables et priorisés |
| Lynis / OpenSCAP / Checkov | M10, Q-CONTROL | résultats de règles → preuves d'évaluation de contrôles (mapping règle → contrôle) ; écarts |
| Export AD / GPO | M10, M1 (analyse) | contrôles d'identité (comptes privilégiés, politique de mots de passe) |
| Gitleaks | M6 | constats « secret » (sans valeur) |
| sslyze / ssh-audit lancés par le Core sur WEB01 | M7, Q-CLOCK | inventaire crypto, risque quantique |
| Fichiers bruts de chaque rapport | M12 | preuves + scellement ML-DSA |
| Campagnes initiale / finale | M11, M14 | comparaison avant / après (tableau du cahier § 7.7) |

- **Sans attendre MAROCOMMERCE** : je génère de vrais rapports (Nmap, Trivy, Lynis, OpenSCAP, sslyze) sur nos conteneurs `lab-legacy` / `lab-pqc`, ce qui fournit des fichiers réels pour les tests et les empreintes de formats. Les rapports de la camarade serviront ensuite de seconde jeu de validation.
- **Réseau** : import de fichiers uniquement dans la première phase (copie, dossier partagé, upload). L'exécution depuis QAIROS (cahier § 5.3, 2ᵉ phase) est **hors périmètre du premier lot**.

### 6.2 Prototype IA

Contrat : [contracts/ai-service.md](../contracts/ai-service.md). Stratégie :

1. **Avant réception** : contrat v1 figé (entrées = *context bundle* JSON construit par le Core avec les seules données autorisées ; sorties = analyse / recommandations structurées avec références vérifiables ; erreurs normalisées). La camarade peut s'y conformer dès maintenant. Un **mock** du service (dans `ai/mock/`) permet de tester la passerelle sans le prototype.
2. **Passerelle dans Core** (`services/ai/`) : unique point d'appel, délai maximal, indicateur `AI_ENABLED` ; si l'IA est absente ou en erreur → erreur claire, **le reste de la plateforme fonctionne**.
3. **Validation de chaque sortie, côté Core** : toute référence (`type`, `id`) doit exister et appartenir à l'organisation de l'appelant ; sinon la sortie est rejetée ou marquée non vérifiée (anti-hallucination). Le **validateur déterministe de plans de migration** (FIPS 203/204/205 ou hybride, cohérence avec le niveau DGSSI, échéance ≤ `deadline_date`, dépendances respectées) est dans le Core ; il rejette même si l'IA est remplacée.
4. **Compte de service** : principal `service:ai` limité à la lecture du *context bundle* et à l'écriture de brouillons (`ai_analyses`, `ai_recommendations`, `migration_plans` en `draft`). Aucune permission d'approuver, vérifier, clore, accepter ; traçabilité dans `ai_requests`.
5. **À la livraison du ZIP** : (a) contrôle de licences (tout doit être libre), (b) recherche de secrets (Gitleaks), (c) tests fournis exécutés en conteneur isolé, (d) revue d'architecture, (e) couche d'adaptation vers le contrat, (f) tests d'intégration avec les cas de test fournis. Elle ne modifie pas le dépôt.
6. **Dépendance de planning** : date de livraison du prototype inconnue → la Phase 4 est planifiée après la Phase 3 ; si elle arrive plus tôt, l'intégration est avancée sans bloquer le reste.

---

## 7. Mapping cahier des charges → fonctionnalités

| Cahier | Exigence | Fonctionnalité QAIROS | Lot |
|---|---|---|---|
| § 2 Organisations et accès | organisations, utilisateurs, rôles, permissions | M1 (existant) + matrice RBAC, sessions, revues, SoD | 2 |
| § 2 Actifs | inventaire, classification | M2 (existant) + logiciels, candidats, score, proposition | 3A |
| § 2 Services métier | association actifs ↔ services | M3 (existant) + dépendances, impact | 3A |
| § 2 Cartographie | relations, dépendances | M4 (existant) + chemins, simulations, calque | 3A, 3C |
| § 2 Surface d'attaque | éléments exposés | M5 : `exposed_services`, changements | 3A |
| § 2 Vulnérabilités | centralisation, classification, suivi | M6 + Q-THREAT | 3B |
| § 2 CBOM / crypto | inventaire et analyse | M7 (existant) + agilité, PQC, qualité | 3C |
| § 2 Q-CLOCK | suivi de l'évolution | Quantum Risk Engine + Temporal Engine | 3C |
| § 2 Risques / § final ISO 27005 | identification → traitement → suivi | M9 (méthodologie paramétrable) | 3D |
| § 2.1 Conformité | exigences, contrôles, versions, preuves | M10 + référentiels typés | 3D |
| § 2 Audits et constats | planification, constats, corrections | M11 + Q-CONTROL | 3E |
| § 2 Registre des preuves | collecte, rattachement, traçabilité | M12 + ledger ML-DSA | 3E |
| § 2 / § 6 IA | analyse, recommandations expliquées | M13 (passerelle, validateur, brouillons) | 4 |
| § 2 Reporting | indicateurs, rapports | M14 | 3F |
| § 2 extensions | Q-THREAT, Q-CONTROL | voir 5.1, 5.2 | 3B, 3E |
| § 5.1 chaîne fonctionnelle (10 étapes) | découverte → rapports → suivi | § 3.3 | 3A–3F |
| § 5.2 formats Lynis, OpenSCAP, Nmap, Greenbone, ZAP, Trivy, Gitleaks, Checkov | importeurs | `connectors/importers/` (8 outils + SARIF) | 3A |
| § 5.3 phase 1 import ; phase 2 exécution contrôlée | import d'abord | exécution : complémentaire | — |
| § 6.1 livraison du prototype IA | ZIP + docs + cas de test | § 6.2 | 4 |
| § 7.2–7.7 expérimentation avant / après | campagnes, comparaison, recommandation ≠ correction appliquée | `audit_campaigns`, `campaign_comparisons`, `remediations.applied_at` | 3E, 3F |
| § 10 critères d'acceptation | plateforme, outils, IA, environnement, évaluation | § 8 (critères par phase) | toutes |
| § 11 sécurité | audits limités, données fictives, secrets hors code, IA vérifiée | `scopes`, variables d'environnement, validateur | transverse |

---

## 8. Planning détaillé et critères d'acceptation

Jours indicatifs (J1 = 2026-12-07). Règle : **qualité avant échéance** ; chaque phase se termine par tests verts, mise à jour de la mémoire, compte rendu A–E, attente de votre validation.

| Phase | Contenu | Durée estimée | Critères d'acceptation |
|---|---|---|---|
| **1** Analyse et architecture | ce document, contrats, mémoire | J1 | vos 7 livrables remis ; validation de vos décisions D1–D9 |
| **2** Fondations (compléments) | noyau d'import (lot, preuve brute, `evidence` minimal), `domain_events`, données de référence globales, compte de service, M1 complet (RBAC données, sessions, SoD, revues, profil d'org) | J2 | 175 tests existants toujours verts ; matrice de permissions modifiable sans toucher le code ; session révoquée refusée immédiatement ; conflit de rôles détecté ; accès hors organisation → 404 sur tout nouvel objet |
| **3A** Inventaire et collecte | `software_inventory`, importeurs Nmap / OpenVAS / Trivy / Lynis / OpenSCAP (puis ZAP / Gitleaks / Checkov), `exposed_services`, changements, candidats, rapprochement, criticité, M3 impact, M4 chemins / what-if | J3–J4 | chaque importeur validé sur **vrais** rapports ; fichier mal formé ou hors périmètre rejeté proprement ; doublon non créé ; shadow IT listé ; chemin d'attaque correct sur un jeu connu ; simulation d'isolement cohérente |
| **3B** Vulnérabilités et Q-THREAT | import NVD / KEV / EPSS, `technical_findings`, moteur d'applicabilité, priorisation, tendances | J4–J5 | jeu de cas CVE : version dans / hors plage, bannière seule → `uncertain`, produit absent → `not_applicable` ; KEV force la priorité ; décision humaine non écrasée ; trois états détecté / applicable / vérifié distincts |
| **3C** M7 et Q-CLOCK | agilité, PQC, qualité CBOM, **Quantum Risk Engine**, **Temporal Engine**, calque quantique du graphe | J5–J6 | résultats Monte Carlo identiques à graine égale ; « en retard » signalé ; les deux moteurs sans import croisé (test d'architecture) ; échéance de migration visible comme `time_event` ; hypothèses renvoyées avec le résultat |
| **3D** Risques et conformité | M9 (méthodologie 27005 paramétrable, corrélation, résiduel, projeté), M10 (référentiels, applicabilité, contrôles, écarts) | J6–J7 | import de référentiel rejeté si source / version / type / identifiant / contrôle manque ; ISO 27005 : critère d'acceptation appliqué ; un contrôle « conforme » sans preuve n'est pas compté démontré ; risque recalculé après correction |
| **3E** Audit, Q-CONTROL, preuves | M11, workflow de remédiation, SoD, M12 (evidence, Merkle, liboqs ML-DSA-65) | J7–J8 | un plan `source=ai` ne peut être approuvé par l'IA ; vérificateur = responsable refusé ; preuve modifiée ou bloc altéré → `verify` échoue et localise ; réouverture sur réapparition ; clôture impossible sans preuve |
| **3F** Reporting | moteur d'indicateurs, rapports, comparaison avant / après | J8 | tableau avant / après du cahier § 7.7 produit depuis deux campagnes ; agrégats cloisonnés par organisation |
| **4** IA | passerelle, mock, validateur, intégration du prototype | J8–J9 (selon livraison) | IA coupée → Core intact ; référence inexistante rejetée ; option non conforme rejetée ; sortie en `draft` ; aucune fuite entre organisations |
| **5** Stabilisation | tests, sécurité, relations entre modules, documentation, export OpenAPI | J9 | suite complète verte ; test d'isolation sur **chaque** route ; revue des permissions ; contrats à jour ; scénario complet de bout en bout exécutable |
| **6–8** Frontend et validation globale | système graphique, composants, modules, tests bout en bout | **voir ci-dessous** | parcours validés par rôle ; droits vérifiés côté serveur |

### Réalisme du calendrier (à décider)

Le backend (phases 2 à 5) tient raisonnablement en ≈ 9 jours **si les imports et référentiels se passent sans blocage**. Le frontend décrit (≈ 80 écrans) ne tient pas dans les 10 jours. Deux options :

- **A — 10 jours stricts** : backend complet + frontend limité aux écrans de démonstration (ci-dessous, en vues génériques liste / fiche), le reste en phase complémentaire.
- **B — ≈ 14 jours** : backend complet + frontend complet et validé.

Je recommande **B** si la date le permet, sinon **A**. Votre choix en conditionne les phases 6–8.

### Indispensable à la démonstration

M1 (RBAC, SoD) · M2 + rapprochement · M3 · M4 (graphe, chemins, calque quantique) · M5 (exposition, changements) · importeurs Nmap / OpenVAS / Trivy / Lynis / OpenSCAP · M6 + Q-THREAT (applicabilité) · M7 · Q-CLOCK (deux moteurs) · M9 (corrélation, résiduel) · M10 (ISO 27001 / 27002, 05-20, 09-08, NIST CSF) · M11 · Q-CONTROL (workflow + SoD) · M12 (ledger signé) · M13 (passerelle + validateur) · M14 (KPI + comparaison avant / après).
Écrans : connexion et mise en page, vue d'ensemble, actifs (liste, fiche), carte avec calque quantique, centre d'import, vulnérabilités et applicabilité, crypto, Q-CLOCK (explorateur, simulateur), risques, conformité, centre de remédiation et de validation, registre et vérification, assistant IA, comparaison avant / après.

### Phase complémentaire (après la démonstration)

Détection d'anomalies de comportement (M1), anomalies de graphe (M4), tendances prédictives (M14), rapports programmés et diffusion, indicateurs de compromission (Q-THREAT), exécution contrôlée des scanners depuis QAIROS (cahier § 5.3), WebSocket / notifications temps réel, import CBOMkit, tableaux de bord par profil avancés, résumés exécutifs rédigés par l'IA.

---

## 9. Risques

| Risque | Impact | Parade |
|---|---|---|
| Vraies sorties d'outils différentes du format supposé | importeurs faux | fixtures issues de vrais rapports (nos labs, puis MAROCOMMERCE) |
| Prototype IA livré tard ou incompatible | Phase 4 | contrat + mock + passerelle prêts ; Core indépendant |
| Réseau Wi-Fi bloque le pont VirtualBox | pas d'audit direct | import par fichiers (déjà prévu) ; VPN en secours |
| Contenu des lois marocaines non confronté aux textes | fausses obligations | `source_verified=false` affiché, jamais présenté comme vérifié |
| Rétroportage de correctifs (Debian / Ubuntu) | faux positifs CVE | preuve de version pondérée, statut `uncertain`, revue humaine |
| 8 Go de RAM côté PC 2 | audits lourds | audits séquentiels, snapshots |
| Volume du frontend | échéance | options A / B ci-dessus |
| liboqs à compiler (Dockerfile) | ML-DSA indisponible | tâche isolée en 3E, image dédiée |

---

## 10. Décisions à valider (écarts avec l'existant ou les documents)

| # | Décision | Justification |
|---|---|---|
| D1 | Le **validateur déterministe** d'IA est dans `core` (et non dans `qairos-ai` comme dans le brief initial) | les garanties « humain dans la boucle » doivent tenir même si le service IA est remplacé ou bogué |
| D2 | **Tables de référence globales** sans `org_id` (CVE, KEV, EPSS, référentiels, bibliothèque de contrôles), lecture seule via l'API, écrites par tâche système | ce sont des données publiques partagées ; l'organisation choisit ses référentiels (`organization_frameworks`) |
| D3 | Conserver `org_id` (le cahier dit `organization_id`) ; `created_by` / `metadata` sur les **nouvelles** tables seulement | aucun contrat externe n'expose le nom ; `audit_logs` trace déjà l'auteur de chaque écriture |
| D4 | Ajout de types d'observation `configuration`, `software`, `secret` → contrat `observation.schema.json` **v1.1** (ajout seul) | nécessaires aux importeurs Lynis / OpenSCAP / Nmap / Gitleaks ; compatible v1.0 |
| D5 | `overdue` est un **état dérivé** (`effective_status`) et non une transition | il dépend de l'heure, pas d'une action ; le Temporal Engine le calcule |
| D6 | Un seul rôle principal par utilisateur ; la SoD est contrôlée **par action** (journal des événements), pas par cumul de rôles ; `user_roles` multiples reportés | évite de casser l'authentification existante ; la SoD reste appliquée techniquement |
| D7 | Contenu des référentiels rédigé par moi (JSON versionné, schéma), lois marocaines en `source_verified=false` jusqu'à confrontation aux textes officiels | la camarade ne produit plus les référentiels ; honnêteté sur ce qui n'est pas vérifié |
| D8 | `docs/PLAN.md` et `docs/AVANCEMENT.md` deviennent l'historique ; la référence est `QAIROS_PROJECT_MEMORY.md` + `QAIROS_CHANGELOG.md` | exigence 11.1–11.3 |
| D9 | Phase 3 découpée en 3A–3F, **chacune avec compte rendu et validation** | taille de la phase ; contrôle à chaque jalon |
