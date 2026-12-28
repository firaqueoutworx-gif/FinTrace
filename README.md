# FinTrace-Bench — Evidence-Grounded Evaluation of AI Agents for Long-Horizon Financial Due Diligence

FinTrace-Bench is a reproducible, zero-cost local AI research platform comparing three agent architectures on evidence-grounded financial due diligence tasks using local Ollama models.

> **Research Disclaimer:** The included pilot dataset is synthetic (`5` fictional companies, `20` Markdown documents, `15` templated tasks across `3` families) and is not expert-validated. All prototype results are exploratory.

## Research Objectives

- **RQ1 (Financial Reasoning):** Multi-document financial question accuracy.
- **RQ2 (Evidence Grounding):** Verifiable documentary citation precision and recall.
- **RQ3 (Financial Reconciliation):** Cross-document inconsistency detection and authoritative source resolution.
- **RQ4 (Architecture Comparison):** Baseline RAG (A) vs. Tool-Using Agent (B) vs. Evidence-Verified Agent (C).
- **RQ5 (Reliability):** Unsupported claims, invalid citations, numerical errors, and partial abstention.

## Quick Start (Windows PowerShell)

```powershell
cd "D:\personal work\Fellowship\FinTrace-Bench"
.\scripts\setup.ps1
.\scripts\ingest.ps1
.\scripts\validate.ps1
.\scripts\test.ps1
.\scripts\start.ps1
```

Open:
- **Research Dashboard:** http://localhost:5173
- **API OpenAPI Docs:** http://localhost:8000/docs

## Running the Pilot Benchmark

```powershell
.\scripts\run_benchmark.ps1 -Model "llama3.1:8b" -Split "all" -Strategy "hybrid" -TopK 5
```

## Running the MCP Financial Tool Server

```powershell
python mcp_server\server.py
```

## Docker Deployment

```powershell
docker compose up --build
```

## Architecture & Documentation

- [Initial Dataset Audit](docs/INITIAL_DATASET_AUDIT.md)
- [Dataset Inventory](docs/DATASET_INVENTORY.md)
- [Requirements Traceability](docs/REQUIREMENTS_TRACEABILITY.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Research Limitations](docs/RESEARCH_LIMITATIONS.md)
- [Demo Guide](docs/DEMO_GUIDE.md)
