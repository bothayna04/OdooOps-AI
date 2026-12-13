$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
python scripts/bootstrap.py
if ($LASTEXITCODE -ne 0) { throw 'Bootstrap a echoue' }
Write-Host 'Demarrage de PostgreSQL ...'
docker compose up -d db
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose a echoue' }
Write-Host 'Initialisation de la base de DEMONSTRATION Odoo (a faire une seule fois) ...'
Write-Host 'Si la base existe deja, ne relancez pas la commande init; lancez docker compose up -d --build.'
Write-Host 'Commande init : docker compose run --rm odoo -d odooops -i base,odoo_aiops_incident --stop-after-init --without-demo'
Write-Host 'Puis : docker compose up -d --build'
