# QAIROS — Plan complet des étapes (P0 à P36)

Numérotation : **P0–P12 = back-end qairos-core** (identique à la section 12 de le brief initial),
**P13+ = tout le reste** (contrats, labs, frontend, IA, intégration, livrables).
Chaque étape se termine par des tests verts et un commit. Légende : ✅ fait · ⏭️ en cours / suivante · ⬜ à faire.
M1 = membre 1 (plateforme + quantique) · M2 = membre 2 (IA, intégrations, contenu).

---

## A. Back-end qairos-core (M1)

### P0 — Squelette ✅
- FastAPI, configuration par variables d'environnement, SQLAlchemy 2, Alembic (schéma `core`), Celery + Valkey.
- Docker Compose : postgres (pgvector), valkey, core, worker ; profils `core`, `ai`, `full`.
- `/health`, ruff, pytest.
- **Acceptation** : la pile démarre ; `/health` = 200.

### P1 — Authentification, rôles, cloisonnement, journal ✅
- Tables `organizations`, `users`, `audit_logs` ; Argon2id ; JWT.
- `current_user`, `current_org`, `require_roles`, `get_in_org` (404 hors organisation).
- `/auth/login`, `/auth/me`, `/organizations`, `/users`, `/audit-log` ; commande `create-org`.
- **Acceptation** : accès inter-organisation → 404 ; rôles respectés.

### P2 — Socle : actifs, services, cartographie ⏭️
- Tables `assets`, `asset_history`, `business_services`, `service_assets`, `zones`, `dependencies`, `flows`.
- CRUD + archivage des actifs ; historique des modifications (diff JSON) ; import CSV (rapport ligne par ligne des erreurs).
- Services métier avec niveau DGSSI et durée de confidentialité ; liaison service ↔ actifs.
- Zones de confiance, dépendances (« source dépend de target »), flux (protocole, port, service).
- `GET /graph` : nœuds (actifs, services, zones) + arêtes (dépendances, flux).
- **Acceptation** : CRUD testé pour chaque entité, cloisonnement testé, graphe cohérent.

### P3 — Propagation de la durée de confidentialité X
- Service `propagation` : X(actif) = max des services supportés, directement ou transitivement via les dépendances.
- X(flux) = max(X source, X cible, X du service du flux).
- Requête récursive (CTE PostgreSQL) avec détection des cycles ; recalcul à chaque modification.
- Exposé dans `/assets/{id}` et `/graph`.
- **Acceptation** : jeu connu → valeurs attendues ; graphe avec cycle → pas de boucle infinie.

### P4 — Collecte : périmètres et observations
- Tables `scopes`, `observations`, `observation_matches`.
- `POST /observations` (lot, format `contracts/observation.schema.json`), `dedup_key`, mise à jour de `last_seen`.
- Rattachement : IP / hostname / FQDN exact → `confirmed` ; sous-domaine ou même /24 → `uncertain` ; sinon non rattachée.
- `GET /observations`, `GET /observations/uncertain`, `POST /observations/{id}/match` (confirmer / rejeter).
- Contrôle de périmètre : une cible hors scope est refusée.
- **Acceptation** : doublon non créé ; confirmé / incertain correct ; provenance conservée.

### P5 — Cryptographie et CBOM (Q-CLOCK)
- Connecteurs : sslyze (API Python), ssh-audit (`-j`), analyse simple du code (regex) ; `subprocess` sans shell, arguments validés.
- `POST /crypto/scan` (tâche Celery, 202 + task_id), `GET /tasks/{id}`.
- Table `crypto_assets` + classification (section 7.3 : vulnérable, hybride, PQC, non applicable, faiblesses classiques).
- `GET /crypto/assets`, `GET /crypto/cbom` (CycloneDX 1.6 JSON).
- **Dépend de** : P14 (labs).
- **Acceptation** : `lab-legacy` → RSA-2048 vulnérable ; `lab-pqc` → hybride ; CBOM valide au schéma CycloneDX.

### P6 — Horloge quantique (Mosca + Monte Carlo)
- Tables `migration_estimates`, `quantum_parameters`, `quantum_assessments`.
- Tirage de Z par CDF par morceaux (transformée inverse), graine fixée, N = 10 000.
- `p_exposure`, `deadline_date` (plus grand d tel que P ≤ seuil), `late`, `priority_score`.
- `POST /quantum/assess` (Celery), `GET /quantum/assessments`, `GET /quantum/clock/{asset_id}`, `GET/PUT /quantum/parameters` (RSSI).
- Couleur quantique des flux dans `/graph`.
- **Acceptation** : résultats identiques à graine égale ; « en retard » correctement signalé ; hypothèses renvoyées avec le résultat.

