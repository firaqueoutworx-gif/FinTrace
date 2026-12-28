$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

Write-Host "=== FinTrace-Bench Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example" -ForegroundColor Green
}

$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating Python virtual environment (system-site-packages)..."
    python -m venv --system-site-packages ".venv"
}

Write-Host "Checking backend core imports..."
& $VenvPy -c "import fastapi, uvicorn, pydantic, sqlalchemy, httpx, langgraph, mcp; print('Backend packages OK')"

if (Test-Path (Join-Path $ProjectRoot "frontend\package.json")) {
    Push-Location -LiteralPath (Join-Path $ProjectRoot "frontend")
    if (-not (Test-Path "node_modules")) {
        Write-Host "Installing frontend dependencies..."
        npm install
    }
    Pop-Location
}

Write-Host "Checking Ollama..."
try {
    $tags = Invoke-RestMethod -Uri "http://localhost:11434/api/tags" -TimeoutSec 3
    Write-Host "Ollama connected! Models:" -ForegroundColor Green
    $tags.models | ForEach-Object { Write-Host "  - $($_.name)" }
} catch {
    Write-Warning "Ollama not reachable at http://localhost:11434. Start Ollama before running benchmarks."
}

Write-Host "Setup complete!" -ForegroundColor Green
