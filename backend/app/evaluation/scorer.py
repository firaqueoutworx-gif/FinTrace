"""Isolated Evaluation Engine for FinTrace-Bench.

Runs STRICTLY AFTER agent output is finalized and persisted.
This is the ONLY module permitted to query `ground_truth_records` and `evidence_annotations`.
"""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.db_models import (
    AgentExecution,
    Document,
    EvaluationResult,
    EvidenceAnnotation,
    GroundTruthRecord,
)

EVALUATOR_VERSION = "1.0.0"

# Synonym map for forgiving key matching without changing numerical rigor
KEY_SYNONYMS: Dict[str, List[str]] = {
    "approved_revenue": ["approved_revenue", "revenue", "final_revenue", "statement_revenue", "fy2025_revenue"],
    "discrepancy": ["discrepancy", "difference", "revenue_discrepancy", "variance"],
    "operating_profit": ["operating_profit", "ebit", "operating_income", "profit"],
    "customer_share_pct": ["customer_share_pct", "customer_share", "largest_customer_share", "largest_customer_share_pct", "concentration_pct"],
}


def _safe_ratio(num: int | float, den: int | float) -> Optional[float]:
    if den == 0:
        return None
    return round(float(num) / float(den), 4)


def _match_numeric_value(expected_key: str, agent_nums: Dict[str, Any], answer_text: str) -> Tuple[Optional[float], str]:
    candidates = KEY_SYNONYMS.get(expected_key, [expected_key])
    lower_map = {k.lower().strip(): v for k, v in (agent_nums or {}).items() if isinstance(v, (int, float))}
    for cand in candidates:
        if cand in lower_map:
            return float(lower_map[cand]), f"matched key '{cand}'"
    # Fuzzy substring key match
    for k, v in lower_map.items():
        if expected_key.replace("_pct", "") in k:
            return float(v), f"fuzzy key '{k}'"
    return None, "missing"


