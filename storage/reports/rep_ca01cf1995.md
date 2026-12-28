# FinTrace-Bench Research Report — Pilot Smoke Benchmark — C1 (A vs B vs C)

**Generated:** 2026-12-28T15:49:34.346943+00:00  
**Benchmark:** FinTrace-Bench — Evidence-Grounded Evaluation of AI Agents for Long-Horizon Financial Due Diligence  
**Data Notice:** Synthetic pilot dataset (`n = 15` tasks, `5` fictional companies). Exploratory prototype results only.

## 1. Research Objectives
- **RQ1 (Financial Reasoning):** Multi-document financial question accuracy.
- **RQ2 (Evidence Grounding):** Verifiable documentary citation reliability.
- **RQ3 (Reconciliation):** Cross-document inconsistency detection and resolution.
- **RQ4 (Architecture Comparison):** Agent A (Baseline RAG) vs. Agent B (Tool-Using) vs. Agent C (Evidence-Verified).
- **RQ5 (Reliability):** Unsupported claims, invalid citations, and partial abstention.

## 2. Dataset Summary
- **Dataset:** `FinTrace-Bench Pilot v1.0` (`pilot_v1`)
- **SHA-256 Hash:** `286c0772b732c33a7d06c6ac421f8fafad5d1cec7b8e679a8a5618ab1e4bd486`
- **Counts:** 5 companies, 20 documents, 15 tasks
- **Validation Status:** `valid_with_warnings`

## 3. Experimental Setup & Observed Results
- **Experiment ID:** `exp_f335fad132` (`partially_completed`)
- **Model:** `llama3.1:8b` | **Embedding:** `nomic-embed-text:latest`
- **Retrieval:** `hybrid` (top_k=5)
- **Repetitions:** 1 | **Seed:** `42` | **Git Commit:** `N/A`
- **Runtime:** 454661.9100 ms

| Agent | Runs (OK/Total) | Exact Success | Numeric Acc. | Citation Prec. | Citation Recall | Unsupp. Claims | Abstention Acc. | Avg Latency (ms) | Avg Tools |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_rag` | 2/3 | 0.5000 | 0.5000 | 1.0000 | 1.0000 | 0.0000 | 1.0000 | 24571.8750 | 0.0000 |
| `evidence_verified` | 3/3 | 0.6667 | 1.0000 | 0.8333 | 0.8889 | 0.0000 | 1.0000 | 46347.0933 | 14.0000 |
| `tool_agent` | 3/3 | 0.6667 | 1.0000 | 0.8889 | 0.7778 | 0.0000 | 1.0000 | 27703.1167 | 5.6667 |

## 4. Limitations & Research Integrity
- The pilot dataset contains 15 templated tasks across 5 fictional companies and 3 task families.
- `discrepancy` (5) and `customer_share_pct` (30.0%) are constant across companies; company-disjoint splits alone do not prevent template leakage.
- Ground-truth records are strictly isolated in a separate database table and never indexed into vector storage or exposed to agents/MCP tools.
- Automated evaluation metrics should be paired with human expert financial review before making publication claims.