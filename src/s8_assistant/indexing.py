from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .catalog import Catalog, file_fingerprint, load_manifest, save_manifest
from .chunking import build_passages
from .config import AppSettings
from .extractors import SUPPORTED_EXTENSIONS, extract_document
from .models import ExtractionIssue, Passage
from .ollama_client import OllamaClient


class EmbeddingModelMismatch(RuntimeError):
    pass


@dataclass(slots=True)
class SyncReport:
    indexed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    issues: dict[str, list[ExtractionIssue]] = field(default_factory=dict)


class IndexManager:
    def __init__(
        self,
        settings: AppSettings,
        ollama: OllamaClient,
        client=None,
    ):
        self.settings = settings
        self.ollama = ollama
        if client is None:
            import chromadb
            from chromadb.config import Settings

            client = chromadb.PersistentClient(
                path=str(settings.chroma_dir),
                settings=Settings(
                    anonymized_telemetry=False,
                    chroma_product_telemetry_impl=(
                        "s8_assistant.telemetry.NoopProductTelemetry"
                    ),
                ),
            )
        self.client = client
        self.collection = self._collection()
        self.catalog = Catalog(settings.documents_dir, settings.catalog_path)

    def _collection(self):
        return self.client.get_or_create_collection(
            name=self.settings.index.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def rebuild(self) -> SyncReport:
        try:
            self.client.delete_collection(self.settings.index.collection_name)
        except Exception:
            pass
        self.collection = self._collection()
        save_manifest(
            self.settings.manifest_path,
            {"embedding_model": self.settings.ollama.embedding_model, "documents": {}},
        )
        return self.sync()

    def sync(self) -> SyncReport:
        report = SyncReport()
        entries = self.catalog.discover()
        manifest = load_manifest(self.settings.manifest_path)
        configured_model = self.settings.ollama.embedding_model
        previous_model = manifest.get("embedding_model")
        if previous_model and previous_model != configured_model and self.collection.count():
            raise EmbeddingModelMismatch(
                f"L’index utilise `{previous_model}`, mais la configuration demande "
                f"`{configured_model}`. Utilisez « Reconstruire l’index »."
            )
        manifest["embedding_model"] = configured_model
        documents = manifest.setdefault("documents", {})

        active = {
            relative
            for relative, entry in entries.items()
            if entry.get("present") and Path(relative).suffix.lower() in SUPPORTED_EXTENSIONS
        }
        for relative in list(documents):
            if relative not in active:
                self.collection.delete(where={"source_path": relative})
                documents.pop(relative, None)
                report.removed.append(relative)

        for relative in sorted(active):
            path = self.settings.documents_dir / Path(relative)
            file_hash = file_fingerprint(path)
            catalog_fields = {
                key: entries[relative].get(key)
                for key in (
                    "year",
                    "curriculum",
                    "document_type",
                    "status",
                    "version",
                    "application",
                )
            }
            fingerprint = hashlib.sha256(
                (file_hash + json.dumps(catalog_fields, sort_keys=True)).encode("utf-8")
            ).hexdigest()
            previous = documents.get(relative, {})
            if previous.get("fingerprint") == fingerprint:
                report.unchanged.append(relative)
                continue
            try:
                extraction = extract_document(path)
                report.issues[relative] = extraction.issues
                if not extraction.usable:
                    self.collection.delete(where={"source_path": relative})
                    message = "; ".join(issue.message for issue in extraction.issues)
                    self.catalog.mark_processed(relative, "inexploitable", message, fingerprint, 0)
                    documents[relative] = {
                        "fingerprint": fingerprint,
                        "passage_count": 0,
                        "status": "inexploitable",
                    }
                    report.failed[relative] = message
                    continue
                passages = build_passages(
                    extraction,
                    self.settings.documents_dir,
                    entries[relative],
                    self.settings.index.chunk_size,
                    self.settings.index.chunk_overlap,
                )
                embeddings = self._embed_passages(passages)
                self.collection.delete(where={"source_path": relative})
                self._add_passages(passages, embeddings)
                warning_text = "; ".join(
                    f"{issue.locator + ': ' if issue.locator else ''}{issue.message}"
                    for issue in extraction.issues
                    if issue.level == "warning"
                )
                message = f"{len(passages)} passage(s) indexé(s)."
                if warning_text:
                    message += f" Avertissements : {warning_text}"
                self.catalog.mark_processed(
                    relative, "indexé", message, fingerprint, len(passages)
                )
                documents[relative] = {
                    "fingerprint": fingerprint,
                    "passage_count": len(passages),
                    "status": "indexé",
                }
                report.indexed.append(relative)
            except Exception as exc:
                message = str(exc)
                self.catalog.mark_processed(relative, "erreur", message)
                report.failed[relative] = message

        manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
        save_manifest(self.settings.manifest_path, manifest)
        return report

    def _embed_passages(self, passages: list[Passage]) -> list[list[float]]:
        output: list[list[float]] = []
        size = self.settings.index.embedding_batch_size
        for start in range(0, len(passages), size):
            output.extend(self.ollama.embed(item.text for item in passages[start : start + size]))
        return output

    def _add_passages(
        self, passages: list[Passage], embeddings: list[list[float]]
    ) -> None:
        if not passages:
            return
        size = 500
        for start in range(0, len(passages), size):
            batch = passages[start : start + size]
            self.collection.add(
                ids=[item.id for item in batch],
                documents=[item.text for item in batch],
                metadatas=[item.metadata for item in batch],
                embeddings=embeddings[start : start + size],
            )
