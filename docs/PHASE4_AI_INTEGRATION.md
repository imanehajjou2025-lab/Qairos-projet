# Phase 4 — Intégration du service IA (côté Core)

Statut : **COMPLETED_PENDING_VALIDATION**. Le prototype IA de la camarade n'est pas encore livré : le
Core est intégré au **contrat** `contracts/ai-service.md` et testé avec un service simulé (`ai/mock/`).
Aucun test n'a été fait avec un vrai modèle (Ollama) : voir limites.

## 1. Règles respectées
| Règle | Mise en œuvre | Vérifié par |
|---|---|---|
| Le Core possède calculs, décisions déterministes et validations | le contexte envoyé contient des **résultats de moteurs** (scores Q-THREAT, Q-CLOCK) que l'IA explique ; plans validés par `engines/ai/plan_validator` ; références vérifiées par `filter_refs` | `test_p4_ai.py` |
| L'IA ne contourne jamais les règles | sorties = brouillons (`source=ai`, `status=draft`), texte nettoyé (caractères de contrôle), aucune action déclenchée par une sortie ; le texte libre des données est isolé sous `untrusted` et tronqué | `test_untrusted_text_cannot_change_state` |
| Validation humaine avant tout effet | approbation d'un plan = `plan.approve` (humaine uniquement, refusée à analyste / auditeur / admin et au compte de service) ; **approuver n'exécute rien** : aucune route de QAIROS ne modifie l'infrastructure | `test_compliant_plan_is_validated_then_approved_by_a_human` |
| Traçabilité | table `ai_requests` (qui, tâche, question, empreinte SHA-256 du contexte, objets transmis, modèle, durée, empreinte de la réponse, statut, erreur) **même en cas d'échec** + journal d'audit (`ai.*`, `ai.plan.approve/reject`, `ai.analysis.review`) ; consultation par `auditlog.read` (`GET /ai/requests`) | `test_analysis_is_a_validated_traced_draft` |
| Testable indépendamment ; indisponibilité sans effet sur le reste | passerelle unique `services/ai_gateway.py` (transport injectable) ; `AI_ENABLED=false` par défaut ; échecs → 503/502 limités aux routes `/ai/*` ; `GET /ai/status` ne lève jamais d'erreur | `test_ai_disabled_does_not_affect_other_modules`, `test_failures_…`, `test_network_failure_…` |
| Cloisonnement | le contexte est construit depuis l'organisation de l'appelant (404 sinon, **rien envoyé à l'IA**) ; références hors contexte rejetées | `test_isolation_between_organisations`, `test_plan_isolation_…` |

## 2. Flux
`POST /ai/{analyze|chat|summary|migration-plan}` → (1) contrôle de permission `ai.use` et de périmètre
→ (2) construction du *context bundle* (taille bornée `AI_MAX_CONTEXT_BYTES`) → (3) trace `ai_requests`
→ (4) appel HTTP (délai `AI_TIMEOUT_SECONDS`, jeton `AI_SERVICE_TOKEN`) → (5) validation du schéma de
sortie → (6) filtrage des références / citations → (7) pour un plan : **validateur déterministe** par
étape → (8) enregistrement du brouillon → (9) revue ou approbation humaine.

## 3. Validateur de plans de migration (déterministe, dans le Core)
Par étape : actif du contexte et vulnérable au quantique ; algorithme cible = FIPS 203/204/205 ou hybride
(RSA/ECDSA/X25519 seuls refusés) ; force ≥ catégorie NIST 3 si DGSSI ≥ 3 ; début ≤ fin ; fin ≤ date limite
Q-CLOCK (actif en retard : avertissement) ; dépendances connues, sans cycle, début ≥ fin des dépendances ;
une étape dépendant d'une étape rejetée est rejetée. À l'approbation, **seules les étapes valides** sont
approuvées ; les autres restent visibles, marquées non approuvées.

## 4. API (préfixe `/api/v1/ai`)
`GET /status` · `POST /analyze` · `POST /chat` · `POST /summary` · `POST /migration-plan` ·
`GET /analyses[/{id}]` · `POST /analyses/{id}/review` (acknowledged | dismissed) ·
`GET /migration-plans[/{id}]` · `POST /migration-plans/{id}/approve|reject` · `GET /requests` (traçabilité).
Types d'objets pris en charge : actif, service, constat technique, risque, évaluation quantique, actif cryptographique.

## 5. Configuration
`AI_ENABLED` (défaut `false`), `AI_URL`, `AI_SERVICE_TOKEN`, `AI_TIMEOUT_SECONDS` (120), `AI_MAX_CONTEXT_BYTES`.
Nouvelle permission `ai.use` (tous les rôles humains) ; migration `p4a1`.

## 6. Limites et suite
- **Aucun test avec un vrai modèle** : qualité des réponses, latence réelle, robustesse aux injections
  sophistiquées non mesurées (le Core est protégé par construction : il ne fait jamais confiance au contenu).
- **RAG / documents** : non intégré ; `context.documents` est vide, donc toute citation est écartée
  (compteur `rejected_citations`). À brancher quand le prototype indexera des documents.
- Le compte de service `ai_service` (lecture de contexte / écriture de brouillons par API) existe mais n'est
  pas utilisé : dans ce contrat, le Core pousse le contexte, l'IA ne rappelle pas le Core.
- Non fait : conversion d'une recommandation en remédiation (action humaine à ajouter), historique de
  conversation multi-tours, limitation de débit par utilisateur, journalisation du texte complet des réponses
  (seule l'empreinte est conservée dans `ai_requests` ; le texte est dans `ai_analyses`).
- À la livraison du prototype : contrôle des licences, recherche de secrets, exécution de ses tests en
  conteneur isolé, couche d'adaptation, tests d'intégration (plan de stabilisation S9).
