$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw "Nexora is not set up. Run .\scripts\setup.ps1 first."
}

Push-Location $ProjectRoot
try {
    & $VenvPython scripts\make_icon.py
    & $VenvPython -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --name Nexora `
        --paths src `
        --icon assets\nexora.ico `
        --add-data "assets;assets" `
        --collect-all keyring `
        src\nexora\app.py
    Write-Host "Built dist\Nexora\Nexora.exe"
} finally {
    Pop-Location
}

