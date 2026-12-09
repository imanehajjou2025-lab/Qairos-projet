# À lancer sous Windows (PowerShell administrateur) depuis la racine du dépôt :
#   .\scanner-agent\install\setup-windows-gateway.ps1 -HostOnlyIp 192.168.56.1 -KaliIp 192.168.56.101
# Crée le certificat auto-signé de la passerelle, la règle de pare-feu (réseau Host-only, port 8443, IP de Kali seulement)
# et affiche la commande de démarrage. PostgreSQL et Valkey ne sont JAMAIS publiés.
param([Parameter(Mandatory)][string]$HostOnlyIp, [Parameter(Mandatory)][string]$KaliIp, [int]$Port = 8443)
$ErrorActionPreference = "Stop"
$dir = Join-Path $PWD "infra\gateway-certs"; New-Item -ItemType Directory -Force $dir | Out-Null
if (-not (Test-Path "$dir\gateway.crt")) {
  openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout "$dir\gateway.key" -out "$dir\gateway.crt" `
    -subj "/CN=qairos-gateway" -addext "subjectAltName=IP:$HostOnlyIp" | Out-Null
}
Remove-NetFirewallRule -DisplayName "QAIROS agent gateway" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "QAIROS agent gateway" -Direction Inbound -Protocol TCP -LocalPort $Port `
  -LocalAddress $HostOnlyIp -RemoteAddress $KaliIp -Action Allow -Profile Any | Out-Null
Write-Host "Règle pare-feu : TCP $Port, local $HostOnlyIp, distant $KaliIp uniquement."
Write-Host "Certificat à copier sur Kali : $dir\gateway.crt  ->  /etc/qairos-agent/core-ca.pem"
Write-Host "Démarrage :  `$env:KALI_HOST_IP='$HostOnlyIp'; docker compose -p qairos-e2e -f infra/docker-compose.yml --env-file .env --profile core --profile kali up -d agent-gateway"
