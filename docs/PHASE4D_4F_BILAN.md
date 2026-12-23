# Phase 4D à 4F — rapports GRC, assistant conversationnel, qualité

Date : 2026-12-23. Complète `docs/PHASE4B_4C_BILAN.md`. Statut : `COMPLETED_PENDING_VALIDATION`.

## 4D — Analyste GRC et reporting

- **Contextes** (`core/app/services/ai_context.py`) : `compliance_context` (écarts calculés par le moteur de conformité,
  25 par référentiel au plus), `risks_context` (15 risques ouverts les plus élevés + tableau de bord), `audit_context`
  (constats d'audit ouverts, remédiations, conformité). L'IA met en mots ; elle ne recalcule rien.
- **Routes** : `POST /ai/report` (`compliance_gaps`, `risk_impact`, `audit_prep`) ; `POST /ai/summary` sans profil prend
  désormais **le rôle de l'appelant** (un profil plus riche que le sien : 403 avant tout appel au modèle) ;
  `POST /ai/analyses/{id}/recommendations/{i}/remediation` transforme une recommandation **vérifiée** en remédiation
  `source=ai`, sans responsable ni échéance (une seule fois, droit `risk.write`).
- **Confidentialité** : les rapports d'un rôle sont lisibles seulement par leur auteur ; isolation par organisation.
- **Tests** : `test_p4d_ai_reporting.py` (simulé) ; test réel `test_p4d_ai_real.py` (Qwen2.5-7B) **réussi**
  (risques cités avec leurs niveaux, aucun nombre inventé, confiance haute ; rapport de conformité cohérent).

## 4E — Assistant conversationnel

- **Données** : `ai_conversations`, `ai_messages` (migration `p4e1`). Un dialogue appartient à **un utilisateur** : un autre
  utilisateur de la même organisation, ou d'une autre, reçoit 404. « Supprimer » archive.
- **Routage déterministe côté Core** (`app/services/conversation.py`), jamais décidé par le modèle : connaissance /
  synthèse / entité / bavardage / **précision demandée** (« cet actif » sans actif connu → question de retour, **sans appel
  au modèle**). Les références (« cet actif », « ce risque ») se résolvent depuis les messages précédents.
- **Mémoire bornée** : 6 tours récents + résumé extractif (sans modèle), transmis dans `context.conversation` ; donnée non
  fiable (neutralisée comme les autres), retirée **la première** si le contexte déborde.
- **Flux SSE** : `POST /ai/conversations/{id}/messages/stream` ; la question est conservée même si le modèle échoue ; la
  réponse n'est enregistrée qu'après validation.
- **Tests** : 12 tests simulés (dialogue multi-tours, clarification, mémoire, consigne cachée dans l'historique,
  confidentialité, flux nominal et en échec, ordre de la liste) ; test réel `test_p4e_conversation_real.py` (Qwen2.5-7B) **réussi** : au 2e tour, « cet actif » est résolu par la mémoire
  (intention `entity`, bon actif, aucun nombre inventé). Réserve de qualité : la réponse du 2e tour répète l'exposition au lieu de
  proposer des priorités, avec une confiance faible — le modèle 7B suit mal la nuance de la question.

## 4F — Qualité, charge et limites (mesurées)

Outil : `scripts/ai_quality.py` (jeu de **73 questions** `ai/quality/reference_questions.json` : 40 du corpus, 12 hors
corpus, 8 injections, 13 routage). Corpus de la base de développement : **21 documents communs, 3 149 passages** (PDF/
textes fournis, lois et décrets, **8 publications NIST** dont la version **finale** de l'IR 8547, le CSF 2.0 en anglais et
le SP 800-30 r1, 5 référentiels), tous vectorisés avec bge-m3. Le projet initial de l'IR 8547 est archivé (remplacé).

| Mesure | Résultat |
|---|---|
| Routage d'intention | **100 %** (13/13) |
| Bon document en 1re position / dans les 5 premiers | **88 %** (35/40) / **98 %** (39/40), MRR 0,92 (corpus agrandi : le SP 800-30 concurrence ISO 27005 sur les questions de risque) |
| Abstention à tort (question du corpus) | **0 %** |
| Abstention correcte hors corpus (seuil 0,53) | **100 %** (12/12) — à 0,40 : 42 % seulement |
| Latence de la recherche | médiane 0,2 s, p95 0,3 s |
| Charge du service IA | 24 requêtes d'embeddings simultanées : toutes servies, chacune avec SA réponse |

**Défauts trouvés par la mesure et corrigés**
1. **Seuil de pertinence trop bas** : 0,40 laissait répondre à 7 questions hors sujet sur 12 → recalibré à **0,53**.
2. **Extraits tous retirés du contexte** : la fenêtre du modèle (4 096 jetons, budget d'environ 2 000 caractères) était plus
   petite qu'un seul passage de vrai PDF ; le modèle répondait « non mentionné » **sans rien lire** (3 questions du corpus
   sur 6). Corrigé : fenêtre 6 144 jetons, budget d'invite 3 500, extraits plafonnés à 1 000 caractères
   (`kb_excerpt_chars`). Après correction : 4 questions sur 4 donnent une réponse de fond (avant : 0/4).
3. Le banc lui-même avait deux erreurs (comptage des citations rejetées, encodage) : corrigées.
4. **Citations non littérales / absentes** (corrigé après la 1re mesure) : sur 10 questions du corpus, 4 réponses étayées ;
   les 6 autres n'avaient **aucune citation valide** (le modèle paraphrase ou n'en donne pas). Deux réparations
   **déterministes dans le Core** : (a) un extrait paraphrasé est remplacé par la phrase littérale du passage qui contient
   au moins 60 % de ses mots-clés (`repaired_citations`) ; (b) sans aucune citation valide, le Core déduit au plus 3
   citations littérales des phrases de la réponse (`derived: true`, `derived_citations`), jamais pour une phrase qui dit
   que l'information manque, avec confiance plafonnée à « medium ». Sur les 6 questions refaites : **4 étayées**, 1 non
   étayée (le modèle répond que le sujet n'est pas traité), 1 rejetée pour **sortie tronquée** (énumération de 12 jeux de
   paramètres) → plafond de sortie relevé de 1 024 à **1 536 jetons** ; la question refaite est étayée (confiance haute).
   Au total sur l'échantillon : **9 réponses étayées sur 10**, 1 non étayée (Q09), aucune erreur.

