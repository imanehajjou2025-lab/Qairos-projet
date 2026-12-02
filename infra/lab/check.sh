#!/bin/bash
# Contrôle manuel d'une cible de lab depuis un conteneur (OpenSSL 3.5, OpenSSH 10).
# Usage : lab-check <hôte>   (ex. lab-check lab-pqc)
set -uo pipefail
HOST="${1:?usage : lab-check <hôte>}"
GROUPS_ALL="X25519MLKEM768:X25519:prime256v1:secp384r1"

echo "=== TLS ${HOST}:443 ==="
for proto in tls1_1 tls1_2 tls1_3; do
    out="$(echo | timeout 5 openssl s_client -connect "${HOST}:443" -servername "${HOST}" \
        -"${proto}" -groups "${GROUPS_ALL}" -cipher 'DEFAULT:@SECLEVEL=0' 2>&1)"
    # « New, <version>, Cipher is <suite> » ; la version exacte est dans « Protocol : »
    # quand la session est affichée (TLS 1.1 / 1.2), sinon dans la ligne « New, » (TLS 1.3).
    cipher="$(grep -m1 -oE 'Cipher is [^ ]+' <<<"${out}" | sed 's/Cipher is //')"
    if [[ -n "${cipher}" && "${cipher}" != "(NONE)" ]]; then
        version="$(grep -m1 -E '^ *Protocol *:' <<<"${out}" | sed 's/.*: *//')"
        [[ -z "${version}" ]] && version="$(grep -m1 -oE '^New, [^,]+' <<<"${out}" | sed 's/New, //')"
        group="$(grep -m1 -E 'Negotiated TLS1.3 group|(Server|Peer) Temp Key' <<<"${out}" \
            | sed 's/^ *//')"
        echo "${proto} : accepté — ${version} — ${cipher} — ${group}"
    else
        echo "${proto} : refusé"
    fi
done
echo | timeout 5 openssl s_client -connect "${HOST}:443" -servername "${HOST}" \
    -groups "${GROUPS_ALL}" -cipher 'DEFAULT:@SECLEVEL=0' 2>/dev/null \
    | openssl x509 -noout -subject -text 2>/dev/null \
    | grep -E 'subject=|Public Key Algorithm|Public-Key:|ASN1 OID|Signature Algorithm' \
    | sort -u | sed 's/^ */  certificat : /'

echo "=== SSH ${HOST}:22 ==="
timeout 5 ssh -vv -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o KexAlgorithms=+diffie-hellman-group14-sha1,mlkem768x25519-sha256 \
    -o HostKeyAlgorithms=+ssh-rsa -o Ciphers=+aes128-cbc \
    "nobody-qairos@${HOST}" true 2>&1 \
    | awk '
        /peer server KEXINIT proposal/ { peer = 1 }
        peer && /KEX algorithms:/ { sub(/^debug[0-9]*: /, ""); print "  proposé par le serveur : " $0 }
        peer && /host key algorithms:/ { sub(/^debug[0-9]*: /, ""); print "  proposé par le serveur : " $0; peer = 0 }
        /kex: algorithm:|kex: host key algorithm:|Server host key:/ { sub(/^debug[0-9]*: /, ""); print "  négocié : " $0 }
    '
exit 0
