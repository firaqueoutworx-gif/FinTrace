"""Unit tests for dataset parsing, validation, chunking, financial tools, and evaluation scoring."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.database import Base, init_db
from backend.app.evidence.tools import FinancialToolSuite
from backend.app.ingestion.parser import parse_markdown_sections
from backend.app.ingestion.service import IngestionService
from backend.app.retrieval.chunker import chunk_document
from backend.app.retrieval.retriever import RetrieverService


@pytest.fixture()
def temp_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    init_db(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        IngestionService(db).ingest_dataset(dataset_id="pilot_v1", index_vectors=False)
        yield db
    finally:
        db.close()


def test_parse_markdown_sections():
    text = "# C1_statement\n\nIntro\n\n## FY2025\nRevenue: 110.\n"
    secs = parse_markdown_sections(text)
    assert len(secs) == 1
    assert secs[0]["section"] == "FY2025"
    assert "Revenue: 110" in secs[0]["content"]


def test_chunk_document_preserves_metadata():
    doc = {
        "document_id": "C1_statement",
        "company_id": "C1",
        "document_type": "statement",
        "reporting_period": "FY2025",
        "content": "# C1\n## FY2025\nRevenue: 110.",
        "sections": [{"section": "FY2025", "char_start": 5, "char_end": 28, "content": "Revenue: 110."}],
    }
    chunks = chunk_document(doc, chunk_size=200, chunk_overlap=20)
    assert len(chunks) == 1
    assert chunks[0]["document_id"] == "C1_statement"
    assert chunks[0]["section"] == "FY2025"


def test_financial_calculations_and_normalization(temp_db):
    tools = FinancialToolSuite(temp_db, "pilot_v1")

    op = tools.calculate_operating_profit(110, 65, 21)
    assert op["gross_profit"] == 45.0
    assert op["operating_profit"] == 24.0

    fcf = tools.calculate_free_cash_flow(16, 6)
    assert fcf["free_cash_flow"] == 10.0

    ratio = tools.calculate_financial_ratio(33, 110, as_percentage=True, ratio_name="customer_share_pct")
    assert ratio["value"] == 30.0

    pct = tools.calculate_percentage_change(100, 120)
    assert pct["percentage_change"] == 20.0

    norm = tools.normalize_financial_units(2.5, "billions", "millions")
    assert norm["value"] == 2500.0

    div0 = tools.calculate_financial_ratio(10, 0)
    assert "error" in div0


def test_extract_metrics_and_cross_doc_inconsistency(temp_db):
    tools = FinancialToolSuite(temp_db, "pilot_v1")
    rev = tools.extract_financial_metric("C1_statement", "revenue")
    assert rev["found"] is True
    assert rev["value"] == 110.0

    inc = tools.find_cross_document_inconsistencies("C1")
    assert len(inc["inconsistencies"]) == 1
    assert inc["inconsistencies"][0]["difference"] == 5.0
    assert inc["inconsistencies"][0]["authoritative_source"] == "C1_statement"


def test_verify_evidence_reference(temp_db):
    tools = FinancialToolSuite(temp_db, "pilot_v1")
    ok = tools.verify_evidence_reference("C1_statement", "FY2025", "FY2025 revenue: 110")
    assert ok["valid"] is True
    assert ok["quote_verified"] is True

    bad_doc = tools.verify_evidence_reference("C99_fake", "FY2025")
    assert bad_doc["valid"] is False

    bad_sec = tools.verify_evidence_reference("C1_statement", "FY1999")
    assert bad_sec["valid"] is False


def test_keyword_retrieval(temp_db):
    ret = RetrieverService(temp_db)
    results = ret.retrieve("pilot_v1", "operating expenses cost of goods sold", strategy="keyword", top_k=3, company_id="C2")
    assert len(results) > 0
    assert results[0]["document_id"] == "C2_statement"
