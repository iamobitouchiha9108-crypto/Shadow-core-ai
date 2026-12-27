Write-Host "=== SHADOW-CORE-AI v3 Windows Setup ===" -ForegroundColor Cyan
python --version
python -m py_compile main.py
Write-Host ""
Write-Host "Core build runs on Python standard library (zero mandatory pip installs)." -ForegroundColor Green
Write-Host "To start:"
Write-Host '  $env:SHADOW_OWNER_NAME="Your Name"'
Write-Host '  $env:SHADOW_OWNER_PIN="choose-a-strong-pin"'
Write-Host "  python main.py --mode local"
Write-Host "Open http://127.0.0.1:8000 in your browser."
