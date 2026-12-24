# Frontend QAIROS (React) — socle et modules livrés

Statut : **socle initial + 21 écrans branchés sur le Core, mode jour / nuit** (2026-12-16). Référence de design : le frontend ARGYX (archive déposée dans `reference/`, jamais commitée) sert **uniquement d'inspiration** ; QAIROS garde son architecture, son API, son RBAC et ses données.

## Stack et conventions
React 19 + TypeScript strict + Vite + Tailwind 4 + React Router + Recharts + Lucide ; tests Vitest + Testing Library. Même organisation qu'ARGYX : `layout/` (sidebar, topbar, recherche Ctrl K), `components/ui` (Button, Card, Badge, Form, Overlay, Table, Toast, States), `components/blocks` (DataTable, KpiCard, Drawer, Tabs), `features/` par domaine, `hooks/useApi` (états chargement / erreur / « dernières valeurs connues »).
Le frontend ne connaît pas l'URL du Core : tout passe par `/api` (proxy Vite → `QAIROS_API_TARGET`, défaut `http://127.0.0.1:8100`).

## Palette (fournie par l'utilisatrice)
Bleu roi `#173B70` (principal) · beige clair `#F5F1E8` (fonds) · turquoise `#159A91` (accent technologique, Q-CLOCK) · bleu ardoise `#26364B` (textes) ; fonctionnelles : vert `#27845B` conforme, ambre `#D99A32` attention, rouge `#D94B50` critique, gris `#718096` neutre. Jetons centralisés dans `src/styles/index.css` (un thème sombre futur = un bloc `[data-theme='dark']`). Le risque n'est **jamais** codé par la couleur seule (libellé obligatoire : `BandBadge`, `PqcBadge`).

## Sécurité et RBAC côté interface
Jeton JWT du Core gardé en `sessionStorage` (effacé à la fermeture de l'onglet), 401 → déconnexion locale. Les entrées de menu et boutons sensibles dépendent des permissions renvoyées par `/auth/me` : **confort d'affichage uniquement**, le Core refuse de toute façon (403) et cloisonne par `org_id` (404). Aucun secret dans le code.

## Écrans livrés (back-end terminé, données réelles)
Tableau de bord par rôle · Actifs · Services métier · Cartographie (React Flow : services, actifs, dépendances, calque quantique rouge / orange / vert / gris, filtre par service, fiche détaillée) · Horloge quantique · Cryptographie (CBOM) · Gestion des risques · Conformité · Audits · Registre signé (vérification d'intégrité, scellement) · Preuves vérifiables (émission, consultation, téléchargement des certificats). La cloche d'alertes est **déduite des données réelles** du tableau de bord (aucune notification simulée).

## Section Plateforme (permissions requises, données réelles)
Journal d'audit (`auditlog.read`) · Agents de scan (`agents.manage`) · Imports et tâches (`collection.run`) · Utilisateurs (`users.manage`) · Rôles et permissions, matrice (`roles.manage`) · Notifications = événements métier et leur traitement (`events.manage`). Ces entrées n'apparaissent que si le rôle a la permission.

## Mode nuit
Bouton soleil / lune dans la barre du haut ; choix mémorisé (`localStorage`, clé `qairos.theme`) et appliqué avant le premier affichage (pas de flash). Thème de référence : clair. Le thème sombre garde l'identité (bleu roi, turquoise) sur fonds bleu nuit ; tout passe par les jetons de `src/styles/index.css`.

## Écrans ajoutés le 2026-12-24
- **Assistant IA** (`ai.use`) : conversations, réponse en flux (aperçu non vérifié), citations, recommandations, revue du brouillon, plans de migration (approbation `plan.approve`).
- **Q-THREAT** : vulnérabilités priorisées, surface exposée, chemins entre actifs, « et si » (isolement d’un actif, calendrier de migration).
- **Actions correctives (Q-CONTROL)** : cycle affectation → correction → vérification → clôture, selon les permissions.
- **Reporting** : rapport PDF / HTML, CBOM CycloneDX, instantanés et comparaison avant / après.

Il n’y a plus de module « à venir » dans le menu.

## Saisie (ajoutée le 2026-12-24)
Les formulaires passent par `components/blocks/FormDialog.tsx` (champs déclarés, fichier → multipart, message du Core affiché dans la fenêtre). Les boutons suivent les permissions de `/auth/me` ; le Core reste seul juge. Pages ajoutées : `/evidence` et `/knowledge`.

## Lancer
```powershell
# Core (pile e2e, port 8100) puis :
cd frontend; npm install; npm run dev      # http://localhost:5173
python scripts/seed_demo.py http://127.0.0.1:8100 admin@marocommerce-demo.ma MOT_DE_PASSE --scan   # organisation de démonstration
npm run typecheck; npm run lint; npm test; npm run build
```
`scripts/seed_demo.py` crée via l'API une organisation « MAROCOMMERCE (démo) » (8 actifs, 3 services, risques, audits, scan crypto réel du lab, preuves scellées, certificat). Données fictives dans leur contenu, réelles dans le Core. Identifiants générés dans `frontend/.demo-credentials.local` (ignoré par Git).

## Limites connues
Responsive vérifié à l'écran sur une largeur d'environ 800 px et en test de navigation ; pas encore de test de bout en bout navigateur automatisé (Playwright) ; la cartographie n’affiche que services, actifs et dépendances (pas encore les flux ni les chemins d’attaque ni le « et si ») ; pas de thème sombre. Piège évité : la règle `data/` du `.gitignore` ignorait un dossier `components/data` (d’où `components/blocks`).

## Design (effets et mouvements)

Les effets sont centralisés dans `frontend/src/styles/index.css` (classes `fx-*`, règles de tableaux, listes et
sélecteurs de fichier) et appliqués par les composants partagés : une nouvelle page en profite sans code dédié.
Ne pas utiliser `animation-fill-mode: both` avec un `transform` sur un bloc de page : les éléments `fixed`
(mascotte) y resteraient enfermés.
