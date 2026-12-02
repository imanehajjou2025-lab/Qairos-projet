#!/bin/bash
# Démarre la cible de lab dans le mode demandé (legacy ou pqc).
# Changer de mode (scénario de migration) : recréer le conteneur avec un autre LAB_MODE ;
# les clés sont régénérées selon le mode.
set -euo pipefail

MODE="${LAB_MODE:-legacy}"
CONF_DIR="/opt/lab/${MODE}"
if [[ ! -d "${CONF_DIR}" ]]; then
    echo "LAB_MODE inconnu : ${MODE} (attendu : legacy ou pqc)" >&2
    exit 1
fi
NAME="$(hostname)"

rm -f /etc/lab/* /etc/ssh/ssh_host_*
case "${MODE}" in
    legacy)
        # Certificat RSA-2048 signé en SHA-256 (vulnérable au quantique : Shor).
        openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 365 \
            -keyout /etc/lab/key.pem -out /etc/lab/cert.pem \
            -subj "/CN=${NAME}/O=QAIROS lab legacy" -addext "subjectAltName=DNS:${NAME}" 2>/dev/null
        ssh-keygen -q -t rsa -b 2048 -N "" -f /etc/ssh/ssh_host_rsa_key
        ;;
    pqc)
        # L'échange de clés est hybride post-quantique ; le certificat reste ECDSA P-256
        # (pas encore de certificats ML-DSA reconnus par les clients courants).
        openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -sha256 -nodes -days 365 \
            -keyout /etc/lab/key.pem -out /etc/lab/cert.pem \
            -subj "/CN=${NAME}/O=QAIROS lab pqc" -addext "subjectAltName=DNS:${NAME}" 2>/dev/null
        ssh-keygen -q -t ed25519 -N "" -f /etc/ssh/ssh_host_ed25519_key
        ;;
esac
chmod 600 /etc/lab/key.pem

cp "${CONF_DIR}/nginx.conf" /etc/nginx/conf.d/lab.conf
sed -i "s/__NAME__/${NAME}/g" /etc/nginx/conf.d/lab.conf
cp "${CONF_DIR}/sshd_config" /etc/ssh/sshd_config

/usr/sbin/sshd -t
nginx -t -q
/usr/sbin/sshd
echo "Lab ${NAME} prêt en mode ${MODE} (HTTPS 443, SSH 22)"
exec nginx -g "daemon off;"
