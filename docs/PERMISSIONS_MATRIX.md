# Matrice des permissions par défaut (générée)

Source : `core/app/permissions.py` — régénérer avec `python scripts/export_contracts.py`. 
`H` = permission réservée à un humain (jamais accordée au compte de service IA). Les rôles d'une organisation peuvent être ajustés en base.

| Permission | Libellé | admin | rssi | analyst | auditor | executive | ai_service |
|---|---|---|---|---|---|---|---|
| `organization.manage` | Modifier l'organisation et son profil | ✅ |  |  |  |  |  |
| `users.manage` | Gérer les utilisateurs et leurs rôles additionnels | ✅ |  |  |  |  |  |
| `roles.manage` | Gérer les rôles et la matrice de permissions | ✅ |  |  |  |  |  |
| `scopes.manage` | Gérer les périmètres autorisés | ✅ |  |  |  |  |  |
| `inventory.write` | Créer / modifier actifs, services, zones, dépendances, flux | ✅ | ✅ | ✅ |  |  |  |
| `collection.run` | Lancer des scans et importer des rapports | ✅ | ✅ | ✅ |  |  |  |
| `scans.approve` **H** | Approuver l'exécution d'un scan par un agent | ✅ | ✅ |  |  |  |  |
| `agents.manage` **H** | Enregistrer, révoquer les agents scanners | ✅ |  |  |  |  |  |
| `observations.review` | Confirmer ou rejeter les rattachements d'observations |  | ✅ | ✅ |  |  |  |
| `auditlog.read` | Consulter le journal d'audit | ✅ | ✅ |  | ✅ |  |  |
| `access.read` | Consulter l'analyse et les revues d'accès | ✅ | ✅ |  | ✅ |  |  |
| `access.review` | Mener les revues d'accès et traiter les anomalies d'accès | ✅ | ✅ |  |  |  |  |
| `audit.write` | Conduire les audits : missions, tests, constats |  |  |  | ✅ |  |  |
| `risk.write` | Créer et modifier les risques |  | ✅ | ✅ |  |  |  |
| `compliance.write` | Gérer contrôles, correspondances et évaluations |  | ✅ | ✅ |  |  |  |
| `quantum.manage` | Modifier les hypothèses quantiques (CDF, seuil, graine) |  | ✅ |  |  |  |  |
| `evidence.read` | Consulter et télécharger les preuves | ✅ | ✅ | ✅ | ✅ |  |  |
| `evidence.write` | Déposer des preuves et les rattacher | ✅ | ✅ | ✅ | ✅ |  |  |
| `events.manage` | Superviser et relancer les événements de domaine | ✅ |  |  |  |  |  |
| `remediation.assign` **H** | Affecter une action corrective |  | ✅ |  |  |  |  |
| `remediation.submit` | Soumettre une correction et ses preuves |  |  | ✅ |  |  |  |
| `remediation.verify` **H** | Vérifier indépendamment une correction |  | ✅ |  | ✅ |  |  |
| `remediation.close` **H** | Clôturer ou rouvrir une action |  | ✅ |  | ✅ |  |  |
| `risk.accept` **H** | Accepter un risque |  | ✅ |  |  | ✅ |  |
| `plan.approve` **H** | Approuver un plan de traitement ou de migration |  | ✅ |  |  | ✅ |  |
| `ledger.seal` **H** | Sceller le registre de preuves | ✅ | ✅ |  | ✅ |  |  |
| `ledger.verify` | Vérifier l'intégrité du registre | ✅ | ✅ |  | ✅ |  |  |
| `ai.use` | Interroger l'assistant IA et consulter ses brouillons | ✅ | ✅ | ✅ | ✅ | ✅ |  |
| `knowledge.read` | Consulter et interroger la base de connaissances | ✅ | ✅ | ✅ | ✅ | ✅ |  |
| `knowledge.read.confidential` | Lire les documents classés confidentiels | ✅ | ✅ |  | ✅ |  |  |
| `knowledge.write` | Importer des documents dans la base de connaissances | ✅ | ✅ | ✅ |  |  |  |
| `knowledge.manage` | Charger les référentiels, archiver, réindexer la base | ✅ | ✅ |  |  |  |  |
| `ai.context.read` | Lire le contexte autorisé (service IA) |  |  |  |  |  | ✅ |
| `ai.draft.write` | Déposer des brouillons d'analyse (service IA) |  |  |  |  |  | ✅ |
