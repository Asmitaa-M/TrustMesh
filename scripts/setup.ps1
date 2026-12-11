# TrustMesh setup for Windows PowerShell. Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
foreach ($tool in "node", "npm", "python") { if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "$tool is not installed or not on PATH. See START_HERE.md." } }
Write-Host "== contracts ==" -ForegroundColor Cyan
Set-Location "$root\contracts"; npm ci
Write-Host "== backend ==" -ForegroundColor Cyan
Set-Location "$root\backend"; python -m venv .venv; & .\.venv\Scripts\python.exe -m pip install --upgrade pip; & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Write-Host "== frontend ==" -ForegroundColor Cyan
Set-Location "$root\frontend"; npm ci
if (-not (Test-Path "$root\.env")) { Copy-Item "$root\.env.example" "$root\.env"; Write-Host "Created .env from .env.example" }
if (-not (Test-Path "$root\frontend\.env.local")) { Copy-Item "$root\frontend\.env.example" "$root\frontend\.env.local" }
Write-Host "Setup complete. Next: scripts\start-all.ps1" -ForegroundColor Green
