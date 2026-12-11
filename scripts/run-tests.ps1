$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location "$root\contracts"; npx hardhat test
Set-Location "$root\backend"; & .\.venv\Scripts\python.exe -m pytest app/tests
Set-Location "$root\frontend"; npm run typecheck; npm run lint; npm test
