# Cibles de démonstration QAIROS (P14) : une seule image, deux modes (LAB_MODE).
#   legacy : nginx RSA-2048, TLS 1.1/1.2, échanges de clés classiques ; OpenSSH algorithmes anciens
#   pqc    : nginx TLS 1.3 avec échange hybride X25519MLKEM768 ; OpenSSH mlkem768x25519
# Debian 13 (trixie) fournit OpenSSL 3.5 (ML-KEM natif) et OpenSSH 10.
# Ces conteneurs sont VOLONTAIREMENT faibles (mode legacy) : à n'exposer que sur 127.0.0.1.
FROM debian:trixie-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx-light openssh-server openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/nginx/sites-enabled/default /etc/ssh/ssh_host_* \
    && mkdir -p /run/sshd /etc/lab

COPY legacy/ /opt/lab/legacy/
COPY pqc/ /opt/lab/pqc/
COPY entrypoint.sh /usr/local/bin/lab-entrypoint
COPY check.sh /usr/local/bin/lab-check
# Fins de ligne LF garanties (le dépôt est aussi édité sous Windows).
RUN sed -i 's/\r$//' /usr/local/bin/lab-entrypoint /usr/local/bin/lab-check /opt/lab/*/* \
    && chmod 0755 /usr/local/bin/lab-entrypoint /usr/local/bin/lab-check

ENV LAB_MODE=legacy
EXPOSE 443 22
HEALTHCHECK --interval=10s --timeout=3s --retries=10 \
    CMD bash -c 'echo > /dev/tcp/127.0.0.1/443 && echo > /dev/tcp/127.0.0.1/22'

ENTRYPOINT ["/usr/local/bin/lab-entrypoint"]
