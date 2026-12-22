#!/usr/bin/env bash
# Installe l'agent QAIROS sur Kali/Debian. À lancer en root depuis scanner-agent/ :  sudo bash install/install-kali.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo"; exit 1; }
here="$(cd "$(dirname "$0")/.." && pwd)"
apt-get install -y python3 python3-venv python3-pip nmap lynis openscap-scanner ssg-base ssg-debderived >/dev/null
id qairos-agent >/dev/null 2>&1 || useradd --system --home /var/lib/qairos-agent --shell /usr/sbin/nologin qairos-agent
install -d -o qairos-agent -g qairos-agent -m 0700 /var/lib/qairos-agent /var/lib/qairos-agent/work
install -d -o root -g qairos-agent -m 0750 /etc/qairos-agent
python3 -m venv /opt/qairos-agent/venv
/opt/qairos-agent/venv/bin/pip install --quiet "$here"
[ -f /etc/qairos-agent/agent.toml ] || install -o root -g qairos-agent -m 0640 "$here/install/agent.toml.example" /etc/qairos-agent/agent.toml
install -m 0644 "$here/install/qairos-agent.service" /etc/systemd/system/qairos-agent.service
# Audit Lynis en root par un service à commande figée, démarrable par l'agent seulement (polkit)
install -m 0755 -o root -g root "$here/install/qairos-lynis" /usr/local/sbin/qairos-lynis
install -m 0644 "$here/install/qairos-lynis.service" /etc/systemd/system/qairos-lynis.service
install -d -m 0755 /etc/polkit-1/rules.d
install -m 0644 "$here/install/50-qairos-lynis.rules" /etc/polkit-1/rules.d/50-qairos-lynis.rules
systemctl daemon-reload
cat <<MSG
Installé. Reste à faire (à la main, une seule fois) :
  1. copier le certificat de la passerelle :  /etc/qairos-agent/core-ca.pem
  2. écrire le jeton (affiché une fois par Core) :  sudo install -m 0600 -o qairos-agent /dev/stdin /etc/qairos-agent/token
  3. éditer /etc/qairos-agent/agent.toml (core_url, allowed_targets, self_addresses)
  4. vérifier :  sudo -u qairos-agent /opt/qairos-agent/venv/bin/python -m qairos_scanner_agent.cli --check
  5. démarrer :  sudo systemctl enable --now qairos-agent
MSG
