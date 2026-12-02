# QAIROS — Description détaillée de la solution

> « QAIROS — voir le risque d'aujourd'hui, anticiper celui de demain, agir au bon moment. »

Ce document rassemble **tous les détails** de la solution : ceux du brief (le brief initial),
du cahier des charges v3.1 et du parcours utilisateur ([docs/](.)), et **les décisions prises pendant le
développement**. À relire au début de chaque session. Le suivi au jour le jour est dans
[AVANCEMENT.md](AVANCEMENT.md), le plan des étapes dans [PLAN.md](PLAN.md).

Règle de mise à jour : toute décision de conception nouvelle est ajoutée à la section 10
(« Décisions prises »), avec sa date et sa raison.

---

## 1. La solution en bref

QAIROS est une plateforme **GRC** (gouvernance, risque, conformité) qui relie dans un même outil :
actifs, services métier, exposition technique, risques, contrôles et obligations réglementaires
(ISO 27001, NIST CSF 2.0, loi 05-20, loi 09-08).

Elle ajoute **le temps** grâce au module **Q-CLOCK** :
1. inventaire automatique de la cryptographie de chaque système (CBOM CycloneDX) ;
2. calcul, à partir de la sensibilité et de la durée de confidentialité des données, de la
   **probabilité qu'elles soient déchiffrées par un ordinateur quantique** ;
3. **date limite** pour commencer la migration vers la cryptographie post-quantique (PQC).

Les preuves d'audit sont conservées dans un **registre infalsifiable signé en ML-DSA** (FIPS 204).
Un **assistant IA local** répond en citant ses sources et propose des plans de migration
**contrôlés par des règles puis validés par un humain**.

Deux questions guident le produit :

| Composante | Question | Contenu |
|---|---|---|
| Socle GRC | « Où suis-je exposé ? » | Actifs, cartographie, surface d'attaque, vulnérabilités, risques, conformité, audit, preuves, IA |
| Module Q-CLOCK | « Quand serai-je exposé ? » | Inventaire crypto, horloge quantique, plan de migration, preuves signées post-quantique |

**Nom** : Q (quantique, Q-CLOCK) + AI (intelligence artificielle) + Kairos (le moment juste pour agir).
Inspiration : Chronos (le temps qui passe) vs Kairos (le moment opportun) ; Janus, dieu aux deux
visages, gardien des transitions, qui regarde passé et avenir.

---

## 2. Problématique et arguments (pour le rapport et le jury)

### 2.1. GRC manuelle et cloisonnée
- Seuls **29 %** des organisations disent que leurs programmes de conformité respectent régulièrement
  les exigences ; **39 %** seulement de la collecte de preuves est automatisée (Swimlane / Help Net Security).
- Approche intégrée et automatisée : **27 %** de compromissions en 2025 contre **50 %** au cas par cas (Hyperproof).
- Maroc : sur **72** applications web d'organismes publics et d'IIV évaluées en 2026, **31** avaient des
  vulnérabilités critiques ; la DGSSI note des écarts de conformité entre établissements (Le Matin).

### 2.2. Cryptographie à date de fin officielle
- **NIST IR 8547** (final, octobre 2026) : algorithmes de signature et d'échange de clés vulnérables au
  quantique **dépréciés après 2030, interdits après 2035**, y compris RSA-3072, P-256, Ed25519.
- **UE** : tous les États membres commencent la transition d'ici fin 2026 ; infrastructures critiques migrées fin 2030.
- **Global Risk Institute** : 26 experts estiment entre **28 % et 49 %** la probabilité d'un ordinateur
  quantique capable de casser la cryptographie d'ici 10 ans.
