"""End-to-end dataset ingestion pipeline with strict ground-truth isolation."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.exceptions import DatasetError
from backend.app.core.logging import get_logger
from backend.app.ingestion.parser import (
    DEFAULT_HELD_OUT_COMPANIES,
    compute_dataset_hash,
    extract_text_from_file,
    parse_document_metadata,
    parse_ground_truth_dir,
    parse_tasks_dir,
    resolve_dataset_dir,
)
from backend.app.ingestion.validator import validate_parsed_dataset
from backend.app.models.db_models import (
    BenchmarkTask,
    Company,
    Dataset,
    Document,
    DocumentChunk,
    EvidenceAnnotation,
    GroundTruthRecord,
)
from backend.app.retrieval.chunker import chunk_document
from backend.app.retrieval.embeddings import EmbeddingService
from backend.app.retrieval.retriever import VectorStoreManager

logger = get_logger("ingestion")

SUPPORTED_DOC_EXTS = {".md", ".txt", ".json", ".jsonl", ".csv", ".pdf", ".docx"}


class IngestionService:
    """Ingests datasets into SQLite (with isolated ground truth) and ChromaDB (documents only)."""

    def __init__(self, db: Session):
        self.db = db

    def ingest_dataset(
        self,
        dataset_path: Optional[str] = None,
        dataset_id: str = "pilot_v1",
        name: str = "FinTrace-Bench Pilot v1.0",
        index_vectors: bool = True,
        chunk_size: int = 800,
        chunk_overlap: int = 120,
        embedding_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        settings = get_settings()
        raw_path = Path(dataset_path or settings.resolved_dataset_path).resolve()
        if not raw_path.exists():
            raise DatasetError(f"Dataset path does not exist: {raw_path}")

        dataset_root, docs_dir, tasks_dir, gt_dir = resolve_dataset_dir(raw_path)
        logger.info("Ingesting dataset '%s' from %s", dataset_id, dataset_root)

        # 1. Discover & parse financial documents ONLY from documents/
        parsed_docs: List[Dict[str, Any]] = []
        for path in sorted(docs_dir.iterdir()):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_DOC_EXTS:
                continue
            # Defensive guard: never treat ground_truth files as documents
            if "ground_truth" in path.parts or "ground_truth" in path.name.lower():
                continue
            text = extract_text_from_file(path)
            parsed_docs.append(parse_document_metadata(path, text))

        # 2. Parse benchmark tasks
        parsed_tasks = parse_tasks_dir(tasks_dir)

        # 3. Parse ground-truth labels separately (evaluator-only!)
        parsed_gts = parse_ground_truth_dir(gt_dir)

        # 4. Validate schemas & references
        validation = validate_parsed_dataset(parsed_docs, parsed_tasks, parsed_gts)

        # 5. Compute deterministic content hash
        dataset_hash = compute_dataset_hash(dataset_root)

        # 6. Persist Dataset record (idempotent re-ingestion)
        existing = self.db.get(Dataset, dataset_id)
        if existing is not None:
            # Clear dependent tables cleanly for deterministic re-ingestion
            for model_cls in (
                GroundTruthRecord,
                BenchmarkTask,
                DocumentChunk,
                Document,
                Company,
            ):
                self.db.execute(delete(model_cls).where(model_cls.dataset_id == dataset_id))
            self.db.flush()
            ds = existing
            ds.name = name
            ds.source_path = str(raw_path)
            ds.content_hash = dataset_hash
            ds.validation_status = validation["status"]
            ds.validation_report = validation
        else:
            ds = Dataset(
                id=dataset_id,
                name=name,
                description="Synthetic financial due diligence benchmark dataset (pilot seed).",
                source_path=str(raw_path),
                version="1.0.0",
                content_hash=dataset_hash,
                is_synthetic=True,
                validation_status=validation["status"],
                validation_report=validation,
            )
            self.db.add(ds)
            self.db.flush()

        # 7. Persist Companies
        company_map: Dict[str, Dict[str, Any]] = {}
        for d in parsed_docs:
            cid = d["company_id"]
            if cid not in company_map:
                company_map[cid] = {
                    "company_id": cid,
                    "name": d["company_name"],
                    "split": "held_out" if cid in DEFAULT_HELD_OUT_COMPANIES else "dev",
                    "currency": d["currency"],
                    "units": d["units"],
                    "is_fictional": d["is_synthetic"],
                }
        for cinfo in sorted(company_map.values(), key=lambda x: x["company_id"]):
            self.db.add(Company(dataset_id=dataset_id, **cinfo))

        # 8. Persist Documents & Chunks
        all_chunks: List[Dict[str, Any]] = []
        for d in parsed_docs:
            doc_row = Document(
                dataset_id=dataset_id,
                document_id=d["document_id"],
                company_id=d["company_id"],
                company_name=d["company_name"],
                title=d["title"],
                document_type=d["document_type"],
                reporting_period=d["reporting_period"],
                publication_date=d["publication_date"],
                currency=d["currency"],
                units=d["units"],
                source_filename=d["source_filename"],
                source_path=d["source_path"],
                content=d["content"],
                content_hash=d["content_hash"],
                sections_json=d["sections"],
                is_synthetic=d["is_synthetic"],
            )
            self.db.add(doc_row)
            self.db.flush()

            doc_chunks = chunk_document(d, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            for ch in doc_chunks:
                self.db.add(
                    DocumentChunk(
                        dataset_id=dataset_id,
                        document_pk=doc_row.id,
                        **ch,
                    )
                )
            all_chunks.extend(doc_chunks)

        # 9. Persist Benchmark Tasks (agent-accessible, NO ground-truth fields)
        for t in parsed_tasks:
            tid = t.get("id") or t.get("task_id")
            cid = t["company_id"]
            self.db.add(
                BenchmarkTask(
                    dataset_id=dataset_id,
                    task_id=tid,
                    company_id=cid,
                    split="held_out" if cid in DEFAULT_HELD_OUT_COMPANIES else "dev",
                    category=t.get("category", "general"),
                    difficulty=t.get("difficulty", "medium"),
                    question=t["question"],
                    document_ids=t.get("document_ids", []),
                )
            )

        # 10. Persist Ground-Truth Records in isolated evaluator-only tables
        for gt in parsed_gts:
            raw_clean = {k: v for k, v in gt.items() if not k.startswith("_")}
            gt_row = GroundTruthRecord(
                dataset_id=dataset_id,
                task_id=gt["task_id"],
                numeric_values=gt.get("numeric_values", {}),
                expected_answer=gt.get("answer"),
                tolerance=float(gt.get("tolerance", 0.02)),
                abstain=bool(gt.get("abstain", False)),
                abstain_scope=gt.get("abstain_scope", "none"),
                rubric=gt.get("rubric", ""),
                raw_json=raw_clean,
                content_hash=gt.get("_content_hash", ""),
            )
            self.db.add(gt_row)
            self.db.flush()
            for ev in gt.get("evidence", []):
                self.db.add(
                    EvidenceAnnotation(
                        ground_truth_id=gt_row.id,
                        document_id=ev["document_id"],
                        section=ev.get("section", "FY2025"),
                    )
                )

        ds.company_count = len(company_map)
        ds.document_count = len(parsed_docs)
        ds.task_count = len(parsed_tasks)
        self.db.commit()

        # 11. Index document chunks ONLY into ChromaDB (never ground truth!)
        index_report: Dict[str, Any] = {"indexed": 0, "backend": "skipped"}
        if index_vectors:
            emb_svc = EmbeddingService(model=embedding_model)
            vs = VectorStoreManager()
            index_report = vs.index_chunks(dataset_id, all_chunks, emb_svc)

        report = {
            "dataset_id": dataset_id,
            "name": name,
            "source_path": str(raw_path),
            "content_hash": dataset_hash,
            "counts": {
                "companies": len(company_map),
                "documents": len(parsed_docs),
                "chunks": len(all_chunks),
                "tasks": len(parsed_tasks),
                "ground_truth_records": len(parsed_gts),
            },
            "validation": validation,
            "vector_index": index_report,
            "ground_truth_indexed": False,
        }
        logger.info("Ingestion complete: %s", report["counts"])
        return report

    def validate_existing(self, dataset_id: str) -> Dict[str, Any]:
        ds = self.db.get(Dataset, dataset_id)
        if ds is None:
            raise DatasetError(f"Dataset '{dataset_id}' not found")
        raw_path = Path(ds.source_path)
        dataset_root, docs_dir, tasks_dir, gt_dir = resolve_dataset_dir(raw_path)
        parsed_docs = [
            parse_document_metadata(p, extract_text_from_file(p))
            for p in sorted(docs_dir.iterdir())
            if p.is_file() and p.suffix.lower() in SUPPORTED_DOC_EXTS
        ]
        parsed_tasks = parse_tasks_dir(tasks_dir)
        parsed_gts = parse_ground_truth_dir(gt_dir)
        validation = validate_parsed_dataset(parsed_docs, parsed_tasks, parsed_gts)
        ds.validation_status = validation["status"]
        ds.validation_report = validation
        self.db.commit()
        return validation
