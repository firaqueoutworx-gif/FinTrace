"""Agent A — Baseline RAG Agent.

Workflow:
1. Receive AgentTaskView (NO ground truth).
2. Single retrieval pass (semantic / keyword / hybrid).
3. Construct grounded prompt context.
4. Generate structured JSON answer via local Ollama LLM.
5. Return StandardAgentOutput with citations and execution metadata.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.agents.base import (
    AGENT_VERSION,
    EventCallback,
    PROMPT_VERSION,
    _emit,
    extract_numeric_map,
    format_chunks_for_prompt,
    make_output_dict_result,
    normalize_citations,
)
from backend.app.llm.ollama_client import OllamaClient, extract_json_object
from backend.app.retrieval.embeddings import EmbeddingService
from backend.app.retrieval.retriever import RetrieverService
from backend.app.schemas.domain import (
    AgentTaskView,
    ClaimRecord,
    ExecutionMetadata,
    StandardAgentOutput,
)

BASELINE_SYSTEM_PROMPT = """You are a financial due diligence analyst.
Answer the user's question using ONLY the provided financial document excerpts.
Return STRICT JSON with this exact schema:
{
  "answer": "clear concise financial answer",
  "numeric_values": {"metric_name": number},
  "citations": [{"document_id": "exact document_id", "section": "exact section", "supporting_quote": "short verbatim quote"}],
  "claims": [{"claim": "material financial claim", "document_id": "source doc", "section": "FY2025"}],
  "abstain": false,
  "abstain_scope": "none",
  "abstention_reason": null,
  "rationale": "brief reasoning"
}
Use snake_case numeric_values keys such as: approved_revenue, discrepancy, operating_profit, customer_share_pct.
If part of the question cannot be answered from the provided text, set "abstain": true and describe what cannot be determined in "abstain_scope" and "abstention_reason" while still answering the parts that ARE supported.
Do NOT invent document IDs, numbers, or quotes."""


class BaselineRAGAgent:
    agent_type = "baseline_rag"

    def __init__(self, db: Session, dataset_id: str, ollama_client: Optional[OllamaClient] = None):
        self.db = db
        self.dataset_id = dataset_id
        self.ollama = ollama_client or OllamaClient()

    def run(
        self,
        task: AgentTaskView,
        model: str,
        embedding_model: Optional[str] = None,
        retrieval_strategy: str = "hybrid",
        top_k: int = 5,
        temperature: float = 0.0,
        seed: Optional[int] = None,
        on_event: EventCallback = None,
        **_kwargs: Any,
    ) -> Dict[str, Any]:
        t_start = time.perf_counter()
        _emit(on_event, "task_started", f"[Baseline RAG] Started task {task.task_id}", {"task_id": task.task_id})

        # 1. Single retrieval pass
        _emit(on_event, "retrieval_started", f"Retrieving top-{top_k} chunks ({retrieval_strategy})")
        t_ret = time.perf_counter()
        emb = EmbeddingService(model=embedding_model) if embedding_model else EmbeddingService()
        retriever = RetrieverService(self.db, embedding_service=emb)
        chunks = retriever.retrieve(
            dataset_id=self.dataset_id,
            query=task.question,
            strategy=retrieval_strategy,
            top_k=top_k,
            company_id=task.company_id,
            allowed_document_ids=task.document_ids or None,
        )
        ret_ms = round((time.perf_counter() - t_ret) * 1000.0, 2)
        _emit(on_event, "documents_retrieved", f"Retrieved {len(chunks)} chunks in {ret_ms} ms", {"count": len(chunks)})

        # 2. Construct prompt
        context = format_chunks_for_prompt(chunks)
        prompt = (
            f"Company ID: {task.company_id}\n"
            f"Question: {task.question}\n\n"
            f"Retrieved Financial Documents:\n{context}\n\n"
            "Respond with valid JSON only."
        )

        # 3. Single LLM call
        llm_res = self.ollama.generate(
            prompt=prompt,
            model=model,
            system=BASELINE_SYSTEM_PROMPT,
            temperature=temperature,
            seed=seed,
            json_mode=True,
        )
        raw_text = llm_res["text"]
        parsed = extract_json_object(raw_text) or {}
        _emit(on_event, "candidate_answer_generated", "LLM generated structured answer")

        chunk_map = {c["chunk_id"]: c for c in chunks}
        citations = normalize_citations(parsed.get("citations", []), chunk_map)
        claims: List[ClaimRecord] = []
        for raw_c in parsed.get("claims", []) if isinstance(parsed.get("claims"), list) else []:
            if isinstance(raw_c, dict) and raw_c.get("claim"):
                c_doc = str(raw_c.get("document_id", "")).strip()
                c_sec = str(raw_c.get("section", "FY2025")).strip()
                ev = normalize_citations([{"document_id": c_doc, "section": c_sec}], chunk_map) if c_doc else []
                claims.append(ClaimRecord(claim=str(raw_c["claim"]), evidence=ev, verification_status="insufficient_evidence"))

        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        output = StandardAgentOutput(
            task_id=task.task_id,
            agent_type="baseline_rag",
            answer=str(parsed.get("answer") or raw_text).strip(),
            numeric_values=extract_numeric_map(parsed.get("numeric_values", {})),
            claims=claims,
            calculations=[],
            contradictions=[],
            citations=citations,
            abstained=bool(parsed.get("abstain", False)),
            abstention_reason=parsed.get("abstention_reason"),
            abstain_scope=str(parsed.get("abstain_scope", "none") or "none"),
            rationale=str(parsed.get("rationale", "")),
            execution_metadata=ExecutionMetadata(
                model=llm_res["model"],
                prompt_version=PROMPT_VERSION,
                agent_version=AGENT_VERSION,
                temperature=temperature,
                seed=seed,
                retrieval_strategy=retrieval_strategy,
                top_k=top_k,
                verification_enabled=False,
                latency_ms=total_ms,
                retrieval_latency_ms=ret_ms,
                llm_latency_ms=llm_res["latency_ms"],
                tool_latency_ms=0.0,
                verification_latency_ms=0.0,
                retrieval_count=1,
                tool_call_count=0,
                model_call_count=1,
                prompt_tokens=llm_res["prompt_tokens"],
                completion_tokens=llm_res["completion_tokens"],
                iterations=1,
            ),
        )
        return make_output_dict_result(output, raw_text, chunks, [])
