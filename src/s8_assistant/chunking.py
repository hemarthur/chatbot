from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .models import ExtractionResult, Passage


def stable_document_id(relative_path: str) -> str:
    normalized = relative_path.replace("\\", "/").casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def _pieces(text: str, max_chars: int, overlap: int) -> list[str]:
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []
    paragraphs = [part.strip() for part in re.split(r"\n+", text) if part.strip()]
    output: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                output.append(current)
                current = ""
            start = 0
            while start < len(paragraph):
                end = min(start + max_chars, len(paragraph))
                if end < len(paragraph):
                    boundary = paragraph.rfind(" ", start + max_chars // 2, end)
                    if boundary > start:
                        end = boundary
                output.append(paragraph[start:end].strip())
                if end >= len(paragraph):
                    break
                start = max(end - overlap, start + 1)
            continue
        candidate = f"{current}\n{paragraph}".strip()
        if current and len(candidate) > max_chars:
            output.append(current)
            prefix = current[-overlap:].lstrip() if overlap else ""
            current = f"{prefix}\n{paragraph}".strip()
        else:
            current = candidate
    if current:
        output.append(current)
    return output


def build_passages(
    extraction: ExtractionResult,
    documents_root: Path,
    catalog_metadata: dict,
    chunk_size: int,
    chunk_overlap: int,
) -> list[Passage]:
    relative = extraction.path.resolve().relative_to(documents_root.resolve()).as_posix()
    document_id = stable_document_id(relative)
    passages: list[Passage] = []
    for unit in extraction.units:
        for part_number, text in enumerate(
            _pieces(unit.text, chunk_size, chunk_overlap), start=1
        ):
            identity = f"{document_id}|{unit.locator_type}|{unit.locator}|{part_number}|{text}"
            passage_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
            metadata = {
                "document_id": document_id,
                "source_path": relative,
                "source_name": extraction.path.name,
                "locator_type": unit.locator_type,
                "locator": unit.locator,
                "part": part_number,
                "unit_type": unit.unit_type,
                "title": unit.title or extraction.document_metadata.get("title", ""),
                "year": catalog_metadata.get("year") or "",
                "curriculum": catalog_metadata.get("curriculum") or "",
                "document_type": catalog_metadata.get("document_type") or "",
                "status": catalog_metadata.get("status") or "",
                "version": catalog_metadata.get("version")
                or extraction.document_metadata.get("version", ""),
                "application": catalog_metadata.get("application")
                or extraction.document_metadata.get("application", ""),
            }
            passages.append(Passage(passage_id, document_id, text, metadata))
    return passages
