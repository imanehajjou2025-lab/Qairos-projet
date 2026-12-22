# Fiche de contrôle — décrets marocains lus par OCR

Aide à la validation humaine de `source_verified`. **Aucun référentiel n'est marqué vérifié** : c'est à la personne qui confronte les intitulés au texte officiel de le faire, décret par décret.

## Méthode

- Les trois PDF sont des scans sans couche de texte. Le texte a été lu en local (Tesseract 5, français, 300 dpi, `scripts/ocr/ocr_decrees.sh`) et n'est jamais commité : seuls l'identifiant d'article et un intitulé court (chapitre / section) sont repris dans `contracts/frameworks/`.
- Un numéro d'article que l'OCR n'a pas lu est comblé d'après la numérotation continue et marqué `[à vérifier : OCR]` dans son intitulé.
- À confronter : (1) que chaque article existe, (2) que son rattachement au chapitre / à la section est exact, (3) l'orthographe des intitulés (les accents peuvent avoir été mal lus).

## Résumé

| Décret | Articles | Non lus par l'OCR (à vérifier en priorité) | SHA-256 du PDF source |
|---|---|---|---|
| Décret 2-21-406 (application de la loi 05-20) | 46 | aucun | `e97d55474c909e43…` |
| Décret 2-08-518 (cryptographie, loi 53-05) | 26 | art. 4, art. 19 | `dc567e6b9335d59d…` |
| Décret 2-09-165 (application de la loi 09-08) | 51 | art. 48 | `10aa2c96ccad093a…` |

## Décret 2-21-406 (application de la loi 05-20)

Source : Bulletin officiel n° 7028 (7-10-2021) · publié le 2021-07-15 · `source_verified` : **false** pour les 46 articles.

| Articles | Chapitre — section | Contrôlé |
|---|---|---|
| 1 | Chapitre premier — Des organes de gouvernance de la cybersécurité — Section première — De l’autorité… | ☐ |
| 2 à 5 | Chapitre premier — Des organes de gouvernance de la cybersécurité — Section 2 — Du comité stratégique de la… | ☐ |
| 6 à 8 | Chapitre premier — Des organes de gouvernance de la cybersécurité — Section 3 — Du comité de gestion des cr… | ☐ |
| 9 | Chapitre II — Du dispositif de sécurité des systèmes d’information — Section première — Dispositions… | ☐ |
| 10 à 17 | Chapitre II — Du dispositif de sécurité des systèmes d’information — Section première — Disposition… | ☐ |
| 18 | Chapitre II — Du dispositif de sécurité des systèmes d’information — Section 2 — De la liste des secteurs… | ☐ |
| 19 | Chapitre II — Du dispositif de sécurité des systèmes d’information — Section 3 — Des dispositions propres… | ☐ |
| 20 à 27 | Chapitre III — Des critères de qualification des prestataires d'audit — Section première — Des crit… | ☐ |
| 28 à 33 | Chapitre III — Des critères de qualification des prestataires d'audit — Section 2 — Des modalités de dérou… | ☐ |
| 34 à 41 | Chapitre III — Des critères de qualification des prestataires d'audit — Section 3 — Des critères de qualif… | ☐ |
| 42 à 46 | Chapitre IV — Des dispositions diverses, transitoires et finales | ☐ |

## Décret 2-08-518 (cryptographie, loi 53-05)

Source : Bulletin officiel n° 5744 (18-6-2009) · publié le 2009-05-21 · `source_verified` : **false** pour les 26 articles.

| Articles | Chapitre — section | Contrôlé |
|---|---|---|
| 1 à 2 | Chapitre premier — Dispositions générales | ☐ |
| 3 | Chapitre II — Dispositions relatives aux déclarations préalables d'importation | ☐ |
| 4 ⚠ non lu par l’OCR | Chapitre II — Dispositions relatives aux déclarations préalables | ☐ |
| 5 à 7 | Chapitre II — Dispositions relatives aux déclarations préalables d'importation | ☐ |
| 8 à 15 | Chapitre III — Modalités de délivrance des autorisations préalables | ☐ |
| 16 à 18 | Chapitre IV — Dispositions relatives à l'agrément des personnes qui entendent | ☐ |
| 19 ⚠ non lu par l’OCR | Chapitre IV — Dispositions relatives à l'agrément des personnes qui | ☐ |
| 20 | Chapitre IV — Dispositions relatives à l'agrément des personnes qui entendent | ☐ |
| 21 à 26 | Chapitre V — Dispositions relatives à l'agrément des prestataires de services | ☐ |

## Décret 2-09-165 (application de la loi 09-08)

Source : Bulletin officiel (numéro à confirmer) · publié le 2009-05-21 · `source_verified` : **false** pour les 51 articles.

| Articles | Chapitre — section | Contrôlé |
|---|---|---|
| 1 à 5 | Chapitre premier — La Commission nationale de contrôle de la protection — Section 1 — Conditions et modalit… | ☐ |
| 6 à 9 | Chapitre premier — La Commission nationale de contrôle de la protection — Section 2 — Règles de fonctionnem… | ☐ |
| 10 à 11 | Chapitre premier — La Commission nationale de contrôle de la protection — Section 2 — Règles de fonctionne… | ☐ |
| 12 à 15 | Chapitre premier — La Commission nationale de contrôle de la protection — Section 3 — Administration de la… | ☐ |
| 16 à 22 | Chapitre premier — La Commission nationale de contrôle de la protection — Section 4 — Des pouvoirs d'inves… | ☐ |
| 23 à 24 | Chapitre I — Des avis, des autorisations et des déclarations — Section 1 — Dispositions générales | ☐ |
| 25 | Chapitre I — Des avis, des autorisations et des déclarations — Section 2 — Des avis de la CNDP | ☐ |
| 26 | Chapitre I — Des avis, des autorisations et des déclarations — Section 3 — De la déclaration | ☐ |
| 27 à 28 | Chapitre I — Des avis, des autorisations et des déclarations — Section 4 — Des autorisations | ☐ |
| 29 à 30 | Chapitre III — Dispositions particulières à certaines catégories de traitements — Section 1 — Les conditio… | ☐ |
| 31 à 33 | Chapitre III — Dispositions particulières à certaines catégories de traitements — Section 2 — Traitement u… | ☐ |
| 34 à 37 | Chapitre IV — Des droits des personnes — Section 1 — Dispositions communes | ☐ |
| 38 à 39 | Chapitre IV — Des droits des personnes — Section 2 — Du droit d'accès | ☐ |
| 40 à 42 | Chapitre IV — Des droits des personnes — Section 3 — Du droit de rectification | ☐ |
| 43 à 45 | Chapitre IV — Des droits des personnes — Section 4 — Du droit d'opposition | ☐ |
| 46 à 47 | Chapitre V — Du transfert des données à caractére personnel | ☐ |
| 48 ⚠ non lu par l’OCR | Chapitre V — Du transfert des données à caractére | ☐ |
| 49 à 51 | Chapitre V — Du transfert des données à caractére personnel | ☐ |
