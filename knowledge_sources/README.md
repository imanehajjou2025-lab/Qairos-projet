# knowledge_sources — documents sources de la base de connaissances QAIROS

Dossier **local et privé** : les fichiers qu'il contient ne sont jamais commités
(voir `.gitignore`), jamais copiés dans une image Docker (`.dockerignore`), jamais écrits dans les journaux.
Seuls ce README et `INVENTORY.csv` (métadonnées, sans contenu) sont suivis par Git.

## Où placer vos fichiers

| Dossier | Contenu | Exemples |
|---|---|---|
| `NIST/` | Publications NIST (domaine public US, mais gardées hors Git par défaut) | CSF 2.0, SP 800-53 r5, SP 800-30, SP 800-208, FIPS 203/204/205, IR 8547 |
| `ISO/` | Normes ISO/IEC **protégées par droit d'auteur** | 27001, 27002, 27005, 27701… |
| `autres/` | Autres référentiels | loi 05-20, loi 09-08, DGSSI, EBIOS RM, CIS, documents internes |

Formats acceptés : PDF, DOCX, Markdown, texte. Gardez le nom d'origine du fichier.
Un fichier par document ; ne regroupez pas plusieurs normes dans un PDF.

## Inventaire (obligatoire avant ingestion)

Une ligne par document dans `INVENTORY.csv`. Trois décisions **indépendantes** (valeurs `yes` / `no` / `unknown`) :

| Colonne | Question | Qui décide |
|---|---|---|
| `source_verified` | Le document est-il authentique (éditeur officiel, édition et empreinte SHA-256 contrôlées) ? | vérification documentaire |
| `rights_verified` | Les droits d'usage sont-ils établis (licence, achat, domaine public) et leurs conditions notées dans `usage_conditions` ? | vous |
| `ingestion_approved` | L'ingestion dans la base de connaissances est-elle autorisée ? | vous, explicitement |

L'authenticité n'entraîne **jamais** l'autorisation d'ingérer : une norme ISO authentique achetée peut avoir
`source_verified=yes` et `ingestion_approved=no`. Le chargeur (4B) refuse tout document dont
`ingestion_approved` n'est pas `yes` **et** dont `rights_verified` n'est pas `yes`.

Conséquences pour l'assistant :
- `source_verified` ≠ `yes` → le document n'est pas présenté comme référence normative validée (mention explicite) ;
- normes ISO (droits restreints) → usage interne ; les réponses citent la référence (norme, édition, clause, page) et résument, sans reproduire le texte ;
- les colonnes `*_by` et `sha256` assurent la traçabilité (qui a décidé, sur quel fichier exact).
