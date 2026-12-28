$ErrorActionPreference = "SilentlyContinue"
Write-Host "Stopping FinTrace-Bench processes..." -ForegroundColor Yellow
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*backend.app.main:app*" -or $_.CommandLine -like "*vite*" } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force
}
Write-Host "Stopped." -ForegroundColor Green
