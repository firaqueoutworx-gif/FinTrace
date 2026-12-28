"""Shared deterministic financial tools & document access layer.

Used identically by both direct Python LangGraph agents AND the MCP server.
Strictly isolated: ZERO access to ground_truth_records or evidence_annotations.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import IsolationViolationError
from backend.app.models.db_models import Document, DocumentChunk
from backend.app.retrieval.retriever import RetrieverService


UNIT_TO_MILLIONS: Dict[str, float] = {
    "ones": 1e-6,
    "units": 1e-6,
    "thousands": 1e-3,
    "thousand": 1e-3,
    "millions": 1.0,
    "million": 1.0,
    "billions": 1e3,
    "billion": 1e3,
}

# Deterministic regex extractors tuned for financial prose/tables
METRIC_PATTERNS: Dict[str, str] = {
    "revenue": r"(?:FY\d{4}\s+)?(?:claims\s+(?:FY\d{4}\s+)?)?revenue(?:\s+of)?\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
    "cost_of_goods_sold": r"cost of goods sold\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
    "operating_expenses": r"operating expenses\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
    "operating_cash_flow": r"operating cash flow\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
    "capital_expenditure": r"capital expenditure\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
    "largest_customer_revenue": r"largest customer revenue\s*[:\s]\s*(-?\d+(?:\.\d+)?)",
}


def _check_isolation(identifier: str) -> None:
    lowered = identifier.lower()
    if any(tok in lowered for tok in ("ground_truth", "gold_label", "expected_answer", "rubric")):
        raise IsolationViolationError(f"Unauthorized access attempt blocked for '{identifier}'")


class FinancialToolSuite:
    """Typed, logged, ground-truth-isolated financial tool implementations."""

    def __init__(self, db: Session, dataset_id: str, retriever: Optional[RetrieverService] = None):
        self.db = db
        self.dataset_id = dataset_id
        self.retriever = retriever or RetrieverService(db)
        self.call_log: List[Dict[str, Any]] = []

    def _record(self, tool_name: str, inputs: Dict[str, Any], outputs: Dict[str, Any], t0: float, error: Optional[str] = None) -> Dict[str, Any]:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        self.call_log.append(
            {
                "step_index": len(self.call_log),
                "tool_name": tool_name,
                "inputs": inputs,
                "outputs": outputs,
                "latency_ms": latency_ms,
                "success": error is None,
                "error_message": error,
            }
        )
        return outputs

    # 1. search_financial_documents
    def search_financial_documents(
        self,
        query: str,
        company_id: Optional[str] = None,
        document_type: Optional[str] = None,
        reporting_period: Optional[str] = None,
        strategy: str = "hybrid",
        top_k: int = 5,
        allowed_document_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {
            "query": query,
            "company_id": company_id,
            "document_type": document_type,
            "strategy": strategy,
            "top_k": top_k,
        }
        try:
            _check_isolation(query)
            if document_type:
                _check_isolation(document_type)
            results = self.retriever.retrieve(
                dataset_id=self.dataset_id,
                query=query,
                strategy=strategy,
                top_k=top_k,
                company_id=company_id,
                document_type=document_type,
                reporting_period=reporting_period,
                allowed_document_ids=allowed_document_ids,
            )
            return self._record("search_financial_documents", inputs, {"results": results, "count": len(results)}, t0)
        except Exception as exc:
            return self._record("search_financial_documents", inputs, {"error": str(exc)}, t0, error=str(exc))

    # 2. retrieve_document_section
    def retrieve_document_section(self, document_id: str, section: str = "FY2025") -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"document_id": document_id, "section": section}
        try:
            _check_isolation(document_id)
            _check_isolation(section)
            doc = self.db.scalar(
                select(Document).where(
                    Document.dataset_id == self.dataset_id,
                    Document.document_id == document_id,
                )
            )
            if doc is None:
                return self._record(
                    "retrieve_document_section",
                    inputs,
                    {"found": False, "error": f"Document '{document_id}' not found"},
                    t0,
                    error=f"Document '{document_id}' not found",
                )
            for s in doc.sections_json or []:
                if s.get("section", "").lower() == section.lower():
                    out = {
                        "found": True,
                        "document_id": doc.document_id,
                        "company_id": doc.company_id,
                        "document_type": doc.document_type,
                        "section": s["section"],
                        "content": s["content"],
                        "char_start": s.get("char_start", 0),
                        "char_end": s.get("char_end", len(doc.content)),
                        "currency": doc.currency,
                        "units": doc.units,
                    }
                    return self._record("retrieve_document_section", inputs, out, t0)
            return self._record(
                "retrieve_document_section",
                inputs,
                {"found": False, "document_id": document_id, "section": section, "error": "Section not found"},
                t0,
                error="Section not found",
            )
        except Exception as exc:
            return self._record("retrieve_document_section", inputs, {"error": str(exc)}, t0, error=str(exc))

    # 3. get_document_metadata
    def get_document_metadata(self, document_id: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"document_id": document_id}
        try:
            _check_isolation(document_id)
            doc = self.db.scalar(
                select(Document).where(
                    Document.dataset_id == self.dataset_id,
                    Document.document_id == document_id,
                )
            )
            if doc is None:
                return self._record("get_document_metadata", inputs, {"found": False}, t0, error="Not found")
            out = {
                "found": True,
                "document_id": doc.document_id,
                "company_id": doc.company_id,
                "company_name": doc.company_name,
                "title": doc.title,
                "document_type": doc.document_type,
                "reporting_period": doc.reporting_period,
                "currency": doc.currency,
                "units": doc.units,
                "sections": [s.get("section") for s in (doc.sections_json or [])],
                "is_synthetic": doc.is_synthetic,
            }
            return self._record("get_document_metadata", inputs, out, t0)
        except Exception as exc:
            return self._record("get_document_metadata", inputs, {"error": str(exc)}, t0, error=str(exc))

    # 4. extract_financial_metric
    def extract_financial_metric(self, document_id: str, metric_name: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"document_id": document_id, "metric_name": metric_name}
        try:
            _check_isolation(document_id)
            doc = self.db.scalar(
                select(Document).where(
                    Document.dataset_id == self.dataset_id,
                    Document.document_id == document_id,
                )
            )
            if doc is None:
                return self._record("extract_financial_metric", inputs, {"found": False}, t0, error="Document not found")

            key = metric_name.lower().strip().replace(" ", "_")
            pattern = METRIC_PATTERNS.get(key)
            if pattern is None:
                escaped = re.escape(metric_name.strip())
                pattern = rf"{escaped}\s*[:\s]\s*(-?\d+(?:\.\d+)?)"
            m = re.search(pattern, doc.content, flags=re.IGNORECASE)
            if not m:
                return self._record(
                    "extract_financial_metric",
                    inputs,
                    {"found": False, "document_id": document_id, "metric_name": metric_name},
                    t0,
                )
            val = float(m.group(1))
            out = {
                "found": True,
                "document_id": document_id,
                "metric_name": key,
                "value": val,
                "currency": doc.currency,
                "units": doc.units,
                "matched_text": m.group(0).strip(),
            }
            return self._record("extract_financial_metric", inputs, out, t0)
        except Exception as exc:
            return self._record("extract_financial_metric", inputs, {"error": str(exc)}, t0, error=str(exc))

    # 5. compare_financial_metrics
    def compare_financial_metrics(
        self, label_a: str, value_a: float, label_b: str, value_b: float
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"label_a": label_a, "value_a": value_a, "label_b": label_b, "value_b": value_b}
        diff = round(value_b - value_a, 6)
        abs_diff = round(abs(diff), 6)
        pct_diff = round((diff / value_a) * 100.0, 4) if value_a != 0 else None
        out = {
            "label_a": label_a,
            "value_a": value_a,
            "label_b": label_b,
            "value_b": value_b,
            "difference": diff,
            "abs_difference": abs_diff,
            "pct_difference": pct_diff,
            "is_consistent": abs_diff < 1e-6,
        }
        return self._record("compare_financial_metrics", inputs, out, t0)

    # 6. calculate_percentage_change
    def calculate_percentage_change(self, old_value: float, new_value: float) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"old_value": old_value, "new_value": new_value}
        if old_value == 0:
            return self._record("calculate_percentage_change", inputs, {"error": "Division by zero"}, t0, error="Division by zero")
        pct = round(((new_value - old_value) / old_value) * 100.0, 4)
        out = {"old_value": old_value, "new_value": new_value, "change": round(new_value - old_value, 6), "percentage_change": pct}
        return self._record("calculate_percentage_change", inputs, out, t0)

    # 7. calculate_financial_ratio
    def calculate_financial_ratio(
        self, numerator: float, denominator: float, as_percentage: bool = False, ratio_name: str = "ratio"
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"numerator": numerator, "denominator": denominator, "as_percentage": as_percentage, "ratio_name": ratio_name}
        if denominator == 0:
            return self._record("calculate_financial_ratio", inputs, {"error": "Division by zero"}, t0, error="Division by zero")
        val = numerator / denominator
        if as_percentage:
            val *= 100.0
        out = {
            "ratio_name": ratio_name,
            "value": round(val, 4),
            "unit": "percent" if as_percentage else "ratio",
            "formula": f"({numerator} / {denominator})" + (" * 100" if as_percentage else ""),
        }
        return self._record("calculate_financial_ratio", inputs, out, t0)

    # 8. normalize_financial_units
    def normalize_financial_units(
        self, value: float, from_unit: str, to_unit: str = "millions"
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"value": value, "from_unit": from_unit, "to_unit": to_unit}
        f = UNIT_TO_MILLIONS.get(from_unit.lower().strip())
        t = UNIT_TO_MILLIONS.get(to_unit.lower().strip())
        if f is None or t is None:
            return self._record("normalize_financial_units", inputs, {"error": f"Unsupported unit conversion: {from_unit} -> {to_unit}"}, t0, error="Unsupported unit")
        normalized = round((value * f) / t, 6)
        return self._record("normalize_financial_units", inputs, {"original": value, "from_unit": from_unit, "to_unit": to_unit, "value": normalized}, t0)

    # 9. verify_evidence_reference
    def verify_evidence_reference(
        self, document_id: str, section: str = "FY2025", quote: str = ""
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"document_id": document_id, "section": section, "quote": quote}
        try:
            _check_isolation(document_id)
            doc = self.db.scalar(
                select(Document).where(
                    Document.dataset_id == self.dataset_id,
                    Document.document_id == document_id,
                )
            )
            if doc is None:
                return self._record("verify_evidence_reference", inputs, {"valid": False, "reason": "Document does not exist"}, t0)
            sec_match = next(
                (s for s in (doc.sections_json or []) if s.get("section", "").lower() == section.lower()),
                None,
            )
            if sec_match is None:
                return self._record("verify_evidence_reference", inputs, {"valid": False, "reason": f"Section '{section}' not found in '{document_id}'"}, t0)
            quote_verified = True
            if quote.strip():
                norm_sec = re.sub(r"\s+", " ", sec_match["content"].lower())
                norm_q = re.sub(r"\s+", " ", quote.lower().strip())
                quote_verified = norm_q in norm_sec
            out = {
                "valid": True,
                "document_exists": True,
                "section_exists": True,
                "quote_verified": quote_verified,
                "document_id": doc.document_id,
                "section": sec_match["section"],
                "section_content": sec_match["content"],
            }
            return self._record("verify_evidence_reference", inputs, out, t0)
        except Exception as exc:
            return self._record("verify_evidence_reference", inputs, {"valid": False, "error": str(exc)}, t0, error=str(exc))

    # 10. find_cross_document_inconsistencies
    def find_cross_document_inconsistencies(self, company_id: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"company_id": company_id}
        try:
            _check_isolation(company_id)
            docs = list(
                self.db.scalars(
                    select(Document).where(
                        Document.dataset_id == self.dataset_id,
                        Document.company_id == company_id,
                    )
                ).all()
            )
            revenues: Dict[str, float] = {}
            authority_notes: List[str] = []
            for d in docs:
                m = re.search(METRIC_PATTERNS["revenue"], d.content, flags=re.IGNORECASE)
                if m and d.document_type != "notes":
                    revenues[d.document_id] = float(m.group(1))
                if d.document_type == "notes":
                    if "approved final source" in d.content.lower():
                        authority_notes.append(f"{d.document_id}: statement is approved final source; presentation is preliminary.")

            inconsistencies: List[Dict[str, Any]] = []
            items = list(revenues.items())
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    (doc_a, val_a), (doc_b, val_b) = items[i], items[j]
                    if abs(val_a - val_b) > 1e-6:
                        auth = doc_a if "statement" in doc_a else (doc_b if "statement" in doc_b else None)
                        inconsistencies.append(
                            {
                                "metric": "revenue",
                                "source_a": doc_a,
                                "value_a": val_a,
                                "source_b": doc_b,
                                "value_b": val_b,
                                "difference": round(abs(val_a - val_b), 4),
                                "authoritative_source": auth,
                                "explanation": "; ".join(authority_notes) if authority_notes else "Unreconciled difference across documents.",
                            }
                        )
            out = {
                "company_id": company_id,
                "checked_documents": [d.document_id for d in docs],
                "inconsistencies": inconsistencies,
                "authority_notes": authority_notes,
            }
            return self._record("find_cross_document_inconsistencies", inputs, out, t0)
        except Exception as exc:
            return self._record("find_cross_document_inconsistencies", inputs, {"error": str(exc)}, t0, error=str(exc))

    # Helper deterministic arithmetic calculations for operating profit / FCF
    def calculate_operating_profit(self, revenue: float, cogs: float, opex: float) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"revenue": revenue, "cost_of_goods_sold": cogs, "operating_expenses": opex}
        gross_profit = round(revenue - cogs, 4)
        operating_profit = round(gross_profit - opex, 4)
        out = {
            "gross_profit": gross_profit,
            "operating_profit": operating_profit,
            "formula": f"{revenue} - {cogs} - {opex}",
        }
        return self._record("calculate_operating_profit", inputs, out, t0)

    def calculate_free_cash_flow(self, operating_cash_flow: float, capital_expenditure: float) -> Dict[str, Any]:
        t0 = time.perf_counter()
        inputs = {"operating_cash_flow": operating_cash_flow, "capital_expenditure": capital_expenditure}
        fcf = round(operating_cash_flow - capital_expenditure, 4)
        out = {
            "free_cash_flow": fcf,
            "formula": f"{operating_cash_flow} - {capital_expenditure}",
        }
        return self._record("calculate_free_cash_flow", inputs, out, t0)
