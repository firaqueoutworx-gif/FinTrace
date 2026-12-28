"""Statistical aggregation across agent architectures, categories, difficulties, and splits."""
from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.db_models import AgentExecution, BenchmarkTask, EvaluationResult


def _stats(values: List[float]) -> Dict[str, Any]:
    if not values:
        return {"mean": None, "median": None, "std": None, "n": 0, "ci95": None}
    n = len(values)
    mean = statistics.fmean(values)
    median = statistics.median(values)
    std = statistics.stdev(values) if n > 1 else 0.0
    ci95 = (1.96 * std / math.sqrt(n)) if n > 1 else None
    return {
        "mean": round(mean, 4),
        "median": round(median, 4),
        "std": round(std, 4),
        "n": n,
        "ci95": round(ci95, 4) if ci95 is not None else None,
    }


def _summarize_group(items: List[tuple[AgentExecution, Optional[EvaluationResult]]]) -> Dict[str, Any]:
    total = len(items)
    completed = [x for x in items if x[0].status == "completed"]
    failed = total - len(completed)
    evaluated = [(ex, ev) for ex, ev in items if ev is not None]

    def collect(attr: str) -> List[float]:
        out: List[float] = []
        for _, ev in evaluated:
            v = getattr(ev, attr, None)
            if isinstance(v, bool):
                out.append(1.0 if v else 0.0)
            elif isinstance(v, (int, float)):
                out.append(float(v))
        return out

    return {
        "total_runs": total,
        "completed_runs": len(completed),
        "failed_runs": failed,
        "completion_rate": round(len(completed) / total, 4) if total else None,
        "exact_task_success": _stats(collect("exact_task_success")),
        "numeric_accuracy": _stats(collect("numeric_accuracy")),
        "citation_validity_rate": _stats(collect("citation_validity_rate")),
        "citation_precision": _stats(collect("citation_precision")),
        "citation_recall": _stats(collect("citation_recall")),
        "evidence_coverage": _stats(collect("evidence_coverage")),
        "claim_support_rate": _stats(collect("claim_support_rate")),
        "unsupported_claim_rate": _stats(collect("unsupported_claim_rate")),
        "invalid_citation_rate": _stats(collect("invalid_citation_rate")),
        "contradiction_recall": _stats(collect("contradiction_recall")),
        "abstention_accuracy": _stats(collect("abstention_correct")),
        "retrieval_precision_at_k": _stats(collect("retrieval_precision_at_k")),
        "retrieval_recall_at_k": _stats(collect("retrieval_recall_at_k")),
        "retrieval_mrr": _stats(collect("retrieval_mrr")),
        "latency_ms": _stats([ex.latency_ms for ex, _ in completed]),
        "tool_call_count": _stats([float(ex.tool_call_count) for ex, _ in completed]),
        "retrieval_count": _stats([float(ex.retrieval_count) for ex, _ in completed]),
        "model_call_count": _stats([float(ex.model_call_count) for ex, _ in completed]),
        "prompt_tokens": _stats([float(ex.prompt_tokens) for ex, _ in completed]),
        "completion_tokens": _stats([float(ex.completion_tokens) for ex, _ in completed]),
    }


def aggregate_experiment_metrics(db: Session, experiment_id: str) -> Dict[str, Any]:
    executions = list(
        db.scalars(
            select(AgentExecution).where(AgentExecution.experiment_id == experiment_id)
        ).all()
    )
    if not executions:
        return {"by_agent": {}, "by_category": {}, "by_split": {}, "by_company": {}, "by_difficulty": {}, "total_runs": 0}

    eval_map = {
        ev.execution_id: ev
        for ev in db.scalars(
            select(EvaluationResult).where(EvaluationResult.experiment_id == experiment_id)
        ).all()
    }
    dataset_id = executions[0].dataset_id
    task_map = {
        t.task_id: t
        for t in db.scalars(
            select(BenchmarkTask).where(BenchmarkTask.dataset_id == dataset_id)
        ).all()
    }

    pairs = [(ex, eval_map.get(ex.id)) for ex in executions]

    by_agent: Dict[str, list] = defaultdict(list)
    by_category: Dict[str, list] = defaultdict(list)
    by_split: Dict[str, list] = defaultdict(list)
    by_company: Dict[str, list] = defaultdict(list)
    by_difficulty: Dict[str, list] = defaultdict(list)

    for ex, ev in pairs:
        by_agent[ex.agent_type].append((ex, ev))
        task = task_map.get(ex.task_id)
        if task:
            by_category[f"{ex.agent_type}::{task.category}"].append((ex, ev))
            by_split[f"{ex.agent_type}::{task.split}"].append((ex, ev))
            by_difficulty[f"{ex.agent_type}::{task.difficulty}"].append((ex, ev))
        by_company[f"{ex.agent_type}::{ex.company_id}"].append((ex, ev))

    return {
        "total_runs": len(executions),
        "by_agent": {k: _summarize_group(v) for k, v in sorted(by_agent.items())},
        "by_category": {k: _summarize_group(v) for k, v in sorted(by_category.items())},
        "by_split": {k: _summarize_group(v) for k, v in sorted(by_split.items())},
        "by_difficulty": {k: _summarize_group(v) for k, v in sorted(by_difficulty.items())},
        "by_company": {k: _summarize_group(v) for k, v in sorted(by_company.items())},
        "statistical_note": "Pilot sample size (n=15 tasks across 3 templates) is exploratory and not statistically conclusive.",
    }
