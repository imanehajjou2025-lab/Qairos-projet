# Phase 5B — Stabilisation finale (2026-12-24)

État : `VALIDATED` (2026-12-24, avec 5A).

## 1. Suites de tests
- Service IA : **83 réussis**, 18 ignorés (tests réels désactivés).
- Core : **772 réussis, 10 ignorés, 0 échec (27 min, code final)**.
- Les éléments S1 à S9 de `docs/STABILISATION_PLAN.md` étaient déjà traités (sauf S2, partiel : rapports réels ZAP et
  Checkov non produits ; OpenVAS écarté). Ils ne sont pas refaits.

## 2. Scénario de bout en bout (`scripts/e2e_stack.py`)
Pile Docker **neuve**, base vide (projet Compose séparé `qairos-5b`) : 17 migrations appliquées sans erreur, puis
utilisateurs, périmètre, scan réel des deux laboratoires, CBOM CycloneDX 1.6, Q-CLOCK par le worker (le laboratoire
hérité est « en retard » pour X = 25 ans), preuve, scellement et vérification ML-DSA, analyse IA et flux SSE avec
Qwen2.5-7B réel, plan de migration (brouillon), approbation par un analyste refusée (**403**).

Le plan de migration a d'abord échoué (délai dépassé, voir § 3), il a réussi au second essai après correction
(**HTTP 201 en 449 s**) ; les autres étapes ont réussi au premier essai. Le validateur du Core a rejeté une étape
proposant `TLSv1.2` comme cible (non conforme à FIPS 203/204/205 ou hybride).

## 3. Défauts trouvés et corrigés
| Défaut | Correction |
|---|---|
| Plan de migration au-delà du délai : l'élargissement de 4F (contexte 3 500, sortie 1 536) s'appliquait à toutes les tâches | Réservé à la base de connaissances (`AI_KNOWLEDGE_MAX_*`) ; les autres tâches reviennent à 2 000 / 1 024 ; délais 840 s (IA) et 900 s (Core) |
| `scripts/e2e_stack.py` non rejouable (noms en double) et plantait sur une étape en échec | Noms uniques, contrôle d'approbation sauté si le plan n'existe pas |
| Alertes HIGH corrigeables dans les images (openssl, glibc, zstd, shadow) | `apt-get upgrade` dans les deux Dockerfile |
| `pypdf` 6.x (lit des PDF importés par les utilisateurs) | `pypdf >= 7.2` (7.4.2) ; tests de la base de connaissances verts |
| Outils de build vulnérables (`setuptools`, `wheel`, `jaraco.context`) | Mis à jour dans les images |

## 4. Revue de sécurité
- **Secrets** (Gitleaks 8.30.1, 151 commits) : 8 alertes, toutes des faux positifs (mot `key_exchange` dans des tests,
  valeur de test de `JWT_SECRET`). Aucun secret réel trouvé.
- **Dépendances** (Trivy 0.70.0) : `package-lock.json` sans vulnérabilité HIGH/CRITICAL ; images Core et IA : **0** sur
  les paquets Debian après correction. **1** alerte restante, faux positif : la copie de `setuptools` 70.3.0 embarquée
  dans `pip` (inventaire `bom.cdx.json`), la version installée est 84.2.1.
- **Configuration** : 3 alertes « conteneur en root » sur des images utilitaires locales (cible de laboratoire
  volontairement faible, image de test de l'agent, image OCR). Les images Core et IA tournent sans privilège root.
- Cloisonnement par organisation et matrice routes × rôles : couverts par la suite de tests.

## 5. Limites
- IA sur CPU : environ 7 à 8 min pour le plan de migration.
- La confirmation Bitcoin de l'ancrage 5A est constatée (bloc 981348) sans nœud Bitcoin local (en-tête lu sur un explorateur).
- S2 partiel (ZAP, Checkov sans rapports réels) ; frontend des phases 6 à 8 incomplet ; liaison avec le PC de
  l'entreprise de démonstration non faite (prévue à la fin).
- Gitleaks utilisé avec l'étiquette `latest` (version 8.30.1) : non épinglé.
