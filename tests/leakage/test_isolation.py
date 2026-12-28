"""Research integrity and ground-truth isolation / leakage prevention tests."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.database import init_db
from backend.app.evidence.tools import FinancialToolSuite
from backend.app.ingestion.service import IngestionService
from backend.app.models.db_models import Document, DocumentChunk
from backend.app.schemas.domain import AgentTaskView


@pytest.fixture()
def isolated_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    init_db(engine)
    db = sessionmaker(bind=engine)()
    try:
        report = IngestionService(db).ingest_dataset(dataset_id="pilot_v1", index_vectors=False)
        yield db, report
    finally:
        db.close()


def test_ground_truth_excluded_from_documents_and_chunks(isolated_db):
    db, report = isolated_db
    assert report["ground_truth_indexed"] is False

    docs = list(db.scalars(select(Document)).all())
    chunks = list(db.scalars(select(DocumentChunk)).all())
    assert len(docs) == 20
    assert len(chunks) >= 20

    for d in docs:
        assert "ground_truth" not in d.document_id.lower()
        assert "ground_truth" not in d.source_path.lower()
        assert "abstain_scope" not in d.content.lower()
        assert "customer_share_pct" not in d.content.lower()

    for c in chunks:
        assert "ground_truth" not in c.chunk_id.lower()
        assert "abstain_scope" not in c.text.lower()


def test_agent_task_view_has_no_ground_truth_fields():
    fields = set(AgentTaskView.model_fields.keys())
    forbidden = {"numeric_values", "rubric", "tolerance", "abstain", "abstain_scope", "evidence", "expected_answer"}
    assert fields.isdisjoint(forbidden)


def test_financial_tools_block_ground_truth_access(isolated_db):
    db, _ = isolated_db
    tools = FinancialToolSuite(db, "pilot_v1")

    r1 = tools.retrieve_document_section("ground_truth/T01")
    assert "error" in r1
    assert "blocked" in r1["error"].lower() or "unauthorized" in r1["error"].lower()

    r2 = tools.search_financial_documents("ground_truth rubric")
    assert "error" in r2
    assert "blocked" in r2["error"].lower() or "unauthorized" in r2["error"].lower()

    r3 = tools.get_document_metadata("expected_answer_T01")
    assert "error" in r3
    assert "blocked" in r3["error"].lower() or "unauthorized" in r3["error"].lower()