### P7 — Risques
- Tables `risk_scenarios` (dont « Collecte maintenant, déchiffrement plus tard »), `risks`, `risk_links`.
- Matrice 5×5, niveaux inhérent et résiduel ; risque projeté sur 10 ans (`level × P(Z ≤ t)`).
- `POST /risks/{id}/accept` (RSSI / direction uniquement).
- **Acceptation** : risque relié à actifs / services / contrôles / observations ; courbe projetée générée.

### P8 — Conformité
- Tables `frameworks`, `requirements`, `controls`, `mappings`, `control_assessments`.
- Import du JSON de référentiels fourni par M2 (P27) ; identifiants et intitulés courts ISO seulement.
- `GET /compliance/summary` : taux par référentiel ; faiblesse crypto → écart sur ISO A.8.24, 05-20, 09-08, NIST IR 8547.
- **Acceptation** : import du JSON ; taux par référentiel corrects.

### P9 — Audit, preuves, plans de traitement
- Tables `audit_missions` (modèle `pqc_readiness`), `audit_tests`, `findings`, `evidence`, `action_plans`.
- `POST /evidence` : upload, SHA-256, stockage local ; entrée en attente dans le registre.
- `POST /action-plans/{id}/approve` : RSSI / direction ; un plan `source=ai` reste brouillon tant qu'un humain n'a pas approuvé.
- **Acceptation** : l'IA ne peut pas approuver ; seuls RSSI / direction approuvent.

### P10 — Registre de preuves ML-DSA
- Compilation de liboqs dans le Dockerfile ; clé ML-DSA-65 hors dépôt (volume).
- Tables `ledger_blocks`, `ledger_entries` ; arbre de Merkle ; chaînage ; signature.
- `POST /ledger/seal`, `GET /ledger/blocks`, `GET /ledger/verify`, `GET /ledger/public-key`.
- **Acceptation** : modifier une preuve ou un bloc → `verify` échoue et indique l'élément invalide.

### P11 — Tableaux de bord
- `GET /dashboard/{role}` : RSSI (top 5 risques, actifs rouges, conformité, plans en retard), analyste, auditeur, direction.
- **Acceptation** : agrégats corrects et cloisonnés par organisation.

### P12 — Jeu de démo et robustesse (back-end)
- Script de chargement du jeu de démo (P13) ; tests : import mal formé, doublon, tâche interrompue, source indisponible, IA indisponible.
- **Acceptation** : scénario de démo exécutable de bout en bout côté API.

---

## B. Contrats et infrastructure

### P13 — Contrats partagés (M1 + M2, à figer au plus tôt)
- `contracts/observation.schema.json`, `contracts/ai_answer.schema.json`.
- `contracts/openapi-core.yaml` (exporté de FastAPI), `contracts/openapi-ai.yaml`.
- `contracts/demo/` : 2 organisations, ~15 actifs, 3 services (dont « Dossier patient », niveau 4, 25 ans), flux, 20 exigences, 15 contrôles, comptes par rôle.
- **Acceptation** : schémas validés par les deux services ; toute modification passe par une PR relue.

### P14 — Laboratoires de démo (M1)
- `infra/lab/legacy` : nginx RSA-2048 + TLS 1.2, ancien OpenSSH.
- `infra/lab/pqc` : nginx Open Quantum Safe, TLS hybride X25519MLKEM768.
- Ajout au profil `full` (et un profil `lab`).
- **Acceptation** : sslyze / ssh-audit voient bien RSA-2048 sur legacy et l'hybride sur pqc.

### P15 — Liaison des deux PC (M1 + M2)
- WireGuard PC-1 ↔ PC-2 ; `.env` communs (`JWT_SECRET`, `CORE_URL`, `AI_URL`, `OLLAMA_URL`).
- **Acceptation** : qairos-ai (PC-2) appelle core et Ollama (PC-1).

---

## C. Frontend (M1)

### P16 — Squelette frontend
- Vite + React + TypeScript + Tailwind ; routeur ; client API typé (généré depuis `openapi-core.yaml`).
- Page de connexion, gestion du jeton, menu selon le rôle, libellés en français.
- **Acceptation** : connexion / déconnexion ; menu différent par rôle.

### P17 — Pages socle (après P2, P3)
- Actifs (liste, fiche, historique, import CSV), services métier, zones, administration des utilisateurs.
- **Acceptation** : CRUD depuis l'interface ; X propagée visible sur la fiche actif.

