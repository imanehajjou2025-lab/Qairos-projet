# Rapport de validation — Phases 1, 2, 3 et 4A (2026-12-09)

Établi après exécution réelle des tests et des vérifications ci-dessous. Distinction explicite :
**unitaire / intégration API+base / outil réel / Docker complet / synthétique**. Un test ignoré n'est pas un test réussi.

## 1. Chiffres de tests (exécutés le 2026-12-09)

| Suite | Collectés | Réussis | Échoués | Ignorés | Nature |
|---|---|---|---|---|---|
| Core (`core/tests`) | 549 | 547 | 0 | 2 | intégration API + PostgreSQL réel ; `ruff` propre |
| Service IA (`ai/tests`) | 83 | 74 | 0 | 9 | unitaire + Mock ; 9 ignorés = tests Ollama réel (`AI_REAL_TESTS=1`) |

Les 11 tests ignorés sont tous des tests « vrai modèle » : ils n'ont **pas** été relancés aujourd'hui.
Dernier résultat connu (docs/PHASE4A_BILAN.md) : 9/9 (service) et 2/2 (Core) avec Qwen2.5-7B.

## 2. Phase 1 — Architecture : vérifié

| Exigence | Vérification réelle |
|---|---|
| Core déterministe séparé du service IA | test statique (AST) : `ai/qairos_ai` n'importe ni sqlalchemy, ni psycopg, ni le code du Core ; le Core n'importe pas `qairos_ai` |
| Q-THREAT / Q-CLOCK / Q-CONTROL séparés | moteurs `engines/threat`, `engines/quantum/{risk,temporal}_engine`, `services/remediation` présents (test) |
| Obligation légale ≠ norme ≠ recommandation | `RequirementType` = {regulatory, normative, recommendation} (test) |
| Protection de `knowledge_sources/` | seuls README et INVENTORY suivis par Git ; fichiers déposés ignorés par Git ; exclu des contextes Docker ; inventaire à 3 statuts séparés ; aucune ingestion approuvée sans droits vérifiés et approbateur |
| Aucun texte de norme dans le dépôt | `short_text` ≤ 400 caractères dans les référentiels fournis |
| Non-régression données existantes | migrations rejouées depuis base vide et depuis la révision précédente (`e2e_migration.py`, upgrade/downgrade p6a1) |

Ajouté : `tests/test_phase1_invariants.py` (12 tests).
**Limite** : seul le référentiel NIST CSF 2.0 est chargé ; ISO 27001/27002/27005, EBIOS RM et lois 05-20 / 09-08 attendent vos documents (ingestion interdite sans votre accord).

## 3. Phase 2 — Sécurité et gouvernance : vérifié

Tests existants **relancés** (non réécrits), tous réussis : authentification, RBAC en base (matrice, rôles personnalisés, garde anti-verrouillage), révocation et expiration de sessions, comptes de service IA (aucune permission « humaine »), séparation des tâches, revues d'accès, événements isolés, preuves (SHA-256, altération détectée), imports de paquets (ZIP piégés, liens symboliques, hors périmètre), échéances dérivées, isolation multi-organisation (404), toute route exige une authentification, toute table porte `org_id`.
**Preuve que ces garde-fous sont actifs** : le test « toute table porte org_id » a échoué sur ma nouvelle table `agent_nonces`; corrigé (modèle + migration).

## 4. Phase 3 — Q-THREAT, Q-CLOCK, Q-CONTROL, registre

