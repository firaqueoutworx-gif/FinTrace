"""MCP Tool Server for FinTrace-Bench.

Exposes the exact same deterministic FinancialToolSuite used by Python agents.
Enforces strict ground-truth isolation at the server boundary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

# Allow running directly as `python mcp_server/server.py`
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.fastmcp import FastMCP  # type: ignore

from backend.app.core.database import get_session_factory, init_db
from backend.app.evidence.tools import FinancialToolSuite

mcp = FastMCP("FinTrace-Bench Financial Tools")


def _with_tools(dataset_id: str, fn):
    init_db()
    factory = get_session_factory()
    db = factory()
    try:
        tools = FinancialToolSuite(db, dataset_id)
        return json.dumps(fn(tools), indent=2)
    finally:
        db.close()


@mcp.tool()
def search_financial_documents(
    query: str,
    dataset_id: str = "pilot_v1",
    company_id: Optional[str] = None,
    document_type: Optional[str] = None,
    strategy: str = "hybrid",
    top_k: int = 5,
) -> str:
    """Search permitted financial documents (ground truth is strictly excluded)."""
    return _with_tools(
        dataset_id,
        lambda t: t.search_financial_documents(
            query=query, company_id=company_id, document_type=document_type, strategy=strategy, top_k=top_k
        ),
    )


@mcp.tool()
def retrieve_document_section(document_id: str, section: str = "FY2025", dataset_id: str = "pilot_v1") -> str:
    """Retrieve a specific section from an ingested financial document."""
    return _with_tools(dataset_id, lambda t: t.retrieve_document_section(document_id=document_id, section=section))


@mcp.tool()
def get_document_metadata(document_id: str, dataset_id: str = "pilot_v1") -> str:
    """Get structured metadata for an ingested financial document."""
    return _with_tools(dataset_id, lambda t: t.get_document_metadata(document_id=document_id))


@mcp.tool()
def extract_financial_metric(document_id: str, metric_name: str, dataset_id: str = "pilot_v1") -> str:
    """Deterministically extract a named financial metric from a document."""
    return _with_tools(dataset_id, lambda t: t.extract_financial_metric(document_id=document_id, metric_name=metric_name))


@mcp.tool()
def compare_financial_metrics(label_a: str, value_a: float, label_b: str, value_b: float) -> str:
    """Compare two financial metric values deterministically."""
    return _with_tools("pilot_v1", lambda t: t.compare_financial_metrics(label_a, value_a, label_b, value_b))


@mcp.tool()
def calculate_percentage_change(old_value: float, new_value: float) -> str:
    """Calculate percentage change from old_value to new_value."""
    return _with_tools("pilot_v1", lambda t: t.calculate_percentage_change(old_value, new_value))


@mcp.tool()
def calculate_financial_ratio(
    numerator: float, denominator: float, as_percentage: bool = False, ratio_name: str = "ratio"
) -> str:
    """Calculate a financial ratio deterministically."""
    return _with_tools(
        "pilot_v1",
        lambda t: t.calculate_financial_ratio(numerator, denominator, as_percentage, ratio_name),
    )


@mcp.tool()
def normalize_financial_units(value: float, from_unit: str, to_unit: str = "millions") -> str:
    """Normalize financial values between ones, thousands, millions, and billions."""
    return _with_tools("pilot_v1", lambda t: t.normalize_financial_units(value, from_unit, to_unit))


@mcp.tool()
def verify_evidence_reference(
    document_id: str, section: str = "FY2025", quote: str = "", dataset_id: str = "pilot_v1"
) -> str:
    """Verify that a cited document, section, and optional quote exist in the permitted corpus."""
    return _with_tools(dataset_id, lambda t: t.verify_evidence_reference(document_id, section, quote))


@mcp.tool()
def find_cross_document_inconsistencies(company_id: str, dataset_id: str = "pilot_v1") -> str:
    """Identify revenue discrepancies across a company's ingested financial documents."""
    return _with_tools(dataset_id, lambda t: t.find_cross_document_inconsistencies(company_id))


if __name__ == "__main__":
    mcp.run()
