# SHADOW-CORE-AI v3.3.0 — Windows PowerShell Start Script
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (Test-Path ".env") {
  Get-Content ".env" | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
      $parts = $line -split "=", 2
      $k = $parts[0].Trim()
      $v = $parts[1].Trim().Trim('"').Trim("'")
      if ($k -match "^[A-Za-z_][A-Za-z0-9_]*$" -and -not [Environment]::GetEnvironmentVariable($k, "Process")) { [Environment]::SetEnvironmentVariable($k, $v, "Process") }
    }
  }
}

$venvPy = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { $venvPy = "python" }

$url = "http://$($env:SHADOW_HOST ?? '127.0.0.1'):$($env:SHADOW_PORT ?? '8000')"
Write-Host "Starting SHADOW-CORE-AI at $url ..." -ForegroundColor Cyan
Start-Process $url | Out-Null
& $venvPy main.py @args
