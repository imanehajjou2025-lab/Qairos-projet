# QAIROS — Journal chronologique des étapes

Les entrées existantes ne sont jamais supprimées. Détail antérieur à la Phase 1 : `docs/AVANCEMENT.md`.
Modèle : date · étape · objectif · modifications · fichiers · tests · résultats · décisions · état de validation.

---

## 2026-12-28 — Accueil des dossiers et administration de la plateforme

- Après la connexion : choix du dossier sans menu latéral ; « Changer de dossier » dans le menu.
- Administrateur principal (`grant-platform-admin`) : entreprises et leurs comptes, sans accès au contenu des dossiers.
- Administrateur d’entreprise : crée ses dossiers ; données existantes reprises dans « Premier Test de la plateforme » (`adopt-study`).
- Migrations `p7c1`, `p7d1`. En-tête aligné, tableau de bord plus compact.

## 2026-12-27 — Module « Dossiers d’étude »

- Compte consultant (accordé par `python -m app.cli grant-consultant`), qui ouvre et suit les études.
- Un dossier = une organisation cloisonnée, avec un compte réservé à la consultante (rôles admin, RSSI, analyste).
- Parcours en 12 étapes calculé à partir des données réelles ; migration `p7b1`.

## 2026-12-27 — Q-THREAT, registre signé, imports

- Q-THREAT : une ligne par CVE, les trois à corriger d’abord, détail par paquet.
- Registre signé : bandeau d’intégrité et chaîne visuelle des blocs.
- Imports : sources reconnues, scans maîtrisés en tête, statuts en clair.

## 2026-12-27 — Loi 53-05, diplôme centré, feuille de route allégée

- Loi 53-05 (43 articles) ajoutée d’après le PDF du Bulletin officiel ; elle porte le décret 2-08-518 dans le diplôme.
- Diplôme centré, sans défilement ; fiche des exigences avec liaison groupée aux contrôles.
- Feuille de route : une version affichée à la fois, en tableau aligné.

## 2026-12-27 — Conformité, assistant et carte en écrans fixes

- Conformité : diplôme à sceaux hiérarchisé (loi → décrets, norme → guides), fiche avec liaison groupée aux contrôles, contrôles présentés en « remparts ».
- Référentiels chargés dans la base de démonstration : ISO 27005, NIST CSF, annexe A, décrets 2-08-518, 2-09-165, 2-21-406.
- Assistant IA : écran fixe, étiquettes retirées des réponses, sujet reconnu automatiquement, feuille de route redessinée.
- Cartographie en écran fixe ; libellés plus valorisants.

## 2026-12-27 — Q-THREAT : catalogues publics et applicabilité

- Catalogues chargés dans la base de démonstration : CISA KEV 2026.12.23, FIRST EPSS du 2026-12-27, NVD limité aux 30 CVE présentes.
- Corrigé : une faille signalée par un scanner ayant lu les paquets installés n’est plus écartée parce que NVD nomme le produit autrement.

## 2026-12-27 — Cartographie

- Lecture de gauche à droite (services, actifs, dépendances), cartes d’actifs et de services, chaîne mise en évidence au survol, recherche sur la carte, flux distingués, tuiles propres au module.

## 2026-12-27 — Modules : indicateurs, filtres et fiches

- Tuiles d’indicateurs propres à chaque module (style tableau de bord).
- Filtres simples communs aux tableaux : recherche sans accents et multi-mots, listes limitées aux valeurs présentes avec leur nombre, « Effacer ».
- Fiches de détail revues (actif à onglets, service, risque, référentiel, mission, Q-CONTROL, horloge, certificat, carte) avec des blocs communs.

## 2026-12-27 — Historique des rapports

- Rapports générés conservés avec date, auteur, taille et SHA-256 (table `report_archives`, migration p7a1) ; `POST /reports`, `GET /reports`, téléchargement ; tableau dans la page Reporting.
- Page Reporting : bulletin de posture, feuille de route en colonnes, indicateurs propres au reporting.
- CBOM CycloneDX 1.6 indenté (`.cdx.json`), validé avec le validateur officiel. Compte RSSI de démonstration : « Imane RSSI ».

## 2026-12-27 — Reporting

- Page Reporting : synthèse (jauges, actions conseillées, chiffres clés), livrables, frise des instantanés, comparaison en barres.
- Rapport PDF / HTML : couverture avec logo, synthèse pour la direction, risques, échéances post-quantiques, inventaire cryptographique, vulnérabilités, actions, preuve d’intégrité du registre (si le rôle peut la vérifier), méthode et annexe des indicateurs.

## 2026-12-27 — Tableau de bord et en-têtes