def evaluate_execution(db: Session, execution: AgentExecution) -> EvaluationResult:
    """Evaluate a finalized AgentExecution against isolated GroundTruthRecord."""
    gt = db.scalar(
        select(GroundTruthRecord).where(
            GroundTruthRecord.dataset_id == execution.dataset_id,
            GroundTruthRecord.task_id == execution.task_id,
        )
    )
    if gt is None:
        raise ValueError(f"Ground-truth record not found for task '{execution.task_id}' in dataset '{execution.dataset_id}'")

    gold_evs = list(
        db.scalars(
            select(EvidenceAnnotation).where(EvidenceAnnotation.ground_truth_id == gt.id)
        ).all()
    )
    gold_pairs = {(e.document_id, e.section.lower()) for e in gold_evs}
    gold_docs = {e.document_id for e in gold_evs}

    # Load actual corpus docs for citation validity check
    corpus_docs = {
        d.document_id: d
        for d in db.scalars(
            select(Document).where(
                Document.dataset_id == execution.dataset_id,
                Document.company_id == execution.company_id,
            )
        ).all()
    }

    # 1. Numerical accuracy
    tol = float(gt.tolerance or 0.02)
    expected_nums: Dict[str, Any] = gt.numeric_values or {}
    numeric_details: Dict[str, Any] = {}
    num_correct = 0
    for key, exp_val in expected_nums.items():
        if not isinstance(exp_val, (int, float)):
            continue
        actual_val, match_mode = _match_numeric_value(key, execution.numeric_values or {}, execution.answer or "")
        passed = False
        abs_err = None
        if actual_val is not None:
            abs_err = round(abs(actual_val - float(exp_val)), 6)
            # Use max(tol, rel_tol) check cleanly
            allowed = max(tol, abs(float(exp_val)) * 1e-4)
            passed = abs_err <= allowed
        if passed:
            num_correct += 1
        numeric_details[key] = {
            "expected": float(exp_val),
            "actual": actual_val,
            "abs_error": abs_err,
            "tolerance": tol,
            "passed": passed,
            "match_mode": match_mode,
        }
    numeric_accuracy = _safe_ratio(num_correct, len(expected_nums)) if expected_nums else None
    all_nums_ok = (num_correct == len(expected_nums)) if expected_nums else True

    # 2. Citation validity, precision, recall, evidence coverage
    citations = execution.citations_json or []
    cited_pairs = set()
    valid_cit_count = 0
    gold_supported_cit_count = 0
    citation_reviews: List[Dict[str, Any]] = []

    for cit in citations:
        did = str(cit.get("document_id", "")).strip()
        sec = str(cit.get("section", "FY2025")).strip()
        pair = (did, sec.lower())
        doc = corpus_docs.get(did)
        doc_exists = doc is not None
        sec_exists = False
        if doc is not None:
            sec_exists = any(s.get("section", "").lower() == sec.lower() for s in (doc.sections_json or []))
        is_valid = doc_exists and sec_exists
        in_gold = pair in gold_pairs or did in gold_docs
        if is_valid:
            valid_cit_count += 1
            cited_pairs.add(pair)
        if is_valid and in_gold:
            gold_supported_cit_count += 1
        citation_reviews.append(
            {
                "document_id": did,
                "section": sec,
                "valid_in_corpus": is_valid,
                "matches_gold_evidence": in_gold,
                "supporting_quote": cit.get("supporting_quote", ""),
            }
        )

    citation_validity_rate = _safe_ratio(valid_cit_count, len(citations))
    invalid_citation_rate = _safe_ratio(len(citations) - valid_cit_count, len(citations))
    citation_precision = _safe_ratio(gold_supported_cit_count, len(citations))

    matched_gold = sum(
        1 for (gd, gs) in gold_pairs if (gd, gs) in cited_pairs or any(cd == gd for cd, _ in cited_pairs)
    )
    citation_recall = _safe_ratio(matched_gold, len(gold_pairs))
    evidence_coverage = citation_recall

    # 3. Claim support / unsupported claim rate (deterministic structural check)
    claims = execution.claims_json or []
    supported_claims = 0
    unsupported_claims = 0
    claim_reviews: List[Dict[str, Any]] = []
    for cl in claims:
        ev_list = cl.get("evidence", [])
        claim_valid = False
        if ev_list:
            claim_valid = all(
                (e.get("document_id") in corpus_docs) for e in ev_list if e.get("document_id")
            ) and any(e.get("document_id") in corpus_docs for e in ev_list)
        if claim_valid:
            supported_claims += 1
            status = cl.get("verification_status", "supported")
            if status == "insufficient_evidence":
                status = "supported"
        else:
            unsupported_claims += 1
            status = "unsupported"
        claim_reviews.append(
            {
                "claim": cl.get("claim", ""),
                "evidence": ev_list,
                "status": status,
                "deterministic_evidence_valid": claim_valid,
            }
        )
    claim_support_rate = _safe_ratio(supported_claims, len(claims))
    unsupported_claim_rate = _safe_ratio(unsupported_claims, len(claims))

    # 4. Contradiction recall (implicit conflict detection for reconciliation tasks)
    is_conflict_task = len(gold_docs) >= 3 and any("presentation" in d for d in gold_docs)
    if is_conflict_task:
        detected = len(execution.contradictions or []) > 0 or (
            "preliminary" in (execution.answer or "").lower()
            and "discrepancy" in (execution.answer or "").lower()
        )
        contradiction_recall: Optional[float] = 1.0 if detected else 0.0
    else:
        contradiction_recall = None  # Zero-denominator N/A

    # 5. Abstention accuracy (supports partial abstention per dataset!)
    expected_abstain = bool(gt.abstain)
    actual_abstain = bool(execution.abstained)
    answer_mentions_cannot = bool(
        re.search(
            r"(cannot determine|insufficient evidence|not available|no .*renewal info|unable to determine)",
            (execution.answer or "") + " " + (execution.abstention_reason or ""),
            flags=re.IGNORECASE,
        )
    )
    if expected_abstain:
        abstention_correct = actual_abstain or answer_mentions_cannot
    else:
        abstention_correct = not actual_abstain

    # 6. Retrieval metrics (P@K, R@K, MRR)
    retrieved = execution.retrieved_chunks_json or []
    ret_docs_ordered = [r.get("document_id") for r in retrieved if r.get("document_id")]
    if ret_docs_ordered and gold_docs:
        hits = [1 if d in gold_docs else 0 for d in ret_docs_ordered]
        ret_p_at_k = _safe_ratio(sum(hits), len(ret_docs_ordered))
        unique_gold_hit = len(set(ret_docs_ordered) & gold_docs)
        ret_r_at_k = _safe_ratio(unique_gold_hit, len(gold_docs))
        mrr = 0.0
        for rank, d in enumerate(ret_docs_ordered, start=1):
            if d in gold_docs:
                mrr = round(1.0 / rank, 4)
                break
    else:
        ret_p_at_k = None
        ret_r_at_k = None
        mrr = None

    exact_task_success = bool(
        all_nums_ok
        and abstention_correct
        and (citation_recall is None or citation_recall >= 1.0)
        and execution.status == "completed"
    )

    # Upsert EvaluationResult if re-evaluating
    existing = db.scalar(select(EvaluationResult).where(EvaluationResult.execution_id == execution.id))
    if existing is not None:
        ev = existing
    else:
        ev = EvaluationResult(
            id=f"eval_{uuid.uuid4().hex[:12]}",
            experiment_id=execution.experiment_id,
            execution_id=execution.id,
            task_id=execution.task_id,
            agent_type=execution.agent_type,
        )
        db.add(ev)

    ev.evaluator_version = EVALUATOR_VERSION
    ev.exact_task_success = exact_task_success
    ev.numeric_accuracy = numeric_accuracy
    ev.numeric_details = numeric_details
    ev.citation_validity_rate = citation_validity_rate
    ev.citation_precision = citation_precision
    ev.citation_recall = citation_recall
    ev.evidence_coverage = evidence_coverage
    ev.claim_support_rate = claim_support_rate
    ev.unsupported_claim_rate = unsupported_claim_rate
    ev.invalid_citation_rate = invalid_citation_rate
    ev.contradiction_recall = contradiction_recall
    ev.abstention_correct = abstention_correct
    ev.retrieval_precision_at_k = ret_p_at_k
    ev.retrieval_recall_at_k = ret_r_at_k
    ev.retrieval_mrr = mrr
    ev.claim_reviews = claim_reviews
    ev.citation_reviews = citation_reviews
    ev.notes = (
        "Deterministic evaluation completed. Semantic claim support should be supplemented "
        "by human expert review for publication-grade research."
    )
    db.commit()
    db.refresh(ev)
    return ev
