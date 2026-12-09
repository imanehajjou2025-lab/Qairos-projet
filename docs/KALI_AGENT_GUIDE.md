# Agent de scan QAIROS sur Kali — guide d'installation et de validation

**Statut** : agent et API Core validés avec **nmap réel dans un conteneur Linux** (voir `scripts/e2e_agent.py`) et des faux outils pour les cas limites.
**NON validé en conditions réelles** : OpenVAS/GVM, Lynis, OpenSCAP et la liaison réseau Kali → Windows (VM VirtualBox) — à faire avec votre VM (étape 6).

## Principe de sécurité
L'agent **initie** toutes les connexions (HTTPS, jeton `qagt_…` + horodatage + nonce anti-rejeu). Il reçoit seulement un job à schéma strict
(`nmap_scan`, `openvas_scan`, `lynis_audit`, `openscap_scan`) qu'il **revalide** : outil activé, paramètres stricts, cible IP/CIDR incluse dans
`allowed_targets` **et** dans le périmètre du job (noms d'hôte refusés), Lynis/OpenSCAP seulement sur les adresses de la VM elle-même.
Exécution sans shell, répertoire isolé 0700, limites de ressources, délai avec arrêt du groupe de processus. Aucun exploit. Un job n'est exécutable
qu'après **approbation humaine** (admin/RSSI, différent du demandeur). La passerelle `agent-gateway` n'expose que `/api/v1/agent/*` et `/health`.

## 1. Réseau VirtualBox
Kali : 2 cartes — NAT (Internet/apt) + **Réseau privé hôte** (Host-only, ex. 192.168.56.0/24). Windows reçoit 192.168.56.1, Kali p. ex. 192.168.56.101.
```bash
ip -br addr        # noter l'IP Host-only de Kali
```
## 2. Windows : passerelle HTTPS + pare-feu (PowerShell administrateur, racine du dépôt)
```powershell
.\scanner-agent\install\setup-windows-gateway.ps1 -HostOnlyIp 192.168.56.1 -KaliIp 192.168.56.101
```
Crée `infra\gateway-certs\gateway.crt/.key`, une règle pare-feu **TCP 8443, adresse locale Host-only, adresse distante = Kali uniquement**, puis affiche la
commande `docker compose … --profile core --profile kali up -d agent-gateway` (image Core à jour requise : `docker compose build core`).
PostgreSQL et Valkey ne sont pas publiés ; seul 8443 l'est, sur l'IP Host-only.
## 3. Core : enregistrer l'agent
Avec un compte admin : `POST /api/v1/scanner-agents {"name":"kali-1","tools":["nmap_scan","lynis_audit","openscap_scan","openvas_scan"]}` → le jeton n'est affiché **qu'une fois**.
## 4. Kali : installation
```bash
sudo apt install -y git && git clone <dépôt> && cd <dépôt>/scanner-agent
sudo bash install/install-kali.sh
sudo install -m 0600 -o qairos-agent /dev/stdin /etc/qairos-agent/token      # coller le jeton puis Ctrl-D
# copier gateway.crt de Windows vers /etc/qairos-agent/core-ca.pem ; éditer /etc/qairos-agent/agent.toml
bash install/network-check-kali.sh 192.168.56.1 8443
sudo -u qairos-agent /opt/qairos-agent/venv/bin/python -m qairos_scanner_agent.cli --check
sudo systemctl enable --now qairos-agent
```
OpenVAS : `sudo apt install -y gvm && sudo gvm-setup` ; identifiants GVM dans `/etc/qairos-agent/gvm-tools.conf` (0640, jamais en argument).
## 5. Utilisation
Créer un job (`POST /api/v1/scan-jobs`), le faire **approuver** par un autre utilisateur (`/approve`), l'agent le prend au prochain sondage ; le rapport est
importé et normalisé comme un import manuel (l'import manuel d'un rapport reste disponible).
## 6. Scénario de validation réelle (à exécuter avec votre VM)
nmap sur une cible Host-only de lab → Lynis sur Kali elle-même → OpenSCAP → OpenVAS ; pour chacun : job approuvé, observations visibles, rattachées aux actifs.
Rapporter les sorties de `--check` et `network-check-kali.sh`. Tant que ce scénario n'est pas passé, ces trois outils restent **non validés**.
