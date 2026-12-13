from __future__ import annotations

import mimetypes
from pathlib import Path


OFFICE_MIME_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def resolve_source_path(documents_root: Path, relative_path: str | None) -> Path | None:
    """Resolve a source only when it is an existing file inside the corpus root."""
    if not relative_path:
        return None
    root = documents_root.resolve()
    candidate = (root / relative_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def document_mime_type(path: Path) -> str:
    return OFFICE_MIME_TYPES.get(
        path.suffix.lower(),
        mimetypes.guess_type(path.name)[0] or "application/octet-stream",
    )
