# Rapport de vérification — décrets marocains lus par OCR

Date : 2026-12-23. **Vérifié sur délégation de l'utilisatrice**, par comparaison avec les pages du Bulletin officiel (les PDF source).

## Ce qui a été vérifié

1. **Numérotation** : chaque décret va de l'article 1 au dernier article, sans trou ni doublon (46, 26 et 51 articles).
2. **Trois numéros que l'OCR n'avait pas lus** (art. 4 et 19 du 2-08-518, art. 48 du 2-09-165) : confirmés en regardant la page du Bulletin officiel (articles présents, bon chapitre).
3. **Titres de chapitres et de sections** : comparés à l'image, via des planches de découpes des pages (`scripts/ocr/heading_sheets.py`). Tous correspondent.
4. **Une erreur d'OCR corrigée** : le décret 2-09-165 a un « Chapitre II » que l'OCR lisait « Chapitre I » ; la page le confirme.

## Limites

- Seuls les **identifiants d'articles** et les **titres de chapitres / sections** sont repris : les articles de ces décrets n'ont pas de titre propre, et leur texte n'est pas stocké.
- Les intitulés de plus de 120 caractères sont tronqués avec « … ».
- Le numéro du Bulletin officiel du 2-09-165 (n° 5744 du 18-6-2009) a été lu sur la page.

## Résumé

| Décret | Articles | `source_verified` | SHA-256 du PDF source |
|---|---|---|---|
| Décret 2-21-406 (application de la loi 05-20) | 46 | **true** (46/46) | `e97d55474c909e43…` |
| Décret 2-08-518 (cryptographie, loi 53-05) | 26 | **true** (26/26) | `dc567e6b9335d59d…` |
| Décret 2-09-165 (application de la loi 09-08) | 51 | **true** (51/51) | `10aa2c96ccad093a…` |

## Pas encore vérifiés (restent à `false`)

- Loi 05-20 (53 articles), loi 09-08 (67), décret 2-24-921 (20) : numérotation complète, mais titres non comparés à l'image.
- ISO/IEC 27001, 27002, 27005 : normes protégées, sommaires tirés de copies d'aperçu ; quatre intitulés de 27002 viennent d'une table de repli (`FALLBACK_27002`) et doivent être confrontés à la norme.
- NIST CSF 2.0 : à confronter au document officiel.