- Menace active : **« harvest now, decrypt later »** (capturer aujourd'hui, déchiffrer plus tard).
- **ANSSI** : inclure la menace quantique dans l'analyse de risque, commencer l'inventaire crypto maintenant.
- **OMB M-26-15** (juin 2026, États-Unis) : inventaire continu des actifs cryptographiques → CBOM central.

### 2.3. Un CBOM sans gouvernance ne sert à rien
Un inventaire cryptographique ne réduit pas le risque à lui seul : sa valeur vient du lien avec l'impact
métier, la responsabilité, les priorités de remédiation et la gouvernance continue (GARP, oct. 2026).
**C'est exactement ce que fait QAIROS : relier le CBOM au socle GRC.**

### 2.4. Vide au Maroc
- Le cadre impose déjà des protections proportionnées : classification (loi 05-20, art. 5), sécurité selon
  l'état de l'art (loi 09-08, art. 23), encadrement de la cryptographie (décret 2-08-518).
- Guide de classification DGSSI : données de niveaux 3 et 4 = sensibles au sens de la 05-20, protections
  renforcées dont résidence sur le territoire national.
- Aucune publication DGSSI sur la transition post-quantique, aucun outil national reliant ce risque aux
  obligations marocaines (à la date de la recherche).

### 2.5. Question centrale
Comment relier, dans une même plateforme, actifs, exposition, risques, contrôles et obligations, tout en
anticipant le moment où la cryptographie qui protège les données sensibles deviendra insuffisante ?

---

## 3. Innovations (ce qui différencie QAIROS)

1. **Héritage de la durée de confidentialité X** : définie une fois par service métier, propagée
   automatiquement à tous les actifs et flux dépendants (personne ne la ressaisit actif par actif).
2. **Horloge quantique** : probabilité d'exposition et date limite d'action par actif (Mosca + Monte Carlo).
3. **Calque quantique sur la cartographie** : flux colorés selon leur cryptographie et leur risque.
4. **Registre des risques temporel** : niveau actuel + courbe de risque projetée (« faible aujourd'hui, critique en 2031 »).
5. **Registre de preuves post-quantique** : arbre de Merkle + chaîne de hachages + signature ML-DSA.
   Argument jury : *la plateforme qui audite le risque quantique est elle-même résistante au quantique.*
6. **IA explicable et encadrée** : RAG avec citations, raisonnement sur le graphe, agent contrôlé par un
   validateur déterministe puis par un humain. *L'IA propose, les règles valident, l'humain décide.*

---

## 4. Utilisateurs et parcours

### 4.1. Rôles
| Rôle | Qui | Ce qu'il fait |
|---|---|---|
| `admin` | Responsable de la plateforme | Organisation, comptes, périmètres autorisés |
| `rssi` | Responsable sécurité | Pilote inventaire, risques, priorités, décisions ; paramètres quantiques |
| `analyst` | Équipe technique / SOC | Lance les scans, vérifie les observations, suit les corrections |
| `auditor` | Audit interne / externe | Missions, preuves, constats ; vérifie le registre |
| `executive` | DG, comité des risques | Tableaux de bord, valide les décisions importantes |

### 4.2. Matrice des permissions (section 9 de le brief initial)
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
| Lire le journal d'audit *(décision P1)* | ✅ | ✅ | | ✅ | |

### 4.3. Parcours en 8 étapes
1. **Mise en place** (admin, une fois) : organisation, comptes, rôles ; périmètres autorisés (IP, domaines, exclusions). Aucun scan hors périmètre.
2. **Décrire l'organisation** (RSSI) : services métier (« Dossier patient », « Paiement en ligne », « Messagerie ») avec niveau DGSSI et durée de confidentialité (dossier patient : niveau 4, 25 ans) ; import CSV des actifs ; liens actifs ↔ services ; zones, flux, dépendances. La durée se propage automatiquement.
3. **Collecter** (analyste) : import OpenVAS, découverte de surface d'attaque, scan crypto ; rattachement automatique, file des rattachements incertains à confirmer.
4. **Risque présent** (RSSI) : registre alimenté par les observations, matrice, clic sur un service → ce qui le met en danger.
5. **Risque futur / Q-CLOCK** (RSSI) : CBOM, horloge par actif (ex. « VPN du siège — RSA-2048 — Dossier patient — 2,1 ans pour commencer la migration »), calque quantique, courbe projetée.
6. **Conformité** (RSSI, auditeur) : chaque faiblesse = écart rattaché (ISO 27001 A.8.24, 05-20, 09-08, échéances NIST) ; taux par référentiel.
7. **Décider et agir** (RSSI, direction) : question à l'assistant (« Quels services critiques seront exposés avant 2030 ? ») ; l'agent propose un plan, le validateur écarte le non conforme, le RSSI approuve ; la direction valide les acceptations de risque.
8. **Prouver et suivre** : nouveau scan après correction (risque en baisse, contrôle vert) ; preuve scellée en ML-DSA ; « Vérifier l'intégrité » ; rapport d'audit ; synthèse PDF pour la direction.

### 4.4. Page d'accueil par rôle
| Rôle | Contenu |
|---|---|
| RSSI | Top 5 des risques, actifs rouges sur l'horloge, taux de conformité, plans en retard |
| Analyste | Observations à confirmer, scans récents, corrections à faire |
| Auditeur | Missions en cours, constats ouverts, preuves à vérifier |
| Direction | Une page : niveau de risque global, tendance, échéances quantiques, décisions à prendre |

### 4.5. Usage dans le temps
Une fois : mise en place, services, inventaire, carte · Chaque semaine : scans, confirmations, suivi ·
Chaque mois : revue des risques et de l'horloge · Trimestre / année : mission d'audit, rapport, revue des hypothèses quantiques.

---

## 5. Modules

| # | Module | Fonction | Service |
|---|---|---|---|
| M1 | Organisations et accès | Organisations, utilisateurs, rôles, cloisonnement | core |
| M2 | Actifs | Inventaire, classification DGSSI, criticité, propriétaire, localisation, historique | core |
| M3 | Services métier | Services, classification, durée de confidentialité X | core |
| M4 | Cartographie | Actifs, zones, flux, dépendances, calque quantique | core |
| — | Pipeline d'observations | Normalisation, déduplication, rattachement | core |
| M5 | Surface d'attaque | Périmètres, domaines, expositions (Amass / SpiderFoot) | ai → core |
| M6 | Vulnérabilités | Import Greenbone / OpenVAS XML, priorisation, suivi | ai → core |
| M7 | Cryptographie | Découverte, CBOM CycloneDX, statut PQC | core |
| M8 | Horloge quantique | Mosca, Monte Carlo, échéances, score de priorité | core |
| M9 | Risques | Scénarios ISO 27005 / EBIOS RM, résiduel et projeté, traitement | core |
| M10 | Conformité | Référentiels versionnés, exigences, contrôles, mappings, évaluations | core (contenu M2) |
| M11 | Audit | Missions (dont « Préparation post-quantique »), tests, constats, preuves, actions | core |
| M12 | Registre de preuves | Merkle, chaîne, signature ML-DSA, vérification | core |
| M13 | IA | RAG, assistant, agent de migration | ai |
| M14 | Restitution | Tableaux de bord, rapports PDF | core (+ PDF côté ai) |

**Hors périmètre du prototype** : scans actifs sur OT (import ou collecte passive seulement), migration
automatique sans validation humaine, inventaire HSM / TPM, certification officielle.

---

## 6. Architecture et technologies

```
frontend (React)  ──REST/JWT──►  qairos-core (FastAPI)  ◄──REST/JWT──  qairos-ai (FastAPI)
                                   │  PostgreSQL (schéma core)            │  PostgreSQL + pgvector (schéma ai)
                                   │  Valkey + Celery                     │  Ollama (LLM local)
                                   │  stockage local des preuves          │
                                   └─ scanners crypto, lab-legacy, lab-pqc
```

| Couche | Technologies (toutes libres) |
|---|---|
| Interface | React, TypeScript, Tailwind CSS, React Flow |
| qairos-core | Python 3.11, FastAPI, SQLAlchemy 2 (sync), Alembic, Pydantic v2, psycopg 3 |
| qairos-ai | Python 3.11, FastAPI ; RAG, assistant, agent, imports |
| Données | PostgreSQL 16 + pgvector (une instance, schémas `core` et `ai`) |
| Tâches | Valkey + Celery (scans, Monte Carlo, imports, indexation) |
| Fichiers | Volume Docker local + SHA-256 (preuves, CBOM, rapports) |
| Sécurité | Argon2id (mots de passe), PyJWT HS256 |
| Crypto | liboqs-python (ML-DSA-65), OpenSSL 3.5+ / Open Quantum Safe (TLS hybride ML-KEM), NumPy |
| Scanners | sslyze 7 (API Python, détecte X25519MLKEM768), ssh-audit (`-j`), analyse du code (regex / Semgrep) ; CBOMkit cité au cahier |
| Format | CycloneDX 1.6 JSON (CBOM) |
| IA | Ollama, Qwen3-4B ou Mistral 7B (Apache 2.0), nomic-embed-text ou bge-m3 |
| Rapports | WeasyPrint |
| Qualité | pytest, httpx, ruff |
| Déploiement | Docker Compose, profils `core`, `ai`, `full` |

### 6.1. Flux de traitement
Organisation / rôles / périmètre → services + classification + X → import / collecte d'actifs et
d'observations → normalisation + déduplication (provenance gardée) → rattachement (incertains signalés)
→ propagation de X + horloge quantique → liens constats ↔ risques ↔ contrôles ↔ exigences → registre
de preuves, vues, rapports → validation par un utilisateur habilité.

### 6.2. Machines
| Machine | Contenu |
|---|---|
| PC-1 (16 Go) | core, frontend, Ollama, labs `legacy` et `pqc`, Greenbone sur Kali (allumé pour les scans) ; démo finale `--profile full` |
| PC-2 (8 Go) | qairos-ai (Docker sous WSL2 ou Podman) ; utilise l'Ollama de PC-1 via WireGuard |

### 6.3. Liaison binôme
Dépôt GitHub unique (`core/`, `frontend/`, `ai/`, `contracts/`), une branche par membre, fusion par PR
avec tests. Contrats figés tôt ; toute modification de `contracts/` = PR relue par les deux. Chacun
travaille avec un mock de l'autre jusqu'à l'intégration. `.env` communs (même `JWT_SECRET`), hors dépôt.

---

## 7. Règles métier (formules et détails)

### 7.1. Observations
- `dedup_key = sha256(source_tool | type | target | identifiant normalisé)` (ex. CVE, algorithme + port).
  Clé existante → mise à jour de `last_seen`, pas de doublon, provenance conservée.
- Rattachement : IP / hostname / FQDN exact → `confirmed` ; sous-domaine ou même /24 → `uncertain`
  (file analyste) ; rien → non rattachée.
- Champs : source, version du connecteur, périmètre, horodatages (premier vu, dernier vu, ingestion),
  type, sévérité, statut, données normalisées, artefact brut, SHA-256, référence de bloc du registre,
  confiance, état de vérification, champs crypto (protocole, algorithme, taille de clé, certificat, statut PQC).

### 7.2. Propagation de X
- X(actif) = **max** des `confidentiality_years` des services supportés, directement ou transitivement :
  si A dépend de B, B hérite des services de A.
- X(flux) = max(X source, X cible, X du `service_id` du flux).
- CTE récursive PostgreSQL avec gestion des cycles. Une relation calculée est une piste, pas une preuve.

### 7.3. Classification cryptographique
| Algorithmes | `quantum_vulnerable` | `pqc_status` |
|---|---|---|
| RSA, DSA, DH, ECDH, ECDSA, Ed25519, X25519 seuls | true | vulnerable |
| Hybride X25519MLKEM768 (ou équivalent) | false | hybrid |
| ML-KEM, ML-DSA, SLH-DSA | false | pqc |
| AES-256, SHA-256/384 | false | not_applicable |
| AES-128, 3DES, SHA-1, TLS < 1.2 | faiblesse classique signalée | not_applicable |

### 7.4. Horloge quantique (Mosca + Monte Carlo)
- **Exposé si (d + Y) + X > Z** ; d = délai avant de commencer la migration.
- X = durée de confidentialité ; Y = durée de migration ; Z = années avant un ordinateur quantique capable.
- Z tiré d'une **CDF par morceaux** (`quantum_parameters.z_cdf`) par transformée inverse.
  Défaut démo : `{5: 0.10, 10: 0.38, 15: 0.60, 20: 0.75, 30: 0.90}` (au-delà de 30 ans : le reste).
  **À dire au jury** : la valeur à 10 ans (0,38) est le milieu de la fourchette d'experts (28–49 %) ;
  les autres points sont extrapolés ; tout est modifiable et affiché.
- Y par défaut selon le type d'actif : app 1 an, cloud 1 an, network 2 ans, ot 4 ans (à compléter : it, iot).
- `p_exposure` = part des tirages exposés avec d = 0 ; N = 10 000 ; graine fixe.
- `deadline_date` = aujourd'hui + d*, d* = plus grand d ≥ 0 avec P(exposition) ≤ seuil (0,2) ; sinon `late = true`.
- `priority_score = p_exposure × poids_criticité × (1,5 si exposé sur Internet, sinon 1)`.
- Seuls les actifs ayant au moins un `crypto_asset` vulnérable sont évalués ; les autres : p = 0.
- Risque projeté : série annuelle sur 10 ans de `level × P(Z ≤ t)` pour les risques liés à des actifs vulnérables.

### 7.5. CBOM
CycloneDX 1.6 JSON, par organisation ou par actif ; composants `cryptographic-asset` (algorithmes,
protocoles, certificats) liés aux actifs.

### 7.6. Registre de preuves
- Nouvelle preuve → `ledger_entries` (SHA-256 du fichier).
- Scellement : entrées en attente → bloc ; `merkle_root` ; `block_hash = sha256(index | prev_hash | merkle_root | created_at)` ;
  `signature = ML-DSA-65(block_hash)` via `oqs.Signature("ML-DSA-65")`.
- Clé privée dans un volume hors dépôt ; clé publique via `/ledger/public-key`.
- `verify` recalcule empreintes, racines, chaînage, signatures et renvoie le premier élément invalide.

### 7.7. IA
- RAG : import → extraction (titre, version, page, section) → découpage → embeddings → pgvector →
  recherche filtrée par organisation et droits → `{answer, citations[{doc_id, title, page, section, excerpt}], missing_info[], confidence}`.
- Assistant : RAG + `/graph` + `/quantum/assessments` de core.
- Agent de migration : plan (ordre, cible hybride ML-KEM + X25519 pour les flux exposés, effort) →
  validateur déterministe (FIPS 203/204/205 ou hybride, cohérent avec `dgssi_level`, échéance ≤ deadline)
  → `POST core /action-plans` (`status=draft`, `source=ai`).
- Ollama indisponible → erreur claire, le reste fonctionne.

---

## 8. Sécurité et garde-fous (non négociables)

1. **Cloisonnement** : chaque ligne porte `org_id` ; hors organisation → **404** (jamais 403, pour ne rien révéler), y compris via l'IA.
2. **Humain dans la boucle** : l'IA n'approuve pas d'audit, n'accepte pas de risque, ne clôture pas d'action ; ses sorties sont des brouillons.
3. **Provenance** conservée (source, date, périmètre, SHA-256, confiance), même après déduplication.
4. **Périmètre autorisé** : aucun scan hors `Scope` ; pas de commande arbitraire (liste fixe, pas de shell, arguments validés) ; limites de débit ; OT en passif.
5. **Documents importés = données non fiables** : leurs instructions ne changent ni droits ni règles.
6. **GRC sans IA** : tout fonctionne si l'IA est arrêtée.
7. **Reproductibilité** : graine fixe, hypothèses affichées.
8. **Libre et gratuit** ; normes ISO : seulement identifiants et intitulés courts, jamais le texte.
9. JWT + RBAC par ressource ; TLS ; secrets hors dépôt ; actions sensibles journalisées.

---

## 9. Évaluation (critères du cahier des charges)

| Domaine | Critères |
|---|---|
| GRC | CRUD et archivage ; observation avec source, date, périmètre, preuve ; confirmé vs incertain ; risque relié à actifs, services, contrôles, actions ; audit reliant test, constat, preuve, action |
| Cloisonnement | Jamais d'accès aux données d'une autre organisation, y compris via l'IA |
| Q-CLOCK | CBOM CycloneDX valide ; algorithmes vulnérables détectés ; propagation vérifiée sur un jeu connu ; Monte Carlo reproductible ; falsification détectée ; baisse du risque après migration du serveur de démo |
| IA | Questions de référence : fidélité, citations justes, manques signalés, droits respectés ; validateur rejette le non conforme |
| Robustesse | Source indisponible, import mal formé, document illisible, doublon, tâche interrompue, IA indisponible |

**Livrables** : dossier de conception, modèle et dictionnaire des données, code versionné, environnement
de démo reproductible + guide d'installation, prototype GRC, module Q-CLOCK, prototype IA, rapport
technique, présentation et démonstration.

**Scénario de démo final** : (1) deux organisations, A ne voit jamais B ; (2) « Dossier patient » niveau 4,
25 ans, carte de ses actifs et flux ; (3) import OpenVAS, surface d'attaque, scan crypto → observations
rattachées ; (4) calque quantique, « VPN : 2,1 ans », risque projeté ; (5) question à l'assistant avec
citations et manques ; (6) plan de l'agent, rejet par le validateur, approbation RSSI ; (7) migration de
`lab-legacy` en TLS hybride, nouveau scan, risque en baisse, preuve scellée ML-DSA ; (8) vérification
d'intégrité, export du rapport.

**Prolongements** : connecteurs Wazuh, OpenCTI, Cloud ; OT / IoT ; chemins d'attaque ; tiers (dont état
PQC), BIA, continuité ; inventaire HSM / TPM / PKI ; multi-organisations ; recherche hybride.

---

## 10. Décisions prises pendant le développement

| Date | Décision | Raison |
|---|---|---|
| 2026-12-02 | Dépôt dans `C:\Users\DELL\Documents\QAIROS projet` ; une branche par étape (`core/p0-skeleton`, `core/p1-auth`…), empilées | Garder `main` propre ; chaque étape relisible |
| 2026-12-02 | SQLAlchemy **synchrone** (psycopg 3), partagé API + Celery | Plus simple pour CTE récursives, Celery et tests |
| 2026-12-02 | Une seule instance PostgreSQL (image `pgvector/pgvector:pg16`), schémas `core` et `ai` | Économie de RAM sur PC-1 ; pgvector déjà présent pour M2 |
| 2026-12-02 | Toutes les tables dans le schéma `core` (`MetaData(schema=...)`), Alembic crée le schéma | Séparer core et ai dans la même base |
| 2026-12-02 | Conventions de nommage des contraintes (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`) | Migrations stables et lisibles |
| 2026-12-02 | Énumérations stockées en texte + contrainte CHECK (`native_enum=False`) | Ajout de valeurs sans migration de type PostgreSQL |
| 2026-12-02 | `/health` à la racine **et** sous `/api/v1` ; renvoie 200 avec `status=degraded` si la base est indisponible | Sonde Docker simple ; diagnostic lisible |
| 2026-12-02 | Ports hôte paramétrables ; **PostgreSQL Docker exposé sur 5433** | Un PostgreSQL local occupe déjà 5432 sur PC-1 |
| 2026-12-02 | `JWT_SECRET` ≥ 32 caractères, valeur `change-me…` refusée au démarrage | Éviter un secret par défaut en démo |
| 2026-12-02 | Mots de passe **Argon2id**, 12 caractères minimum | État de l'art |
| 2026-12-02 | JWT HS256 (claims `sub`, `org`, `role`, `type`, `iss`, `iat`, `exp`) ; **rôle et état relus en base à chaque requête** ; jeton refusé si `org` ≠ organisation réelle | Révocation et changement de rôle immédiats |
| 2026-12-02 | Message unique « Identifiants invalides » + vérification d'une empreinte factice si l'email est inconnu | Ne pas révéler l'existence d'un compte |
| 2026-12-02 | **Création d'organisation par commande** (`python -m app.cli create-org`), pas par l'API | Aucun rôle de la matrice ne couvre plusieurs organisations |
| 2026-12-02 | `/organizations` : chacun ne voit que la sienne ; seul l'admin la renomme | Cloisonnement |
| 2026-12-02 | Email **unique sur toute la plateforme** | Connexion par email sans choisir l'organisation |
| 2026-12-02 | Un admin ne peut ni se désactiver ni retirer son propre rôle | Ne pas bloquer une organisation |
| 2026-12-02 | Journal d'audit lisible par admin, RSSI, auditeur (non précisé dans la matrice) | Rôles de pilotage et de contrôle |
| 2026-12-02 | Journal écrit dans la **même transaction** que l'action ; jamais de mot de passe dans `payload` | Cohérence et confidentialité |
| 2026-12-02 | IP client validée avant écriture (colonne INET), sinon vide | Bug trouvé en P1 (valeur non IP) |
| 2026-12-02 | Erreurs en français : 401 « Authentification requise » / « Jeton invalide ou expiré », 403 « Action non autorisée pour votre rôle », 404 « Ressource introuvable », 422 « Données invalides » + liste `erreurs` | Convention le brief initial |
| 2026-12-02 | Tests sur une vraie base `qairos_test` (créée, migrée par Alembic, vidée par TRUNCATE après chaque test) | Tester les vraies requêtes PostgreSQL (CTE, JSONB, INET) |
| 2026-12-02 | Venv local en Python 3.12 (3.11 absent du PC) ; image Docker en 3.11 | Disponibilité locale |
| 2026-12-02 | Valkey joint via le schéma `redis://` (client `redis`, licence MIT) | Celery ne connaît que ce schéma ; Valkey parle le même protocole |
| 2026-12-02 | P2 — **Archivage** des actifs au lieu de suppression (`DELETE` = `archived=true`) ; archivés exclus des listes (sauf `include_archived`), du graphe, et non liables | Garder historique, preuves et liens d'audit |
| 2026-12-02 | P2 — Nom d'actif, de service, de zone **unique par organisation** ; doublon → 409 | Import CSV idempotent (mise à jour par nom) |
| 2026-12-02 | P2 — Hostname / FQDN normalisés en minuscules sans point final ; IP validée (stockée en INET) | Rattachement fiable des observations en P4 (même /24) |
| 2026-12-02 | P2 — `zones.trust_level` de 1 (non fiable : Internet, DMZ) à 4 (très fiable) | Non précisé dans le brief |
| 2026-12-02 | P2 — Mises à jour partielles (`PATCH`) : seuls les champs envoyés changent ; `null` refusé sur les champs obligatoires, accepté pour effacer un champ optionnel | Éviter les erreurs 500 et les effacements involontaires |
| 2026-12-02 | P2 — Historique actif : `{"created": {...}}` puis `{champ: {before, after}}` ; aucune entrée si rien ne change | Lisible et compact |
| 2026-12-02 | P2 — Import CSV **synchrone et tout-ou-rien** (2 Mo, 5 000 lignes max) ; une ligne invalide → 422 + rapport, rien d'enregistré ; `dry_run` pour valider ; services séparés par une barre verticale | Petits fichiers : pas besoin de Celery ; un import partiel serait source d'erreurs |
| 2026-12-02 | P2 — Supprimer une zone garde ses actifs (zone vidée) ; supprimer un service supprime ses liens, les flux gardent leur trace (`service_id` à vide) | Pas de perte d'inventaire |
| 2026-12-02 | P2 — Référence à un objet d'une autre organisation (zone, actif, service) → 404 | Même règle que l'accès direct |
| 2026-12-02 | P2 — Format `/graph` stable : `nodes[{id, kind, label, data}]`, `edges[{id, kind, source, target, data}]` ; `data.x_years` et `data.quantum` (`unknown`) déjà présents | Le frontend peut démarrer avant P3 / P6 |
| 2026-12-02 | P2 — `flows.crypto_asset_id` sera ajouté en P5 (la table `crypto_assets` n'existe pas encore) | Une migration par changement de schéma |
| 2026-12-02 | P2 — Erreurs de validation traduites en français (`french_message`), aussi dans le rapport d'import | Convention le brief initial |
| 2026-12-02 | P3 — X **calculé à la demande** (pas de colonne stockée) ; la valeur figée pour l'horloge sera enregistrée dans `quantum_assessments.x_years` (P6) | Toujours cohérent après toute modification ; graphes de petite taille |
| 2026-12-02 | P3 — CTE récursive avec `UNION` sur les paires (actif, service) | Terminaison garantie sur les cycles sans tableau de chemin |
| 2026-12-02 | P3 — Sens : si A dépend de B, **B hérite** des services de A (pas l'inverse) | Règle 7.2 : l'infrastructure porte les données des applications qu'elle sert |
| 2026-12-02 | P3 — Un actif archivé ne porte ni ne transmet de durée (la chaîne est coupée) | Cohérent avec son exclusion du graphe |
| 2026-12-02 | P3 — `x_years = null` si aucun service (différent de 0, qui est une durée déclarée) | Distinguer « non classé » de « sans exigence » |
| 2026-12-02 | P3 — `GET /assets/{id}/confidentiality` : services contributeurs triés par durée, avec le plus court chemin de dépendances (« Base hérite 25 ans via Serveur ») | Explicabilité ; une relation calculée reste une piste, pas une preuve |
| 2026-12-02 | P4 — `scope_id` **obligatoire** dans chaque lot ; une seule cible hors périmètre (ou exclue) → **tout le lot refusé** (422 + liste des cibles) ; périmètre inactif → 422 | Principe n° 4 (aucune collecte hors périmètre) |
| 2026-12-02 | P4 — Syntaxe des périmètres : IP, CIDR, domaine exact, `*.domaine` (sous-domaines seulement) ; exclusions prioritaires ; gestion des périmètres réservée à l'admin, lecture pour tous | Matrice section 9 |
| 2026-12-02 | P4 — `dedup_key` = SHA-256 de (outil, type, cible normalisée, port, identifiant en minuscules) séparés par une barre verticale, **calculée par core** (pas par le client) | Le port distingue deux constatations sur un même hôte |
| 2026-12-02 | P4 — Provenance dans une table `observation_sightings` : chaque réception (outil, version, `raw_ref`, `sha256`, date, périmètre, auteur) est ajoutée, jamais écrasée | Principe n° 3 |
| 2026-12-02 | P4 — L'état courant (gravité, titre, données normalisées…) vient de l'observation **la plus récente** (`observed_at`) ; une plus ancienne élargit seulement `first_seen` | Imports dans le désordre |
| 2026-12-02 | P4 — Une observation `resolved` revue lors d'un nouveau passage repasse `open` | Détecter les régressions après correction |
| 2026-12-02 | P4 — Rattachement : exact (IP, hostname, FQDN) → `confirmed` ; même /24 (IPv4) ou /64 (IPv6), sous-domaine dans un sens ou l'autre, nom court identique → `uncertain` ; l'exact masque le partiel ; actifs archivés ignorés | Règle 7.1 précisée |
| 2026-12-02 | P4 — `match_type` étendu avec **`rejected`** (décision de l'analyste) ; les décisions humaines (`decided_by`, `decided_at`) ne sont jamais écrasées par le rattachement automatique | Éviter qu'un rejet revienne à chaque import |
| 2026-12-02 | P4 — File incertaine = observations avec au moins un rattachement incertain et **aucun confirmé**, triée par gravité | Après confirmation, l'observation sort de la file |
| 2026-12-02 | P4 — Confirmer / rejeter : RSSI et analyste (pas l'admin) ; ingestion : admin, RSSI, analyste ; lecture : tous | Matrice section 9 |
| 2026-12-02 | P4 — `observed_at` sans fuseau = UTC ; `normalized` limité à 64 Ko ; champs inconnus refusés (`extra=forbid`) | Robustesse du contrat |
| 2026-12-02 | P4 — Ingestion synchrone (1 000 observations max par lot) | Taille raisonnable ; Celery réservé aux scans (P5) |
| 2026-12-02 | P14 — **Une seule image de lab, deux modes** (`LAB_MODE=legacy` / `pqc`) ; clés et certificats régénérés au démarrage selon le mode | La migration de la démo (étape 7) = recréer `lab-legacy` en mode `pqc` |
| 2026-12-02 | P14 — Base **Debian 13 trixie** (OpenSSL 3.5, OpenSSH 10) au lieu d'images Open Quantum Safe | ML-KEM natif, pas d'image tierce à télécharger, même base pour les deux modes |
| 2026-12-02 | P14 — Lab pqc : échange de clés **hybride uniquement** (X25519MLKEM768), certificat **ECDSA P-256** (signature encore classique) | Résultat de scan sans ambiguïté ; les clients courants ne reconnaissent pas encore les certificats ML-DSA. À expliquer au jury : l'hybride protège la **confidentialité** (harvest now, decrypt later), la signature reste à migrer |
| 2026-12-02 | P14 — Lab legacy : TLS 1.1 + 1.2 et suites RSA statique / 3DES (`@SECLEVEL=0`), SSH DH-group14-SHA1, `ssh-rsa`, AES-CBC, HMAC-SHA1 | Faiblesses classiques détectables en plus du risque quantique |
| 2026-12-02 | P14 — Labs exposés sur 127.0.0.1 seulement (8443/2222 et 9443/2223), profils `lab` et `full` ; aucune connexion SSH possible (`AllowUsers` inexistant) | Cibles volontairement faibles |
| 2026-12-02 | P14 → P5 — **sslyze 7** détecte les groupes post-quantiques (`--supported_groups` : « Supported Post-Quantum groups ») ; ssh-audit liste `mlkem768x25519-sha256` | Pas besoin d'un scanner maison pour l'hybride ; image core à passer sur `python:3.11-slim-trixie` |
| 2026-12-02 | P5 — Granularité : un constat = (protocole, usage, algorithme, taille de clé) par cible:port ; chacun devient une **observation** (provenance, identifiant `tls:key_exchange:x25519mlkem768`) **et** un élément `crypto_assets` | Relier l'inventaire au pipeline d'observations (règle 7.1) |
| 2026-12-02 | P5 — Usage `protocol` ajouté (versions TLS) en plus de key_exchange / signature / encryption / hash | TLS < 1.2 doit apparaître comme faiblesse |
| 2026-12-02 | P5 — Gravité : échange de clés vulnérable = **haute** (collecter maintenant, déchiffrer plus tard), signature vulnérable = moyenne, hybride / PQC = info ; faiblesses : TLS < 1.2, RC4, MD5, 3DES = haute, SHA-1 = moyenne, AES-128 / CBC = basse | Le risque quantique sur la confidentialité vient de l'échange de clés |
| 2026-12-02 | P5 — Échange **RSA statique** (suites `TLS_RSA_WITH_*`) inventorié comme échange de clés RSA de la taille du certificat | Pas de confidentialité persistante : le plus exposé au « harvest now » |
| 2026-12-02 | P5 — Hybrides reconnus : X25519MLKEM768, SecP256r1MLKEM768, mlkem768x25519-sha256, **sntrup761x25519-sha512** (NTRU Prime, non normalisé NIST mais hybride) | À traiter par le validateur P30 (cible = FIPS 203 / hybride normalisé) |
| 2026-12-02 | P5 — Inventaire : un élément qui n'est plus vu par un scan **réussi** est **retiré** (`retired_at`), jamais supprimé ; son observation passe à `resolved` | Trace de la migration (démo étape 7) et baisse du risque |
| 2026-12-02 | P5 — `crypto_assets.asset_id` = actif du rattachement **confirmé** de l'observation ; mis à jour quand l'analyste confirme un rattachement incertain | Pas d'actif deviné |
| 2026-12-02 | P5 — Table `tasks` (cloisonnée) pour `GET /tasks/{id}` au lieu de lire le résultat Celery | Le résultat Celery n'est pas cloisonné par organisation |
| 2026-12-02 | P5 — Scan : cibles explicites ou, par défaut, actifs du périmètre (premier identifiant autorisé : FQDN, hostname, IP) en TLS 443 et SSH 22, 100 cibles max ; périmètre **revérifié à l'exécution** ; pause = 1 / `rate_limit` entre cibles ; cible injoignable = erreur dans le rapport, la tâche réussit | Principe n° 4 + robustesse (source indisponible) |
| 2026-12-02 | P5 — Connecteurs : sslyze via son API Python, ssh-audit via `subprocess` **sans shell**, chemin résolu par `shutil.which`, arguments = hôte normalisé + port entier, délai maximal | Principe n° 4 (aucune commande arbitraire) |
| 2026-12-02 | P5 — Analyse du code : règles regex (RSA / EC / Ed25519 / X25519 / DH, ML-KEM / ML-DSA / SLH-DSA, MD5, SHA-1, 3DES, RC4, ECB, TLS 1.0/1.1) ; ZIP lu en mémoire (5 Mo, 2 000 fichiers, 50 Mo décompressés, extensions texte) ; cible `code-<id>` rattachée directement à l'actif, sans périmètre réseau | Code = donnée non fiable, jamais exécutée |
| 2026-12-02 | P5 — CBOM CycloneDX 1.6 : actifs (device / application / platform) + `cryptographic-asset` (algorithm, protocol, certificate) + dépendances actif → crypto ; propriétés `qairos:pqc_status`, `qairos:quantum_vulnerable`… ; éléments retirés exclus ; **validé en test par le schéma officiel** (cyclonedx-python-lib, strict) | Règle 7.5 |
| 2026-12-02 | P5 — Image core sur `python:3.11-slim-trixie` (OpenSSL 3.5) ; scanners dans l'extra `scanners` (installé dans Docker, pas dans le venv Windows) ; tests avec captures réelles des labs (`tests/fixtures`) et Celery en mode immédiat (`CELERY_EAGER`) | Tests rapides sans les labs ; scan réel vérifié dans Docker |

---

## 11. Patterns de code à réutiliser (qairos-core)

- **Modèle métier** : `class X(IdMixin, TimestampMixin, OrgScopedMixin, Base)` → `id`, `created_at`, `updated_at`, `org_id`.
  Importer le modèle dans `app/models/__init__.py` (sinon Alembic ne le voit pas).
- **Migration** : `alembic revision --autogenerate -m "..."` (avec `DATABASE_URL` du `.env`, port 5433), relire, une migration par changement.
- **Route** : `user: User = Depends(require_roles(Role.RSSI, ...))` pour les droits ; `org_id: CurrentOrg` pour la lecture ;
  `get_in_org(db, Model, id, org_id)` pour charger un objet (404 hors organisation) ; toutes les listes filtrent `Model.org_id == org_id`.
- **Journal** : `audit.record(db, org_id=..., user_id=..., action="module.verbe", entity_type=..., entity_id=..., payload=..., ip=client_ip(request))` puis `db.commit()`.
- **Erreurs** : `app/errors.py` (`not_found()`, `forbidden()`, `conflict()`, `bad_request()`, `unauthorized()`).
- **Tests** : fixtures `db`, `client`, `org_a`, `org_b` (un utilisateur par rôle, mot de passe `PASSWORD`), `login(user)` → en-têtes.
  Pour chaque module : test de cloisonnement (objet de B depuis A → 404) + test des rôles (403).

---

## 12. Environnement local (PC-1)

- Dépôt : `C:\Users\DELL\Documents\QAIROS projet`.
- Pile : `docker compose -f infra/docker-compose.yml --env-file .env --profile core up -d --build`
  → API http://localhost:8000 (docs : `/docs`), PostgreSQL 127.0.0.1:5433, Valkey 127.0.0.1:6379.
- Tests : `cd core` puis `.venv\Scripts\python -m pytest` (pile Docker démarrée) ; lint : `.venv\Scripts\python -m ruff check .` et `ruff format .`.
- `.env` local créé avec des secrets aléatoires (non commité). Le binôme doit recevoir le même `JWT_SECRET` hors dépôt.
- Base Docker : organisation de démo `chu-atlas`, admin `admin@chu-atlas.ma` (mot de passe de démo local `Demo-Admin-Chu-2026!`).

---

## 13. Points ouverts et incohérences à régler

| Point | Détail | Statut |
|---|---|---|
| Section 13 du cahier des charges absente | Le sommaire annonce « 13. Hypothèses et limites » mais le texte saute de 12 à 14 ; y mettre les hypothèses de Z | À faire (rapport) |
| « Score de crypto-agilité » | Cité au cahier (M8), absent de le brief initial | À décider (définir ou retirer) |
| CBOMkit | Cité au cahier, le brief initial prévoit regex / Semgrep | Décidé en P5 : regex maison (pas de dépendance Java) ; CBOMkit en prolongement |
| Y par défaut pour `it` et `iot` | Non précisé (seulement app, network, ot, cloud) | À fixer en P6 |
| Horodatage `created_at` | `now()` PostgreSQL = début de transaction : deux lignes d'une même transaction ont la même date (tri secondaire par id) | Acceptable ; passer à `clock_timestamp()` si besoin |
| Version CycloneDX | Brief : 1.6 ; la 1.7 ajoute des listes normalisées d'algorithmes | 1.6 retenue et validée par le schéma officiel (P5) |
| Licence sslyze | sslyze est sous AGPL-3.0, utilisé comme bibliothèque dans le service core | Compatible avec un projet open source ; à mentionner dans le rapport |
| Contrats P13 | `observation.schema.json` v1.0 proposé (P4) ; reste `ai_answer.schema.json`, OpenAPI, jeu de démo | À relire / compléter avec le binôme |
| Fusion des branches | `core/p0-skeleton` → `core/p4-observations` → `infra/p14-labs` → `core/p5-crypto` (empilées) pas encore fusionnées dans `main` ; pas encore de dépôt GitHub distant | À faire |

---

## 14. Références

1. NIST IR 8547 — Transition to PQC Standards, oct. 2026.
2. NIST FIPS 203, 204, 205, août 2024.
3. Commission européenne — Cryptographie post-quantique (feuille de route).
4. ANSSI — FAQ cryptographie post-quantique.
5. SonarSource — Why you need a CBOM (Global Risk Institute, OMB M-26-15).
6. GARP — Prescription for Quantum Security: A CBOM, oct. 2026.
7. Help Net Security — étude Swimlane sur la conformité.
8. Hyperproof — Going Agentic, 2026.
9. Le Matin — contrôles DGSSI et révision de la loi, nov. 2026.
10. Le360 — guide de classification de la DGSSI.
11. ISO/IEC 27001, 27002, 27005, 22301 ; IEC 62443 ; NIST CSF 2.0, SP 800-82 Rev. 3, AI RMF 1.0 ; EBIOS RM ; OWASP CycloneDX.
12. Bulletin officiel : loi 05-20, décrets 2-21-406 et 2-24-921, loi 09-08, décrets 2-09-165 et 2-08-518.
13. GRC Nexus, cahier des charges v1.0, 26 nov. 2026 (projet d'origine intégré dans QAIROS v3.1).