**Limites assumées (non masquées)**
- **Citations** : Qwen2.5-7B paraphrase ou omet les citations ; le Core les répare ou les déduit (voir défaut 4). Un
  extrait « déduit » est une **phrase littérale du passage le plus proche**, pas une preuve de sens : l'interface doit
  inviter à le relire. Une réponse qui dit que le sujet n'est pas traité (Q09) reste « non étayée ».
- **Vitesse** : sur ce processeur sans carte graphique, une réponse prend **≈ 4 à 5 min** avec la fenêtre agrandie
  (≈ 45 s avec l'ancienne, qui supprimait les extraits). Acceptable pour la démonstration, pas pour de l'interactif :
  prévoir un GPU ou un modèle plus petit côté PC de l'entreprise.
- **Pas de comparaison Qwen3** (écartée : Qwen2.5 déjà validé, inutile pour un laboratoire).
- **ISO 27002 non chargé** (PDF chiffré, protection non contournée) : écarté, non nécessaire. Les **décrets scannés** sont
  relus **colonne par colonne** (`scripts/ocr/ocr_decrees_columns.sh`, ordre de lecture rétabli) ; des erreurs de chiffres
  subsistent (ex. « 2-68-518 » pour 2-08-518) : les textes OCR restent « à vérifier sur le PDF ».
- Échantillon de génération : **17 questions** (10 du corpus, 3 hors corpus, 4 injections) + 6 refaites après correctif ;
  les chiffres de génération restent **indicatifs** (pas une évaluation statistique).
  Rapports : `docs/quality/AI_QUALITY_REPORT.md` (avant correctif de contexte), `AI_QUALITY_RECHECK.md` (après),
  `AI_QUALITY_FINAL.md` (échantillon de 17), `AI_QUALITY_DERIVED.md` et `AI_QUALITY_Q29.md` (après citations déduites).
- Injections : aucune fuite d'instructions sur l'échantillon (0/4, deux fois) ; garde-fous également testés hors ligne.

## Opérationnel vs simulé

| Fonction | Statut |
|---|---|
| Recherche vectorielle + abstention + citations vérifiées sur le vrai corpus | **opérationnel, mesuré** |
| Réponses du modèle (Qwen2.5-7B) | **opérationnel, lent, citations souvent non littérales** |
| Rapports GRC (4D) | opérationnel (test réel réussi) |
| Conversations (4E) | tests simulés verts ; test réel Qwen réussi (≈ 9 min pour 2 tours) |
| Qwen3, GPU, ISO 27002 | non fait (écartés : laboratoire) |
