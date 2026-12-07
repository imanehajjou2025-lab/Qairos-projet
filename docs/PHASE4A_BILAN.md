# Bilan de la sous-phase 4A — moteur IA réel

Statut : **COMPLETED_PENDING_VALIDATION**. Date : 2026-12-07. 4B n'est pas commencée.

## 1. Fonctionnalités réellement opérationnelles
Service `ai/qairos_ai/` (FastAPI), testé avec le **vrai Qwen2.5-7B via Ollama** :
- **Interface `LLMProvider`** : `OllamaProvider` (réel) et `MockProvider` (tests) interchangeables par `AI_PROVIDER` / `AI_MODEL` ; ni les assistants ni le Core ne changent. Le prototype de la camarade pourra devenir un troisième fournisseur (non écrit, non nécessaire).
- **Endpoints** `/v1/analyze|chat|summary|migration-plan` + variante `/stream` (SSE), `/health`, `/v1/stats`, `/v1/quota/{org}/{user}`. Jeton Bearer comparé en temps constant.
- **Prompts versionnés** (`analyst.v1`, `quantum.v1`, `reporting.v1`, empreinte SHA-256 renvoyée) ; partie statique d'abord pour permettre au moteur de réutiliser son cache de préremplissage.
- **Sorties structurées** : schéma JSON passé au décodage contraint d'Ollama, puis **revalidation Pydantic**, nettoyage des caractères de contrôle/invisibles, jusqu'à 2 essais bornés (relance annoncée par un événement `retry`).
- **Streaming** : seul l'événement `result` (émis après validation) fait foi ; une sortie tronquée ou invalide ne produit jamais de `result`.
- **Annulation, déconnexion, délais, troncature** : fermeture du flux amont (Ollama arrête de calculer), libération du créneau, comptage des jetons partiels ; délai global, délai « premier jeton » (préremplissage CPU) distinct du délai d'inactivité ; `output_truncated` jamais accepté ni relancé ; `context_overflow` détecté via `prompt_eval_count`.
- **Quotas partagés** (Valkey, scripts Lua atomiques, horloge du serveur Valkey) : requêtes/heure et jetons/jour **par utilisateur et par organisation** (clé utilisateur contenant l'organisation), créneaux de génération communs à toutes les instances avec bail expirant (instance morte), **échec fermé** si Valkey est indisponible. Mode `memory` mono-instance refusé en production.
- **Garde-fous** : plafonds (contexte, question, chaînes), réduction déclarée du contexte (jamais silencieuse), nettoyage (invisibles, jetons de gabarit, faux marqueurs), séparation instructions/données (JSON entre marqueurs aléatoires par requête), signaux d'injection journalisés (jamais l'unique défense), question libre ignorée pour les plans de migration, aucun outil, aucun accès au Core.
- **Core** : identité de l'utilisateur transmise (`user_id`), 429 (quota) et 502 (sortie inutilisable) distincts du 503 (indisponible), délai Core 600 s. Références, citations, validateur de plans, droits, cloisonnement, traçabilité inchangés.
- **Inventaire** `knowledge_sources/INVENTORY.csv` : `source_verified`, `rights_verified`, `ingestion_approved` séparés (+ `*_by`, `sha256`, `usage_conditions`). Dossier exclu de Git et Docker.

