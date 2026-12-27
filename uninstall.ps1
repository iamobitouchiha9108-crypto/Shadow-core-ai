# SHADOW-CORE-AI v3.3.0 — Windows PowerShell Safe Uninstaller
param([switch]$PurgeData)
Set-Location $PSScriptRoot
if (Test-Path ".\stop.ps1") { .\stop.ps1 }
if (Test-Path ".venv") { Remove-Item -Recurse -Force ".venv"; Write-Host "Removed .venv." }
if ($PurgeData) {
  if (Test-Path "shadow_data") { Remove-Item -Recurse -Force "shadow_data" }
  if (Test-Path ".env") { Remove-Item -Force ".env" }
  Write-Host "Purged shadow_data and .env." -ForegroundColor Yellow
} else {
  Write-Host "Preserved shadow_data and .env. Use -PurgeData to remove them." -ForegroundColor Green
}
