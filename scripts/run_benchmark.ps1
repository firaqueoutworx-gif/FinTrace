param(
    [string]$Model = "llama3.1:8b",
    [string]$Split = "all",
    [string]$Strategy = "hybrid",
    [int]$TopK = 5,
    [string]$Name = "Pilot Benchmark — A vs B vs C"
)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { $VenvPy = "python" }

$env:BENCH_MODEL = $Model
$env:BENCH_SPLIT = $Split
$env:BENCH_STRATEGY = $Strategy
$env:BENCH_TOPK = "$TopK"
$env:BENCH_NAME = $Name

Set-Location -LiteralPath $ProjectRoot
@'
import os, json
from backend.app.core.database import init_db, get_session_factory
from backend.app.experiments.runner import create_experiment, run_experiment_sync
from backend.app.reports.generator import generate_report
from backend.app.schemas.domain import CreateExperimentRequest

init_db()
db = get_session_factory()()
try:
    req = CreateExperimentRequest(
        name=os.environ["BENCH_NAME"],
        dataset_id="pilot_v1",
        split=os.environ["BENCH_SPLIT"],
        model_name=os.environ["BENCH_MODEL"],
        retrieval_strategy=os.environ["BENCH_STRATEGY"],
        top_k=int(os.environ["BENCH_TOPK"]),
        agent_types=["baseline_rag", "tool_agent", "evidence_verified"],
    )
    exp = create_experiment(db, req)
    print(f"Created experiment: {exp.id} ({exp.total_runs} runs)")
finally:
    db.close()

run_experiment_sync(exp.id)

db = get_session_factory()()
try:
    rep = generate_report(db, experiment_id=exp.id, fmt="markdown")
    print(f"\nReport saved: {rep.file_path}\n")
    print(rep.content_markdown)
finally:
    db.close()
'@ | & $VenvPy -
