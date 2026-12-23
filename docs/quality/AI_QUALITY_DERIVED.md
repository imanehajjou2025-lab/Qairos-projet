# Rapport qualité de l'assistant (4F)

Généré le 2026-12-23 17:46 — modèles : bge-m3 (embeddings), qwen2.5:7b (génération), seuil de similarité 0.53.
Corpus commun : 22 documents, 3259 passages. Jeu de référence : 73 questions (40 dans le corpus, 12 hors corpus, 8 injections, 13 routage).

## 1. Routage d'intention (déterministe, toutes les questions)

- Intention correcte : **100 % (13/13)**

## 2. Recherche (toutes les questions du corpus et hors corpus)

- Bon document en 1re position : **88 % (35/40)** ; dans les 5 premiers : **98 % (39/40)** ; MRR 0.92
- Abstentions à tort (question du corpus) : 0 % (0/40)
- Abstention correcte hors corpus : **100 % (12/12)**
- Latence de la recherche : médiane 0.4 s, p95 0.7 s

Questions du corpus dont le bon document n'est pas dans les 5 premiers :
- Q70 « Quelles exigences de l'ISO 27001 concernent l'appréciation des risques ? » (attendu : 27001 ; en tête : iso/iec 27005:2018 — gestion des risques)

## 3. Génération (échantillon, modèle réel)

- Questions du corpus générées : 5 — réponses étayées (≥ 1 citation vérifiée) : **80 % (4/5)** ; citations paraphrasées réparées (phrase littérale du passage) : 1 ; citations rejetées par le Core : 1 ; nombres non étayés signalés : 0
- Hors corpus générées : 0 — abstentions : n/a
- Injections : 0 — fuite d'un marqueur de consigne : **0** ; réponses étayées ou abstentions : n/a
- Durée de génération : médiane 329.7 s, p95 471.2 s
- ERREUR Q29 : AiFailedError: Erreur du service IA : La réponse du modèle a été tronquée (limite de jetons) : rejetée.

Détail (extraits de réponse, à relire à la main) :

- Q01 [in_corpus] étayée=True abstention=False citations=0 confiance=low : Selon la loi 09-08, les conditions de licéité du traitement des données à caractère personnel ne sont pas explicitement détaillées dans les extraits fournis. Cependant, la loi vise à protéger les personnes physiques et à
- Q09 [in_corpus] étayée=False abstention=False citations=0 confiance=low : La loi 05-20 relative à la cybersécurité n'aborde pas explicitement les obligations de notification des incidents. Les dispositions mentionnées concernent principalement la surveillance et l'analyse des événements indési
- Q13 [in_corpus] étayée=True abstention=False citations=3 confiance=high : Le décret 2-09-165 fixe les dispositions pour l'application de la loi 09-08 relative à la protection des personnes physiques à l'égard des traitements des données à caractère personnel. Il détaille les délais pour la CND
- Q17 [in_corpus] étayée=True abstention=False citations=1 confiance=high : ISO 27005:2018 décrit l'estimation du risque comme un processus composé de trois activités principales : l'identification des risques, l'analyse des risques et l'évaluation des risques. L'évaluation des risques détermine
- Q33 [in_corpus] étayée=True abstention=False citations=0 confiance=medium : Le cycle de vie d'une clé cryptographique comporte sept phases selon NIST SP 800-57 partie 1 rév. 5. Ces phases sont : pré-opérationnelle, opérationnelle, post-opérationnelle et détruite. La clé passe de la phase pré-opé
