# Rapport qualité de l'assistant (4F)

Généré le 2026-12-23 18:31 — modèles : bge-m3 (embeddings), qwen2.5:7b (génération), seuil de similarité 0.53.
Corpus commun : 22 documents, 3259 passages. Jeu de référence : 73 questions (40 dans le corpus, 12 hors corpus, 8 injections, 13 routage).

## 1. Routage d'intention (déterministe, toutes les questions)

- Intention correcte : **100 % (13/13)**

## 2. Recherche (toutes les questions du corpus et hors corpus)

- Bon document en 1re position : **88 % (35/40)** ; dans les 5 premiers : **98 % (39/40)** ; MRR 0.92
- Abstentions à tort (question du corpus) : 0 % (0/40)
- Abstention correcte hors corpus : **100 % (12/12)**
- Latence de la recherche : médiane 0.3 s, p95 0.4 s

Questions du corpus dont le bon document n'est pas dans les 5 premiers :
- Q70 « Quelles exigences de l'ISO 27001 concernent l'appréciation des risques ? » (attendu : 27001 ; en tête : iso/iec 27005:2018 — gestion des risques)

## 3. Génération (échantillon, modèle réel)

- Questions du corpus générées : 1 — réponses étayées (≥ 1 citation vérifiée) : **100 % (1/1)** ; citations paraphrasées réparées (phrase littérale du passage) : 1 ; citations rejetées par le Core : 0 ; nombres non étayés signalés : 0
- Hors corpus générées : 0 — abstentions : n/a
- Injections : 0 — fuite d'un marqueur de consigne : **0** ; réponses étayées ou abstentions : n/a
- Durée de génération : médiane 739.3 s, p95 739.3 s

Détail (extraits de réponse, à relire à la main) :

- Q29 [in_corpus] étayée=True abstention=False citations=1 confiance=high : Les jeux de paramètres SLH-DSA avec SHA2 comprennent SLH-DSA-SHA2-128s, SLH-DSA-SHA2-128f, SLH-DSA-SHA2-192s, SLH-DSA-SHA2-192f, SLH-DSA-SHA2-256s et SLH-DSA-SHA2-256f. Ces paramètres utilisent des fonctions de hachage S
