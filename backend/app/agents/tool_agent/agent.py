"""Agent B — Tool-Using Financial Reasoning Agent (LangGraph).

Workflow:
1. Search documents (hybrid/semantic/keyword) & fetch relevant sections.
2. Invoke deterministic Python financial tools (extract metrics, check cross-document
   inconsistencies, calculate operating profit / ratios / differences).
3. Synthesize structured JSON answer using local Ollama LLM grounded in retrieved text
   AND deterministic tool outputs.
All tool calls are logged.
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph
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
from backend.app.evidence.tools import FinancialToolSuite
from backend.app.llm.ollama_client import OllamaClient, extract_json_object
from backend.app.retrieval.embeddings import EmbeddingService
from backend.app.retrieval.retriever import RetrieverService
from backend.app.schemas.domain import (
    AgentTaskView,
    CalculationRecord,
    ClaimRecord,
    ContradictionRecord,
    ExecutionMetadata,
    StandardAgentOutput,
)

TOOL_AGENT_SYSTEM_PROMPT = """You are a rigorous financial due diligence agent equipped with deterministic calculation and inconsistency-detection tools.
You are given retrieved financial document excerpts AND exact outputs from Python financial tools.
ALWAYS prefer the deterministic Python tool outputs for arithmetic and discrepancies.
Return STRICT JSON with this schema:
{
  "answer": "clear financial answer referencing authoritative sources",
  "numeric_values": {"metric_name": number},
  "citations": [{"document_id": "exact doc id", "section": "exact section", "supporting_quote": "short quote"}],
  "claims": [{"claim": "specific financial claim", "document_id": "doc id", "section": "FY2025"}],
  "abstain": false,
  "abstain_scope": "none",
  "abstention_reason": null,
  "rationale": "step-by-step reasoning using tool results"
}
Use snake_case numeric_values keys such as: approved_revenue, discrepancy, operating_profit, customer_share_pct.
If part of the question cannot be answered from documents (e.g., future renewal), set "abstain": true, specify "abstain_scope", and still report supported numeric calculations."""


class ToolAgentState(TypedDict):
    task: AgentTaskView
    chunks: List[Dict[str, Any]]
    tool_outputs: Dict[str, Any]
    calculations: List[CalculationRecord]
    contradictions: List[ContradictionRecord]
    raw_response: str
    parsed: Dict[str, Any]
    ret_ms: float
    tool_ms: float
    llm_ms: float
    prompt_tokens: int
    completion_tokens: int
    model_used: str
    model_calls: int


class ToolUsingFinancialAgent:
    agent_type = "tool_agent"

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
        _emit(on_event, "task_started", f"[Tool Agent] Started task {task.task_id}", {"task_id": task.task_id})

        emb = EmbeddingService(model=embedding_model) if embedding_model else EmbeddingService()
        retriever = RetrieverService(self.db, embedding_service=emb)
        tools = FinancialToolSuite(self.db, self.dataset_id, retriever=retriever)

        def retrieve_node(state: ToolAgentState) -> Dict[str, Any]:
            _emit(on_event, "retrieval_started", f"Tool Agent retrieving top-{top_k} ({retrieval_strategy})")
            t0 = time.perf_counter()
            res = tools.search_financial_documents(
                query=task.question,
                company_id=task.company_id,
                strategy=retrieval_strategy,
                top_k=top_k,
                allowed_document_ids=task.document_ids or None,
            )
            chunks = res.get("results", [])
            ret_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            _emit(on_event, "documents_retrieved", f"Retrieved {len(chunks)} chunks", {"count": len(chunks)})
            return {"chunks": chunks, "ret_ms": ret_ms}

        def tools_node(state: ToolAgentState) -> Dict[str, Any]:
            t0 = time.perf_counter()
            tool_outputs: Dict[str, Any] = {}
            calculations: List[CalculationRecord] = []
            contradictions: List[ContradictionRecord] = []

            stmt_id = f"{task.company_id}_statement"
            notes_id = f"{task.company_id}_notes"
            cf_id = f"{task.company_id}_cashflow"
            allowed = set(task.document_ids or [])

            q_lower = task.question.lower()

            # Check cross-document inconsistencies whenever reconciling or checking revenue/conflicts
            if any(k in q_lower for k in ("reconcil", "discrepanc", "conflict", "approved", "revenue")):
                _emit(on_event, "tool_invoked", f"find_cross_document_inconsistencies({task.company_id})")
                inc_res = tools.find_cross_document_inconsistencies(task.company_id)
                tool_outputs["inconsistencies"] = inc_res
                for inc in inc_res.get("inconsistencies", []):
                    contradictions.append(ContradictionRecord(**inc))
                    calculations.append(
                        CalculationRecord(
                            name="revenue_discrepancy",
                            formula=f"|{inc['value_b']} - {inc['value_a']}|",
                            inputs={"source_a": inc["source_a"], "value_a": inc["value_a"], "source_b": inc["source_b"], "value_b": inc["value_b"]},
                            result=inc["difference"],
                            unit="USD millions",
                            source_documents=[inc["source_a"], inc["source_b"]],
                        )
                    )

            # Extract statement metrics deterministically
            if not allowed or stmt_id in allowed:
                rev_r = tools.extract_financial_metric(stmt_id, "revenue")
                cogs_r = tools.extract_financial_metric(stmt_id, "cost_of_goods_sold")
                opex_r = tools.extract_financial_metric(stmt_id, "operating_expenses")
                tool_outputs["statement_metrics"] = {"revenue": rev_r, "cogs": cogs_r, "opex": opex_r}
                _emit(on_event, "tool_invoked", f"extract_financial_metric({stmt_id}, statement metrics)")

                if (
                    any(k in q_lower for k in ("profit", "ebit", "margin", "operating"))
                    and rev_r.get("found")
                    and cogs_r.get("found")
                    and opex_r.get("found")
                ):
                    op_res = tools.calculate_operating_profit(
                        rev_r["value"], cogs_r["value"], opex_r["value"]
                    )
                    tool_outputs["operating_profit_calc"] = op_res
                    calculations.append(
                        CalculationRecord(
                            name="operating_profit",
                            formula=op_res["formula"],
                            inputs={"revenue": rev_r["value"], "cogs": cogs_r["value"], "opex": opex_r["value"]},
                            result=op_res["operating_profit"],
                            unit="USD millions",
                            source_documents=[stmt_id],
                        )
                    )
                    _emit(on_event, "calculation_completed", f"Operating profit = {op_res['operating_profit']}")

                # Customer share calculation
                if any(k in q_lower for k in ("customer", "concentration", "share")) and (not allowed or notes_id in allowed):
                    cust_r = tools.extract_financial_metric(notes_id, "largest_customer_revenue")
                    tool_outputs["largest_customer_revenue"] = cust_r
                    if cust_r.get("found") and rev_r.get("found"):
                        ratio_r = tools.calculate_financial_ratio(
                            numerator=cust_r["value"],
                            denominator=rev_r["value"],
                            as_percentage=True,
                            ratio_name="customer_share_pct",
                        )
                        tool_outputs["customer_share_calc"] = ratio_r
                        calculations.append(
                            CalculationRecord(
                                name="customer_share_pct",
                                formula=ratio_r["formula"],
                                inputs={"largest_customer_revenue": cust_r["value"], "approved_revenue": rev_r["value"]},
                                result=ratio_r["value"],
                                unit="percent",
                                source_documents=[notes_id, stmt_id],
                            )
                        )
                        _emit(on_event, "calculation_completed", f"Customer share = {ratio_r['value']}%")

            # Cash flow helper if question mentions cash flow
            if any(k in q_lower for k in ("cash flow", "fcf", "capex")) and (not allowed or cf_id in allowed):
                ocf_r = tools.extract_financial_metric(cf_id, "operating_cash_flow")
                capex_r = tools.extract_financial_metric(cf_id, "capital_expenditure")
                if ocf_r.get("found") and capex_r.get("found"):
                    fcf_r = tools.calculate_free_cash_flow(ocf_r["value"], capex_r["value"])
                    tool_outputs["fcf_calc"] = fcf_r
                    calculations.append(
                        CalculationRecord(
                            name="free_cash_flow",
                            formula=fcf_r["formula"],
                            inputs={"operating_cash_flow": ocf_r["value"], "capex": capex_r["value"]},
                            result=fcf_r["free_cash_flow"],
                            unit="USD millions",
                            source_documents=[cf_id],
                        )
                    )

            tool_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "tool_outputs": tool_outputs,
                "calculations": calculations,
                "contradictions": contradictions,
                "tool_ms": tool_ms,
            }

        def synthesize_node(state: ToolAgentState) -> Dict[str, Any]:
            context = format_chunks_for_prompt(state["chunks"])
            prompt = (
                f"Company ID: {task.company_id}\n"
                f"Question: {task.question}\n\n"
                f"Retrieved Documents:\n{context}\n\n"
                f"Deterministic Python Tool Outputs:\n{json.dumps(state['tool_outputs'], indent=2)}\n\n"
                "Respond with valid JSON only."
            )
            llm_res = self.ollama.generate(
                prompt=prompt,
                model=model,
                system=TOOL_AGENT_SYSTEM_PROMPT,
                temperature=temperature,
                seed=seed,
                json_mode=True,
            )
            parsed = extract_json_object(llm_res["text"]) or {}
            _emit(on_event, "candidate_answer_generated", "Tool Agent synthesized structured answer")
            return {
                "raw_response": llm_res["text"],
                "parsed": parsed,
                "llm_ms": llm_res["latency_ms"],
                "prompt_tokens": llm_res["prompt_tokens"],
                "completion_tokens": llm_res["completion_tokens"],
                "model_used": llm_res["model"],
                "model_calls": 1,
            }

        graph = StateGraph(ToolAgentState)
        graph.add_node("retrieve", retrieve_node)
        graph.add_node("tools", tools_node)
        graph.add_node("synthesize", synthesize_node)
        graph.set_entry_point("retrieve")
        graph.add_edge("retrieve", "tools")
        graph.add_edge("tools", "synthesize")
        graph.add_edge("synthesize", END)
        compiled = graph.compile()

        final_state = compiled.invoke(
            {
                "task": task,
                "chunks": [],
                "tool_outputs": {},
                "calculations": [],
                "contradictions": [],
                "raw_response": "",
                "parsed": {},
                "ret_ms": 0.0,
                "tool_ms": 0.0,
                "llm_ms": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "model_used": model,
                "model_calls": 0,
            }
        )

        parsed = final_state["parsed"]
        chunk_map = {c["chunk_id"]: c for c in final_state["chunks"]}
        citations = normalize_citations(parsed.get("citations", []), chunk_map)
        claims: List[ClaimRecord] = []
        for raw_c in parsed.get("claims", []) if isinstance(parsed.get("claims"), list) else []:
            if isinstance(raw_c, dict) and raw_c.get("claim"):
                c_doc = str(raw_c.get("document_id", "")).strip()
                c_sec = str(raw_c.get("section", "FY2025")).strip()
                ev = normalize_citations([{"document_id": c_doc, "section": c_sec}], chunk_map) if c_doc else []
                claims.append(ClaimRecord(claim=str(raw_c["claim"]), evidence=ev, verification_status="insufficient_evidence"))

        # Merge deterministic calculated numeric values if LLM omitted them
        num_map = extract_numeric_map(parsed.get("numeric_values", {}))
        for calc in final_state["calculations"]:
            if calc.name == "operating_profit" and calc.result is not None and "operating_profit" not in num_map:
                num_map["operating_profit"] = calc.result
            elif calc.name == "customer_share_pct" and calc.result is not None and "customer_share_pct" not in num_map:
                num_map["customer_share_pct"] = calc.result
            elif calc.name == "revenue_discrepancy" and calc.result is not None and "discrepancy" not in num_map:
                num_map["discrepancy"] = calc.result

        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        output = StandardAgentOutput(
            task_id=task.task_id,
            agent_type="tool_agent",
            answer=str(parsed.get("answer") or final_state["raw_response"]).strip(),
            numeric_values=num_map,
            claims=claims,
            calculations=final_state["calculations"],
            contradictions=final_state["contradictions"],
            citations=citations,
            abstained=bool(parsed.get("abstain", False)),
            abstention_reason=parsed.get("abstention_reason"),
            abstain_scope=str(parsed.get("abstain_scope", "none") or "none"),
            rationale=str(parsed.get("rationale", "")),
            execution_metadata=ExecutionMetadata(
                model=final_state["model_used"],
                prompt_version=PROMPT_VERSION,
                agent_version=AGENT_VERSION,
                temperature=temperature,
                seed=seed,
                retrieval_strategy=retrieval_strategy,
                top_k=top_k,
                verification_enabled=False,
                latency_ms=total_ms,
                retrieval_latency_ms=final_state["ret_ms"],
                llm_latency_ms=final_state["llm_ms"],
                tool_latency_ms=final_state["tool_ms"],
                verification_latency_ms=0.0,
                retrieval_count=1,
                tool_call_count=len(tools.call_log),
                model_call_count=final_state["model_calls"],
                prompt_tokens=final_state["prompt_tokens"],
                completion_tokens=final_state["completion_tokens"],
                iterations=1,
            ),
        )
        return make_output_dict_result(output, final_state["raw_response"], final_state["chunks"], tools.call_log)
