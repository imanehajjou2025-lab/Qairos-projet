# Agent de scan QAIROS sur Kali — guide d'installation et de validation

**Statut** : agent et API Core validés avec **nmap réel dans un conteneur Linux** (voir `scripts/e2e_agent.py`) et des faux outils pour les cas limites.
**Décision du 22/12/2026 : OpenVAS/GVM est hors périmètre** (trop lourd pour la VM, nmap + Trivy + ZAP + Lynis + OpenSCAP couvrent le besoin). Le code et l'importeur restent en place, désactivés, **non validés en réel** ; ne pas lancer `gvm-setup`.
**NON validé en conditions réelles** : Lynis, OpenSCAP et la liaison réseau Kali → Windows → PC du camarade (VM VirtualBox en mode pont) — à faire avec votre VM (étape 6).

## Principe de sécurité
L'agent **initie** toutes les connexions (HTTPS, jeton `qagt_…` + horodatage + nonce anti-rejeu). Il reçoit seulement un job à schéma strict
(`nmap_scan`, `lynis_audit`, `openscap_scan` ; `openvas_scan` existe dans le code mais est **désactivé**, voir ci-dessous) qu'il **revalide** : outil activé, paramètres stricts, cible IP/CIDR incluse dans
`allowed_targets` **et** dans le périmètre du job (noms d'hôte refusés), Lynis/OpenSCAP seulement sur les adresses de la VM elle-même.
Exécution sans shell, répertoire isolé 0700, limites de ressources, délai avec arrêt du groupe de processus. Aucun exploit. Un job n'est exécutable
qu'après **approbation humaine** (admin/RSSI, différent du demandeur). La passerelle `agent-gateway` n'expose que `/api/v1/agent/*` et `/health`.

## 1. Réseau VirtualBox : mode pont (bridged)
L'environnement de l'entreprise (cibles du lab) est sur le PC de votre camarade : Kali, votre PC Windows et ce PC doivent donc être **sur le même réseau local**.
- VirtualBox → Kali → Réseau → **une seule carte** : *Mode d'accès réseau = Accès par pont*, en choisissant la **carte physique réellement utilisée** (Wi-Fi ou Ethernet) ; mode promiscuité « Autoriser les VM » si le réseau l'exige. La même carte donne aussi Internet pour `apt`.
- Sur Kali : `ip -br addr` → noter l'IP de Kali (ex. 192.168.1.35). Sur Windows : `ipconfig` → noter l'IP de ce PC sur le même réseau (ex. 192.168.1.20). Sur le PC du camarade : son IP (ex. 192.168.1.50).
- Les trois adresses doivent être dans le même sous-réseau. Test : `ping` de Kali vers Windows et vers le PC du camarade (ICMP peut être bloqué par le pare-feu : on teste ensuite les ports).
- Conseil : réserver ces adresses dans le routeur (DHCP statique), sinon une adresse qui change casse la configuration.
- Limites connues : certains réseaux Wi-Fi (campus, entreprise, partage de connexion) **bloquent le mode pont** ou isolent les appareils entre eux (isolation client/AP). Dans ce cas, utiliser un routeur ou un partage de connexion sans isolation, ou un câble Ethernet.
- **Autorisation obligatoire** : ne scanner que le PC de votre camarade, avec son accord explicite, en déclarant son IP exacte (une adresse /32) dans le périmètre (`Scope`) du Core et dans `allowed_targets` de l'agent. Jamais le réseau entier : les autres appareils du réseau local ne vous appartiennent pas.
## 2. Windows : passerelle HTTPS + pare-feu (PowerShell administrateur, racine du dépôt)
```powershell
.\scanner-agent\install\setup-windows-gateway.ps1 -WindowsIp 192.168.1.20 -KaliIp 192.168.1.35
```
Crée `infra\gateway-certs\gateway.crt/.key` (régénérés si l'IP de Windows change : à recopier sur Kali), une règle pare-feu **TCP 8443, adresse locale = IP de Windows, adresse distante = Kali uniquement**, puis affiche la
commande `docker compose … --profile core --profile kali up -d agent-gateway` (image Core à jour requise : `docker compose build core`).
PostgreSQL et Valkey ne sont pas publiés ; seul 8443 l'est, sur l'IP de Windows. En réseau local (et non plus en réseau privé hôte), ce port est joignable par les autres appareils du réseau : le pare-feu n'accepte que l'IP de Kali, et l'agent doit de toute façon présenter son jeton et un horodatage signé, mais **ne faites pas cela sur un réseau public**.
## 3. Core : enregistrer l'agent
Avec un compte admin : `POST /api/v1/scanner-agents {"name":"kali-1","tools":["nmap_scan","lynis_audit","openscap_scan"]}` → le jeton n'est affiché **qu'une fois**.
## 4. Kali : installation
```bash
sudo apt install -y git && git clone <dépôt> && cd <dépôt>/scanner-agent
sudo bash install/install-kali.sh
sudo install -m 0600 -o qairos-agent /dev/stdin /etc/qairos-agent/token      # coller le jeton puis Ctrl-D
# copier gateway.crt de Windows vers /etc/qairos-agent/core-ca.pem ; éditer /etc/qairos-agent/agent.toml
sudo bash install/network-check-kali.sh 192.168.1.20 8443   # sudo : le dossier /etc/qairos-agent est réservé à root et à l'agent
sudo -u qairos-agent /opt/qairos-agent/venv/bin/python -m qairos_scanner_agent.cli --check
sudo systemctl enable --now qairos-agent
```
OpenVAS : non installé ni configuré (hors périmètre). Pour le réactiver un jour : `sudo apt install -y gvm && sudo gvm-setup`, identifiants dans `/etc/qairos-agent/gvm-tools.conf` (0640), puis ajouter `openvas_scan` à `enabled_tools`.
## 5. Utilisation
Créer un job (`POST /api/v1/scan-jobs`), le faire **approuver** par un autre utilisateur (`/approve`), l'agent le prend au prochain sondage ; le rapport est
importé et normalisé comme un import manuel (l'import manuel d'un rapport reste disponible).
## 6. Scénario de validation réelle (à exécuter avec votre VM)
nmap sur le PC du camarade (IP /32 autorisée) → Lynis sur Kali elle-même → OpenSCAP ; pour chacun : job approuvé, observations visibles, rattachées aux actifs.
Rapporter les sorties de `--check` et `network-check-kali.sh`. Tant que ce scénario n'est pas passé, ces outils restent **non validés**.
