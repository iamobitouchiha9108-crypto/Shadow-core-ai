# SHADOW-CORE-AI v3.3.0 — Windows PowerShell Safe Updater
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venvPy = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { $venvPy = "python" }

$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd_HHmmss")
$backupDir = "shadow_data\backups\pre_update_$stamp"
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null

$prevCommit = (git rev-parse HEAD).Trim()
Set-Content -Path "$backupDir\rollback_commit.txt" -Value $prevCommit
if (Test-Path ".env") { Copy-Item ".env" "$backupDir\.env.bak" }
if (Test-Path "shadow_data\shadow_core.db") {
  & $venvPy -c "from shadow_core.database import create_backup; print(create_backup('pre_update_$stamp')['filename'])"
}

git fetch origin main
git merge --ff-only origin/main
if ($LASTEXITCODE -ne 0) { throw "Cannot fast-forward safely. Aborting update." }

& $venvPy -c "from shadow_core.database import initialize; from shadow_core.master_prompt import ensure_registered; initialize(); assert ensure_registered()['integrity_ok']"
& $venvPy -m unittest test_defense.py test_shadow_core.py
if ($LASTEXITCODE -ne 0) {
  Write-Host "Tests failed — rolling back to $prevCommit..." -ForegroundColor Red
  git reset --hard $prevCommit
  if (Test-Path "$backupDir\.env.bak") { Copy-Item "$backupDir\.env.bak" ".env" -Force }
  exit 1
}

Write-Host "Update complete! Backup saved in $backupDir" -ForegroundColor Green
