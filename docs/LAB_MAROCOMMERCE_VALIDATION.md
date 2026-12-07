# Validation sur le laboratoire MAROCOMMERCE — plan de test

**Statut** : préparé, **non exécuté** (laboratoire pas encore disponible). Les échantillons des tests
unitaires (`core/tests/test_p3a_importers.py`) suivent la structure documentée de chaque outil ;
ils prouvent que le code tient ses contrats, **pas** que les importeurs lisent correctement de vrais
rapports. Aucun importeur n'est considéré validé tant que ce plan n'est pas passé.

## 1. Livrables attendus du laboratoire (contrat `contracts/lab-package.md`)
Paquet ZIP + `manifest.json` (empreintes SHA-256) pour les campagnes `initial` puis `final` :
Lynis (`lynis-report.dat`), OpenSCAP (`results.xml`, XCCDF ou ARF), Nmap, OpenVAS, ZAP, Trivy,
Gitleaks, Checkov, `environment.json`. Fichiers bruts, jamais retouchés, versions d'outils notées.

## 2. Importeurs à valider sur de vrais fichiers
| Outil | Point de vigilance connu | Critère d'acceptation |
|---|---|---|
| Lynis | `warning[]` / `suggestion[]` séparés par `\|` ; autres sections ignorées | nombre d'avertissements = celui du rapport HTML ; aucune ligne perdue |
| OpenSCAP | XCCDF autonome **et** ARF ; espaces de noms ; `result` = fail/error/unknown | règles `fail` = celles de `report.html` ; titres résolus ; ARF accepté |
| Nmap / OpenVAS / Trivy | versions récentes des formats | idem échantillons + comparaison avec la sortie console |
| ZAP / Checkov / Gitleaks | variantes JSON vs SARIF | un fichier réel de chaque variante ; **aucune valeur de secret** dans la base |

Si un format réel diffère de l'échantillon : corriger l'importeur, **ajouter le fichier réel
anonymisé comme échantillon de test**, relancer toute la suite.

## 3. Scénario d'intégration (campagne initiale → finale)
1. Importer la campagne `initial` avec un périmètre couvrant le LAN du laboratoire.
2. Vérifier : observations rattachées aux bons actifs (`environment.json`), candidats d'actifs
   (shadow IT) listés, hôtes hors périmètre refusés.
3. Charger les catalogues (NVD, KEV, EPSS) puis `POST /findings/evaluate` : constats Q-THREAT
   cohérents avec Trivy/OpenVAS ; cas « bannière seule » classés `uncertain`.
4. `POST /quantum/assess` ; créer les risques depuis `/risks/suggestions`.
5. Ouvrir les remédiations, appliquer les corrections dans le laboratoire, importer la campagne
   `final`, vérifier par rescan, clôturer.
6. Sceller le registre, `GET /ledger/verify`, comparer `head_hash` à l'ancrage noté après l'étape 5.
7. Exporter `/dashboard/report` avant / après (comparaison manuelle tant que les instantanés ne
   sont pas implémentés).

## 4. Résultats à consigner
Par outil : version, nombre d'éléments dans le rapport source, nombre d'observations importées,
écarts expliqués. Toute divergence non expliquée bloque la validation de l'importeur concerné.
