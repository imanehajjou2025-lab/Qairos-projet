# Registre de preuves — moteurs ML-DSA, gestion des clés, ancrage externe

Statut : moteurs et cycle de vie des clés **implémentés et testés** (Phase 3 ter) ;
ancrage externe **conçu, non implémenté** (planifié en Phase 5, priorité haute).

## 1. Moteurs ML-DSA-65

| | `cryptography` (PyCA) | `dilithium-py` | liboqs-python |
|---|---|---|---|
| Rôle dans QAIROS | **production** (extra `pqc`) | développement / tests seulement | non retenu |
| Implémentation | OpenSSL ≥ 3.5 (Rust/`openssl`), maintenue, wheels binaires | Python pur, non audité | C (Open Quantum Safe), à compiler |
| Canaux auxiliaires | traitement à temps constant d'OpenSSL | **non protégé** | variable selon la version |
| Clé privée | graine 32 o (ξ) | expansée 4032 o (dérivable de la graine) | expansée 4032 o |
| Refusé si `ENVIRONMENT=prod` | non | **oui** (`SignerUnavailableError`) | — |

**Interopérabilité vérifiée** (tests `test_engines_are_interoperable_from_the_same_seed` et
`test_ml_dsa_interoperability_with_openssl`) : à graine identique, `cryptography` et `dilithium-py`
produisent la **même clé publique** (1952 o) et chacun valide les signatures (3309 o) de l'autre ;
le CLI OpenSSL 3.5.7 valide aussi nos signatures et inversement. Les moteurs sont donc
interchangeables **parce que** la clé privée stockée est la graine, pas la clé expansée.
liboqs n'est pas retenu : même algorithme, mais compilation C à maintenir sans bénéfice vs OpenSSL.
Limites : signature « pure » ML-DSA, contexte vide, mode randomisé (hedged) ; toute évolution
(contexte, pré-hachage) doit repasser les tests croisés.

## 2. Cycle de vie des clés privées
- **Génération** : graine aléatoire (`os.urandom`), clé publique dérivée ; `key_id = SHA-256(clé publique)`.
- **Conservation** : un fichier par clé (`<org>.<key_id[:16]>.key`), création exclusive, mode 0600, volume
  dédié `/data/ledger` appartenant à un utilisateur non root ; **jamais** en base, en journal ni dans l'API.
- **Sauvegarde** : `python -m app.cli ledger-key-backup` → graine chiffrée (scrypt + AES-256-GCM, liée à
  l'organisation et à la clé), passphrase ≥ 16 caractères fournie hors ligne (`QAIROS_KEY_PASSPHRASE`) et
  conservée séparément de la sauvegarde ; `ledger-key-restore` vérifie que la clé restaurée correspond au `key_id`.
  Procédure : sauvegarder à chaque création/rotation, copie hors site, test de restauration trimestriel.
- **Perte** : le scellement est refusé (409) ; aucune régénération silencieuse ; restauration ou rotation par un humain.
- **Rotation** (`POST /ledger/keys/rotate`, permission humaine `ledger.seal`) : la clé active devient `retired`,
  ses blocs restent valides ; recommandée annuellement et à chaque départ d'un administrateur ayant accès au volume.
- **Révocation** (`POST /ledger/keys/{id}/revoke`, motif obligatoire, `compromised_since` optionnel) : les blocs
  signés à partir de cette date sont **invalides** ; les précédents restent valides avec avertissement
  (« à réattester ») ; une nouvelle clé active est créée immédiatement. Toutes ces actions sont au journal d'audit.
- **Reste à faire** : chiffrement de la graine au repos par une clé externe (KMS/HSM ou passphrase au démarrage),
  réattestation automatique des blocs antérieurs à une compromission, alerte d'expiration de rotation.

## 3. Ancrage externe — architecture cible (Phase 5)

### 3.1 Menace visée
Un attaquant contrôlant **PostgreSQL, le stockage des preuves et l'hôte du Core** (donc aussi les clés de
signature) peut réécrire tout le registre de façon cohérente : preuves, Merkle, chaînage, signatures valides.
Aucune vérification interne ne le détecte. Il faut donc **un témoin hors de son périmètre**, en ajout seul.

