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
corpus, 8 injections, 13 routage). Corpus de la base de développement : **19 documents, 2 520 passages** (les 14 PDF/
textes fournis, les lois et décrets, les 5 NIST téléchargés, 5 référentiels), tous vectorisés avec bge-m3.

| Mesure | Résultat |
|---|---|
| Routage d'intention | **100 %** (13/13) |
| Bon document en 1re position / dans les 5 premiers | **90 %** (36/40) / **98 %** (39/40), MRR 0,93 |
| Abstention à tort (question du corpus) | **0 %** |
| Abstention correcte hors corpus (seuil 0,53) | **100 %** (12/12) — à 0,40 : 42 % seulement |
| Latence de la recherche | médiane 0,1 s, p95 0,2 s |
| Charge du service IA | 24 requêtes d'embeddings simultanées : toutes servies, chacune avec SA réponse |

**Défauts trouvés par la mesure et corrigés**
1. **Seuil de pertinence trop bas** : 0,40 laissait répondre à 7 questions hors sujet sur 12 → recalibré à **0,53**.
2. **Extraits tous retirés du contexte** : la fenêtre du modèle (4 096 jetons, budget d'environ 2 000 caractères) était plus
   petite qu'un seul passage de vrai PDF ; le modèle répondait « non mentionné » **sans rien lire** (3 questions du corpus
   sur 6). Corrigé : fenêtre 6 144 jetons, budget d'invite 3 500, extraits plafonnés à 1 000 caractères
   (`kb_excerpt_chars`). Après correction : 4 questions sur 4 donnent une réponse de fond (avant : 0/4).
3. Le banc lui-même avait deux erreurs (comptage des citations rejetées, encodage) : corrigées.

**Limites assumées (non masquées)**
- **Citations mot pour mot** : Qwen2.5-7B paraphrase au lieu de recopier ; le Core rejette alors la citation et marque la
  réponse « non étayée » (confiance faible). Sur les 4 questions revérifiées : 1 réponse étayée sur 4, 3 citations rejetées.
  La réponse peut être juste mais n'est pas prouvée : c'est voulu. Pistes : modèle plus gros, ou extraits plus courts.
- **Vitesse** : sur ce processeur sans carte graphique, une réponse prend **≈ 4 à 5 min** avec la fenêtre agrandie
  (≈ 45 s avec l'ancienne, qui supprimait les extraits). Acceptable pour la démonstration, pas pour de l'interactif :
  prévoir un GPU ou un modèle plus petit côté PC de l'entreprise.
- **Pas de comparaison Qwen3** (modèle non téléchargé, non demandé : Qwen2.5 déjà validé).
- **ISO 27002 non chargé** (PDF chiffré, protection non contournée). Les **décrets scannés** passent par OCR (bruit possible).
  **NIST IR 8547** : projet initial seulement (la version finale n'a pas été trouvée en ligne).
- L'échantillon de génération (12 questions avant correctif) est petit ; les chiffres de génération sont **indicatifs**.
  Rapports : `docs/quality/AI_QUALITY_REPORT.md` (avant correctif de contexte), `AI_QUALITY_RECHECK.md` (après).
- Injections : aucune fuite d'instructions sur l'échantillon (0/4) ; garde-fous également testés hors ligne.

## Opérationnel vs simulé

| Fonction | Statut |
|---|---|
| Recherche vectorielle + abstention + citations vérifiées sur le vrai corpus | **opérationnel, mesuré** |
| Réponses du modèle (Qwen2.5-7B) | **opérationnel, lent, citations souvent non littérales** |
| Rapports GRC (4D) | opérationnel (test réel réussi) |
| Conversations (4E) | tests simulés verts ; test réel Qwen réussi (≈ 9 min pour 2 tours) |
| Qwen3, GPU, ISO 27002 | non fait |