- Tableau de bord : bannière illustrée, indice de préparation post-quantique, priorités et raccourcis, grandes tuiles, répartition cryptographique, carte des risques, actifs les plus exposés, anneaux de conformité (données réelles de l’API).
- En-têtes de toutes les pages : nouvelles accroches et boutons en pastilles ; « En direct » et « Système en ligne ».
- Badge « Généré le » retiré ; organisation de démonstration renommée « MAROCOMMERCE » (base de dev et `scripts/seed_demo.py`).

## 2026-12-27 — Page de connexion en deux moitiés

- Présentation animée (réseau et cadran Q-CLOCK) d’un côté ; logo, connexion et bouton jour / nuit de l’autre.

## 2026-12-27 — Démonstration de migration post-quantique

- `lab-legacy` passé en TLS/SSH hybride, rescanné et réévalué : exposition 85,5 % → 0 % ; signatures encore classiques.
- Preuve déposée, registre scellé (bloc 2, ML-DSA-65) et vérifié.
- Horloge quantique : un actif corrigé reste affiché (`include_resolved`), au lieu de disparaître du tableau.

## 2026-12-27 — Logo officiel

- Logo de `frontend/Logo.png` : versions claire et sombre, sans slogan dans le menu, bouclier seul menu replié,
  complet à la connexion, icône d'onglet. Recréées par `scripts/make_logo.ps1`.

## 2026-12-27 — Énumérations et synthèse de l'assistant

- « Quelles sont les… » : le passage qui annonce le nombre d'éléments passe en tête ; CSF 2.0 vérifié (six fonctions).
- La synthèse demandée à l'assistant est écrite par le Core à partir des tableaux de bord, sans modèle :
  la version du modèle annonçait des risques acceptés qui n'existaient pas.

## 2026-12-27 — Assistant : salutations, aiguillage, découpage des lois

- Salutations, remerciements et demande d'aide : réponse fixe, sans modèle (idée reprise de SocAI : aiguiller avant le modèle, dire qui répond).
- Seuls « cet/cette/ce/ces » demandent de quel objet on parle ; question générale post-quantique → base de connaissances.
- En-tête « Bulletin officiel » retiré et une section par article ; textes rechargés (`--rechunk`).
- Projet initial de l'IR 8547 désactivé dans le corpus.
- Série de 12 questions avec Qwen 7B : CSF 2.0 faux (cinq fonctions au lieu de six), loi 09-08 art. 4 incomplète,
  synthèse confuse. Les réponses restent des brouillons à relire.

## 2026-12-27 — Base de connaissances : texte nommé dans la question

- « loi 05-20 », « décret n° 2-21-406 » : les passages du texte intégral nommé sont cherchés à part et passent en premier.
- Les numéros présents dans les titres et sections des sources ne sont plus signalés comme absents.
- Vérifié avec le vrai modèle sur la question de classification : réponse tirée de la loi (article 5).

## 2026-12-24 — Design complet inspiré d'ARGYX (en attente de validation)

- Palette QAIROS et mode nuit conservés ; aucune donnée ajoutée ou simulée, aucune nouvelle dépendance.
- Boutons à dégradé et reflet, champs et listes avec halo, barres de filtres, tableaux animés, onglets en pastilles.
- En-têtes néon, cartes KPI lumineuses, graphiques en dégradé, conformité en barres de progression.
- Menu et barre du haut, connexion, fenêtres et panneaux animés, mascotte (tableau de bord et assistant IA).
- Fenêtres et panneaux rendus dans `<body>` : les styles de l'en-tête ne les atteignent plus.
- Animations coupées si le système demande la réduction des mouvements.

## 2026-12-24 — Frontend complet et rapports (en attente de validation)

- Saisie sur tous les écrans métier : actifs (dont import CSV), services, cartographie, périmètres et scans, Q-CLOCK, risques, conformité, audits, utilisateurs, agents, décisions sur les vulnérabilités, export du registre.
- Nouvelles pages « Preuves et fichiers » et « Base de connaissances ».
- Rapport HTML / PDF refait aux couleurs de la plateforme (libellés français, tableaux, barres, pagination).
- Testé à l’écran : toutes les pages pour les cinq rôles, formulaires principaux, largeur mobile, mode nuit. Pas de test navigateur automatisé (Playwright non installé).

---

## 2026-12-24 — Plan de migration et actifs archivés

- Le plan ne porte que sur les actifs à cryptographie vulnérable (même critère pour choisir et valider) ; contexte réduit.
- Validateur : la famille de l’algorithme cible doit couvrir un usage vulnérable de l’actif (signature ≠ échange de clés) ; le Core propose la cible (`replace_with`).
- Les vulnérabilités d’un actif archivé sortent des listes et compteurs ; doublons de test archivés (démo).
- Essai réel Qwen 7B : 3 étapes valides sur 3 (278 s) ; il a omis `lab-pqc` (signature ECDSA) : un plan n’est pas garanti complet.