### P18 — Cartographie (après P2 ; calque après P6)
- React Flow : actifs, services, zones, flux, dépendances ; clic sur un service → ce qui le met en danger.
- Calque quantique : flux colorés selon le risque.
- **Acceptation** : la carte du « Dossier patient » s'affiche ; le calque change les couleurs.

### P19 — Observations (après P4)
- Liste filtrable, file des rattachements incertains, confirmation / rejet.

### P20 — Pages Q-CLOCK (après P5, P6)
- CBOM, horloge par actif (« X ans pour commencer la migration »), classement par priorité, paramètres (hypothèses affichées).

### P21 — Risques (après P7)
- Registre, matrice 5×5, courbe projetée, acceptation par RSSI / direction.

### P22 — Conformité et audit (après P8, P9)
- Taux par référentiel, écarts, missions, constats, upload de preuves, plans de traitement et approbation.

### P23 — Registre (après P10)
- Liste des blocs, bouton « Vérifier l'intégrité » avec résultat détaillé.

### P24 — Tableaux de bord (après P11)
- Page d'accueil par rôle (RSSI, analyste, auditeur, direction).

---

## D. Service IA qairos-ai (M2)

### P25 — Squelette qairos-ai
- FastAPI, JWT partagé avec core, schéma `ai` + pgvector, client Ollama, mock de core.
- **Acceptation** : `/health` ; erreur claire si Ollama est indisponible.

### P26 — Imports OpenVAS et Amass / SpiderFoot
- Parsing XML OpenVAS et JSON Amass → `observation.schema.json` → `POST core /observations`.
- **Acceptation** : un fichier mal formé est rejeté proprement ; observations rattachées dans core.

### P27 — Référentiels en JSON
- ISO 27001 (identifiants + intitulés courts), NIST CSF 2.0, lois 05-20 et 09-08, décret 2-08-518, NIST IR 8547 ; contrôles et mappings.
- **Acceptation** : importable par P8.

### P28 — RAG
- Import, extraction (titre, version, page, section), découpage, embeddings, pgvector, recherche filtrée par organisation et droits.
- Réponse `{answer, citations[], missing_info[], confidence}`.
- **Acceptation** : citations exactes ; aucune fuite entre organisations.

### P29 — Assistant
- RAG + appels à core (`/graph`, `/quantum/assessments`).
- **Acceptation** : « Quels services critiques seront exposés avant 2030 ? » → réponse sourcée.

### P30 — Agent de migration + validateur
- Proposition de plan → validateur déterministe (FIPS 203/204/205 ou hybride, cohérence DGSSI, échéance) → `POST core /action-plans` en brouillon.
- **Acceptation** : une option non conforme est rejetée ; le plan arrive en `draft`, `source=ai`.

### P31 — Page assistant et rapports PDF
- Page assistant dans le frontend ; rapports WeasyPrint (direction, audit, préparation post-quantique).

### P32 — Jeu de questions de référence
- Questions + réponses attendues ; mesure : fidélité, citations, signalement des manques, respect des droits.

---

## E. Intégration et livraison (M1 + M2)

### P33 — Intégration 1 (J8)
- Appels réels ai ↔ core ; imports → observations ; assistant → graphe.

### P34 — Intégration 2 (J12)
- Scénario complet sur PC-1, profil `full` (section 13 de le brief initial).

### P35 — Tests finaux
- Tests de bout en bout, cloisonnement via l'IA, répétition chronométrée de la démo.

### P36 — Livrables
- Rapport technique, dictionnaire des données, guide d'installation, présentation, vidéo de secours.

---

## Calendrier indicatif (15 jours)

| Jour | M1 | M2 |
|---|---|---|
| J1 | P0 ✅, P1 ✅, P13 | P13, P25 |
| J2 | P2, P14 | P25, P27 |
| J3 | P3, P4, P16 | P26 |
| J4 | P5 | P27, P28 |
| J5 | P6 ; test des contrats avec mocks | P28 |
| J6 | P7, P17 | P28 |
| J7 | P8, P18 | P29 |
| J8 | **P33 Intégration 1** | **P33** |
| J9 | P9, P19, P20 | P30 |
| J10 | P10, P21 | P30, P31 |
| J11 | P11, P22, P23, P24 | P31 |
| J12 | **P34 Intégration 2** | **P34** |
| J13 | P12, P35 | P32, P35 |
| J14–J15 | P36 | P36 |

**En cas de retard, supprimer dans l'ordre** : P30 (agent), Amass / SpiderFoot dans P26, PDF détaillés dans P31, puis alléger P11 / P24.
**Non négociables** : P1 (cloisonnement), P5 (CBOM), P3 + P6 (horloge), P10 (registre signé), P28 (RAG avec citations).
