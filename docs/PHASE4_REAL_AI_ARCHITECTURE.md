# Service IA réel de QAIROS — architecture et plan (proposition à valider)

Statut : **proposition, aucun code écrit pour cette nouvelle stratégie**. Remplace la dépendance au prototype
de la camarade : celui-ci devient un fournisseur optionnel derrière la même interface. Les décisions de la
Phase 4 (Core propriétaire des calculs, brouillons, validation humaine, cloisonnement, traçabilité) sont conservées.

## 1. Analyse de l'existant
- **Déjà en place (Phase 4, côté Core)** : passerelle unique, contexte borné et cloisonné, brouillons
  `ai_analyses` / `migration_plans`, validateur déterministe de plans, filtre de références, traçabilité
  `ai_requests`, permission `ai.use`, indisponibilité sans effet sur le reste, contrat `contracts/ai-service.md`.
- **Simulé** : le service IA lui-même (`ai/mock/`). Aucun modèle réel, aucune base de connaissances.
- **Absent** : modèle de langage, RAG, conversations, streaming, limites de consommation, garde-fous
  d'injection côté service, évaluation de qualité.
- **Machine de développement mesurée** : i7-1355U (10 cœurs), **15,7 Go de RAM, aucun GPU dédié** (Iris Xe), Ollama 0.40.21
  avec `qwen2.5:1.5b` et `qwen2.5:7b` déjà installés. Mesure (génération de 90 jetons, CPU) :
  | Modèle | Débit | Chargement à froid | Qualité observée |
  |---|---|---|---|
  | qwen2.5:1.5b (Apache 2.0) | **22,8 jetons/s** | 4,8 s | réponse fausse sur un point technique (RSA-2048 « largement suffisant ») |
  | qwen2.5:7b (Apache 2.0) | **5,5 jetons/s** | 14,9 s | réponse correcte et cohérente |
  Conséquence : une réponse de 400 jetons coûte ~75 s en 7B ; le contexte envoyé doit rester petit
  (le préremplissage CPU n'est pas encore mesuré : à mesurer en 4A) ; le 120 s du contrat est insuffisant pour du
  rédactionnel long → **streaming + traitement asynchrone obligatoires**.

## 2. Choix du modèle (à confirmer par évaluation en 4A)
| Candidat | Licence | Taille | Remarque |
|---|---|---|---|
| **Qwen2.5-7B-Instruct** (retenu par défaut) | Apache 2.0 | 4,7 Go Q4 | installé, mesuré, bon français, sorties JSON, contexte 32 k |
| Qwen3-4B / Qwen3-8B | Apache 2.0 | 2,5 / 5 Go | probablement meilleurs en raisonnement ; **à télécharger pour comparer** |
| Mistral 7B | Apache 2.0 | 4,1 Go | bon français, plus ancien |
| Phi-4-mini | MIT | 2,5 Go | rapide, français plus faible |
| Llama 3.x, Gemma | licences spécifiques (non OSI) | — | écartés (contrainte « libre et open source ») |
Décision proposée : **Qwen2.5-7B-Instruct** comme modèle de référence (déjà là, licence libre, qualité suffisante
en CPU), **Qwen2.5-1.5B** pour les tâches légères (reformulation de requête, classification d'intention), et une
**évaluation chiffrée** (jeu de questions de référence, 4F) avant d'adopter Qwen3. Le modèle est un réglage
(`AI_MODEL`), jamais du code : changer de modèle ne touche ni le Core ni les prompts de sécurité.
**Embeddings** : `bge-m3` (MIT, multilingue, 1024 dim., ~1,2 Go) recommandé pour le français ; alternative
`nomic-embed-text` (Apache 2.0, 274 Mo, plus faible en français). **Non installés : téléchargement à autoriser.**

## 3. Architecture cible
```
 utilisateur ─► frontend ─► Core (FastAPI, propriétaire des données et des droits)
                              │  ① Planificateur de contexte (déterministe) : intention → objets, résultats de moteurs
                              │  ② Base de connaissances + RAG (pgvector, schéma core, org_id + droits, classification)
                              │  ③ Conversations (mémoire bornée, par utilisateur)         ④ Validation des sorties
                              ▼  jeton de service, bundle JSON borné (contrat v1.1)
                   qairos-ai (service autonome, sans accès à la base du Core)
                     ├ Assistants : Analyst · GRC · Quantum · Reporting (prompts versionnés + schémas de sortie)
                     ├ Garde-fous : séparation instructions / données, nettoyage, quotas, budgets, délais
                     └ LLMProvider (interface) ─► OllamaProvider (défaut) · MockProvider (tests) · ProtoProvider (optionnel)
                                                  └ embeddings : /v1/embed
```
**Décision clé — où vit la base de connaissances ?** *Dans le Core* (recommandé). Les documents sont des données
de l'organisation : tenant, permissions, classification et audit y sont déjà appliqués par le code existant. Le
service IA reste un **moteur de langage sans état** (il calcule des embeddings et génère du texte), donc ne peut
pas fuiter entre organisations même s'il est bogué. Alternative (schéma `ai` + pgvector dans le service IA, comme
prévu dans le brief initial) : plus autonome mais duplique le contrôle d'accès ; non retenue sauf avis contraire.
- **L'IA n'appelle pas le Core** : pas de *tool calling* en première version (fragile en CPU et surface d'attaque).
  Le planificateur de contexte du Core choisit déterministiquement les données (avec les droits de l'utilisateur) ;
  un *tool calling* borné et en lecture seule pourra être ajouté ensuite.
- **Contrat v1.1** (ajouts seuls) : `POST /v1/embed`, flux SSE pour `/v1/chat`, champs `history`, `documents[].chunk_id`,
  `limits`, sorties `grounded: bool`, `abstained: bool`.

## 4. Fiabilité des réponses (« ne pas inventer »)
1. Réponse **fondée sur le contexte fourni** : chaque affirmation normative doit citer un `chunk_id` ou une entité du bundle.
2. **Abstention** : si la recherche ne renvoie rien d'assez pertinent, réponse « information non disponible dans la base »
   (seuil de similarité réglable), jamais de réponse de mémoire sur une exigence.
3. **Vérification déterministe côté Core** : le `chunk_id` existe, appartient à l'organisation et à l'utilisateur,
   l'extrait cité est une sous-chaîne du chunk ; sinon la citation est supprimée et la réponse marquée « non vérifiée ».
4. **L'IA ne recalcule jamais** : scores Q-THREAT, dates Q-CLOCK, niveaux de risque, taux de conformité arrivent comme
   `engine_results` ; un contrôle détecte les nombres de la réponse absents du contexte et les signale.
5. **Droits d'auteur / exactitude** : les normes ISO ne sont pas reproduites (identifiants et titres courts uniquement,
   règle du projet). « Expliquer l'exigence ISO 27001 X » s'appuiera sur (a) nos propres résumés rédigés et versionnés,
   (b) les documents que l'organisation importe elle-même (copies sous licence). Sans source : abstention. Articles des lois
   marocaines : `source_verified=false` tant que non vérifiés, et affichés comme tels.

## 5. Sécurité
- **Injections** : séparation stricte système / données (balises et consignes dédiées), nettoyage (caractères de contrôle,
  caractères invisibles, balises de rôle), texte libre isolé sous `untrusted`, détection d'instructions dans les documents
  à l'import (signalement, jamais d'exécution), aucune action déclenchable par une sortie, sorties en JSON contraint.
- **Isolation des documents** : `org_id` + droits évalués **avant** la recherche vectorielle (jamais après) ; un document n'est
  jamais mélangé avec ceux d'une autre organisation dans un même contexte.
- **Données sensibles** : fournisseur externe **interdit par défaut** (liste blanche explicite par organisation, journalisée) ;
  le service IA n'a pas d'accès Internet ; classification des documents (public / interne / confidentiel) filtrée selon le rôle.
- **Consommation** : une génération à la fois côté CPU (file d'attente équitable), quotas par utilisateur et par organisation
  (requêtes/h, jetons/jour), plafonds de contexte et de sortie, délais, annulation, coupe-circuit sur erreurs répétées.
- **Traçabilité** : `ai_requests` étendu (jetons, durée, documents utilisés, version du prompt, modèle) ; texte intégral
  conservé selon une durée de rétention configurable.

## 6. Plan par sous-phases (chacune testée, documentée, puis présentée)
| Sous-phase | Contenu | Livrable vérifiable |
|---|---|---|
| **4A** Moteur IA réel | service `qairos-ai`, `LLMProvider` (Ollama + Mock), prompts versionnés, sorties JSON contraintes, garde-fous, quotas, banc de mesure (débit, préremplissage, mémoire), adaptation de la passerelle du Core, **test avec le vrai Qwen2.5-7B** | analyse d'un actif réel par le vrai modèle ; mesures consignées ; mock conservé pour la CI |
| **4B** Base de connaissances et RAG | tables documents / chunks / embeddings (pgvector), import (texte, Markdown, PDF, DOCX), découpage, embeddings via `/v1/embed`, recherche filtrée, citations vérifiées, abstention, chargement de nos référentiels et résumés | question sur un référentiel → réponse citée ; hors sujet → abstention ; test d'isolation entre organisations |
| **4C** Analyste cybersécurité + Quantique | interprétation des constats (Nmap / OpenVAS / Trivy / ZAP…), explication des scores Q-THREAT, chemins d'attaque, mesures correctives ; Q-CLOCK (jamais recalculé), échéances, scénarios `what-if`, plans de migration | explications fondées sur les `engine_results` ; contrôle des nombres inventés |
| **4D** GRC + Reporting | écarts de conformité, risques et impacts, préparation d'audit ; synthèses et rapports adaptés au rôle et aux permissions, recommandations structurées → brouillons de remédiation (action humaine) | rapport différent selon le rôle ; aucune donnée hors droits |
| **4E** Assistant conversationnel | conversations et messages persistés, mémoire bornée avec résumé glissant, résolution des références (« cet actif »), routage d'intention entre modules, streaming SSE, annulation | dialogue multi-tours cohérent, sans fuite entre utilisateurs |
| **4F** Qualité et exploitation | jeu de questions de référence (≥ 60) avec métriques (fidélité, citations valides, abstention correcte), comparaison Qwen2.5-7B / Qwen3, tests d'injection, charge, documentation des ressources et limites | rapport chiffré ; tableau « opérationnel vs simulé » |

Interface de chat (frontend) : **après** 4A–4E, comme demandé ; avant cela, tout est testable par API.

## 7. Ressources et limites prévues
- **RAM** : modèle 7B ≈ 5–6 Go résidents + PostgreSQL / Core / worker / Docker ≈ 4–6 Go : tient dans 15,7 Go, sans marge pour deux modèles
  chargés en parallèle (`OLLAMA_NUM_PARALLEL=1`, `keep_alive` réglé, contexte plafonné à 4 096 jetons).
- **Latence attendue (CPU)** : ~5 jetons/s en génération ⇒ 20–90 s pour une réponse complète ; l'interface devra afficher le flux.
- **Qualité** : un 7B quantifié peut se tromper ; d'où grounding, citations vérifiées, abstention et brouillons. Aucune
  garantie d'exactitude sur le raisonnement long ; à mesurer en 4F.
- **Disque** : modèles ≈ 6 Go (+ 1,2 Go pour bge-m3) ; 75 Go libres.

## 8. Décisions attendues de votre part
1. **Autoriser le téléchargement** de `bge-m3` (~1,2 Go) pour les embeddings, et éventuellement de `qwen3:4b` / `qwen3:8b` pour la comparaison.
2. **Base de connaissances dans le Core** (recommandé) ou dans le service IA.
3. **Contenu des référentiels** : nos propres résumés rédigés + documents importés par l'organisation (pas de texte ISO reproduit) — d'accord ?
4. Faut-il traiter le **prototype de la camarade** comme `ProtoProvider` optionnel à évaluer plus tard (aucune dépendance) ?
