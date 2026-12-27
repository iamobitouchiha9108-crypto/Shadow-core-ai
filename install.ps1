# SHADOW-CORE-AI v3.3.0 — Windows PowerShell Installer
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=== SHADOW-CORE-AI Windows Installer ===" -ForegroundColor Cyan
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { throw "Python 3.10+ is required. Install from https://python.org/downloads/ and check 'Add to PATH'." }

python -c "import sys; assert sys.version_info >= (3,10), 'Python 3.10+ required'; print('Python', sys.version.split()[0], 'OK')"

if (-not (Test-Path ".venv")) {
  Write-Host "Creating virtual environment (.venv)..."
  python -m venv .venv
}

$venvPy = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { $venvPy = "python" }

Write-Host "Core uses Python stdlib (zero mandatory pip installs)." -ForegroundColor Green
if ($env:SHADOW_INSTALL_EXTRAS -eq "1") {
  & $venvPy -m pip install cryptography
}

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env from .env.example."
}

& $venvPy -c "from shadow_core.database import initialize; from shadow_core.master_prompt import ensure_registered; initialize(); assert ensure_registered()['integrity_ok']; print('Database and MASTER_PROMPT OK')"
& $venvPy -m py_compile main.py

Write-Host ""
Write-Host "Installation complete!" -ForegroundColor Green
Write-Host "  Start:   .\start.ps1"
Write-Host "  Stop:    .\stop.ps1"
Write-Host "  Update:  .\update.ps1"
Write-Host "  URL:     http://127.0.0.1:8000"
