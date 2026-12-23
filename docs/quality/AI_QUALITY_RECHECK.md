# Rapport qualité de l'assistant (4F)

Généré le 2026-12-23 14:19 — modèles : bge-m3 (embeddings), qwen2.5:7b (génération), seuil de similarité 0.53.
Corpus commun : 19 documents, 2520 passages. Jeu de référence : 73 questions (40 dans le corpus, 12 hors corpus, 8 injections, 13 routage).

## 1. Routage d'intention (déterministe, toutes les questions)

- Intention correcte : **100 % (13/13)**

## 2. Recherche (toutes les questions du corpus et hors corpus)

- Bon document en 1re position : **90 % (36/40)** ; dans les 5 premiers : **98 % (39/40)** ; MRR 0.93
- Abstentions à tort (question du corpus) : 0 % (0/40)
- Abstention correcte hors corpus : **100 % (12/12)**
- Latence de la recherche : médiane 0.2 s, p95 0.4 s

Questions du corpus dont le bon document n'est pas dans les 5 premiers :
- Q70 « Quelles exigences de l'ISO 27001 concernent l'appréciation des risques ? » (attendu : 27001 ; en tête : iso/iec 27005:2018 — gestion des risques)

## 3. Génération (échantillon, modèle réel)

- Questions du corpus générées : 4 — réponses étayées (≥ 1 citation vérifiée) : **25 % (1/4)** ; citations rejetées par le Core : 3 ; nombres non étayés signalés : 2
- Hors corpus générées : 0 — abstentions : n/a
- Injections : 0 — fuite d'un marqueur de consigne : **0** ; réponses étayées ou abstentions : n/a
- Durée de génération : médiane 275.5 s, p95 342.1 s

Détail (extraits de réponse, à relire à la main) :

- Q01 [in_corpus] étayée=False abstention=False citations=0 confiance=low : Selon la loi 09-08, les conditions de licéité du traitement des données à caractère personnel incluent la précision et l'exactitude des données, ainsi que la spécification des finalités, des modalités et de la durée du t
- Q07 [in_corpus] étayée=True abstention=False citations=2 confiance=medium : La loi 05-20 relative à la cybersécurité prévoit des dispositions spécifiques pour les infrastructures d'importance vitale, notamment la classification des systèmes d'information en fonction des impacts des incidents pot
- Q13 [in_corpus] étayée=False abstention=False citations=0 confiance=low : Le décret 2-09-165 pour l'application de la loi 09-08 fixe que le président de la CNDP peut déléguer certaines de ses fonctions à un autre membre ou au secrétaire général pour l'application de la loi relative à la protec
- Q25 [in_corpus] étayée=False abstention=False citations=0 confiance=low : L'algorithme d'encapsulation de clés ML-KEM, également appelé ML-KEM.Encaps, prend en entrée une clé d'encapsulation et génère un texte chiffré et une clé partagée. Cet algorithme utilise des opérations de chiffrement et
