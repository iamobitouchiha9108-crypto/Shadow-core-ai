# SHADOW-CORE-AI v3.3.0 — Windows PowerShell Stop Script
$ErrorActionPreference = "SilentlyContinue"
$procs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*main.py*" -and $_.Name -like "python*" }
if ($procs) {
  foreach ($p in $procs) {
    Stop-Process -Id $p.ProcessId -Force
    Write-Host "Stopped SHADOW process PID $($p.ProcessId)." -ForegroundColor Yellow
  }
} else {
  Write-Host "No running SHADOW-CORE-AI Python process found."
}
