# Vérification du registre ML-DSA-65 et du Monte Carlo (Phase 3 bis)

## 1. Registre de preuves — ce qui est vérifié
| Point | Méthode | Résultat |
|---|---|---|
| Conformité FIPS 204 (ML-DSA-65) | tailles : clé publique 1952 o, clé secrète 4032 o, signature 3309 o ; **interopérabilité croisée avec OpenSSL 3.5.7** (implémentation indépendante) : signature OpenSSL vérifiée par `dilithium-py`, signature `dilithium-py` vérifiée par OpenSSL | OK (test `test_ml_dsa_interoperability_with_openssl`, ignoré si OpenSSL < 3.5) |
| liboqs ↔ dilithium-py | **non vérifié** : liboqs n'est pas installé ici ni dans l'image Docker. Les deux suivent FIPS 204 final, donc compatibles en principe ; un test croisé reste à faire dès que liboqs est compilé | OUVERT |
| Clés | génération par organisation ; clé privée dans un fichier créé en exclusivité, mode 0600 (vérifié sous Linux/Docker : `-rw------- qairos`) ; clé publique + `key_id` (SHA-256) en base ; **perte de la clé privée → refus de sceller (409), aucune régénération silencieuse** ; l'historique reste vérifiable | OK |
| Modification d'une preuve (fichier ou empreinte) | tests : localisée au bloc et à l'entrée | OK |
| Suppression d'une preuve / d'une entrée / d'un bloc intermédiaire | tests : détectée (preuve supprimée, nombre d'entrées, index discontinu) | OK |
| Réorganisation (entrées d'un bloc, blocs entre eux) | tests : détectée (racine de Merkle, chaînage) | OK |
| Chaînage, Merkle | séparation de domaine feuille/nœud, arbres de 1 à 257 feuilles, preuves d'inclusion, ordre significatif | OK |
| Signature liée à la clé et au message | autre clé, clé tronquée, message modifié, signature tronquée | OK |

### Limites connues (à traiter avant tout usage en production)
1. **Troncature de la fin de chaîne** : supprimer les derniers blocs laisse une chaîne interne valide.
   Parade ajoutée : `GET /ledger/verify?expected_head=<hash>` compare à une tête **ancrée hors base** ;
   l'ancrage lui-même (publication périodique du `head_hash`) reste à organiser.
2. **Attaquant ayant l'écriture en base ET l'accès au système de fichiers** : il pourrait régénérer clé
   et signatures. Seul un ancrage externe de la clé publique et de la tête de chaîne l'empêche.
3. **Clé privée non chiffrée au repos** (protection : droits du fichier et volume Docker). À renforcer
   (KMS / passphrase) ; pas de rotation de clés ni de sauvegarde automatisées.
4. `dilithium-py` est une implémentation pure Python **non résistante aux canaux auxiliaires** ni
   auditée ; acceptable pour la démonstration, **à remplacer par liboqs** pour la production.
5. Droits 0600 non vérifiables sous Windows (développement local).
**Conclusion : fonctionnel et testé, pas prêt pour la production.**

## 2. Monte Carlo — ce qui est vérifié
- Reproductibilité : même graine → mêmes tirages ; valeur de référence figée de `random.Random(graine)`.
- Justesse : l'estimation de P(exposé) reste à moins de 4 erreurs types de la valeur **analytique**
  (la CDF est linéaire par morceaux), 5 couples (X, Y) × 4 graines, N = 10 000.
- Convergence : erreur ∝ 1/√N (rapport N = 1 000 / 16 000 entre 2,5 et 6, attendu ≈ 4) ; RMSE < 0,006 à N = 16 000.
- Absence de biais sur 40 graines ; distance de Kolmogorov-Smirnov sous le seuil à 1 % ; masse de queue (> 30 ans) = 10 %.
- Échéance d* : dispersion < 0,5 an entre graines ; décroissante avec X.
- Décision : **`random.Random` conservé, NumPy non ajouté** (Mersenne Twister suffisant, aucune
  charge qui le justifie). Précision au réglage par défaut (N = 10 000) : erreur type ≤ 0,005
  (intervalle à 95 % ≈ ±0,01).
- Constat honnête : X et Y étant déterministes, P(exposé) est calculable **sans simulation**
  (`cdf_at`). Le Monte Carlo n'apporte de valeur que si X ou Y deviennent des variables aléatoires
  (incertitude d'estimation) ; à décider avant la Phase 5.
