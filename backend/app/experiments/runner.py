"""Experiment lifecycle manager with persistence, SSE event logging, and cancellation."""
from __future__ import annotations

import json
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.agents.baseline_rag.agent import BaselineRAGAgent
from backend.app.agents.tool_agent.agent import ToolUsingFinancialAgent
from backend.app.agents.verified_agent.agent import EvidenceVerifiedAgent
from backend.app.core.config import get_settings
from backend.app.core.database import get_session_factory
from backend.app.core.logging import get_logger
from backend.app.evaluation.aggregator import aggregate_experiment_metrics
from backend.app.evaluation.scorer import evaluate_execution
from backend.app.models.db_models import (
    AgentExecution,
    BenchmarkTask,
    Dataset,
    ExecutionEvent,
    Experiment,
    ToolCallLog,
)
from backend.app.schemas.domain import AgentTaskView, CreateExperimentRequest

logger = get_logger("experiments")

_CANCEL_FLAGS: Dict[str, bool] = {}
_ACTIVE_THREADS: Dict[str, threading.Thread] = {}


def _detect_git_commit() -> Optional[str]:
    try:
        settings = get_settings()
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(settings.resolved_project_root),
            capture_output=True,
            text=True,
            timeout=3,
        )
        return res.stdout.strip() if res.returncode == 0 else None
    except Exception:
        return None


def make_agent(agent_type: str, db: Session, dataset_id: str):
    if agent_type == "baseline_rag":
        return BaselineRAGAgent(db, dataset_id)
    if agent_type == "tool_agent":
        return ToolUsingFinancialAgent(db, dataset_id)
    if agent_type == "evidence_verified":
        return EvidenceVerifiedAgent(db, dataset_id)
    raise ValueError(f"Unknown agent_type: {agent_type}")


