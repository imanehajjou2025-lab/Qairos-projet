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
| P2 | Actifs, services, zones, dépendances, flux, `/graph` | M1 | ✅ Fait | `core/p2-assets` · `4d05e25` | 2026-12-02 |
| P3 | Propagation de X | M1 | ✅ Fait | `core/p3-propagation` · `ca622a0` | 2026-12-02 |
| P4 | Scopes, observations, déduplication, rattachement | M1 | ✅ Fait | `core/p4-observations` · `a8d7f48` | 2026-12-02 |
| P5 | Crypto, connecteurs, CBOM | M1 | ✅ Fait | `core/p5-crypto` · `b4f24af` | 2026-12-02 |
| P6 | Horloge quantique | M1 | ⏭️ Suivante | — | — |
| P7 | Risques | M1 | ⬜ | — | — |
| P8 | Conformité | M1 | ⬜ | — | — |
| P9 | Audit, preuves, plans | M1 | ⬜ | — | — |
| P10 | Registre ML-DSA | M1 | ⬜ | — | — |
| P11 | Tableaux de bord | M1 | ⬜ | — | — |
| P12 | Démo et robustesse (back-end) | M1 | ⬜ | — | — |
| P13 | Contrats partagés + jeu de démo | M1 + M2 | 🟡 Partiel : `observation.schema.json` v1.0 proposé (à relire par M2) ; reste ai_answer, OpenAPI, démo | — | — |
| P14 | Labs legacy / pqc | M1 | ✅ Fait | `infra/p14-labs` · `b7f18c9` | 2026-12-02 |
| P15 | WireGuard PC-1 ↔ PC-2 | M1 + M2 | ⬜ | — | — |
| P16–P24 | Frontend | M1 | ⬜ | — | — |
| P25–P32 | Service IA | M2 | ❓ État inconnu (à demander au binôme) | — | — |
| P33–P36 | Intégration et livrables | M1 + M2 | ⬜ | — | — |

**Tests core** : 175 passés · **Lint** : ruff OK · **Pile Docker** : postgres, valkey, core, worker OK.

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

### 2026-12-02 (J1) — P2 : actifs, services, zones, dépendances, flux, graphe

