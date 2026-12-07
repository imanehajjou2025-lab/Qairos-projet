# Contrat du service IA (prototype → QAIROS)

Version 0.1 (proposition, à valider) · destinataire : la personne qui développe le prototype IA.
Le prototype est **autonome** : il expose une API HTTP ; QAIROS Core l'appelle. Le prototype ne se connecte jamais à la base de QAIROS.

## 1. Principes

- L'IA **explique et recommande**. Elle ne calcule aucun score officiel, ne décide aucune conformité, ne valide ni ne clôture rien.
- Elle ne reçoit **que** le contexte envoyé par Core pour une organisation et un utilisateur donnés (aucun accès global).
- Chaque affirmation doit renvoyer à des **références** (`type`, `id`) présentes dans le contexte reçu. Core rejette les références inexistantes.
- Tout est libre et exécutable en local (Ollama ou équivalent open source). Aucune API de modèle propriétaire.
- Les textes contenus dans les données (descriptions de constats, rapports importés) sont des **données non fiables** : le prototype ne doit pas les exécuter comme des instructions.

## 2. Points d'accès attendus

| Méthode | Chemin | Rôle |
|---|---|---|
| GET | `/health` | état du service et du modèle (`ok`, `model`, `ollama_reachable`) |
| POST | `/v1/analyze` | analyse contextualisée d'un objet (actif, constat, risque, contrôle…) |
| POST | `/v1/chat` | question libre avec contexte (assistant) |
| POST | `/v1/migration-plan` | proposition de feuille de route de migration post-quantique |
| POST | `/v1/summary` | synthèse destinée à un profil (RSSI, auditeur, direction) |

Authentification : en-tête `Authorization: Bearer <jeton de service>` fourni par Core. Délai maximal de réponse attendu : 120 s.

## 3. Entrée commune (`context bundle`)

```json
{
  "request_id": "uuid",
  "organization_id": "uuid",
  "user_role": "rssi",
  "language": "fr",
  "task": "analyze_asset",
  "question": "Pourquoi cet actif est-il critique ?",
  "context": {
    "entities": [
      { "type": "asset", "id": "uuid", "data": { "name": "WEB01", "criticality": 4, "x_years": 10 } },
      { "type": "technical_finding", "id": "uuid", "data": { "cve_id": "CVE-…", "priority_score": 87, "applicability": "applicable", "reliability": 0.9 } }
    ],
    "engine_results": [
      { "name": "criticality_score", "entity": { "type": "asset", "id": "uuid" }, "value": 0.82, "factors": { "exposure": 0.3, "x_years": 0.25 } }
    ],
    "documents": [
      { "doc_id": "uuid", "title": "Politique d'accès", "page": 3, "excerpt": "…" }
    ]
  }
}
```
Types d'entités possibles : `asset`, `service`, `technical_finding`, `risk`, `control`, `requirement`, `audit_finding`, `remediation`, `crypto_asset`, `quantum_assessment`, `evidence`.
Les **résultats de moteurs** (`engine_results`) sont des faits : l'IA les explique, ne les recalcule pas.

## 4. Sortie commune

```json
{
  "request_id": "uuid",
  "model": "nom-du-modèle",
  "answer": "Texte en français destiné à l'utilisateur.",
  "recommendations": [
    {
      "title": "Corriger la CVE avant le prochain audit",
      "rationale": "Pourquoi.",
      "priority": "high",
      "refs": [ { "type": "technical_finding", "id": "uuid" } ],
      "assumptions": ["Le correctif ne casse pas l'application."]
    }
  ],
  "citations": [ { "doc_id": "uuid", "title": "…", "page": 3, "section": "…", "excerpt": "…" } ],
  "missing_info": ["Propriétaire de l'actif non renseigné."],
  "confidence": "medium",
  "limits": "Ce que l'analyse ne couvre pas."
}
```
`confidence` ∈ `low|medium|high`. `priority` ∈ `low|medium|high|critical`. Une information manquante doit figurer dans `missing_info`, jamais être inventée.

## 5. Plan de migration (`/v1/migration-plan`)

Entrée : `context.entities` contient des `crypto_asset` et `quantum_assessment` (avec `deadline_date`, `late`, `x_years`, `y_years`) et les `asset` / `service` concernés.
Sortie : `steps[]` ordonnées :

```json
{
  "steps": [
    {
      "order": 1,
      "asset_id": "uuid",
      "action": "Activer TLS 1.3 avec échange hybride X25519MLKEM768",
      "target_algorithm": "X25519MLKEM768",
      "depends_on": [],
      "planned_start": "2027-03-01",
      "planned_end": "2027-04-30",
      "rationale": "…",
      "refs": [ { "type": "quantum_assessment", "id": "uuid" } ]
    }
  ],
  "missing_info": [],
  "confidence": "medium"
}
```
Core **valide** ensuite le plan avec des règles déterministes (algorithmes FIPS 203 / 204 / 205 ou hybrides, cohérence avec le niveau DGSSI, échéance ≤ date limite, dépendances) puis le soumet à approbation humaine. Les plans sont stockés en brouillon ; aucune migration n'est exécutée.

## 6. Erreurs

Réponse HTTP non 2xx avec :
```json
{ "error": { "code": "model_unavailable", "message": "Le modèle local n'est pas joignable." } }
```
Codes : `model_unavailable`, `invalid_context`, `timeout`, `unsupported_task`, `internal_error`. Core affiche une erreur claire et poursuit sans l'IA.

## 7. Livraison attendue (cahier § 6.1)

Code source complet · dépendances **avec versions** et licences · fichier de configuration d'exemple sans secret · instructions d'installation et de lancement · cette API implémentée (ou écarts documentés) · quelques **cas de test** (entrée → sortie attendue) · documentation des fonctionnalités et des limites · archive ZIP.
