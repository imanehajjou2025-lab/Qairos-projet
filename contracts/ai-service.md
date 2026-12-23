# Contrat du service IA (prototype → QAIROS)

Version 1.1 (4A) · implémentée par `ai/qairos_ai/` (service réel) ; le prototype tiers éventuel devient un fournisseur optionnel.
Le service est **autonome** : il expose une API HTTP ; QAIROS Core l'appelle. Il ne se connecte jamais à la base de QAIROS. Les ajouts v1.1 sont **rétrocompatibles** (voir § 8).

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

## 8. Contrat v1.1 (sous-phase 4A) — ajouts

**Entrée** : `user_id` (obligatoire) s'ajoute à `organization_id` : les quotas sont comptés par organisation **et** par utilisateur.

**Sortie** : champ additionnel `meta` (`assistant`, `prompt` + `prompt_sha256`, `provider`, `attempts[]` avec durées de chargement / préremplissage / génération, `usage` en jetons, `context_trimmed`, `injection_signals`, `latency_ms`). Le Core l'ignore pour ses décisions.

**Streaming** : `POST /v1/{analyze|chat|summary|migration-plan}/stream` → `text/event-stream`.
Événements : `start` · `delta` (`text`, `attempt`) · `retry` (sortie invalide, relance) · `result` (réponse **validée**, identique au corps de l'endpoint non-flux) · `error` (`code`, `message`, `status`).
Seul `result` fait foi : les `delta` sont une prévisualisation du JSON brut et ceux d'un essai précédant un `retry` doivent être ignorés. Une sortie tronquée ou invalide ne produit **jamais** de `result`.
Fermer la connexion = annuler : la génération est interrompue, le créneau libéré, les jetons consommés comptés.

**Autres points d'accès** : `GET /v1/stats` (compteurs du processus), `GET /v1/quota/{org}/{user}` (consommation courante). `GET /health` ajoute `provider`, `model_available`, `quota_backend`, `quota_reachable`, `prompts`.

**Codes d'erreur ajoutés** (corps `{"error": {"code", "message"}}`) :

| HTTP | code | Signification | Réaction du Core |
|---|---|---|---|
| 400 | `invalid_context` | contexte mal formé (`user_id` absent…) | erreur claire |
| 401 | `unauthorized` | jeton de service invalide | erreur claire |
| 413 | `context_too_large` | contexte ou question hors plafond | erreur claire |
| 429 | `quota_exceeded` (+ `Retry-After`) | quota requêtes/h ou jetons/jour (utilisateur ou organisation) | 429 à l'utilisateur |
| 499 | `cancelled` | client parti | — |
| 502 | `output_truncated` | limite de jetons atteinte : sortie rejetée | 502 |
| 502 | `invalid_output` | JSON/schéma invalide après les essais bornés | 502 |
| 502 | `context_overflow` | fenêtre du modèle saturée : sortie non fiable | 502 |
| 503 | `busy` (+ `Retry-After`) | moteur occupé, file d'attente dépassée | 503 |
| 503 | `quota_unavailable` | compteur partagé (Valkey) indisponible : **échec fermé** | 503 |
| 503 | `model_unavailable` | Ollama injoignable ou modèle absent | 503 |
| 504 | `timeout` | délai global ou d'inactivité dépassé | 503 |

Le service ne modifie jamais les références (`refs`, `citations`) : leur vérification reste au Core.

### 8.x Relais SSE côté Core (jusqu'au client)

Le Core expose `POST /api/v1/ai/{analyze|chat|summary|migration-plan}/stream` (mêmes droits `ai.use`,
mêmes entrées que les routes non diffusées). Réponse `text/event-stream` :

| Événement | Contenu | Remarque |
|---|---|---|
| `start` | `{request_id, model, ...}` | relayé du service |
| `delta` | `{text}` | aperçu uniquement, **ne fait pas foi** |
| `retry` | `{attempt, reason}` | nouvel essai côté service ; l'aperçu précédent est à effacer |
| `: ping` | commentaire SSE | battement (service : toutes les 10 s) ; permet de détecter le départ du client pendant le préremplissage |
| `result` | `AnalysisOut` / `PlanOut` | émis **après** validation par le Core et enregistrement du brouillon |
| `error` | `{status, message}` | aucun brouillon créé ; la requête est tracée |

Départ du client : le générateur est fermé, la connexion amont se ferme, le service annule la
génération (slot et quota libérés) et la requête est tracée avec le code `cancelled`.

## 9. Contrat v1.1 (sous-phase 4B) — base de connaissances

La base de connaissances (documents, passages, vecteurs) **vit dans le Core** ; le service IA reste sans état.

### 9.1 `POST /v1/embed`

Entrée : `{"texts": ["…", …]}` — 1 à 32 textes non vides de 6 000 caractères au plus (413 au-delà, 400 si invalide).
Sortie : `{"model": "bge-m3", "dim": 1024, "embeddings": [[…], …]}` — un vecteur normalisé par texte, dans l'ordre.
Le service nettoie les textes (caractères de contrôle) et ne conserve rien. Modèle indisponible → 503 `model_unavailable`.

### 9.2 Tâche `ask-knowledge` (`POST /v1/ask-knowledge`, SSE `/v1/ask-knowledge/stream`)

Même enveloppe que les autres tâches ; `context.documents[]` porte les **passages retenus par la recherche du Core** :
`{doc_id, title, page, excerpt}` où `doc_id` est l'identifiant du **passage** (`chunk_id`). La sortie est `AnswerOut` ;
chaque `citations[].doc_id` doit être un `doc_id` fourni et `excerpt` une reprise **mot pour mot** (25 mots au plus).
Les extraits sont des données non fiables : le service neutralise ceux qui ressemblent à des instructions
(signalé dans `missing_info` et `meta.neutralized_fields`). Les extraits sont retirés en dernier si le contexte dépasse la limite.

### 9.3 Ce que le Core vérifie (jamais l'IA)

1. **Avant** la recherche : organisation (+ corpus commun `org_id NULL`) et classification autorisée au rôle ;
2. **Abstention** : si aucun passage n'atteint `kb_min_cosine` (0,53 par défaut, recalibré en 4F sur le corpus réel avec bge-m3 : questions du corpus ≥ 0,57, hors corpus ≤ 0,49 ; réglable) — ou, sans embeddings,
   `kb_min_lexical` — le Core répond « information non disponible » **sans appeler le modèle** ;
3. **Citations** : un `doc_id` absent de la recherche, ou un extrait qui n'est pas une sous-chaîne du passage
   (au moins 4 mots, comparaison sans accents ni ponctuation), est écarté ; sans citation vérifiée, la réponse est
   marquée `grounded=false` et `confidence=low`. Deux réparations déterministes du Core (4F, `verification.repaired_citations`
   et `verification.derived_citations`) : (a) un extrait **paraphrasé** dont le `doc_id` est valide est remplacé par la phrase
   littérale du passage qui contient au moins 60 % de ses mots-clés ; (b) si le modèle ne fournit **aucune** citation valide,
   le Core déduit au plus 3 citations littérales (`derived: true`) des phrases de la réponse — sauf celles qui disent que
   l'information manque — et plafonne la confiance à `medium` ; l'interface doit inviter à les relire ;
4. **Nombres** : tout nombre de la réponse absent des extraits et de la question est signalé dans `missing_info`.

## 10. Contrat v1.2 (sous-phases 4D et 4E) — ajouts

Ajouts uniquement : un client v1.1 continue de fonctionner.

### 10.1 Tâches de reporting (4D)
`POST /v1/compliance-gaps`, `/v1/risk-impact`, `/v1/audit-prep` (prompt `reporting.v1`, sortie `AnswerOut`).
Le Core construit le contexte à partir de ses moteurs et de ses tableaux de bord, **limité aux sections que le
rôle de l'appelant peut voir** ; l'IA met en mots, elle ne recalcule rien. `/v1/summary` reçoit désormais
uniquement les sections du rôle réel de l'appelant (un profil plus riche que le sien est refusé par le Core, 403).

### 10.2 Mémoire de conversation (4E)
`context.conversation` (facultatif) : `{summary: str ≤ 1600 car., turns: [{role: user|assistant, text ≤ 800 car.}] ≤ 8}`.
C'est une **donnée non fiable** : nettoyée et neutralisée comme les autres champs, retirée en premier si le contexte
dépasse la limite, et jamais une source de faits (elle sert seulement à comprendre « cet actif », « et pour la loi 09-08 ? »).

### 10.3 API du Core (`/api/v1/ai/…`)
| Route | Rôle |
|---|---|
| `POST /report` `{kind: compliance_gaps|risk_impact|audit_prep, framework_id?, question?}` | rapport GRC adapté au rôle (403 hors des sections du rôle) |
| `POST /analyses/{id}/recommendations/{i}/remediation` | transforme une recommandation vérifiée en remédiation `source=ai` sans responsable ni échéance (`risk.write` requis ; une seule fois) |
| `POST /conversations`, `GET /conversations`, `GET/DELETE /conversations/{id}` | dialogues **privés à leur auteur** (autre utilisateur, même organisation ou non : 404) |
| `POST /conversations/{id}/messages` | un tour de parole : route l'intention (`knowledge`, `summary`, `entity`, `chat`, `clarify`), conserve la question puis la réponse |
| `POST /conversations/{id}/messages/stream` | même tour en SSE : `user`, puis `start`/`delta`, puis `result` (réponse validée) ou `error` |

Le routage et la résolution des références sont **déterministes côté Core** (jamais décidés par le modèle). Une
référence sans objet connu (« cet actif » sans actif évoqué) donne une demande de précision, sans appel au modèle.
Les rapports d'un rôle (`summary`, `compliance-gaps`, `risk-impact`, `audit-prep`) ne sont lisibles que par leur auteur.
