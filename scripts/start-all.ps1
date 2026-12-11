# Starts chain, deploys contracts, then opens the API and web UI in separate windows.
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\contracts'; npx hardhat node"
Write-Host "Waiting for the local chain on port 8545..."
for ($i = 0; $i -lt 60; $i++) { if (Test-NetConnection 127.0.0.1 -Port 8545 -InformationLevel Quiet -WarningAction SilentlyContinue) { break }; Start-Sleep -Milliseconds 700 }
Set-Location "$root\contracts"; npx hardhat run scripts/deploy.js --network localhost
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; & .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm run dev"
Write-Host "Open http://localhost:3000   (API docs: http://127.0.0.1:8000/docs)" -ForegroundColor Green
Write-Host "If you restart the chain, run this script again: a fresh chain needs fresh contract deployments."
