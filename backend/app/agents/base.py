"""Shared base interface and helpers for FinTrace-Bench agents."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from backend.app.schemas.domain import (
    AgentTaskView,
    ClaimRecord,
    EvidenceRef,
    StandardAgentOutput,
)

PROMPT_VERSION = "1.0.0"
AGENT_VERSION = "1.0.0"

EventCallback = Optional[Callable[[str, str, Dict[str, Any]], None]]


def _emit(cb: EventCallback, event_type: str, message: str, payload: Optional[Dict[str, Any]] = None) -> None:
    if cb is not None:
        cb(event_type, message, payload or {})


def normalize_citations(raw_citations: Any, chunk_map: Dict[str, Dict[str, Any]]) -> List[EvidenceRef]:
    """Validate and resolve citations against actually retrieved chunks.

    Never fabricates fake document IDs or quotes.
    """
    out: List[EvidenceRef] = []
    seen = set()
    if not isinstance(raw_citations, list):
        return out
    for item in raw_citations:
        if not isinstance(item, dict):
            continue
        doc_id = str(item.get("document_id", "")).strip()
        section = str(item.get("section", "FY2025")).strip() or "FY2025"
        quote = str(item.get("supporting_quote", "")).strip()
        chunk_id = item.get("chunk_id")
        if not doc_id:
            continue
        # Match against retrieved chunk metadata if present
        matched_chunk = None
        for ch in chunk_map.values():
            if ch["document_id"] == doc_id and ch["section"].lower() == section.lower():
                matched_chunk = ch
                break
        if matched_chunk and not chunk_id:
            chunk_id = matched_chunk["chunk_id"]
        if matched_chunk and not quote:
            quote = matched_chunk["text"][:240]
        key = (doc_id, section)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            EvidenceRef(
                document_id=doc_id,
                section=section,
                chunk_id=chunk_id,
                supporting_quote=quote,
                char_start=matched_chunk.get("char_start") if matched_chunk else None,
                char_end=matched_chunk.get("char_end") if matched_chunk else None,
            )
        )
    return out


def extract_numeric_map(raw_nums: Any) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    if not isinstance(raw_nums, dict):
        return out
    for k, v in raw_nums.items():
        if v is None:
            out[str(k)] = None
        elif isinstance(v, (int, float)):
            out[str(k)] = round(float(v), 6)
        elif isinstance(v, str):
            m = re.search(r"-?\d+(?:\.\d+)?", v.replace(",", ""))
            if m:
                out[str(k)] = round(float(m.group(0)), 6)
    return out


def format_chunks_for_prompt(chunks: List[Dict[str, Any]]) -> str:
    blocks = []
    for i, ch in enumerate(chunks, start=1):
        blocks.append(
            f"[Source {i}] document_id={ch['document_id']} | section={ch['section']} | chunk_id={ch['chunk_id']}\n"
            f"{ch['text']}"
        )
    return "\n\n".join(blocks)


def make_output_dict_result(
    output: StandardAgentOutput,
    raw_response: str,
    retrieved_chunks: List[Dict[str, Any]],
    tool_calls: List[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "output": output,
        "raw_response": raw_response,
        "retrieved_chunks": retrieved_chunks,
        "tool_calls": tool_calls,
    }