### Réalisé et vérifié aujourd'hui
- **RFC 3161 : validation cryptographique réelle** (`openssl ts -verify`, fichier `ANCHOR_TSA_CA_FILE`) : signature CMS, chaîne, usage timeStamping, empreinte. 9 tests avec une autorité locale qui signe de vrais jetons : valide accepté ; jeton altéré, signature altérée, mauvaise empreinte, CA non fiable, certificat expiré, CA absente, faux jeton contenant l'empreinte → **refusés**. Bout en bout (publication + `verify?external`) réussi. Sans CA configurée, le Core émet un avertissement explicite. Aucune TSA publique n'a été interrogée (pas de test avec un vrai FreeTSA).
- **ML-DSA-65 : interopérabilité réelle** : signature produite par QAIROS (moteur `cryptography`/OpenSSL) vérifiée par le binaire `openssl` 3.5.7 indépendant ; signature altérée, autre message, autre clé refusés. (Le document VERIFICATION_PQC_MONTECARLO.md qui disait « non vérifié » est périmé sur ce point.)
- **Importeurs** : Nmap, OpenVAS, Trivy, Gitleaks, ZAP, Checkov, Lynis, OpenSCAP + **SARIF générique ajouté** (n'existait que comme bibliothèque). Matrice commune aux 9 : fichier vide, blancs, binaire, tronqué → rejet sans observation ; réimport idempotent ; hors périmètre refusé ; Gitleaks ne conserve jamais le secret.
- Ancrage Git, clés chiffrées au repos, réattestation, Mosca, portefeuille Monte Carlo, remédiation à 7 états, rapports : suites relancées, toutes vertes.

### Validé en conditions réelles (sessions précédentes, preuves dans les bilans)
pile Docker depuis base vide, worker Celery et reprise après arrêt brutal, Celery Beat, scénario laboratoire → Q-CLOCK → registre → IA, PDF dans le conteneur, Monte Carlo sur 6000 actifs, sauvegarde/restauration.

### Reste à faire (réel)
1. Importeurs **non validés sur de vrais rapports** : Nmap, OpenVAS, Lynis, OpenSCAP, ZAP, Checkov, Trivy (partie vulnérabilités) : leurs tests utilisent des échantillons **synthétiques**. Seuls Gitleaks et Trivy-configuration ont un rapport réel.
2. Catalogues CVE / CISA KEV / EPSS : tests sur jeux de données de test ; pas de vérification avec les flux officiels (réseau/volumétrie).
3. Volumes : imports de plusieurs milliers de résultats (temps de parsing/enregistrement, mémoire) **non mesurés** ; seul le Monte Carlo 6000 actifs l'est.
4. Token RFC 3161 avec une TSA publique réelle, rotation/révocation de clé avec restauration depuis sauvegarde : non rejoués aujourd'hui.
5. liboqs non testé (le moteur de production est `cryptography`/OpenSSL ≥ 3.5, ce qui suffit mais diffère du brief initial).

## 5. Phase 4A — Service IA

### Vérifié aujourd'hui
- 74 tests Mock/unitaires/quotas/garde-fous réussis.
- **Mesures Ollama réelles** (`scripts/measure_ollama.py`, i7-1355U 16 Go) :

| Modèle | Chargement | Génération | Préremplissage | RAM libre consommée |
|---|---|---|---|---|
| qwen2.5:1.5b | 8,4 s | 20,7 jetons/s | 68 jetons/s | ≈ 1,1 Go |
| qwen2.5:7b | 20,5 s | **4,7 jetons/s** | 15,7 jetons/s | ≈ 3,4 Go (RAM libre tombée à ≈ 1 Go) |

Conclusion inchangée : une analyse complète du 7B prend 3,5 à 5,5 min (docs/PHASE4A_BILAN.md) : **utilisable en tâche de fond, pas en interactif**. Je ne qualifie pas ces performances de satisfaisantes.
- Isolation par organisation avant le contexte, aucune action privilégiée sans validation du Core, sorties tronquées/invalides rejetées, références/citations inventées écartées, quotas partagés entre instances (Valkey réel), annulation/déconnexion, service indisponible → 503 : tests du Core et du service réussis ; relais SSE vérifié (7 tests).
- Docker : image du service IA construite, pile complète vérifiée (session précédente).

### Reste à faire (réel)
1. Tests « vrai modèle » (9 + 2) non relancés aujourd'hui (derniers résultats : réussis).
2. Qualité rédactionnelle du 7B **non mesurée** (jeu de référence prévu en 4F).
3. Plusieurs processus uvicorn séparés : cohérence prouvée avec 2 clients Valkey, pas 2 processus réels.
4. Charge réelle sur le vrai modèle et arrêt brutal d'Ollama en cours de génération : non testés (seulement simulés).
5. Le flux SSE n'atteint pas un navigateur : aucun frontend n'existe.

## 6. Chantier B — Scanner Agent / outils de sécurité (partiel)

**Fait côté Core (37 tests d'intégration réussis, rapports XML synthétiques)** : agents enregistrés (jeton affiché une fois, empreinte seule stockée, révocable), jobs à liste blanche d'outils (`nmap_scan`, `openvas_scan`, `lynis_audit`, `openscap_scan`) avec schémas stricts, cible contrôlée contre le périmètre (demande, approbation, claim), **approbation humaine par une personne différente du demandeur**, authentification de l'agent par jeton + horodatage + nonce anti-rejeu, bail / reprise / abandon après tentatives, annulation, rapport transmis au **même pipeline d'import** que le dépôt manuel, cloisonnement par organisation. Un bug réel trouvé et corrigé (jobs à bail expiré non remis en file). Migration p6a1 testée en upgrade/downgrade.

**Pas encore fait** : le programme `qairos-scanner-agent` lui-même (côté Kali), scripts d'installation et de diagnostic réseau, règle pare-feu / réseau Host-only, test de la route Kali → port Docker, mTLS, intégration réelle de Trivy / Gitleaks / Checkov / ZAP / Syft / SonarCloud avec versions figées, tests de volume. **Aucun test avec une vraie VM Kali : tout ce qui touche Kali est « non validé en conditions réelles ».**
Outils présents : images Docker `aquasec/trivy:0.70.0` et `zricethezav/gitleaks:latest` (Gitleaks 8.30.1) ; aucun des autres outils n'est installé sur Windows (nmap, checkov, lynis, oscap, syft absents du PATH ; WSL sans distribution).

## 7. Commits de cette session
`5af8b79` S7 rapports/snapshots/PDF · `c345aa2` docs S1–S9 · `dcd6fcd` RFC 3161 réel, SARIF, invariants Phase 1, matrice importeurs · `2ebf8b4` agent scanner côté Core + interopérabilité ML-DSA.

## 8. Condition avant la 4B
Les points « Reste à faire » des §4 et §5 qui dépendent de **vos rapports réels** (Lynis, OpenSCAP, Nmap, OpenVAS, ZAP, Checkov) et de **votre VM Kali** ne peuvent pas être clos sans vous. Je n'ai pas commencé la 4B.

---

## Addendum du 2026-12-09 — éléments restants traités (preuves)

| Élément | Résultat | Nature de la preuve |
|---|---|---|
| Flux officiels KEV / EPSS / NVD | Chargés (1815 KEV, 421 025 EPSS, 200 CVE NVD), recoupés | **Réel** (flux officiels du 2026-12-09) |
| Import de milliers de résultats | 5000 obs. : nmap 87→6,7 s, openvas 47→3,8 s, trivy 37→2,9 s | Mesure sur rapports **générés** (synthétiques) |
| Rotation / perte / restauration des clés | Scellement refusé sans clé (409 explicite), vérification sans clé OK, restauration OK | **Réel** (pile Docker, `scripts/e2e_key_restore.py`) |
| Jeton RFC 3161 d'une TSA publique | DigiCert et Sectigo : signature + chaîne vérifiées (`tsa_verify`) ; jeton altéré / mauvaise empreinte / expiré refusés | **Réel** (FreeTSA a répondu HTTP 500 : non utilisée) |
| Qualité rédactionnelle Qwen2.5-7B | 6 cas : schéma 100 %, français 100 %, références valides 100 %, rappel des faits 0,86, **1 échec** (cas injection : le jeton piégé est recopié comme un fait, sans obéissance) ; erreurs factuelles relevées (« 4 sur 5 ») | **Réel** (`docs/bench/eval-qwen2.5-7b.json`) |
| 2 processus IA simultanés | Créneau partagé : le 2ᵉ reçoit 503 ; quota partagé : 429 quel que soit le processus | **Réel** (uvicorn ×2 + Valkey) ; note : les 2 premières requêtes du test de quota sont tronquées (502) par conception |
| Arrêt brutal d'Ollama pendant la génération | 503 immédiat, créneau libéré, reprise OK après redémarrage | **Réel** (`scripts/e2e_ai_resilience.py --kill-ollama`) |
| Référentiels ISO 27001/27002/27005, lois 05-20 / 09-08, décret 2-24-921 | 93+93+28+22+67+53+20 entrées (identifiants + intitulés ≤ 120 car.), `source_verified=false`, INVENTORY.csv rempli (10 documents) | Extraction réelle des PDF locaux ; **aucun texte de norme** |
| Décrets 2-21-406, 2-08-518, 2-09-165 | **Non ingérés** : PDF scannés, OCR requis | Limite |
| Gitleaks, Trivy (configs + secrets) | Docker épinglé par empreinte → paquet → import → rattachement ; secret absent des observations | **Réel** (`scripts/e2e_tools_import.py`) |
| Trivy (CVE) | Base déjà présente sur le PC (volume Docker `trivy-cache`, **datée du 2026-07-17**, donc ancienne) utilisée hors ligne (`QAIROS_TRIVY_CACHE`, `QAIROS_TRIVY_OFFLINE=1`) : 9 CVE détectées sur un `requirements.txt` volontairement vulnérable, importées et rattachées | **Réel** (base ancienne : à rafraîchir) |
| Checkov 3.2.510, ZAP 2.16.1 (Docker, versions épinglées) | Checkov : 10 non-conformités IaC importées ; ZAP baseline **passif** sur `lab-legacy` (lab autorisé, HTTPS) : 6 alertes importées. Le rattachement à un actif n'a pas été vérifié pour ZAP (pas d'actif `lab-legacy` créé dans ce scénario) | **Réel** (`scripts/e2e_tools_import.py --tools checkov zap-baseline`) |
| SonarCloud | Importeur + exécuteur API (jeton en variable d'environnement) | Échantillon au format de l'API ; **appel réel non validé** (pas de jeton) |
| Agent de scan (Core) | 37 tests + passerelle limitée à `/agent` | Tests (nmap simulé) |
| Agent de scan (Linux, nmap réel, Core réel) | job → refus sans approbation → auto-approbation refusée → approbation RSSI → scan réel du lab → import → rattachement ; cible hors périmètre refusée | **Réel** (`scripts/e2e_agent.py`, HTTP en réseau Docker de test) |
| Agent sur Kali, OpenVAS, Lynis, OpenSCAP, liaison VirtualBox, HTTPS + pare-feu Windows | Scripts et guide prêts (`scanner-agent/install`, `docs/KALI_AGENT_GUIDE.md`) | **Non validé : dépend de la VM de l'utilisatrice** |
