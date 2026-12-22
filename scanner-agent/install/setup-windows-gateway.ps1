# À lancer sous Windows (PowerShell administrateur) depuis la racine du dépôt :
#   .\scanner-agent\install\setup-windows-gateway.ps1 -WindowsIp 192.168.1.20 -KaliIp 192.168.1.35
# Réseau en pont (bridged) : -WindowsIp = adresse de CE PC sur le réseau local (ipconfig), -KaliIp = adresse de la VM Kali sur le même réseau.
# Crée le certificat auto-signé de la passerelle (régénéré si l'IP de Windows change), la règle de pare-feu
# (TCP 8443, adresse locale = IP de Windows, adresse distante = IP de Kali SEULEMENT) et affiche la commande de démarrage.
# PostgreSQL et Valkey ne sont JAMAIS publiés. Ancien nom du paramètre accepté : -HostOnlyIp.
param(
  [Parameter(Mandatory)][Alias('HostOnlyIp')][string]$WindowsIp,
  [Parameter(Mandatory)][string]$KaliIp,
  [int]$Port = 8443
)
$ErrorActionPreference = "Stop"
# OpenSSL : dans le PATH, sinon celui fourni par Git pour Windows.
$openssl = (Get-Command openssl -ErrorAction SilentlyContinue).Source
if (-not $openssl) { $openssl = @("$env:ProgramFiles\Git\mingw64\bin\openssl.exe", "$env:ProgramFiles\Git\usr\bin\openssl.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1 }
if (-not $openssl) { throw "OpenSSL introuvable : installez Git pour Windows (il fournit openssl.exe) ou ajoutez openssl au PATH." }
$dir = Join-Path $PWD "infra\gateway-certs"; New-Item -ItemType Directory -Force $dir | Out-Null
$marker = "$dir\gateway.ip"
$known = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { "" }
if (-not (Test-Path "$dir\gateway.crt") -or $known -ne $WindowsIp) {
  if ($known -and $known -ne $WindowsIp) { Write-Host "L'IP de Windows a changé ($known -> $WindowsIp) : certificat régénéré, à recopier sur Kali." }
  & $openssl req -x509 -newkey rsa:3072 -nodes -days 365 -keyout "$dir\gateway.key" -out "$dir\gateway.crt" `
    -subj "/CN=qairos-gateway" -addext "subjectAltName=IP:$WindowsIp" | Out-Null
  Set-Content -Path $marker -Value $WindowsIp -NoNewline
}
Remove-NetFirewallRule -DisplayName "QAIROS agent gateway" -ErrorAction SilentlyContinue
New-NetFirewallRule -DisplayName "QAIROS agent gateway" -Direction Inbound -Protocol TCP -LocalPort $Port `
  -LocalAddress $WindowsIp -RemoteAddress $KaliIp -Action Allow -Profile Any | Out-Null
Write-Host "Règle pare-feu : TCP $Port, local $WindowsIp, distant $KaliIp uniquement."
Write-Host "Certificat à copier sur Kali : $dir\gateway.crt  ->  /etc/qairos-agent/core-ca.pem"
Write-Host "Démarrage :  `$env:KALI_HOST_IP='$WindowsIp'; docker compose -p qairos-e2e -f infra/docker-compose.yml --env-file .env --profile core --profile kali up -d agent-gateway"
Write-Host "Conseil : réservez ces deux adresses dans le routeur (DHCP statique) pour qu'elles ne changent pas."
