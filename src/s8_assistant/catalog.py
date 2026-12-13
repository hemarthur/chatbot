from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .extractors import LEGACY_EXTENSIONS, SUPPORTED_EXTENSIONS


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(path)


def file_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class Catalog:
    def __init__(self, documents_dir: Path, catalog_path: Path):
        self.documents_dir = documents_dir.resolve()
        self.path = catalog_path
        self.data: dict[str, dict] = _read_json(self.path, {})

    def discover(self) -> dict[str, dict]:
        present: set[str] = set()
        if self.documents_dir.exists():
            for path in sorted(item for item in self.documents_dir.rglob("*") if item.is_file()):
                if path.name.startswith(("~$", ".")):
                    continue
                relative = path.relative_to(self.documents_dir).as_posix()
                present.add(relative)
                extension = path.suffix.lower()
                entry = self.data.setdefault(
                    relative,
                    {
                        "year": None,
                        "curriculum": None,
                        "document_type": None,
                        "status": None,
                        "version": None,
                        "application": None,
                    },
                )
                entry["size"] = path.stat().st_size
                entry["supported"] = extension in SUPPORTED_EXTENSIONS
                if extension in LEGACY_EXTENSIONS:
                    entry["processing_status"] = "conversion_requise"
                    entry["message"] = (
                        f"Convertir localement {extension} en {extension}x avant indexation."
                    )
                elif extension not in SUPPORTED_EXTENSIONS:
                    entry["processing_status"] = "format_ignore"
                    entry["message"] = f"Format {extension or 'inconnu'} non pris en charge."
                else:
                    entry.setdefault("processing_status", "à_indexer")
                    entry.setdefault("message", "")
        for relative in list(self.data):
            self.data[relative]["present"] = relative in present
            if relative not in present:
                self.data[relative]["processing_status"] = "retiré"
                self.data[relative]["message"] = "Fichier absent du corpus."
        self.save()
        return self.data

    def update_metadata(self, relative: str, values: dict[str, Any]) -> None:
        entry = self.data.setdefault(relative, {})
        for field in (
            "year",
            "curriculum",
            "document_type",
            "status",
            "version",
            "application",
        ):
            if field in values:
                value = values[field]
                entry[field] = value if value not in ("", None) else None
        self.save()

    def mark_processed(
        self,
        relative: str,
        processing_status: str,
        message: str,
        fingerprint: str | None = None,
        passage_count: int = 0,
    ) -> None:
        entry = self.data.setdefault(relative, {})
        entry.update(
            {
                "processing_status": processing_status,
                "message": message,
                "fingerprint": fingerprint,
                "passage_count": passage_count,
                "processed_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        self.save()

    def save(self) -> None:
        _write_json(self.path, self.data)


def load_manifest(path: Path) -> dict:
    return _read_json(path, {"embedding_model": None, "documents": {}})


def save_manifest(path: Path, manifest: dict) -> None:
    _write_json(path, manifest)
