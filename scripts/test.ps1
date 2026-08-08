$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw "Nexora is not set up. Run .\scripts\setup.ps1 first."
}

Push-Location $ProjectRoot
try {
    & $VenvPython -m ruff check .
    & $VenvPython -m pytest
} finally {
    Pop-Location
}