---

## 2026-12-24 — Frontend : essais avec données réelles

- Import d’un rapport Trivy réel (image du laboratoire) dans l’organisation de démonstration : 96 vulnérabilités après recalcul.
- Cycle complet d’une action corrective joué à l’écran (RSSI, analyste, auditrice) ; la séparation des tâches refuse la vérification par la personne qui a affecté.
- Corrigé : `GET /remediations/assignees` (le RSSI ne pouvait affecter qu’à lui-même), preuve jointe depuis la fiche, méthode de vérification, commentaire de clôture, bouton « Recalculer les priorités », dates sans heure.
- Vérifié : chemins, isolement, génération et rejet d’un plan de migration (les trois étapes proposées par Qwen étaient non conformes).

---

## 2026-12-24 — Frontend : Assistant IA, Q-THREAT, actions correctives, reporting

- Quatre écrans branchés sur le Core ; plus aucun module « à venir ».
- Core : `AnalysisOut.citations` ajouté (les citations vérifiées n’étaient pas renvoyées) ; contrat OpenAPI régénéré.
- Vérifié : typecheck, lint, 21 tests, build ; navigateur (question réelle à Qwen, simulation, exports, instantané) ; Core : tests IA, connaissances, conversations et matrice des routes.
- Non vérifié à l’écran : cycle complet d’une action corrective (le compte admin ne crée pas d’action), plans de migration, chemins, isolement d’un actif.
- État : en attente de validation.

---

## 2026-12-24 — Phase 5B : stabilisation finale

- Scénario de bout en bout sur pile Docker neuve (base vide) ; suite Core 772 réussis / 0 échec, IA 83 réussis.
- Corrigé : plan de migration au-delà du délai (grands plafonds réservés à la base de connaissances, délais 840/900 s) ;
  `e2e_stack.py` rejouable ; images Docker à jour (Debian 0 alerte HIGH) ; `pypdf >= 7.2`.
- Revue : Gitleaks (faux positifs seulement), Trivy. Détail : `docs/PHASE5B_BILAN.md`.
- Confirmation Bitcoin de 5A constatée (bloc 981348).
- État : **5A et 5B VALIDÉES par l'utilisatrice le 2026-12-24.**

---

## 2026-12-24 — Phase 4 : corrections des limites (citations, corpus, OCR, pile Docker)

- **Citations** : réparation déterministe des extraits paraphrasés (`nearest_sentence`) et citations déduites par le Core quand
  le modèle n'en fournit aucune valide (`derive_citations`, `derived: true`, jamais pour une phrase d'absence, confiance ≤ medium) ;
  `verification.repaired_citations` / `derived_citations`. Plafond de sortie du modèle 1 024 → 1 536 jetons (énumérations longues).