**Fait** (branche `core/p2-assets`)
- Tables `zones`, `assets`, `asset_history`, `business_services`, `service_assets`, `dependencies`,
  `flows` (migration `995393a83e76`) ; contraintes CHECK (niveaux 1–4, X entre 0 et 100, port,
  pas d'auto-dépendance) ; unicité des noms par organisation.
- Routes : `/assets` (filtres type, zone, exposition, recherche, archivés), `/assets/{id}/history`,
  `DELETE /assets/{id}` = archivage, `/assets/import` (CSV), `/services` + `/services/{id}/assets`,
  `/zones`, `/dependencies`, `/flows`, `/graph` (+ filtre `service_id`).
- Historique des actifs (création, diff champ par champ, auteur) ; journal d'audit pour toutes les écritures.
- Import CSV tout-ou-rien : en-têtes FR/EN, séparateur `,` ou `;`, UTF-8 ou cp1252 (Excel),
  zone et services par nom, mise à jour des actifs existants, `dry_run`, rapport ligne par ligne en français.
- Messages de validation Pydantic traduits en français (`french_message` dans `app/errors.py`).
- Graphe : nœuds zone / service / actif, arêtes supports / dependency / flow ; champs `x_years` et
  `quantum` déjà présents (remplis en P3 et P6) ; actifs archivés exclus ; filtre par service =
  actifs liés + dépendances transitives (cycles gérés) + extrémités des flux du service.

**Vérifié**
- 74 tests passés (35 nouveaux) : CRUD, rôles (lecture seule auditeur / direction), cloisonnement
  (404) sur chaque route, import (succès, mise à jour, rejet total, dry-run, cp1252), graphe.
- Docker : migration appliquée ; sur `chu-atlas` : zone, service « Dossier patient », import CSV
  (2 actifs), flux, `/graph` = 4 nœuds / 3 arêtes.

**Décisions** : voir SOLUTION.md § 10 (entrées P2).

**Problèmes** : curl sous Git Bash envoie mal les accents en JSON → tests manuels faits en Python (httpx).

**Prochaine action** : P3 (propagation de X par CTE récursive, remplir `x_years` dans le graphe).

### 2026-12-02 (J1) — P3 : propagation de la durée de confidentialité X

**Fait** (branche `core/p3-propagation`)
- `app/services/propagation.py` : `asset_x_years` (CTE récursive PostgreSQL, `UNION` sur les paires
  (actif, service) → arrêt garanti sur les cycles), `flow_x_years`, `explain_asset` (parcours en
  largeur inverse : services contributeurs + plus court chemin de dépendances).
- `x_years` ajouté à toutes les réponses actifs (`/assets`, `/assets/{id}`, `/services/{id}/assets`)
  et flux (`/flows`), et dans `/graph` (nœuds actifs, arêtes flux).
- Nouveau : `GET /assets/{id}/confidentiality` (« pourquoi 40 ans ? ») — explicabilité pour le jury.
- Aucune migration : X est calculé à la demande (toujours à jour).

**Vérifié**
- 82 tests passés (8 nouveaux) sur un jeu connu : valeurs attendues, cycle Serveur ⇄ Base, sens de
  l'héritage (la cible hérite de la source), flux avec / sans service, modification de durée
  immédiate, actif archivé qui coupe la chaîne, retrait d'un lien, cloisonnement, cycle pur et
  chaîne de 300 actifs.
- Docker (`chu-atlas`) : Base DPI hérite 25 ans de « Dossier patient » via Serveur DPI.

**Décisions** : voir SOLUTION.md § 10 (entrées P3).

**Prochaine action** : P4 (scopes, ingestion des observations, déduplication, rattachement).
**Rappel** : P13 (contrats, dont `observation.schema.json`) est nécessaire pour P4 → le figer avec le binôme.

### 2026-12-02 (J1) — P4 : périmètres, observations, déduplication, rattachement

**Fait** (branche `core/p4-observations`)
- Contrat partagé **`contracts/observation.schema.json` v1.0** (proposition M1, à relire par M2),
  exemple `contracts/examples/observations.openvas.json`, `contracts/README.md` (règles du contrat).
- Tables `scopes`, `observations`, `observation_sightings` (provenance), `observation_matches`
  (migration `cf4df0946e71`).
- `app/services/scope.py` : syntaxe des périmètres (IP, CIDR, domaine, `*.domaine`), exclusions
  prioritaires, normalisation des cibles.
- `app/services/matching.py` : rattachement exact (IP / hostname / FQDN) → confirmé ; même /24 (/64),
  sous-domaine ou nom court → incertain ; sinon non rattaché ; l'exact masque le partiel.
- `app/services/ingestion.py` : lot tout-ou-rien, contrôle de périmètre, `dedup_key`, mise à jour
  de `last_seen` / `first_seen`, état courant = observation la plus récente, réouverture d'une
  observation résolue revue, provenance ajoutée à chaque réception, rattachement automatique sans
  écraser les décisions humaines.
- Routes : `/scopes` (+ `POST /scopes/{id}/check`), `POST /observations`, `GET /observations`
  (filtres type, gravité, statut, vérification, outil, actif, non rattachées, recherche),
  `GET /observations/uncertain` (triée par gravité), `GET/PATCH /observations/{id}`,
  `POST /observations/{id}/match` (confirmer / rejeter).

**Vérifié**
- 130 tests passés (48 nouveaux) : contrat (schéma JSON valide, exemple accepté, champs identiques
  au modèle), doublons (entre lots et dans un lot), provenance, observation plus ancienne, réouverture,
  rattachements confirmé / incertain / aucun, file incertaine et décisions, nouvel actif rattaché au
  passage suivant, périmètre (hors périmètre, exclusion, inactif), rôles, cloisonnement.
- Docker (`chu-atlas`) : migration appliquée ; l'exemple du contrat crée 2 observations rattachées
  (Serveur DPI, VPN siège) ; ré-ingestion = 0 créée / 2 mises à jour ; 8.8.8.8 refusée (422).

**Décisions** : voir SOLUTION.md § 10 (entrées P4).

**Prochaine action** : P14 (labs `legacy` / `pqc`) puis P5 (connecteurs crypto + CBOM).
**À faire avec le binôme** : relire et valider `contracts/observation.schema.json` (PR).

### 2026-12-02 (J1) — P14 : laboratoires de démonstration legacy / pqc

**Fait** (branche `infra/p14-labs`)
- Image unique `qairos-lab:dev` (`infra/lab/`, Debian 13 : OpenSSL 3.5.9, OpenSSH 10), deux modes :
  - `legacy` : nginx RSA-2048 (SHA-256), TLS 1.1 + 1.2 (pas de 1.3), suites RSA statique / 3DES,
    groupes classiques X25519 / P-256 / P-384 ; OpenSSH avec DH-group14-SHA1, ECDH, clé RSA-2048, `ssh-rsa`, AES-CBC, HMAC-SHA1.
  - `pqc` : nginx TLS 1.3 uniquement, groupe **X25519MLKEM768** seul ; certificat ECDSA P-256 ;
    OpenSSH `mlkem768x25519-sha256` / `sntrup761x25519-sha512`, clé Ed25519.
- Services Compose `lab-legacy` (127.0.0.1:8443 / 2222) et `lab-pqc` (127.0.0.1:9443 / 2223),
  profils `lab` et `full` ; scénario de migration : `LAB_LEGACY_MODE=pqc` puis recréation.
- Script `lab-check <hôte>` dans l'image (versions TLS acceptées, groupe négocié, certificat,
  algorithmes SSH proposés et négociés).

