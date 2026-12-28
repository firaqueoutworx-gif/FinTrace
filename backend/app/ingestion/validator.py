"""Comprehensive dataset integrity validator for FinTrace-Bench."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List


def validate_parsed_dataset(
    documents: List[Dict[str, Any]],
    tasks: List[Dict[str, Any]],
    ground_truths: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Validate structural, referential, and schema integrity of a parsed dataset."""
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Duplicate IDs
    doc_ids = [d["document_id"] for d in documents]
    task_ids = [t.get("id") or t.get("task_id") for t in tasks]
    gt_task_ids = [g.get("task_id") for g in ground_truths]

    for dup, cnt in Counter(doc_ids).items():
        if cnt > 1:
            errors.append(f"Duplicate document_id '{dup}' ({cnt} occurrences)")
    for dup, cnt in Counter(task_ids).items():
        if cnt > 1:
            errors.append(f"Duplicate task_id '{dup}' ({cnt} occurrences)")
    for dup, cnt in Counter(gt_task_ids).items():
        if cnt > 1:
            errors.append(f"Duplicate ground-truth task_id '{dup}' ({cnt} occurrences)")

    doc_map = {d["document_id"]: d for d in documents}
    task_set = set(task_ids)
    gt_map = {g.get("task_id"): g for g in ground_truths}

    referenced_docs = set()
    gold_evidence_docs = set()

    # 2. Task schema & document references
    for task in tasks:
        tid = task.get("id") or task.get("task_id")
        if not tid:
            errors.append("Task missing 'id'")
            continue
        for field in ("company_id", "category", "difficulty", "question", "document_ids"):
            if field not in task or task[field] in (None, ""):
                errors.append(f"Task '{tid}' missing required field '{field}'")

        for did in task.get("document_ids", []):
            referenced_docs.add(did)
            if did not in doc_map:
                errors.append(f"Task '{tid}' references missing document '{did}'")
            elif doc_map[did]["company_id"] != task.get("company_id"):
                warnings.append(
                    f"Task '{tid}' (company {task.get('company_id')}) references doc '{did}' "
                    f"from company {doc_map[did]['company_id']}"
                )

        if tid not in gt_map:
            errors.append(f"Task '{tid}' is missing a ground-truth record")

    # 3. Ground-truth schema & evidence references
    for gt in ground_truths:
        tid = gt.get("task_id")
        if tid not in task_set:
            errors.append(f"Orphan ground-truth record for unknown task '{tid}'")
            continue

        task = next((t for t in tasks if (t.get("id") or t.get("task_id")) == tid), {})
        task_doc_ids = set(task.get("document_ids", []))

        tol = gt.get("tolerance")
        if tol is None or not isinstance(tol, (int, float)) or tol < 0:
            errors.append(f"Ground truth '{tid}' has invalid tolerance: {tol}")

        if "abstain" not in gt or not isinstance(gt.get("abstain"), bool):
            errors.append(f"Ground truth '{tid}' missing boolean 'abstain' field")

        for ev in gt.get("evidence", []):
            did = ev.get("document_id")
            sec = ev.get("section")
            gold_evidence_docs.add(did)
            if did not in doc_map:
                errors.append(f"Ground truth '{tid}' references missing evidence document '{did}'")
                continue
            if did not in task_doc_ids:
                errors.append(f"Ground truth '{tid}' evidence '{did}' is not listed in task.document_ids")
            doc_sections = {s["section"] for s in doc_map[did].get("sections", [])}
            if sec and sec not in doc_sections:
                errors.append(
                    f"Ground truth '{tid}' references missing section '## {sec}' in '{did}' "
                    f"(found: {sorted(doc_sections)})"
                )

        if gt.get("abstain") and gt.get("numeric_values"):
            warnings.append(
                f"Task '{tid}' uses partial abstention (abstain=true, scope='{gt.get('abstain_scope', 'none')}') "
                f"with expected numeric_values {list(gt['numeric_values'].keys())}."
            )

    # 4. Unused documents & template uniformity checks
    unused_in_gt = sorted(set(doc_ids) - gold_evidence_docs)
    if unused_in_gt:
        warnings.append(
            f"{len(unused_in_gt)} documents are not cited in any pilot ground-truth evidence: {unused_in_gt}"
        )

    status = "invalid" if errors else ("valid_with_warnings" if warnings else "valid")
    return {
        "status": status,
        "valid": len(errors) == 0,
        "counts": {
            "companies": len({d["company_id"] for d in documents}),
            "documents": len(documents),
            "tasks": len(tasks),
            "ground_truth_records": len(ground_truths),
            "unused_in_ground_truth": len(unused_in_gt),
        },
        "errors": errors,
        "warnings": warnings,
        "expert_validated": False,
        "note": "Structural and referential validation only; not financial expert validation.",
    }