def emit_event(
    db: Session,
    experiment_id: Optional[str],
    event_type: str,
    message: str,
    task_id: Optional[str] = None,
    agent_type: Optional[str] = None,
    execution_id: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    if not experiment_id:
        return
    ev = ExecutionEvent(
        experiment_id=experiment_id,
        execution_id=execution_id,
        task_id=task_id,
        agent_type=agent_type,
        event_type=event_type,
        message=message,
        payload=payload or {},
    )
    db.add(ev)
    db.commit()


def execute_single_task(
    db: Session,
    dataset_id: str,
    task_row: BenchmarkTask,
    agent_type: str,
    model: str,
    embedding_model: Optional[str] = None,
    retrieval_strategy: str = "hybrid",
    top_k: int = 5,
    temperature: float = 0.0,
    seed: Optional[int] = None,
    verification_enabled: bool = True,
    max_iterations: int = 3,
    experiment_id: Optional[str] = None,
    repetition: int = 1,
    evaluate_after: bool = True,
) -> AgentExecution:
    """Execute one agent on one AgentTaskView (NO ground truth exposed), finalize, then evaluate."""
    # Construct strict AgentTaskView — zero ground-truth fields can cross this boundary
    task_view = AgentTaskView(
        task_id=task_row.task_id,
        company_id=task_row.company_id,
        category=task_row.category,
        difficulty=task_row.difficulty,
        question=task_row.question,
        document_ids=list(task_row.document_ids or []),
    )

    exec_id = f"exec_{uuid.uuid4().hex[:12]}"
    agent = make_agent(agent_type, db, dataset_id)

    def on_ev(event_type: str, message: str, payload: Dict[str, Any]) -> None:
        emit_event(
            db,
            experiment_id=experiment_id,
            event_type=event_type,
            message=message,
            task_id=task_view.task_id,
            agent_type=agent_type,
            execution_id=exec_id,
            payload=payload,
        )

    t0 = time.perf_counter()
    try:
        result = agent.run(
            task=task_view,
            model=model,
            embedding_model=embedding_model,
            retrieval_strategy=retrieval_strategy,
            top_k=top_k,
            temperature=temperature,
            seed=seed,
            verification_enabled=verification_enabled,
            max_iterations=max_iterations,
            on_event=on_ev,
        )
        out = result["output"]
        meta = out.execution_metadata
        exec_row = AgentExecution(
            id=exec_id,
            experiment_id=experiment_id,
            dataset_id=dataset_id,
            task_id=task_view.task_id,
            company_id=task_view.company_id,
            agent_type=agent_type,
            repetition=repetition,
            status="completed",
            model_name=meta.model or model,
            prompt_version=meta.prompt_version,
            agent_version=meta.agent_version,
            answer=out.answer,
            numeric_values=out.numeric_values,
            rationale=out.rationale,
            abstained=out.abstained,
            abstention_reason=out.abstention_reason,
            abstain_scope=out.abstain_scope,
            contradictions=[c.model_dump() for c in out.contradictions],
            calculations=[c.model_dump() for c in out.calculations],
            citations_json=[c.model_dump() for c in out.citations],
            claims_json=[c.model_dump() for c in out.claims],
            retrieved_chunks_json=result["retrieved_chunks"],
            raw_response=result["raw_response"],
            execution_metadata=meta.model_dump(),
            latency_ms=meta.latency_ms,
            retrieval_latency_ms=meta.retrieval_latency_ms,
            llm_latency_ms=meta.llm_latency_ms,
            tool_latency_ms=meta.tool_latency_ms,
            verification_latency_ms=meta.verification_latency_ms,
            retrieval_count=meta.retrieval_count,
            tool_call_count=meta.tool_call_count,
            model_call_count=meta.model_call_count,
            prompt_tokens=meta.prompt_tokens,
            completion_tokens=meta.completion_tokens,
            finalized_at=datetime.now(timezone.utc),
        )
        db.add(exec_row)
        db.flush()
        for tc in result["tool_calls"]:
            db.add(
                ToolCallLog(
                    execution_id=exec_id,
                    step_index=tc["step_index"],
                    tool_name=tc["tool_name"],
                    inputs_json=tc["inputs"],
                    outputs_json=tc["outputs"],
                    latency_ms=tc["latency_ms"],
                    success=tc["success"],
                    error_message=tc.get("error_message"),
                )
            )
        db.commit()
        db.refresh(exec_row)
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.exception("Execution failed for %s / %s: %s", agent_type, task_view.task_id, exc)
        exec_row = AgentExecution(
            id=exec_id,
            experiment_id=experiment_id,
            dataset_id=dataset_id,
            task_id=task_view.task_id,
            company_id=task_view.company_id,
            agent_type=agent_type,
            repetition=repetition,
            status="failed",
            model_name=model,
            latency_ms=elapsed_ms,
            error_message=str(exc),
            finalized_at=datetime.now(timezone.utc),
        )
        db.add(exec_row)
        db.commit()
        db.refresh(exec_row)
        on_ev("task_failed", f"Task {task_view.task_id} failed: {exc}", {"error": str(exc)})
        return exec_row

    # Strictly evaluate AFTER output is finalized and committed
    if evaluate_after:
        try:
            ev = evaluate_execution(db, exec_row)
            on_ev(
                "evaluation_completed",
                f"Evaluated {task_view.task_id} ({agent_type}): exact_success={ev.exact_task_success}",
                {"exact_task_success": ev.exact_task_success, "numeric_accuracy": ev.numeric_accuracy},
            )
        except Exception as exc:
            logger.error("Evaluation failed for %s: %s", exec_id, exc)
            on_ev("evaluation_failed", f"Evaluation failed for {task_view.task_id}: {exc}", {"error": str(exc)})

    return exec_row


def create_experiment(db: Session, req: CreateExperimentRequest) -> Experiment:
    settings = get_settings()
    ds = db.get(Dataset, req.dataset_id)
    if ds is None:
        raise ValueError(f"Dataset '{req.dataset_id}' not found")

    stmt = select(BenchmarkTask).where(BenchmarkTask.dataset_id == req.dataset_id)
    if req.task_ids:
        stmt = stmt.where(BenchmarkTask.task_id.in_(req.task_ids))
    if req.companies:
        stmt = stmt.where(BenchmarkTask.company_id.in_(req.companies))
    if req.split and req.split != "all":
        stmt = stmt.where(BenchmarkTask.split == req.split)
    tasks = list(db.scalars(stmt.order_by(BenchmarkTask.task_id)).all())
    if not tasks:
        raise ValueError("No benchmark tasks match the selected filters")

    model_name = req.model_name or settings.default_llm_model
    emb_model = req.embedding_model or settings.default_embedding_model
    exp_id = f"exp_{uuid.uuid4().hex[:10]}"
    total_runs = len(tasks) * len(req.agent_types) * max(1, req.repetitions)

    exp = Experiment(
        id=exp_id,
        name=req.name,
        description=req.description,
        dataset_id=req.dataset_id,
        dataset_hash=ds.content_hash,
        status="pending",
        config_json=req.model_dump(),
        agent_types=list(req.agent_types),
        task_ids=[t.task_id for t in tasks],
        model_name=model_name,
        embedding_model=emb_model,
        retrieval_strategy=req.retrieval_strategy,
        top_k=req.top_k,
        repetitions=max(1, req.repetitions),
        random_seed=req.random_seed,
        verification_enabled=req.verification_enabled,
        max_iterations=req.max_iterations,
        total_runs=total_runs,
        git_commit=_detect_git_commit(),
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return exp


def run_experiment_sync(experiment_id: str) -> None:
    """Run all configured (repetition, task, agent) tuples in an isolated DB session."""
    factory = get_session_factory()
    db = factory()
    t0 = time.perf_counter()
    try:
        exp = db.get(Experiment, experiment_id)
        if exp is None:
            return
        _CANCEL_FLAGS[experiment_id] = False
        exp.status = "running"
        exp.started_at = datetime.now(timezone.utc)
        exp.completed_runs = 0
        exp.failed_runs = 0
        db.commit()

        emit_event(db, experiment_id, "experiment_started", f"Started experiment '{exp.name}' ({exp.total_runs} runs)")

        tasks = list(
            db.scalars(
                select(BenchmarkTask)
                .where(
                    BenchmarkTask.dataset_id == exp.dataset_id,
                    BenchmarkTask.task_id.in_(exp.task_ids),
                )
                .order_by(BenchmarkTask.task_id)
            ).all()
        )
        temp = float((exp.config_json or {}).get("temperature", 0.0))

        for rep in range(1, exp.repetitions + 1):
            for task_row in tasks:
                for agent_type in exp.agent_types:
                    if _CANCEL_FLAGS.get(experiment_id):
                        exp.status = "cancelled"
                        exp.completed_at = datetime.now(timezone.utc)
                        exp.runtime_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                        db.commit()
                        emit_event(db, experiment_id, "experiment_cancelled", "Experiment cancelled by user")
                        return

                    seed = (exp.random_seed + rep - 1) if exp.random_seed is not None else None
                    ex = execute_single_task(
                        db=db,
                        dataset_id=exp.dataset_id,
                        task_row=task_row,
                        agent_type=agent_type,
                        model=exp.model_name,
                        embedding_model=exp.embedding_model,
                        retrieval_strategy=exp.retrieval_strategy,
                        top_k=exp.top_k,
                        temperature=temp,
                        seed=seed,
                        verification_enabled=exp.verification_enabled,
                        max_iterations=exp.max_iterations,
                        experiment_id=experiment_id,
                        repetition=rep,
                        evaluate_after=True,
                    )
                    if ex.status == "completed":
                        exp.completed_runs += 1
                    else:
                        exp.failed_runs += 1
                    db.commit()

        # Aggregate & finalize
        agg = aggregate_experiment_metrics(db, experiment_id)
        exp.aggregate_metrics = agg
        exp.runtime_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        exp.completed_at = datetime.now(timezone.utc)
        if exp.failed_runs == 0:
            exp.status = "completed"
        elif exp.completed_runs > 0:
            exp.status = "partially_completed"
        else:
            exp.status = "failed"
        db.commit()

        # Persist JSON artifact for reproducibility
        settings = get_settings()
        exp_file = settings.resolved_storage_root / "experiments" / f"{experiment_id}.json"
        exp_file.write_text(
            json.dumps(
                {
                    "id": exp.id,
                    "name": exp.name,
                    "status": exp.status,
                    "dataset_id": exp.dataset_id,
                    "dataset_hash": exp.dataset_hash,
                    "model_name": exp.model_name,
                    "embedding_model": exp.embedding_model,
                    "retrieval_strategy": exp.retrieval_strategy,
                    "top_k": exp.top_k,
                    "config": exp.config_json,
                    "git_commit": exp.git_commit,
                    "runtime_ms": exp.runtime_ms,
                    "aggregate_metrics": agg,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        emit_event(db, experiment_id, "experiment_completed", f"Experiment finished with status '{exp.status}'")
    except Exception as exc:
        logger.exception("Experiment %s crashed: %s", experiment_id, exc)
        exp = db.get(Experiment, experiment_id)
        if exp is not None:
            exp.status = "failed"
            exp.error_message = str(exc)
            exp.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
        _ACTIVE_THREADS.pop(experiment_id, None)


def start_experiment_background(experiment_id: str) -> None:
    if experiment_id in _ACTIVE_THREADS and _ACTIVE_THREADS[experiment_id].is_alive():
        return
    t = threading.Thread(target=run_experiment_sync, args=(experiment_id,), daemon=True)
    _ACTIVE_THREADS[experiment_id] = t
    t.start()


def cancel_experiment(db: Session, experiment_id: str) -> bool:
    exp = db.get(Experiment, experiment_id)
    if exp is None:
        return False
    _CANCEL_FLAGS[experiment_id] = True
    if exp.status == "pending":
        exp.status = "cancelled"
        db.commit()
    return True