- **Prompt de l'analyste** : répond d'abord à la question du tour (priorités, mesures), sans répéter la situation déjà décrite.
- **Corpus** : NIST IR 8547 **finale**, CSWP 29 (CSF 2.0 anglais) et SP 800-30 r1 téléchargés (nvlpubs.nist.gov, accord de l'utilisatrice),
  chargés (737 passages) ; projet initial de l'IR 8547 archivé ; `INVENTORY.csv` : DOC-016 à DOC-018. Décrets scannés relus colonne par colonne
  (`scripts/ocr/ocr_decrees_columns.sh`, option `--replace-ocr`).
- **Pile Docker** : image du Core reconstruite, migration `p4e1` appliquée à la base de développement (ports de test 5543/6479/8100).
- **Mesure** : recherche 88 % (1er) / 98 % (top 5), abstention hors corpus 12/12 ; génération sur 17 questions + 6 refaites : 9 étayées sur 10 questions du corpus, 0 fuite d'injection.
- État : **phase 4 (4A à 4F) VALIDÉE par l'utilisatrice le 2026-12-24.**

---

## 2026-12-23 — Phase 4D (GRC/reporting), 4E (conversations), 4F (qualité)

- **4D** : `/ai/report` (écarts de conformité, impact des risques, préparation d'audit), synthèse au rôle réel de l'appelant, recommandation vérifiée → remédiation `source=ai`. Test réel Qwen2.5-7B réussi.
- **4E** : conversations privées (`ai_conversations`, `ai_messages`, migration `p4e1`), routage déterministe, mémoire bornée, clarification sans appel au modèle, flux SSE.
- **4F** : banc de qualité (73 questions) ; corpus réel chargé (19 documents, 2 520 passages, bge-m3). Routage 100 %, bon document 1er 90 %, abstention hors corpus 100 % après recalibrage du seuil (0,40 → 0,53). **Défaut trouvé** : les extraits de vrais PDF dépassaient le budget de contexte et étaient tous retirés (le modèle répondait « non mentionné » sans rien lire) → fenêtre 6 144 jetons, extraits plafonnés à 1 000 caractères.
- **Limites** : citations non littérales de Qwen 7B (réponses « non étayées »), 4-5 min par réponse sur CPU, ISO 27002 non chargé (PDF chiffré), pas de comparaison Qwen3. Détail : `docs/PHASE4D_4F_BILAN.md`.
- **Inventaire des sources** : droits « déclarés par l'utilisatrice » (fichiers de laboratoire), doublons supprimés.
- **État** : `COMPLETED_PENDING_VALIDATION`.

---

## 2026-12-24 — Phase 4B (base de connaissances) et 4C (analyste cybersécurité / quantique)

- **Objectif** : RAG fiable et explications fondées sur les moteurs, sans que l'IA calcule ni invente.
- **4B** : pgvector (migration `p4b1`), documents/passages, import txt/md/docx/pdf, recherche hybride filtrée par organisation et classification, abstention sans appel au modèle, citations vérifiées (sous-chaîne du passage), ingestion des référentiels (identifiants + intitulés courts), `POST /v1/embed` côté service IA, modèle `bge-m3` (téléchargé avec accord). Permissions `knowledge.*`.
- **4C** : `/ai/explain-scenarios` et `/ai/explain-paths` (faits calculés par le Core), contrôle des nombres sur toutes les analyses (`ai_numbers.py`), prompt `scenario.v1`. Correctif 4A : un champ du contexte ressemblant à une instruction est neutralisé avant le modèle.
- **Mesures réelles** : similarité 0,63 / 0,48 / 0,20 (en sujet / référentiel / hors sujet) → seuil 0,40 ; scénario expliqué par Qwen2.5-7B en 3 min 14, chiffres tous issus du moteur.
- **Tests** : 21 (4B) + 9 (4C) + 80 service IA ; vrais modèles : 2. Détail : `docs/PHASE4B_4C_BILAN.md`.
- **État** : `COMPLETED_PENDING_VALIDATION`.

---

## 2026-12-22 — Restes de la phase 3 : importeurs Amass / SpiderFoot, décrets scannés, passerelle

- **Objectif** : terminer ce qui restait de la phase 3 avant la validation de l'utilisatrice.
- **Importeurs Amass et SpiderFoot (M5)** : `core/app/connectors/importers/osint.py`. Seuls les noms et adresses de la cible déclarée sont importés (le Core refuse un lot entier dès qu'une cible sort du périmètre). **Testés sur échantillons synthétiques uniquement, non validés sur une vraie sortie.**
- **Décrets marocains scannés** (2-21-406, 2-08-518, 2-09-165) : OCR local (Tesseract, français, `scripts/ocr/`), puis nouveaux référentiels de 46, 26 et 51 articles (identifiants + intitulés courts). Trois numéros non lus par l'OCR sont comblés et marqués « à vérifier : OCR ». **`source_verified` reste à false** : c'est une validation humaine (`docs/CONTROLE_SOURCES_DECRETS.md`).
- **Passerelle des agents** : sonde de santé propre (HTTPS 8443) ; elle était « unhealthy » à cause de la sonde héritée du Core, la passerelle fonctionnait.
- **Tests** : suite complète du Core **684 réussis, 6 ignorés, 0 échec** (21 min). Un premier lancement avait échoué sur un test du certificat à cause d'une variable d'encodage que j'avais forcée, et un second avait été faussé par des tests lancés en parallèle sur la même base : les deux ont été refaits seuls.
- **Décisions** : Phase 1 validée par l'utilisatrice (2026-12-22). Mémoire du projet resynchronisée (5A faite, 5B et frontend en cours).
- **État** : phase 3 prête pour la validation ; Amass / SpiderFoot validés en réel (voir ci-dessous).
- **Décrets 2-21-406, 2-08-518 et 2-09-165 vérifiés (`source_verified` = true)**, sur délégation de l'utilisatrice, contre les pages du Bulletin officiel : numérotation complète, trois numéros non lus par l'OCR confirmés à la page, titres de chapitres/sections comparés à l'image (planches `scripts/ocr/heading_sheets.py`), une erreur d'OCR corrigée (« Chapitre I » → II). Détail : `docs/CONTROLE_SOURCES_REFERENTIELS.md`.
- **Les 11 référentiels sont vérifiés (`source_verified` = true)** : lois 05-20 et 09-08 et décret 2-24-921 (colonnes des PDF lues dans l'ordre réel, rattachement des articles corrigé), normes ISO 27001/27002/27005 et Annexe A (titres confrontés à la copie fournie, dont deux titres corrigés : 8.7 corrompu, 5.14), NIST CSF 2.0 (8 intitulés alignés sur la traduction française officielle NIST CSWP 29). Aucune norme téléchargée.
- **Amass et SpiderFoot validés en réel** (reconnaissance passive de `nmap.org`, domaine public, aucun scan actif) :
  - **Amass 5.1.1** n'a plus d'option `-json` : l'importeur lit maintenant le texte de `amass subs -names -ip`. 3 observations (`nmap.org`, `chat.nmap.org`, `scanme.nmap.org`, adresses IPv6).
  - **SpiderFoot** : export JSON réel de 294 événements, 52 observations d'exposition (confiance moyenne). Le scan a été arrêté par la limite de 15 minutes : l'export n'avait que son crochet final manquant, ajouté à la main pour l'import ; l'export tronqué d'origine est refusé par l'importeur (vérifié en réel).
  - **Défaut trouvé par le test réel** : le Core en cours d'exécution était une image Docker antérieure aux importeurs (« aucun importeur pour cet outil ») ; image reconstruite.
  - Quelques noms ressemblent à des fautes de frappe de `scanme` : ils proviennent de sources publiques, ils n'ont pas été vérifiés.

---

## 2026-12-22 — Validation réelle des outils et de l'agent Kali

- **Objectif** : valider en réel, sur l'environnement de l'utilisatrice, le circuit « outil → rapport → import → observations rattachées aux actifs ».
- **Validé en réel (rapports réels importés)** :
  - **Nmap 7.99** : PC Windows (192.168.1.11, 1 port ouvert, ports du Core/passerelle filtrés) et serveur Ubuntu (192.168.1.14, ports 22, 9091, 9100, 9999).
  - **Lynis** : Kali 3.1.7 (44 observations) et Ubuntu 3.0.7 (38 créées, 16 fusionnées) ; **par l'agent**, rapport complet de 126 142 octets, 49 constats.
  - **OpenSCAP** : Ubuntu 22.04.5 (oscap 1.2.17, profil CIS niveau 1, règles SSG 0.1.82 issues de Kali) : 226 réussies, 109 en échec (109 observations), 63 non applicables, 241 non sélectionnées. Non applicable à Kali (mauvaise distribution) ; essais en conteneur sans résultat.
  - **SonarCloud** : projet `imanehajjou2025-lab_Qairos-projet` (35 000 lignes) : 64 observations (sécurité et bugs ; les « code smells » sont volontairement ignorés).
  - **Trivy** : base de vulnérabilités rafraîchie (22/12/2026, SHA-256 vérifié contre le registre officiel).
- **Agent** : passerelle HTTPS sur Windows (8443, limitée à l'adresse de Kali), service systemd sur Kali ; job Nmap de bout en bout (création par l'analyste, auto-approbation refusée, approbation RSSI, exécution, import sans doublon).
- **Défauts trouvés par la validation réelle et corrigés** :
  - Lynis sans `root` saute presque tous ses tests : service systemd `qairos-lynis` à commande figée, démarrable par l'agent seul (règle polkit).
  - `lynis show version` écrasait le rapport copié (rapport de 610 octets, import « success » à vide) : rapport renommé, version interrogée dans un sous-dossier ; l'agent refuse en outre un rapport sans `report_datetime_end=`.
- **Limites** : OpenSCAP validé avec des règles plus récentes que le scanner ; l'agent Kali ne peut pas auditer l'Ubuntu (Lynis et OpenSCAP s'exécutent sur la machine auditée : imports manuels) ; les constats SonarCloud sont rattachés à `pc-windows` faute d'actif « application ».
- **Reste** : réserver les adresses IP (DHCP statique), liste des machines et accord de la camarade avant tout scan de son réseau.

---

## 2026-12-22 — Décision : OpenVAS hors périmètre

- **Objectif** : ne pas bloquer la validation Kali sur un outil lourd (synchronisation de plusieurs Go, VM de 3,9 Go).
- **Décision (utilisatrice)** : OpenVAS/GVM est retiré du périmètre de validation. Les outils retenus pour Kali : Nmap 7.99, Lynis 3.1.7, OpenSCAP 1.4.6 (profils ANSSI-BP-028 Debian 13).
- **Modifications** : guide Kali et `agent.toml.example` (outil `openvas_scan` désactivé, non enregistré pour l'agent) ; réseau VirtualBox en mode pont ; paquet `openscap-scanner`. Le code de l'importeur et du runner OpenVAS reste en place, testé seulement sur échantillon, **non validé en réel**.
- **Constat Kali** : Lynis exécuté en réel (268 tests, indice 60) ; `gvm-setup` jamais lancé.
- **Validation** : outils Kali non encore validés de bout en bout (agent ↔ Core ↔ PC voisin).

---

## 2026-12-07 — Phase 4A : moteur IA réel

- **Objectif** : service IA autonome connecté à un vrai LLM local, interchangeable, avec quotas partagés, flux, annulation, délais et garde-fous, intégré aux contrôles du Core.
- **Modifications** : nouveau service `ai/qairos_ai/` ; passerelle Core (`user_id`, 429/502 distincts, délai 600 s) ; contrat v1.1 ; inventaire `knowledge_sources/` (3 statuts séparés, hors Git/Docker).
- **Tests** : service 73 réussis / 9 ignorés (vrai modèle) ; Core 405 réussis / 2 ignorés, 0 échec ; vrai modèle 9/9 (service) et 2/2 (Core) après correction de 2 échecs initiaux ; ruff propre.
- **Résultats** : analyse réelle Qwen2.5-7B en 3,5–5,5 min sur la machine ; bug de schéma (`title`) trouvé et corrigé grâce au vrai modèle ; détail et limites : `docs/PHASE4A_BILAN.md`.
- **Validation** : `COMPLETED_PENDING_VALIDATION` ; 4B non commencée.

---

## 2026-12-07 — Phase 2 : fondations

- **Objectif** : RBAC flexible, sessions, M1 complet, noyau transverse (événements, preuves, imports, référentiels), sans casser l'existant.
- **Modifications** : permissions en catalogue (code) + matrice rôle→permissions en base (rôles personnalisables, rôles additionnels, effet immédiat) ; sessions (`jti`) révocables, déconnexion, jetons de service à durée limitée (rôle `ai_service`, jamais de permission « humain seulement ») ; règles de séparation des tâches (statiques ; par objet, appliquées en 3E) ; analyse des accès (suggestions, jamais d'action automatique) et revues d'accès (instantané, décision, application vérifiée, pas d'auto-revue) ; profil d'organisation ; événements (outbox) ; preuves adressées par SHA-256 + liens ; import de paquets ZIP sûrs (empreintes, périmètre, résultat par fichier) ; traçabilité des référentiels globaux ; `engines/` (règle `overdue` unique, squelettes risk/temporal) ; contrat d'observation v1.1 (types `configuration`, `software`, `secret`, rétrocompatible).
- **Écarts assumés** : pas de table `permissions` (catalogue dans le code) ; pas de statut `invited` ; tables de référence globales sans `org_id` (D2) ; `ledger_entry_id` des preuves ajouté en 3E.
- **Migration** : `p2a1` (13 tables, colonnes org/user, CHECK élargis, amorçage des organisations existantes) ; aller-retour vérifié ; `alembic check` sans écart.
- **Tests** : 175 existants inchangés + tests Phase 2 (RBAC, accès, preuves, imports, structure/cloisonnement, moteurs, contrat, événements) ; ruff propre.
- **Validation** : `COMPLETED_PENDING_VALIDATION` ; l'utilisatrice a demandé d'enchaîner la Phase 3 puis de valider les Phases 2 et 3 ensemble.

---

## 2026-12-07 — Changement de stratégie IA : service réel autonome (proposition)

- **Décision de l'utilisatrice** : le prototype de la camarade n'est plus une dépendance ; le service IA réel (Ollama, modèle local, RAG, assistants, conversation) est développé ici ; mock conservé pour les tests.
- **Analyse** : machine mesurée (15,7 Go RAM, CPU seul) ; Qwen2.5-7B 5,5 jetons/s, Qwen2.5-1.5B 22,8 jetons/s. Architecture, choix du modèle, sécurité et plan 4A–4F : `docs/PHASE4_REAL_AI_ARCHITECTURE.md` (**aucun code écrit**, en attente de validation).

---

## 2026-12-07 — Phase 3 ter (réserves de validation) et Phase 4 (intégration du service IA)

- **Validation** : Phases 2 et 3 validées par l'utilisatrice avec réserves ; réserves traitées avant la Phase 4.
- **Phase 3 ter** : moteur ML-DSA `cryptography` (graine 32 o, interopérable avec `dilithium-py` et OpenSSL), repli dev refusé en production ; cycle de vie des clés (rotation, révocation avec compromission datée, sauvegarde chiffrée) ; migrations `p3g1`, `p3g2` ; Monte Carlo sous incertitude réelle (analytique si déterministe, lois triangulaires sur Y / X / capacité, `POST /quantum/what-if`) ; conception de l'ancrage externe ; plan de stabilisation (`docs/STABILISATION_PLAN.md`). Docs : `docs/LEDGER_KEYS_AND_ANCHORING.md`, `docs/VERIFICATION_PQC_MONTECARLO.md`.
- **Phase 4** : `app/engines/ai` (validateur de plans, classification des algorithmes, filtre de références), `services/ai*` (contexte, passerelle, orchestration), `api/ai.py`, modèles `ai_requests` / `ai_analyses` / `migration_plans` (migration `p4a1`, permission `ai.use`), service simulé `ai/mock/`, `docs/PHASE4_AI_INTEGRATION.md`.
- **Tests** : voir le compte rendu de Phase 4.
- **Validation** : Phase 4 `COMPLETED_PENDING_VALIDATION` ; Phase 5 non commencée.

---

## 2026-12-07 — Phase 3 bis : vérifications demandées après le compte rendu des Phases 2+3

- **Corrections** : `Dockerfile` n'installait aucun moteur ML-DSA (le registre aurait échoué dans l'image) → extra `pqc-fallback` ajouté ; scellement refusé (409) si la clé privée est perdue au lieu d'en régénérer une en silence ; `verify` renvoie `head_hash` et accepte `expected_head` (ancrage externe contre la troncature de chaîne).
- **Ajouts** : importeurs ZAP, Gitleaks (valeur du secret jamais conservée, SARIF accepté), Checkov (SARIF accepté), OpenSCAP (XCCDF/ARF) ; test d'intégration bout en bout (import → actifs → Q-THREAT → Q-CLOCK → risques → Q-CONTROL → registre → tableaux de bord → cloisonnement) ; tests statistiques Monte Carlo ; tests registre (interopérabilité OpenSSL, réorganisation, suppression, perte de clé).
- **Vérifié** : voir `docs/VERIFICATION_PQC_MONTECARLO.md` (limites listées) ; build Docker de l'image core, migrations depuis une base vide jusqu'à `p3e1`, création d'organisation, dépôt de preuve, scellement et vérification ML-DSA dans le conteneur.
- **Préparé, non exécuté** : `docs/LAB_MAROCOMMERCE_VALIDATION.md`.
- **Reporté (non réalisé)** : proposition de criticité, détection de changements, instantanés avant/après, export PDF.
- **Validation** : `COMPLETED_PENDING_VALIDATION` ; Phase 4 non commencée.

---

## 2026-12-07 — Phase 3 (3A–3F) : collecte, Q-THREAT, Q-CLOCK, risques, conformité, Q-CONTROL, registre, tableaux de bord

- **Objectif** : réaliser la Phase 3 sous-phase par sous-phase (commits 3A→3F sur `core/phase2-foundations`).
- **Réalisé** : voir le tableau de statut et la liste d'écarts de `QAIROS_PROJECT_MEMORY.md` ; migrations `p3b1`, `p3c1`, `p3d1`, `p3e1` ; API `/exposure`, `/findings`, `/quantum`, `/risks`, `/compliance`, `/ledger`, `/remediations`, `/audits`, `/dashboard/{role}`, `/dashboard/report` ; moteurs purs `engines/{threat,quantum,risk,ledger}` ; CLI `load-reference`, `load-framework`.
- **Tests** : voir le compte rendu final (suite complète + ruff).
- **Validation** : `COMPLETED_PENDING_VALIDATION` (validation groupée Phases 2+3).

---

## 2026-12-07 — Phase 1 : analyse et architecture

- **Objectif** : analyser l'existant et le cahier des charges v1.0, intégrer les évolutions (intelligence par module, Q-THREAT, Q-CONTROL, MAROCOMMERCE, ISO 27005, règles de mémoire et de validation), figer l'architecture cible avant toute implémentation.
- **Modifications** : documentation et contrats uniquement ; **aucun code applicatif modifié**.
- **Fichiers créés** : `QAIROS_PROJECT_MEMORY.md`, `QAIROS_CHANGELOG.md`, `docs/PHASE1_ARCHITECTURE.md` (existant, architecture, interactions, modèle de données, Q-THREAT, Q-CONTROL, référentiels, intégration labs et IA, mapping cahier des charges, planning, risques, décisions), `contracts/lab-package.md`, `contracts/ai-service.md`. **Modifié** : le brief initial (pointeur vers la nouvelle mémoire).
- **Tests** : sans objet (aucun code) ; état de la suite existante inchangé : 175 passés.
- **Résultats** : état réel des modules établi (M1–M5 partiels, M7 presque complet, M6, M8–M14, Q-THREAT, Q-CONTROL absents) ; Q-CLOCK séparé en Quantum Risk Engine et Temporal Engine ; rapprochement Q-THREAT spécifié (CPE, plages de version, fiabilité, revue des cas incertains) ; workflow Q-CONTROL à 7 états avec séparation des tâches technique ; format d'échange MAROCOMMERCE défini ; exigences de référentiel typées (source, version, type, identifiant, contrôles) ; planning par phases avec critères d'acceptation.
- **Décisions proposées** : D1–D9 (voir `docs/PHASE1_ARCHITECTURE.md` § 10) ; choix calendrier A / B.
- **Validation** : `COMPLETED_PENDING_VALIDATION`.

---

## 2026-12-02 — P0 à P5 et P14 (antérieur au processus de phases)

Validés étape par étape par l'utilisatrice (« Oui, lance Px »). Détail : `docs/AVANCEMENT.md`.

| Étape | Résumé | Commit |
|---|---|---|
| P0 | squelette FastAPI, SQLAlchemy 2, Alembic (schéma `core`), Celery / Valkey, Docker Compose, `/health` | `7d4b0b7` |
| P1 | organisations, utilisateurs, journal d'audit, JWT, 5 rôles, cloisonnement 404, CLI `create-org` (39 tests) | `869c0e7` |
| P2 | actifs (CSV, historique), services, zones, dépendances, flux, `/graph` (74 tests) | `4d05e25` |
| P3 | propagation de la durée de confidentialité X (CTE récursive, cycles) (82 tests) | `ca622a0` |
| P4 | scopes, observations (déduplication, provenance, rattachement), contrat `observation.schema.json` v1.0 (130 tests) | `a8d7f48` |
| P14 | labs `lab-legacy` (RSA-2048, TLS 1.2) et `lab-pqc` (X25519MLKEM768, SSH hybride) | `b7f18c9` |
| P5 | classification crypto (règle 7.3), connecteurs sslyze / ssh-audit / code, `crypto_assets`, tâche Celery, CBOM CycloneDX 1.6 validé (175 tests) | `b4f24af` |


---

## 2026-12-08 — Compléments Phases 1–4A avant 4B

- **Objectif** : terminer les éléments annoncés mais non réalisés (S1–S9) sans démarrer 4B.
- **Modifications** : relais SSE Core ↔ service IA (+ ping, annulation) ; Dockerfile du service IA ; ancrage externe du registre, export et vérificateur autonome ; graines chiffrées, réattestation, rotation ; Celery beat, reprise sur perte de worker ; importeur Trivy corrigé ; portefeuille Monte Carlo ; instantanés, comparaison, changements, criticité, rapports HTML/PDF (migrations p5a1, p5b1).
- **Tests** : Core suite complète verte (452 collectés, 2 ignorés), IA 83 collectés sans échec, ruff propre ; scénarios réels sur pile Docker (`scripts/e2e_*.py`, `load_*.py`).
- **Limites** : pas de frontend ; 6 importeurs non validés sur rapports réels ; CMS RFC 3161 non validé en code ; Ollama CPU lent.
- **Non fait volontairement** : 4B, BGE-M3, ingestion des documents NIST/ISO.

## 2026-12-09 — Finalisation des restes phases 1–4A
Flux officiels, import par lots, exercice clés réel, jetons RFC 3161 réels (DigiCert/Sectigo), évaluation Qwen, résilience IA réelle,
index de référentiels traçables, exécuteurs Gitleaks/Trivy/Checkov/ZAP/SonarCloud, importeur SonarCloud, agent de scan + passerelle,
scripts Kali. Détail et niveau de preuve : docs/RAPPORT_VALIDATION_PHASES_1_4A.md (addendum). Phase 4B NON commencée.

## 2026-12-16 — Frontend initial (React) et phase 5A
- Socle React 19 / TypeScript / Vite / Tailwind inspiré du frontend ARGYX (sidebar repliable, topbar, Ctrl K, composants, états chargement / erreur / « dernières valeurs connues »), palette QAIROS fournie (bleu roi, beige, turquoise, ardoise). Détail : `docs/FRONTEND.md`.
- 10 écrans branchés sur le Core (tableau de bord par rôle, actifs, services, horloge quantique, CBOM, risques, conformité, audits, registre signé, preuves vérifiables) ; modules non terminés = pages « bientôt » sans données simulées.
- `scripts/seed_demo.py` (organisation de démonstration via l’API), 16 tests Vitest, build et lint propres.
- Phase 5A : certificats de conformité ML-DSA, vérificateur autonome, ancrage OpenTimestamps, matrice routes x rôles, contrat OpenAPI généré.
