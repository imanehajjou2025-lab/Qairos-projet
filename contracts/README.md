# Contrats partagés qairos-core ↔ qairos-ai

Toute modification de ce dossier passe par une **pull request relue par les deux membres**.

| Fichier | Contenu | Statut |
|---|---|---|
| `observation.schema.json` | Lot d'observations envoyé à `POST /api/v1/observations` | v1.1 — types `configuration`, `software`, `secret` ajoutés (rétrocompatible) |
| `examples/observations.openvas.json` | Exemple valide (OpenVAS + Amass) | v1.0 |
| `ai_answer.schema.json` | Réponse de l'assistant `{answer, citations[], missing_info[], confidence}` | à écrire (P13) |
| `openapi-core.yaml` | OpenAPI de qairos-core (généré par `scripts/export_contracts.py`, vérifié par test) | généré |
| `openapi-ai.yaml` | OpenAPI de qairos-ai | M2 |
| `demo/` | Jeu de démo (2 organisations, ~15 actifs, 3 services…) | à écrire (P13) |

## Règles du contrat d'observation

- Le lot porte un `scope_id` : **chaque cible doit appartenir au périmètre** (et pas à ses exclusions),
  sinon tout le lot est refusé (422) avec la liste des cibles en cause.
- La **déduplication** est faite par qairos-core :
  `dedup_key = sha256(source_tool | type | cible normalisée | port | identifier)`.
  Une observation déjà connue n'est pas recréée : `last_seen` est mise à jour et la nouvelle
  provenance (outil, version, `raw_ref`, `sha256`, date) est **ajoutée** à son historique.
- Le **rattachement** aux actifs est fait par qairos-core : correspondance exacte IP / hostname /
  FQDN → `confirmed` ; même /24 ou sous-domaine → `uncertain` (file de l'analyste).
- Le contenu de `normalized`, `title`, `raw_ref` est traité comme **donnée non fiable**.
- qairos-ai s'authentifie avec un compte de service de rôle `ai_service` (jeton à durée limitée émis par
  `POST /users/{id}/service-token`, révocable) ; ce rôle ne peut ni approuver, ni valider, ni clôturer.