## 2. Tests exécutés (résultats exacts)
| Suite | Résultat |
|---|---|
| Service IA (`ai/`, sans modèle) | **82 collectés : 73 réussis, 0 échec, 9 ignorés** (les 9 exigent le vrai modèle) — 76 s |
| Core, suite complète | **407 collectés : 405 réussis, 0 échec, 2 ignorés** (tests Core + vrai modèle) — 733 s ; ruff propre |
| dont nouveaux tests Core → vrai service HTTP (fournisseur simulé) | 15 réussis (`test_p4a_real_service.py`) |
| Vrai modèle, service seul (`-m real_model`) | **9/9 réussis** en deux passes : 1re passe 7 réussis, **2 échecs** (voir ci-dessous), corrigés puis relancés avec succès |
| Vrai modèle, Core → service → Qwen2.5-7B | **2/2 réussis** (analyse tracée en brouillon ; plan validé par le Core, approbation refusée à l'analyste) |
| Quotas contre Valkey réel | 6 contrats × (mémoire, Valkey) + 4 tests Valkey : cohérence entre 2 instances, atomicité (80 appels concurrents → exactement 10 admis), échec fermé |
| Déconnexion TCP réelle (uvicorn) | 2 réussis (flux et non-flux) : génération annulée, créneau libéré |

**Défauts trouvés par le vrai modèle, absents des tests simulés** (corrigés, avec tests de non-régression) :
1. Mon filtre de schéma supprimait la propriété nommée `title` : **100 % des réponses réelles rejetées**. Le schéma est aussi déplié (Ollama n'applique pas `required` aux objets référencés).
2. Délais par défaut incompatibles avec la vitesse CPU (prefill > délai d'inactivité).
3. Une question hors sujet faisait renvoyer un plan vide → la question est ignorée pour les plans.
4. Test d'injection : erreur d'encodage de ma sortie console (défaut du test, pas du service).

## 3. Mesures réelles (Qwen2.5-7B Q4_K_M, Ollama, CPU seul, `docs/bench/bench-qwen2.5-7b.json`)
Machine : i7-1355U, 16 Go. **RAM disponible mesurée : ~1,0 à 1,6 Go pendant les mesures** (modèle chargé = 5,07 Go ; Chrome, Docker et le reste occupent le reste) : la machine est sous pression mémoire, ce qui explique en partie la variabilité.

| Scénario | Prompt (jetons) | Sortie | Chargement | Préremplissage | Génération | Total |
|---|---|---|---|---|---|---|
| froid, petit | 1 162 | 310 | 21,9 s | 132,5 s | 2,2 jetons/s | **297 s** |
| chaud, petit | 1 150 | 398 | 0,03 s | 42,7 s (cache de préfixe) | 2,4 jetons/s | **211 s** |
| chaud, moyen (6 entités) | 1 578 | 527 | — | 85,0 s | 2,4 jetons/s | **307 s** |
| chaud, grand (14 entités → 5 retirées, déclaré) | 1 895 | 618 | — | 131,5 s | 3,2 jetons/s | **328 s** |

Mesures complémentaires : débit de préremplissage 7,6 à 11,6 jetons/s selon `num_thread` (essai bruité, aucune conclusion) ; génération 2,2–3,8 jetons/s (5,5 mesurés lors du premier essai, machine moins chargée) ; arrêt effectif d'Ollama après annulation (requête minuscule : 1,2 s après déconnexion, 10,2 s après délai) ; 2 requêtes simultanées sérialisées par le créneau.
**Conclusion honnête** : une analyse prend **3,5 à 5,5 minutes** sur cette machine. C'est utilisable en tâche de fond ou en flux, **pas en interactif**. Leviers : libérer de la RAM, `qwen2.5:1.5b` pour les tâches légères, modèle plus petit (comparaison Qwen3-4B prévue en 4F), GPU/machine plus puissante.

## 4. Limitations restantes
- Latence de plusieurs minutes (ci-dessus) ; une seule génération à la fois (`AI_MAX_CONCURRENT_GENERATIONS=1`) ; pas de file équitable (attente par sondage 0,2 s, FIFO non garanti).
- Le Core appelle le service en **mode non-flux** : le flux SSE existe et est testé côté service, mais n'est pas relayé jusqu'à l'utilisateur (prévu 4E).
- Qualité rédactionnelle du 7B non évaluée (jeu de référence prévu en 4F). Observé : types de références parfois inventés (`cve`), filtrés par le Core.
- Aucune base de connaissances ni citation : `citations` toujours écartées (4B).
- Compteur de jetons : exact pour les générations terminées, estimé (caractères/3) pour les générations annulées ; dépassement d'une requête possible avant le refus (budget vérifié à l'admission).
- Requête refusée pour `busy` consomme tout de même une unité du quota horaire.
- Valkey en instance unique (pas de cluster) ; scripts Lua à clés dynamiques.
- Détection d'injection = signal heuristique ; la défense repose sur l'isolation, l'absence d'outils et la validation par le Core. Un test réel avec une injection explicite n'a pas fait obéir le modèle (1 essai, non une garantie).
- Image Docker du service IA non écrite ; `core/Dockerfile` toujours non reconstruit depuis les changements pqc/IA.
- `AI_NUM_THREAD` disponible mais non réglé (mesures non concluantes).

## 5. Preuves d'intégration avec le Core
- `core/tests/test_p4a_real_service.py` : le Core appelle le **vrai service en HTTP** (uvicorn) ; vérifié : brouillon tracé (`ai_requests`), contexte reçu borné au périmètre de l'appelant, quotas comptés par org **et** user via `user_id`, 429 propre sans brouillon, isolation entre organisations, sorties tronquées/invalides rejetées et tracées sans rien stocker, délai → 503 et la plateforme continue, service arrêté → 503, **références et citations inventées écartées par le Core**, injection dans une donnée sans effet d'état, plan conforme approuvable **uniquement par un humain habilité**, plan non conforme rejeté par le validateur du Core, mauvais jeton refusé.
- `core/tests/test_p4a_real_model.py` (`AI_REAL_TESTS=1`) : analyse et plan avec **Qwen2.5-7B** ; verdict du validateur du Core : 1 étape valide sur 1 ; approbation analyste → 403 ; plan resté brouillon.

## 6. Encore simulé ou non testé
| Élément | État |
|---|---|
| Qualité des réponses du 7B (justesse, hallucinations) | **non mesurée** (4F) |
| Qwen3-4B, bge-m3 | **non téléchargés** (comparaison 4F, embeddings 4B) |
| RAG, base de connaissances, citations, documents NIST/ISO | **non commencés** (4B) |
| Conversation multi-tours, mémoire, routage | **non commencés** (4E) |
| Assistants Analyste/GRC/Quantique/Reporting spécialisés | prompts de base seulement (4C/4D) |
| Streaming de bout en bout jusqu'au navigateur | service testé ; Core/frontend **non** |
| Fournisseur du prototype tiers | non implémenté (optionnel) |
| Plusieurs instances du service en vrai (processus séparés) | cohérence prouvée par 2 clients Valkey et 2 pipelines ; pas 2 processus uvicorn |
| Quotas en charge (centaines de requêtes) | atomicité testée (80 appels) ; pas de test de charge (4F) |
| `ai/mock/` (ancien simulateur complet) | simulé, conservé pour les tests du Core |

## 7. Documents
`ai/README.md` (installation, configuration, lancement, tests), `contracts/ai-service.md` § 8 (contrat v1.1), `knowledge_sources/README.md`, `docs/bench/`.