### 3.2 Ce qui est ancré
À chaque scellement, un **enregistrement d'ancrage** minimal :
`{org_id, block_index, block_hash (tête de chaîne), merkle_root, key_id, horodatage}`.
À chaque création / rotation / révocation de clé : `{org_id, key_id, empreinte de la clé publique, événement}`
(détecte le remplacement de clé). Plus un **battement quotidien** (tête courante) : l'absence de battement
déclenche une alerte (détecte la suppression silencieuse de l'ancrage).

### 3.3 Où (domaines de confiance indépendants, gratuits)
| Puits | Garantie | Mise en œuvre |
|---|---|---|
| **A. Horodatage RFC 3161** (TSA reconnue, ex. freeTSA ou TSA de l'organisation) | preuve d'existence datée, vérifiable hors ligne avec le certificat de la TSA | jeton `.tsr` conservé par le service d'ancrage et exporté |
| **B. Dépôt Git distant en ajout seul** (compte de dépôt dédié, branche protégée, commits signés) | historique public ou privé non réécrivable par le Core | un commit par ancrage, identifiants **push-only** détenus par le seul service d'ancrage |
| **C. Attestation hors ligne** | témoin humain indépendant | export signé hebdomadaire de la tête, envoyé / imprimé / conservé par l'auditeur |
Recommandation : **A + B** automatiques, **C** pour la gouvernance. Les trois sont indépendants de
PostgreSQL et du stockage des preuves ; il faut compromettre au moins deux domaines pour passer inaperçu.

### 3.4 Composants
- **Service d'ancrage `qairos-anchor`** : processus séparé (hôte et identifiants distincts), consomme l'événement
  `ledger.sealed` de la boîte d'envoi du Core (mécanisme d'événements existant) via une API en lecture seule ;
  publie vers les puits ; réessaie avec reprise ; n'a **aucun** accès en écriture à la base du Core.
- **Table `ledger_anchors`** (org, block_index, head_hash, sink, référence, état, date) : **simple index de
  confort**. Elle n'est **jamais** la source de vérité (l'attaquant peut la modifier).
- **Vérification externe** `GET /ledger/verify?external=true` et outil autonome `qairos-verify` (sans base) :
  relit les puits (jetons TSA, commits Git), puis contrôle pour chaque ancrage que (1) le bloc de même indice
  existe avec le même `block_hash` ; (2) la chaîne actuelle est au moins aussi longue que le dernier ancrage
  (détecte la troncature) ; (3) la clé publique ancrée correspond à celle qui valide les blocs ; (4) aucun
  battement ne manque. Écart ⇒ `first_invalid` + niveau d'alerte « réécriture suspectée ».
- **Export de lot** (`GET /ledger/export`) : blocs, entrées, clés publiques, pour vérification par un tiers.

### 3.5 Limites résiduelles
- Entre deux ancrages, une réécriture de la queue de chaîne est possible (fenêtre = délai d'ancrage ; à
  ancrer à chaque scellement). Un attaquant maître des **trois** puits n'est pas détecté (hors modèle).
- Le TSA et Git prouvent l'existence d'une tête à une date, pas le contenu des preuves (ce rôle revient au Merkle).
- Dépendance réseau : l'indisponibilité d'un puits n'empêche pas de sceller ; l'ancrage est mis en file et signalé « en retard ».

### 3.6 Plan Phase 5 (critères d'acceptation)
1. Table `ledger_anchors`, tâche Celery d'ancrage déclenchée par `ledger.sealed`, puits Git + RFC 3161.
2. Tests : réécriture complète (preuves, blocs, clés régénérés par un attaquant simulé) **détectée** par
   `verify?external=true` ; troncature détectée ; remplacement de clé détecté ; puits indisponible → ancrage en retard, pas d'échec.
3. Outil autonome `qairos-verify` documenté, testé sur un export, utilisable par l'auditeur sans accès à la base.
4. Procédure d'exploitation : rotation des identifiants des puits, surveillance du battement.
