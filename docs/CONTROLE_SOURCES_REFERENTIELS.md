# Rapport de vérification des référentiels (`source_verified`)

Date : 2026-12-23. **Vérifié sur délégation de l'utilisatrice**, par comparaison avec les documents source fournis (dossier `knowledge_sources/`, non versionné). Seuls les identifiants et les intitulés courts sont stockés : le texte des articles et des normes n'est jamais repris.

## Résultat

| Référentiel | Entrées | `source_verified` | Source comparée |
|---|---|---|---|
| Loi marocaine n° 05-20 (MA-LOI-05-20) | 53 | **true** (53/53) | PDF du Bulletin officiel n° 6906 (texte lu dans l'ordre réel des colonnes) |
| Loi marocaine n° 09-08 (MA-LOI-09-08) | 67 | **true** (67/67) | PDF du Bulletin officiel (une colonne) |
| Décret n° 2-21-406 (MA-DECRET-2-21-406) | 46 | **true** (46/46) | Pages scannées du BO (OCR + comparaison visuelle) |
| Décret n° 2-08-518 (MA-DECRET-2-08-518) | 26 | **true** (26/26) | Pages scannées du BO (OCR + comparaison visuelle) |
| Décret n° 2-09-165 (MA-DECRET-2-09-165) | 51 | **true** (51/51) | Pages scannées du BO n° 5744 (OCR + comparaison visuelle) |
| Décret n° 2-24-921 (MA-DECRET-2-24-921) | 20 | **true** (20/20) | PDF du BO n° 7380 (deux colonnes ; frontière de section vérifiée à l'image) |
| ISO/IEC 27001 (ISO-27001) | 28 | **true** (28/28) | Copie de la norme fournie (table des matières) |
| ISO/IEC 27001 (ISO-27001-ANNEXA) | 93 | **true** (93/93) | Titres identiques à ceux de la 27002:2022 (mêmes mesures) |
| ISO/IEC 27002 (ISO-27002) | 93 | **true** (93/93) | Copie de la norme fournie (table des matières) |
| ISO/IEC 27005 (ISO-27005) | 22 | **true** (22/22) | Copie de la norme fournie (table des matières) |
| NIST Cybersecurity Framework (NIST-CSF) | 22 | **true** (22/22) | Traduction française officielle NIST CSWP 29 (26 février 2024) |

## Ce qui a été contrôlé

- **Numérotation** des lois et décrets : de l'article 1 au dernier, sans trou ni doublon.
- **Rattachement** de chaque article à son chapitre et à sa section. Pour les PDF à deux colonnes (loi 05-20, décret 2-24-921), le texte est maintenant lu dans l'ordre réel de lecture (colonne de gauche puis de droite) ; l'ancienne lecture entrelaçait les colonnes et rattachait des articles à la mauvaise section.
- **Décrets scannés** : trois numéros que l'OCR n'avait pas lus (art. 4 et 19 du 2-08-518, art. 48 du 2-09-165) confirmés à la page ; titres de chapitres/sections comparés à l'image ; une erreur d'OCR corrigée (« Chapitre I » → II dans le 2-09-165).
- **Normes ISO** : chaque intitulé retrouvé dans la table des matières de la copie fournie.
- **NIST CSF 2.0** : les 22 catégories comparées à la traduction française officielle.

## Erreurs trouvées et corrigées

- ISO 27002, mesure 8.7 : titre corrompu par le filigrane de la copie (« Protection contre les programImSOes… ») → « Protection contre les programmes malveillants ».
- ISO 27002, mesure 5.14 : « Transfert de l'information » → « Transfert des informations » (intitulé de la copie).
- NIST CSF : 8 intitulés alignés sur la traduction officielle (Politique, Surveillance, Rôles responsabilités et autorités, etc.).
- Décrets 2-21-406, 2-08-518, 2-09-165 : titres complets au lieu de titres coupés ; séquence des chapitres imposée.
- Lois 05-20 et 09-08, décret 2-24-921 : articles rattachés à la bonne section (colonnes lues dans l'ordre réel).

## Limites à connaître

- Les intitulés de plus de 120 caractères sont tronqués avec « … ».
- Les normes ISO ont été comparées à la copie fournie (extrait avec filigrane), pas à la norme complète achetée. Elles sont protégées : aucune copie n'a été téléchargée.
- Le contrôle porte sur la structure et les intitulés, pas sur l'interprétation juridique des articles.
- Tout référentiel ajouté plus tard reste à `false` tant qu'il n'est pas contrôlé ; le chargeur conserve ce drapeau (test dédié).
