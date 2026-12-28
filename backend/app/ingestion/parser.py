"""Document, task, and ground-truth parsers for FinTrace-Bench.

Supports Markdown (.md), JSON (.json), JSONL (.jsonl), CSV (.csv), TXT (.txt),
and extensible optional readers for PDF (.pdf) and DOCX (.docx).
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from backend.app.core.exceptions import DatasetError

# Frozen company-disjoint split per docs/evaluation.md
DEFAULT_DEV_COMPANIES = {"C1", "C2", "C3"}
DEFAULT_HELD_OUT_COMPANIES = {"C4", "C5"}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_dataset_hash(dataset_root: Path) -> str:
    """Deterministic SHA-256 hash over all files in documents/, tasks/, ground_truth/."""
    hasher = hashlib.sha256()
    for subdir in ("documents", "tasks", "ground_truth"):
        folder = dataset_root / subdir
        if not folder.exists():
            continue
        for file_path in sorted(folder.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(dataset_root).as_posix()
                hasher.update(rel.encode("utf-8"))
                hasher.update(file_path.read_bytes())
    return hasher.hexdigest()


def extract_text_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in (".md", ".txt", ".json", ".jsonl", ".csv"):
        return path.read_text(encoding="utf-8")
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)
        except ImportError as exc:
            raise DatasetError(f"PDF support requires pypdf: {path}") from exc
    if suffix == ".docx":
        try:
            from docx import Document as DocxDocument
            doc = DocxDocument(str(path))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError as exc:
            raise DatasetError(f"DOCX support requires python-docx: {path}") from exc
    raise DatasetError(f"Unsupported document format: {suffix}")


def parse_markdown_sections(text: str) -> List[Dict[str, Any]]:
    """Parse Markdown H2 (`## `) sections while preserving exact character offsets."""
    matches = list(re.finditer(r"^##\s+(.+?)\s*$", text, flags=re.MULTILINE))
    if not matches:
        return [
            {
                "section": "General",
                "char_start": 0,
                "char_end": len(text),
                "content": text.strip(),
            }
        ]

    sections: List[Dict[str, Any]] = []
    for idx, match in enumerate(matches):
        section_name = match.group(1).strip()
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        sections.append(
            {
                "section": section_name,
                "char_start": start,
                "char_end": end,
                "content": body,
            }
        )
    return sections


def parse_document_metadata(path: Path, text: str) -> Dict[str, Any]:
    """Extract structured metadata from a financial document file."""
    stem = path.stem
    parts = stem.split("_", 1)
    company_id = parts[0] if parts else stem
    doc_type = parts[1].lower() if len(parts) > 1 else "other"

    title_match = re.search(r"^#\s+(.+?)\s*$", text, flags=re.MULTILINE)
    title = title_match.group(1).strip() if title_match else stem

    company_match = re.search(r"Fictional company:\s*([^.\n]+)", text, flags=re.IGNORECASE)
    company_name = company_match.group(1).strip() if company_match else company_id

    currency = "USD"
    units = "millions"
    if re.search(r"\bEUR\b", text):
        currency = "EUR"
    elif re.search(r"\bGBP\b", text):
        currency = "GBP"
    if re.search(r"\bUSD\s+billions\b", text, flags=re.IGNORECASE):
        units = "billions"
    elif re.search(r"\bUSD\s+thousands\b", text, flags=re.IGNORECASE):
        units = "thousands"

    period_match = re.search(r"\b(FY\d{4}|Q[1-4]\s*\d{4})\b", text)
    reporting_period = period_match.group(1).replace(" ", "") if period_match else "FY2025"

    sections = parse_markdown_sections(text) if path.suffix.lower() == ".md" else [
        {"section": "General", "char_start": 0, "char_end": len(text), "content": text.strip()}
    ]

    is_synthetic = bool(re.search(r"\b(synthetic|fictional)\b", text, flags=re.IGNORECASE))

    split = "held_out" if company_id in DEFAULT_HELD_OUT_COMPANIES else "dev"

    return {
        "document_id": stem,
        "company_id": company_id,
        "company_name": company_name,
        "split": split,
        "title": title,
        "document_type": doc_type,
        "reporting_period": reporting_period,
        "publication_date": None,
        "currency": currency,
        "units": units,
        "source_filename": path.name,
        "source_path": str(path.resolve()),
        "content": text,
        "content_hash": sha256_text(text),
        "sections": sections,
        "is_synthetic": is_synthetic,
    }


def parse_tasks_dir(tasks_dir: Path) -> List[Dict[str, Any]]:
    """Parse task definitions from JSON / JSONL / CSV files."""
    if not tasks_dir.exists():
        raise DatasetError(f"Tasks directory not found: {tasks_dir}")
    tasks: List[Dict[str, Any]] = []
    for path in sorted(tasks_dir.iterdir()):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise DatasetError(f"Corrupted task JSON {path.name}: {exc}") from exc
            if isinstance(data, list):
                tasks.extend(data)
            else:
                tasks.append(data)
        elif path.suffix.lower() == ".jsonl":
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    tasks.append(json.loads(line))
        elif path.suffix.lower() == ".csv":
            with path.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    row["document_ids"] = [d.strip() for d in row.get("document_ids", "").split(",") if d.strip()]
                    tasks.append(row)
    return tasks


def parse_ground_truth_dir(gt_dir: Path) -> List[Dict[str, Any]]:
    """Parse evaluator-only ground truth records. NEVER call from agents or MCP."""
    if not gt_dir.exists():
        return []
    records: List[Dict[str, Any]] = []
    for path in sorted(gt_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() != ".json":
            continue
        try:
            raw_text = path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise DatasetError(f"Corrupted ground-truth JSON {path.name}: {exc}") from exc
        data["_content_hash"] = sha256_text(raw_text)
        data["_source_file"] = path.name
        records.append(data)
    return records


def resolve_dataset_dir(base_path: Path) -> Tuple[Path, Path, Path, Path]:
    """Support passing either the package root or the inner dataset/ folder."""
    if (base_path / "dataset" / "documents").exists():
        root = base_path / "dataset"
    elif (base_path / "documents").exists():
        root = base_path
    else:
        raise DatasetError(f"Could not find documents/ directory under {base_path}")
    return root, root / "documents", root / "tasks", root / "ground_truth"
