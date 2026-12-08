# Plan de stabilisation (Phase 5) — éléments déjà identifiés

Alimenté au fil des phases ; chaque ligne a un critère d'acceptation vérifiable.

| # | Élément | Origine | Critère d'acceptation |
|---|---|---|---|
| S1 | **Ancrage externe du registre** (priorité haute) — conception : `docs/LEDGER_KEYS_AND_ANCHORING.md` § 3 | validation Phases 2+3 | réécriture complète / troncature / remplacement de clé détectés par `verify?external=true` ; puits indisponible sans blocage |
| S2 | Rapports **réels** MAROCOMMERCE (Lynis, OpenSCAP, Nmap, OpenVAS, Trivy, ZAP, Gitleaks, Checkov) | validation Phases 2+3 | plan `docs/LAB_MAROCOMMERCE_VALIDATION.md` exécuté ; fichiers réels anonymisés ajoutés aux tests |
| S3 | **Worker Celery** réel (Valkey) : imports, évaluation Q-CLOCK, événements | validation Phases 2+3 | tâches exécutées hors mode `CELERY_EAGER`, reprise après arrêt du worker, tâche interrompue marquée en échec |
| S4 | **Pile Docker complète** (`--profile core`, `lab`, `full`) | validation Phases 2+3 | `docker compose up` démarre ; scénario de démonstration de bout en bout ; migrations depuis base vide |
| S5 | Protection de la clé de signature au repos (KMS / passphrase au démarrage), réattestation après compromission, alerte de rotation | `docs/LEDGER_KEYS_AND_ANCHORING.md` § 2 | graine jamais en clair sur disque ; blocs antérieurs à une compromission réattestés |
| S6 | Corrélation de la capacité entre actifs dans le Monte Carlo (équipe partagée) ; incertitude sur la CDF de Z | `docs/VERIFICATION_PQC_MONTECARLO.md` § 3 | scénario à ressources partagées documenté et testé |
| S7 | Fonctions complémentaires : proposition de criticité, détection de changements, instantanés avant/après, export PDF | Phases 2+3 | chacune avec tests et critères propres |
| S8 | Charge / performance (imports volumineux, Monte Carlo sur milliers d'actifs), sauvegarde / restauration de la base | Phase 3 | seuils mesurés et consignés |
| S9 | Tests de bout en bout du service IA avec un vrai modèle local (Ollama) | Phase 4 | voir compte rendu Phase 4 |


## État d'exécution (2026-12-08) — preuves

| # | Statut | Preuve / limite |
|---|---|---|
| S1 | fait | ancrage Git en ajout seul + RFC 3161 (contrôle minimal : signature CMS non validée, utiliser `openssl ts -verify`), `verify?external=true`, export + `scripts/qairos_verify.py`, planification Celery beat vérifiée sur la pile réelle (17 tests) |
| S2 | partiel | vrais rapports Gitleaks et Trivy (importeur corrigé : misconfigurations, secrets) ; Lynis, OpenSCAP, Nmap, OpenVAS, ZAP, Checkov non validés sur rapports réels (limite) |
| S3 | fait | worker réel, reprise après arrêt brutal (`acks_late`, `reject_on_worker_lost`, visibility_timeout), `scripts/e2e_worker_recovery.py` |
| S4 | fait | pile Docker depuis base vide, scénario lab → Q-CLOCK → registre → IA, migration p_exposure 0,855 → 0,0 |
| S5 | fait | graines chiffrées au repos (QKEY1, scrypt + AES-GCM), réattestation, alerte de rotation |
| S6 | fait | simulation de portefeuille (équipe partagée, Z commun, incertitude de CDF) ; moteur Mosca exclut les signatures (6 tests) |
| S7 | fait | instantanés immuables, comparaison, changements, proposition de criticité (suggestion seule), HTML + PDF WeasyPrint vérifié dans le conteneur (5 tests) |
| S8 | fait | Monte Carlo sur 6000 actifs mesuré, sauvegarde / restauration de la base vérifiées ; import de très gros volumes non mesuré au-delà |
| S9 | fait (4A) | Ollama CPU : 3,5–5,5 min par analyse (limite matérielle) |

Suites : Core 452 tests collectés, exécution complète `exit=0` (2 ignorés) ; service IA 83 collectés, 0 échec ; ruff propre.
