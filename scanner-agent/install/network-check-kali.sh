#!/usr/bin/env bash
# Diagnostic réseau côté Kali :  bash network-check-kali.sh 192.168.1.20 8443
H="${1:?IP de Windows sur le réseau local}"; P="${2:-8443}"
echo "== interfaces"; ip -br addr
echo "== route vers $H"; ip route get "$H"
echo "== ping"; ping -c 2 -W 2 "$H" || echo "(ICMP peut être bloqué par le pare-feu : sans gravité)"
echo "== port $P"; (exec 3<>/dev/tcp/"$H"/"$P") 2>/dev/null && echo "TCP ouvert" || echo "TCP FERMÉ : pare-feu Windows, mauvaise IP ou passerelle arrêtée"
echo "== HTTPS /health"; curl -sS -m 8 --cacert /etc/qairos-agent/core-ca.pem "https://$H:$P/health" || echo "échec TLS/HTTP"
