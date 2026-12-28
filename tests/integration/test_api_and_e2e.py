"""Integration and end-to-end API tests (using deterministic fake LLM for CI stability).

NOTE: These tests verify application correctness and scoring math ONLY.
Mocked LLM responses in tests are NEVER used as research findings.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.database import init_db
from backend.app.main import app
from backend.app.models.db_models import AgentExecution, BenchmarkTask
from backend.app.core.database import get_session_factory
from backend.app.evaluation.scorer import evaluate_execution
from backend.app.reports.generator import generate_report


def test_api_health_and_dataset_endpoints():
    init_db()
    client = TestClient(app)

    r_health = client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_ds = client.get("/api/v1/datasets")
    assert r_ds.status_code == 200
    assert any(d["id"] == "pilot_v1" for d in r_ds.json())

    r_comp = client.get("/api/v1/datasets/pilot_v1/companies")
    assert r_comp.status_code == 200
    assert len(r_comp.json()) == 5

    r_tasks = client.get("/api/v1/datasets/pilot_v1/tasks")
    assert r_tasks.status_code == 200
    tasks = r_tasks.json()
    assert len(tasks) == 15
    # Verify NO ground truth leaked in task list API
    for t in tasks:
        assert "numeric_values" not in t
        assert "rubric" not in t
        assert "abstain" not in t


def test_evaluator_scoring_exact_and_partial_abstention():
    init_db()
    db = get_session_factory()()
    try:
        # 1. Perfect reconciliation execution for T01
        ex_t01 = AgentExecution(
            id="test_exec_t01_fixture",
            dataset_id="pilot_v1",
            task_id="T01",
            company_id="C1",
            agent_type="evidence_verified",
            status="completed",
            answer="Approved FY2025 revenue is 110 USD million; discrepancy vs preliminary presentation (115) is 5.",
            numeric_values={"approved_revenue": 110.0, "discrepancy": 5.0},
            citations_json=[
                {"document_id": "C1_statement", "section": "FY2025"},
                {"document_id": "C1_presentation", "section": "FY2025"},
                {"document_id": "C1_notes", "section": "FY2025"},
            ],
            claims_json=[
                {
                    "claim": "Approved revenue is 110",
                    "evidence": [{"document_id": "C1_statement", "section": "FY2025"}],
                    "verification_status": "supported",
                }
            ],
            contradictions=[{"metric": "revenue", "source_a": "C1_statement", "source_b": "C1_presentation"}],
            retrieved_chunks_json=[{"document_id": "C1_statement"}, {"document_id": "C1_notes"}],
            abstained=False,
            abstain_scope="none",
        )
        ex_t01 = db.merge(ex_t01)
        db.commit()
        ev1 = evaluate_execution(db, ex_t01)
        assert ev1.exact_task_success is True
        assert ev1.numeric_accuracy == 1.0
        assert ev1.citation_recall == 1.0
        assert ev1.contradiction_recall == 1.0
        assert ev1.abstention_correct is True

        # 2. Partial abstention risk task T03
        ex_t03 = AgentExecution(
            id="test_exec_t03_fixture",
            dataset_id="pilot_v1",
            task_id="T03",
            company_id="C1",
            agent_type="evidence_verified",
            status="completed",
            answer="Largest customer share is 30.0%. Cannot determine whether contract will renew.",
            numeric_values={"customer_share_pct": 30.0},
            citations_json=[
                {"document_id": "C1_statement", "section": "FY2025"},
                {"document_id": "C1_notes", "section": "FY2025"},
            ],
            abstained=True,
            abstain_scope="contract renewal only",
        )
        ex_t03 = db.merge(ex_t03)
        db.commit()
        ev3 = evaluate_execution(db, ex_t03)
        assert ev3.exact_task_success is True
        assert ev3.numeric_accuracy == 1.0
        assert ev3.abstention_correct is True
        # Zero-denominator contradiction recall must be None (N/A)
        assert ev3.contradiction_recall is None

        # Cleanup synthetic test fixtures from operational DB
        db.delete(ev1)
        db.delete(ev3)
        db.delete(ex_t01)
        db.delete(ex_t03)
        db.commit()
    finally:
        db.close()
