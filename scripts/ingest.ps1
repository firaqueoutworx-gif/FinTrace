$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { $VenvPy = "python" }

Set-Location -LiteralPath $ProjectRoot
@'
import json
from backend.app.core.database import init_db, get_session_factory
from backend.app.ingestion.service import IngestionService

init_db()
db = get_session_factory()()
try:
    report = IngestionService(db).ingest_dataset(index_vectors=True)
    print(json.dumps(report, indent=2))
finally:
    db.close()
'@ | & $VenvPy -