**Vérifié**
- `lab-check` : legacy = TLS 1.1/1.2, RSA 2048 bits, SSH classique ; pqc = TLS 1.3, groupe
  X25519MLKEM768, SSH mlkem768x25519-sha256.
- **sslyze 7.0.0** : legacy → RSAPublicKey 2048, groupes secp256r1 / secp384r1 / x25519 ;
  pqc → « Supported Post-Quantum groups: X25519MLKEM768 » (protégé contre « harvest now, decrypt later »).
- **ssh-audit** (`-j`) : legacy → kex dh-group14-sha1…curve25519, clé RSA 2048 ; pqc → kex
  mlkem768x25519-sha256, sntrup761x25519-sha512, clé ssh-ed25519.
- Migration testée : lab-legacy en mode pqc → TLS 1.3 X25519MLKEM768 + SSH mlkem768x25519, puis retour.

**Problèmes / bugs**
- Fichiers shell réécrits en CRLF par une édition Python sous Windows → « no such file or directory »
  dans le conteneur. Corrigé (LF) + `sed 's/$//'` dans le Dockerfile par sécurité.
- sslyze 7 : l'option `--elliptic_curves` est devenue `--supported_groups`.

**Prochaine action** : P5 — connecteurs sslyze (API Python) et ssh-audit (`-j`), image core basée
sur `python:3.11-slim-trixie` (OpenSSL 3.5, sslyze 7 qui détecte ML-KEM), `crypto_assets`, CBOM.

### 2026-12-02 (J1) — P5 : cryptographie, connecteurs, inventaire, CBOM

**Fait** (branche `core/p5-crypto`)
- `app/services/crypto/classify.py` : règle 7.3 (vulnérable / hybride / PQC / non concerné,
  faiblesses classiques, gravité, niveau NIST) ; usage `protocol` ajouté pour les versions TLS.
- `app/services/crypto/normalize.py` : constats TLS (versions, échange RSA statique, groupes
  classiques / post-quantiques / FFDH, chiffrements, MAC, certificat) et SSH (kex, clés d'hôte, chiffrements, MAC).
- Connecteurs : `app/connectors/tls.py` (API sslyze 7), `app/connectors/ssh.py` (`ssh-audit -j`,
  sans shell, arguments validés, délai), `app/connectors/code.py` (regex, ZIP lu en mémoire avec limites).
- Tables `crypto_assets` (inventaire courant + retiré), `tasks` (tâches longues cloisonnées),
  `flows.crypto_asset_id` (migration `72d76f0f2984`).
- Tâche Celery `qairos.crypto_scan` : périmètre revérifié à l'exécution, limite de débit, cible
  injoignable = erreur dans le rapport sans faire échouer la tâche ; constats → observations
  (provenance) → inventaire ; éléments disparus retirés et observations passées à `resolved`.
- Routes : `POST /crypto/scan` (202 + task_id), `GET /tasks/{id}`, `GET /crypto/assets`,
  `GET /crypto/cbom` (CycloneDX 1.6), `POST /crypto/code-scan`.
- Image core sur `python:3.11-slim-trixie` (OpenSSL 3.5) + extra `scanners` (sslyze, ssh-audit).

**Vérifié**
- 175 tests passés (45 nouveaux) : classification (29 cas), normaliseurs sur **captures réelles**
  des labs (`tests/fixtures`), analyse de code, scan en tâche, idempotence, migration, cible
  injoignable, hors périmètre / injection refusés, confirmation d'un rattachement incertain,
  **CBOM validé par le schéma officiel CycloneDX 1.6** (cyclonedx-python-lib, mode strict), rôles, cloisonnement.
- Docker, vrai scan via API + worker : lab-legacy → RSA-2048 vulnérable (TLS et SSH), échanges
  classiques ; lab-pqc → X25519MLKEM768 et mlkem768x25519 **hybrides** ; port 22 en TLS → erreur propre ;
  CBOM valide (46 composants). Migration réelle de lab-legacy en mode pqc puis nouveau scan :
  24 éléments retirés, vulnérables 13 → 4, hybrides 3 → 6. lab-legacy remis en mode legacy ensuite
  (l'inventaire Docker reflète encore la migration jusqu'au prochain scan).

**Problèmes / bugs corrigés**
- Nom d'hôte introuvable : exception sslyze non gérée → transformée en erreur de scan propre.
- Codes couleur ANSI dans les erreurs ssh-audit → retirés.
- Règle de code « TLSv1 » qui attrapait TLSv1.2 → corrigée et testée.

**Prochaine action** : P6 — moteur Mosca + Monte Carlo, paramètres, horloge par actif, priorité, couleur quantique des flux.

---

## 3. Questions en attente

- État d'avancement du binôme (qairos-ai, référentiels JSON) ?
- Le binôme valide-t-il `contracts/observation.schema.json` v1.0 (champs, règle du `scope_id` obligatoire) ?
- Compte de service pour qairos-ai : un utilisateur `analyst` dédié par organisation (à créer).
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
