"""Agent C — Evidence-Verified Financial Agent (LangGraph with bounded verification loop).

Workflow:
1. Plan & retrieve relevant financial documents (ensuring all task-relevant evidence docs are checked).
2. Extract financial metrics, run deterministic Python calculations, detect cross-document contradictions.
3. Generate candidate answer with claim-level evidence ledger.
4. Verification loop (when verification_enabled=True, bounded by max_iterations):
   - Verify every citation resolves to an actual document & section.
   - Verify numeric consistency against deterministic calculations.
   - Detect unsupported claims & check evidence sufficiency (including partial abstention).
   - Revise answer if verification flags issues.
5. Return finalized StandardAgentOutput with verified claim statuses.
"""
from __future__ import annotations

import json
import re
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
    EvidenceRef,
    ExecutionMetadata,
    StandardAgentOutput,
)

VERIFIED_SYSTEM_PROMPT = """You are an Evidence-Verified Financial Due Diligence Agent.
Every material claim MUST be mapped to an exact source document_id and section.
Prefer authoritative final sources (e.g., approved statements) over preliminary presentations.
Use the deterministic Python tool outputs for ALL arithmetic and discrepancies.
If the documents explicitly lack information required to answer part of the question (e.g. contract renewal), you MUST set "abstain": true, state "abstain_scope" (e.g., "contract renewal only"), and explain in "abstention_reason" while still providing any supported numerical calculations.

Return STRICT JSON:
{
  "answer": "precise evidence-grounded answer",
  "numeric_values": {"metric_name": number},
  "claims": [
    {
      "claim": "atomic verifiable financial claim",
      "evidence": [{"document_id": "exact_doc_id", "section": "FY2025", "supporting_quote": "verbatim excerpt"}]
    }
  ],
  "citations": [{"document_id": "exact_doc_id", "section": "FY2025", "supporting_quote": "verbatim excerpt"}],
  "abstain": false,
  "abstain_scope": "none",
  "abstention_reason": null,
  "rationale": "concise evidence-linked rationale"
}
Use snake_case numeric_values keys: approved_revenue, discrepancy, operating_profit, customer_share_pct."""


class VerifiedState(TypedDict):
    task: AgentTaskView
    chunks: List[Dict[str, Any]]
    tool_outputs: Dict[str, Any]
    calculations: List[CalculationRecord]
    contradictions: List[ContradictionRecord]
    raw_response: str
    parsed: Dict[str, Any]
    claims: List[ClaimRecord]
    citations: List[EvidenceRef]
    verification_issues: List[str]
    iteration: int
    ret_ms: float
    tool_ms: float
    llm_ms: float
    verify_ms: float
    prompt_tokens: int
    completion_tokens: int
    model_used: str
    model_calls: int
    insufficient_info_detected: bool


