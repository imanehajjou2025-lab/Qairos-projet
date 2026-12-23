# Phase 5 (sous-lot) — Registre de preuves de conformité vérifiables par un tiers

**Statut (2026-12-16)** : lots V1 à V4 **réalisés et testés** (voir « Avancement » en fin de document) ; V5 (écran) en phases 6–8. À réaliser en phase 5 (stabilisation), après la validation du bilan 4A ; indépendante de la phase 4B (RAG).
**Contexte GRC** : la blockchain n'est pas un moyen de paiement ni un cœur métier. Elle sert uniquement d'**horodatage public** pour rendre les preuves de conformité inaltérables et vérifiables hors de QAIROS.

## 1. Problème
Une organisation doit prouver sa conformité (loi 05-20, loi 09-08, DGSSI, ISO) à des tiers : auditeur, client, assureur cyber, régulateur. Un PDF ou un courriel peut être modifié ou antidaté ; le tiers ne peut rien vérifier seul.

## 2. Principe
QAIROS produit déjà les preuves et les scelle dans son registre signé ML-DSA-65 (M12, phase 3E, **fait**), avec ancrage Git + RFC 3161 (**fait**, jeton réel vérifié DigiCert/Sectigo).
Le sous-lot ajoute :
1. **Ancrage OpenTimestamps (Bitcoin)** comme 3ᵉ puits d'ancrage (`core/app/services/anchoring.py`, patron « puits » existant). Seule l'empreinte (racine du registre) est publiée, jamais de donnée.
2. **Certificat de conformité exportable** : fichier signé ML-DSA contenant périmètre, contrôles évalués, preuves (empreintes SHA-256), date, version des paramètres, + fichier de preuve d'ancrage.
3. **Vérificateur autonome** (base : `scripts/qairos_verify.py`) : un tiers vérifie, sans compte ni accès à QAIROS, (a) l'intégrité du document, (b) sa date, (c) l'émetteur via la clé publique.
4. **Page / API « Preuves vérifiables »** (frontend, phases 6–8) : liste, téléchargement, état de l'ancrage.

## 3. Cas d'usage GRC
Audit (l'auditeur contrôle seul), risque tiers (le fournisseur prouve son niveau), assurance cyber, contrôle régulateur (DGSSI/CNDP), migration PQC (« migré le JJ/MM » opposable).

## 4. Limites assumées
- La signature de Bitcoin (ECDSA) est vulnérable au quantique : l'ancrage prouve **une date**, l'intégrité à long terme reste portée par ML-DSA. À afficher dans le certificat. Les clés ECDSA éventuellement détenues par l'organisation relèvent de Q-CLOCK (CBOM).
- Confirmation Bitcoin : délai de quelques heures ; le certificat a deux états : « en attente d'ancrage » puis « ancré ».
- Dépend du réseau (service de calendrier OpenTimestamps) ; un échec n'empêche jamais de sceller (comportement des puits existants).
- Pas de smart contracts, jetons, cryptomonnaie, ni réseau pair-à-pair. Option d'évolution hors périmètre : nœud témoin externe (consortium permissionné, ex. Hyperledger Besu).

## 4 bis. Boutique MAROCOMMERCE
Reste l'organisation de démonstration (lab, failles volontaires, journal signé des commandes/prix) : elle **utilise** le mécanisme, sans blockchain métier. Option finale simulée : traçabilité produit (registre chaîné, sans réseau).

## 5. Découpage et critères d'acceptation
| Lot | Contenu | Critère | Effort |
|---|---|---|---|
| 5-V1 | Puits OpenTimestamps + vérification | une racine est ancrée puis vérifiée ; fichier altéré → refus ; échec réseau → scellement non bloqué | ≈ 2 j |
| 5-V2 | Certificat de conformité signé + export | le certificat se vérifie hors ligne ; modification d'un octet → refus | 1–2 j |
| 5-V3 | Vérificateur autonome (CLI) | tiers sans accès Core : OK/KO avec raison | 0,5 j |
| 5-V4 | API (`/ledger/certificates`) + droits (admin, rssi, auditor) + journal d'audit | tests de cloisonnement par organisation | 1 j |
| 5-V5 | Écran (phases 6–8) | affichage, téléchargement, état d'ancrage | frontend |

Règles : tests réels distincts des tests simulés (jamais présenter une simulation comme validation) ; aucun secret en journal ; seules des empreintes quittent l'organisation.

## 6. Avancement (2026-12-16)
| Lot | Résultat | Preuve |
|---|---|---|
| 5-V1 OpenTimestamps | Puits `ots` (`ANCHOR_SINKS=git,tsa,ots`) : jeton `.ots` standard, mise à niveau « en attente » → « Bitcoin », vérification de structure et de lien avec l'enregistrement ; panne de calendrier sans blocage du scellement | 6 tests avec **calendrier simulé** + 1 test avec le **calendrier public réel** (`QAIROS_NET_TESTS=1`, réussi : le calendrier a accepté et renvoyé une attestation en attente). **Non testable en automatique** : la confirmation Bitcoin réelle (plusieurs heures) |
| 5-V2 Certificat | `POST /ledger/certificates` : instantané signé ML-DSA-65 (preuves + chemins de Merkle + blocs + clés + ancrages), scellé à son tour comme preuve `attestation` | `tests/test_s1e_certificates.py` (altérations détectées, preuve non scellée ou d'une autre organisation refusée) |
| 5-V3 Vérificateur | `scripts/qairos_verify_certificate.py` : exige la clé publique **hors bande** pour prouver l'origine (sinon avertissement explicite) ; jetons RFC 3161 (`--tsa-ca`) ; OpenTimestamps (`--ots-verify` appelle le client officiel s'il est installé) | CLI exécutée dans un test (conforme / falsifié) |
| 5-V4 API | `GET /ledger/certificates`, `GET /ledger/certificates/{id}` ; émission : `ledger.seal` (humaine : admin, rssi) ; lecture : `ledger.verify` ; journal d'audit | rôles et cloisonnement testés |
### Vérification de 5A (2026-12-24)
- Tests : `test_s1_anchoring`, `test_s1e_certificates`, `test_p5a_route_matrix`, `test_p3e_ledger` font partie de la suite complète du Core
  (772 réussis, 0 échec, ce jour) ; non rejoués une seconde fois.
- **Ancrage réel lancé** : l'empreinte `5a-validation` (SHA-256 d'un texte fixe, aucune donnée de l'organisation) a été envoyée aux
  calendriers publics OpenTimestamps ; jeton `validation/ots/5a-validation.ots` (513 octets), état « en attente » (attendu : la
  confirmation Bitcoin prend plusieurs heures).
- **Contrôle de la confirmation** : `python scripts/ots_check.py validation/ots/5a-validation.ots validation/ots/5a-validation.json`
  met le jeton à niveau, récupère l'en-tête du bloc attesté sur un explorateur public (seul le numéro de bloc est envoyé) et
  recalcule la racine de Merkle : `OK`, `EN ATTENTE` (code 2) ou `KO`. Le cas « en attente » est vérifié ; le cas « confirmé »
  n'a pas pu l'être faute de bloc (il le sera à la première exécution après confirmation).

**Confirmation Bitcoin constatée** (quelques heures après l'envoi) : `scripts/ots_check.py` affiche `OK`, l'empreinte est attestée par le **bloc 981348** (racine de Merkle recalculée et comparée à l'en-tête lu sur un explorateur public ; pas de nœud Bitcoin local).

**Reste** : écran (V5, frontend).
