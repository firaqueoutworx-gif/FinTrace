$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { $VenvPy = "python" }

Write-Host "Starting FinTrace-Bench backend (port 8000)..." -ForegroundColor Cyan
Start-Process -FilePath $VenvPy -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload" -WorkingDirectory $ProjectRoot

Write-Host "Starting FinTrace-Bench frontend (port 5173)..." -ForegroundColor Cyan
$FrontendDir = Join-Path $ProjectRoot "frontend"
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $FrontendDir

Write-Host "Backend:  http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Green