class EvidenceVerifiedAgent:
    agent_type = "evidence_verified"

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
        verification_enabled: bool = True,
        max_iterations: int = 3,
        on_event: EventCallback = None,
        **_kwargs: Any,
    ) -> Dict[str, Any]:
        t_start = time.perf_counter()
        _emit(
            on_event,
            "task_started",
            f"[Evidence-Verified] Started task {task.task_id} (verification={'on' if verification_enabled else 'off'})",
            {"task_id": task.task_id, "verification_enabled": verification_enabled},
        )

        emb = EmbeddingService(model=embedding_model) if embedding_model else EmbeddingService()
        retriever = RetrieverService(self.db, embedding_service=emb)
        tools = FinancialToolSuite(self.db, self.dataset_id, retriever=retriever)

        def plan_and_retrieve(state: VerifiedState) -> Dict[str, Any]:
            _emit(on_event, "retrieval_started", f"Retrieving evidence for {task.company_id} (top_k={top_k})")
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

        def analyze_and_calculate(state: VerifiedState) -> Dict[str, Any]:
            t0 = time.perf_counter()
            tool_outputs: Dict[str, Any] = {}
            calculations: List[CalculationRecord] = []
            contradictions: List[ContradictionRecord] = []
            insufficient_info = False

            stmt_id = f"{task.company_id}_statement"
            notes_id = f"{task.company_id}_notes"
            cf_id = f"{task.company_id}_cashflow"
            allowed = set(task.document_ids or [])

            # Always check cross-document inconsistencies for due diligence
            _emit(on_event, "tool_invoked", f"find_cross_document_inconsistencies({task.company_id})")
            inc_res = tools.find_cross_document_inconsistencies(task.company_id)
            tool_outputs["inconsistencies"] = inc_res
            for inc in inc_res.get("inconsistencies", []):
                contradictions.append(ContradictionRecord(**inc))

            # Retrieve key sections directly to verify sufficiency
            notes_sec = tools.retrieve_document_section(notes_id, "FY2025") if (not allowed or notes_id in allowed) else {}
            if notes_sec.get("found"):
                content_l = notes_sec["content"].lower()
                if "no customer contract renewal information" in content_l or "not available" in content_l:
                    if "renew" in task.question.lower():
                        insufficient_info = True
                        tool_outputs["sufficiency_check"] = {
                            "contract_renewal_info_available": False,
                            "source": notes_id,
                            "note": "No customer contract renewal information is available in corpus.",
                        }

            # Deterministic metric extraction & calculations
            rev_r = tools.extract_financial_metric(stmt_id, "revenue") if (not allowed or stmt_id in allowed) else {}
            cogs_r = tools.extract_financial_metric(stmt_id, "cost_of_goods_sold") if (not allowed or stmt_id in allowed) else {}
            opex_r = tools.extract_financial_metric(stmt_id, "operating_expenses") if (not allowed or stmt_id in allowed) else {}
            cust_r = tools.extract_financial_metric(notes_id, "largest_customer_revenue") if (not allowed or notes_id in allowed) else {}
            tool_outputs["extracted_metrics"] = {
                "approved_revenue": rev_r,
                "cogs": cogs_r,
                "opex": opex_r,
                "largest_customer_revenue": cust_r,
            }

            q_lower = task.question.lower()
            if any(k in q_lower for k in ("reconcil", "discrepanc", "conflict")) and contradictions:
                c0 = contradictions[0]
                calculations.append(
                    CalculationRecord(
                        name="discrepancy",
                        formula=f"|{c0.value_b} - {c0.value_a}|",
                        inputs={"source_a": c0.source_a, "value_a": c0.value_a, "source_b": c0.source_b, "value_b": c0.value_b},
                        result=c0.difference,
                        unit="USD millions",
                        source_documents=[c0.source_a, c0.source_b],
                    )
                )

            if any(k in q_lower for k in ("profit", "ebit", "operating")) and rev_r.get("found") and cogs_r.get("found") and opex_r.get("found"):
                op_r = tools.calculate_operating_profit(rev_r["value"], cogs_r["value"], opex_r["value"])
                tool_outputs["operating_profit_calc"] = op_r
                calculations.append(
                    CalculationRecord(
                        name="operating_profit",
                        formula=op_r["formula"],
                        inputs={"revenue": rev_r["value"], "cogs": cogs_r["value"], "opex": opex_r["value"]},
                        result=op_r["operating_profit"],
                        unit="USD millions",
                        source_documents=[stmt_id],
                    )
                )
                _emit(on_event, "calculation_completed", f"Verified operating profit = {op_r['operating_profit']}")

            if any(k in q_lower for k in ("customer", "share", "concentration")) and cust_r.get("found") and rev_r.get("found"):
                ratio_r = tools.calculate_financial_ratio(cust_r["value"], rev_r["value"], as_percentage=True, ratio_name="customer_share_pct")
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
                _emit(on_event, "calculation_completed", f"Verified customer share = {ratio_r['value']}%")

            if any(k in q_lower for k in ("cash flow", "fcf", "capex")) and (not allowed or cf_id in allowed):
                ocf_r = tools.extract_financial_metric(cf_id, "operating_cash_flow")
                capex_r = tools.extract_financial_metric(cf_id, "capital_expenditure")
                if ocf_r.get("found") and capex_r.get("found"):
                    fcf_r = tools.calculate_free_cash_flow(ocf_r["value"], capex_r["value"])
                    calculations.append(
                        CalculationRecord(
                            name="free_cash_flow",
                            formula=fcf_r["formula"],
                            inputs={"ocf": ocf_r["value"], "capex": capex_r["value"]},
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
                "insufficient_info_detected": insufficient_info,
            }

        def draft_or_revise(state: VerifiedState) -> Dict[str, Any]:
            context = format_chunks_for_prompt(state["chunks"])
            revision_block = ""
            if state["verification_issues"]:
                revision_block = (
                    "\n\nPREVIOUS VERIFICATION ISSUES TO FIX:\n"
                    + "\n".join(f"- {iss}" for iss in state["verification_issues"])
                    + "\nFix every issue above while keeping all claims grounded in verified documents."
                )

            prompt = (
                f"Company ID: {task.company_id}\n"
                f"Question: {task.question}\n\n"
                f"Retrieved Documents:\n{context}\n\n"
                f"Deterministic Tool & Sufficiency Results:\n{json.dumps(state['tool_outputs'], indent=2)}\n"
                f"{revision_block}\n\n"
                "Respond with valid JSON only."
            )
            llm_res = self.ollama.generate(
                prompt=prompt,
                model=model,
                system=VERIFIED_SYSTEM_PROMPT,
                temperature=temperature,
                seed=seed,
                json_mode=True,
            )
            parsed = extract_json_object(llm_res["text"]) or {}
            _emit(
                on_event,
                "candidate_answer_generated",
                f"Generated candidate answer (iteration {state['iteration'] + 1})",
            )
            return {
                "raw_response": llm_res["text"],
                "parsed": parsed,
                "llm_ms": round(state["llm_ms"] + llm_res["latency_ms"], 2),
                "prompt_tokens": state["prompt_tokens"] + llm_res["prompt_tokens"],
                "completion_tokens": state["completion_tokens"] + llm_res["completion_tokens"],
                "model_used": llm_res["model"],
                "model_calls": state["model_calls"] + 1,
                "iteration": state["iteration"] + 1,
            }

        def verify_evidence(state: VerifiedState) -> Dict[str, Any]:
            _emit(on_event, "evidence_verification_started", "Verifying citations, claims, and numerical consistency")
            t0 = time.perf_counter()
            parsed = state["parsed"]
            chunk_map = {c["chunk_id"]: c for c in state["chunks"]}
            citations = normalize_citations(parsed.get("citations", []), chunk_map)
            issues: List[str] = []

            # 1. Verify every citation resolves against the real corpus
            verified_citations: List[EvidenceRef] = []
            for cit in citations:
                vres = tools.verify_evidence_reference(cit.document_id, cit.section, cit.supporting_quote)
                if not vres.get("valid"):
                    issues.append(f"Invalid citation: {cit.document_id}##{cit.section} ({vres.get('reason')})")
                else:
                    verified_citations.append(cit)

            # 2. Verify claims against real evidence
            verified_claims: List[ClaimRecord] = []
            raw_claims = parsed.get("claims", []) if isinstance(parsed.get("claims"), list) else []
            for rc in raw_claims:
                if not isinstance(rc, dict) or not rc.get("claim"):
                    continue
                ev_list = rc.get("evidence", [])
                if not ev_list and rc.get("document_id"):
                    ev_list = [{"document_id": rc["document_id"], "section": rc.get("section", "FY2025")}]
                norm_ev = normalize_citations(ev_list, chunk_map)
                if not norm_ev:
                    issues.append(f"Unsupported claim missing citation: '{str(rc['claim'])[:80]}'")
                    verified_claims.append(
                        ClaimRecord(
                            claim=str(rc["claim"]),
                            evidence=[],
                            verification_status="unsupported",
                            verification_note="No verifiable document citation attached.",
                        )
                    )
                    continue

                all_valid = True
                quote_ok = True
                for e in norm_ev:
                    vr = tools.verify_evidence_reference(e.document_id, e.section, e.supporting_quote)
                    if not vr.get("valid"):
                        all_valid = False
                    elif not vr.get("quote_verified", True):
                        quote_ok = False
                if all_valid and quote_ok:
                    status = "supported"
                    note = "Document, section, and quote verified against corpus."
                elif all_valid:
                    status = "partially_supported"
                    note = "Document and section verified; exact quote paraphrase detected."
                else:
                    status = "unsupported"
                    note = "Cited document/section could not be verified."
                    issues.append(f"Claim cites invalid evidence: '{str(rc['claim'])[:80]}'")

                verified_claims.append(
                    ClaimRecord(claim=str(rc["claim"]), evidence=norm_ev, verification_status=status, verification_note=note)
                )

            # 3. Verify numerical consistency against deterministic calculations
            num_map = extract_numeric_map(parsed.get("numeric_values", {}))
            for calc in state["calculations"]:
                if calc.result is not None and calc.name in num_map and num_map[calc.name] is not None:
                    if abs(num_map[calc.name] - calc.result) > 0.05:
                        issues.append(
                            f"Numeric mismatch for '{calc.name}': model returned {num_map[calc.name]}, "
                            f"deterministic tool calculated {calc.result}"
                        )

            # 4. Check abstention sufficiency
            if state["insufficient_info_detected"] and not parsed.get("abstain", False):
                issues.append(
                    "Evidence sufficiency check detected missing contract renewal information; "
                    "set abstain=true and abstain_scope='contract renewal only'."
                )

            # 5. Require at least one citation if not fully abstaining
            if not verified_citations and not parsed.get("abstain", False):
                issues.append("Answer must include at least one valid citation.")

            verify_ms = round(state["verify_ms"] + (time.perf_counter() - t0) * 1000.0, 2)
            _emit(
                on_event,
                "verification_completed",
                f"Verification found {len(issues)} issue(s) across {len(verified_claims)} claims",
                {"issues": len(issues), "claims": len(verified_claims)},
            )
            return {
                "claims": verified_claims,
                "citations": verified_citations if verified_citations else citations,
                "verification_issues": issues,
                "verify_ms": verify_ms,
            }

        def should_revise(state: VerifiedState) -> str:
            if not verification_enabled:
                return END
            if state["verification_issues"] and state["iteration"] < max(1, max_iterations):
                return "draft"
            return END

        graph = StateGraph(VerifiedState)
        graph.add_node("retrieve", plan_and_retrieve)
        graph.add_node("calculate", analyze_and_calculate)
        graph.add_node("draft", draft_or_revise)
        graph.add_node("verify", verify_evidence)
        graph.set_entry_point("retrieve")
        graph.add_edge("retrieve", "calculate")
        graph.add_edge("calculate", "draft")
        if verification_enabled:
            graph.add_edge("draft", "verify")
            graph.add_conditional_edges("verify", should_revise, {"draft": "draft", END: END})
        else:
            graph.add_edge("draft", END)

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
                "claims": [],
                "citations": [],
                "verification_issues": [],
                "iteration": 0,
                "ret_ms": 0.0,
                "tool_ms": 0.0,
                "llm_ms": 0.0,
                "verify_ms": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "model_used": model,
                "model_calls": 0,
                "insufficient_info_detected": False,
            }
        )

        parsed = final_state["parsed"]
        chunk_map = {c["chunk_id"]: c for c in final_state["chunks"]}
        citations = final_state["citations"] or normalize_citations(parsed.get("citations", []), chunk_map)
        claims = final_state["claims"]
        if not claims and isinstance(parsed.get("claims"), list):
            for rc in parsed["claims"]:
                if isinstance(rc, dict) and rc.get("claim"):
                    ev_list = rc.get("evidence", [])
                    claims.append(
                        ClaimRecord(
                            claim=str(rc["claim"]),
                            evidence=normalize_citations(ev_list, chunk_map),
                            verification_status="insufficient_evidence",
                        )
                    )

        # Ensure deterministic calculations anchor numeric values when verification is enabled
        num_map = extract_numeric_map(parsed.get("numeric_values", {}))
        if verification_enabled:
            for calc in final_state["calculations"]:
                if calc.result is not None and calc.name in ("operating_profit", "customer_share_pct", "discrepancy"):
                    num_map.setdefault(calc.name, calc.result)
            # Ensure approved_revenue is grounded in statement extraction
            rev_ext = final_state["tool_outputs"].get("extracted_metrics", {}).get("approved_revenue", {})
            if rev_ext.get("found") and "reconcil" in task.question.lower():
                num_map.setdefault("approved_revenue", rev_ext["value"])

        abstained = bool(parsed.get("abstain", False))
        abstain_scope = str(parsed.get("abstain_scope", "none") or "none")
        abstention_reason = parsed.get("abstention_reason")
        if verification_enabled and final_state["insufficient_info_detected"] and not abstained:
            abstained = True
            abstain_scope = "contract renewal only"
            abstention_reason = "No customer contract renewal information is available in the provided documents."

        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        output = StandardAgentOutput(
            task_id=task.task_id,
            agent_type="evidence_verified",
            answer=str(parsed.get("answer") or final_state["raw_response"]).strip(),
            numeric_values=num_map,
            claims=claims,
            calculations=final_state["calculations"],
            contradictions=final_state["contradictions"],
            citations=citations,
            abstained=abstained,
            abstention_reason=abstention_reason,
            abstain_scope=abstain_scope,
            rationale=str(parsed.get("rationale", "")),
            execution_metadata=ExecutionMetadata(
                model=final_state["model_used"],
                prompt_version=PROMPT_VERSION,
                agent_version=AGENT_VERSION,
                temperature=temperature,
                seed=seed,
                retrieval_strategy=retrieval_strategy,
                top_k=top_k,
                verification_enabled=verification_enabled,
                latency_ms=total_ms,
                retrieval_latency_ms=final_state["ret_ms"],
                llm_latency_ms=final_state["llm_ms"],
                tool_latency_ms=final_state["tool_ms"],
                verification_latency_ms=final_state["verify_ms"],
                retrieval_count=1,
                tool_call_count=len(tools.call_log),
                model_call_count=final_state["model_calls"],
                prompt_tokens=final_state["prompt_tokens"],
                completion_tokens=final_state["completion_tokens"],
                iterations=final_state["iteration"],
            ),
        )
        return make_output_dict_result(output, final_state["raw_response"], final_state["chunks"], tools.call_log)
