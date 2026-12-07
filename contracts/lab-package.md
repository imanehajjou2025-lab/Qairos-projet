# Contrat « paquet de laboratoire » (MAROCOMMERCE → QAIROS)

Version 0.1 (proposition, à valider) · destinataire : la personne qui construit MAROCOMMERCE.
Principe : **une archive ZIP par campagne**, importée telle quelle par QAIROS (`POST /imports/packages`).
Les formats exacts des outils dépendent de leurs versions : fournir les **vrais fichiers** produits, jamais retouchés.

## 1. Structure de l'archive

```
marocommerce-initial-2026-12-10.zip
├── manifest.json            (obligatoire)
├── environment.json         (obligatoire pour la 1re campagne, puis à jour si l'inventaire change)
├── ad-export.json           (optionnel, produit par DC01)
└── reports/
    ├── lynis/lynis-report.dat   (+ lynis.log)
    ├── openscap/results.xml     (XCCDF ou ARF)  (+ report.html facultatif)
    ├── nmap/*.xml               (nmap -oX)
    ├── openvas/*.xml            (export XML du rapport Greenbone)
    ├── zap/*.json
    ├── trivy/*.json             (ou .sarif)
    ├── gitleaks/*.json          (ou .sarif)
    └── checkov/*.json           (ou .sarif)
```
Seuls les dossiers des outils réellement exécutés sont requis.

## 2. `manifest.json`

```json
{
  "schema_version": "0.1",
  "organization_slug": "marocommerce",
  "campaign": { "kind": "initial", "label": "Audit initial", "snapshot": "snap-initial-01" },
  "collected_at": "2026-12-10T14:32:00+01:00",
  "collected_by": "nom de la personne",
  "files": [
    {
      "path": "reports/lynis/lynis-report.dat",
      "tool": "lynis",
      "tool_version": "3.1.1",
      "target": "192.168.1.103",
      "command": "lynis audit system --quick",
      "sha256": "…64 hexa…"
    }
  ]
}
```
- `campaign.kind` : `initial` ou `final` (ou `periodic`).
- `target` : IP ou nom de la machine auditée ; doit appartenir au **périmètre autorisé** déclaré dans QAIROS, sinon le fichier est refusé.
- `sha256` : empreinte du fichier (`sha256sum` / `Get-FileHash`). QAIROS la recalcule : un écart = fichier refusé.
- Ne jamais mettre de mot de passe, clé ou jeton dans le manifeste ni dans les commandes.

## 3. `environment.json` (inventaire déclaré)

```json
{
  "schema_version": "0.1",
  "zones": [{ "name": "LAN interne", "trust_level": 3 }],
  "assets": [
    {
      "name": "WEB01", "type": "it", "hostname": "web01", "ip": "192.168.1.103",
      "os_name": "Ubuntu Server", "os_version": "22.04", "environment": "prod",
      "owner": "Responsable IT", "zone": "LAN interne",
      "criticality": 4, "dgssi_level": 3, "internet_exposed": false,
      "software": [
        { "product": "nginx", "version": "1.18.0" },
        { "product": "postgresql", "version": "14.11" }
      ]
    }
  ],
  "services": [
    {
      "name": "Vente en ligne", "owner": "Direction commerciale", "category": "metier",
      "dgssi_level": 3, "confidentiality_years": 10,
      "justification": "Données clients fictives",
      "assets": ["WEB01"]
    }
  ],
  "dependencies": [{ "source": "WEB01", "target": "DC01", "kind": "authentication" }],
  "flows": [{ "source": "CLIENT01", "target": "WEB01", "protocol": "https", "port": 443 }]
}
```
Valeurs : `type` ∈ `it|cloud|ot|iot|app|network` ; `environment` ∈ `prod|test|dev` ; `criticality` et `dgssi_level` de 1 à 4 ; `trust_level` de 1 à 4.
Toutes les données sont **fictives**. Les versions logicielles doivent être celles réellement installées.

## 4. `ad-export.json` (optionnel, depuis DC01)

À produire avec PowerShell (module ActiveDirectory) ; **aucun hachage ni mot de passe**.

```json
{
  "schema_version": "0.1",
  "domain": "marocommerce.local",
  "exported_at": "2026-12-10T14:10:00+01:00",
  "users": [{ "sam": "j.alaoui", "enabled": true, "last_logon": "2026-12-09", "password_never_expires": false, "groups": ["Comptabilite"] }],
  "privileged_groups": { "Domain Admins": ["administrateur"], "Administrators": ["administrateur"] },
  "password_policy": { "min_length": 8, "complexity": true, "max_age_days": 90, "lockout_threshold": 5 },
  "gpos": [{ "name": "Default Domain Policy", "linked_to": "marocommerce.local", "enabled": true }]
}
```

## 5. Ce que QAIROS fait du paquet

1. Vérifie le manifeste, les SHA-256, la structure de chaque fichier et l'appartenance des cibles au périmètre.
2. Conserve chaque fichier brut comme **preuve** (empreinte, horodatage), puis le normalise (observations avec provenance).
3. Rapproche les résultats avec l'inventaire déclaré (`environment.json`) ; les machines vues mais non déclarées sont signalées.
4. Alimente vulnérabilités, expositions, contrôles de conformité, risques et indicateurs.
5. Compare les campagnes `initial` et `final`.

Un fichier invalide n'empêche pas l'import des autres : le rapport d'import indique le motif par fichier.

## 6. Ce que nous attendons de vous (liste de contrôle)

- [ ] Snapshot VirtualBox **avant** toute correction, nommé dans le manifeste.
- [ ] Adresses IP définitives de DC01, CLIENT01, WEB01 (et réservation côté routeur si possible).
- [ ] `environment.json` fidèle à ce qui est installé (versions exactes).
- [ ] Rapports **bruts** (pas de copie d'écran, pas de fichier édité).
- [ ] Liste des mauvaises configurations introduites volontairement, avec leur nom de contrôle attendu.
- [ ] Liste des corrections appliquées entre l'audit initial et final (date, machine, description).
- [ ] Paquet `final` produit avec **les mêmes commandes** que le paquet `initial`.
