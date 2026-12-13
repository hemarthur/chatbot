from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse


@dataclass(slots=True)
class OllamaSettings:
    base_url: str = "http://127.0.0.1:11434"
    chat_model: str = "qwen2.5:3b"
    embedding_model: str = "bge-m3:latest"
    timeout_seconds: int = 120
    temperature: float = 0.1


@dataclass(slots=True)
class IndexSettings:
    collection_name: str = "s8_academique"
    chunk_size: int = 1100
    chunk_overlap: int = 160
    embedding_batch_size: int = 16
    retrieval_candidates: int = 12
    top_k: int = 5
    max_semantic_distance: float = 1.25
    min_hybrid_score: float = 0.08


@dataclass(slots=True)
class AppSettings:
    project_root: Path
    documents_dir: Path
    chroma_dir: Path
    catalog_path: Path
    manifest_path: Path
    conversations_dir: Path
    ollama: OllamaSettings = field(default_factory=OllamaSettings)
    index: IndexSettings = field(default_factory=IndexSettings)


def _absolute(root: Path, raw: str) -> Path:
    path = Path(raw).expanduser()
    return path.resolve() if path.is_absolute() else (root / path).resolve()


def validate_local_ollama_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise ValueError(
            "OLLAMA_BASE_URL doit désigner un serveur local "
            "(localhost, 127.0.0.1 ou ::1)."
        )
    return url.rstrip("/")


def load_settings(config_path: str | Path | None = None) -> AppSettings:
    root = Path(__file__).resolve().parents[2]
    default_ollama = OllamaSettings()
    path = Path(config_path or os.getenv("S8_CONFIG", root / "config.toml"))
    raw: dict = {}
    if path.exists():
        with path.open("rb") as handle:
            raw = tomllib.load(handle)

    paths = raw.get("paths", {})
    ollama_raw = raw.get("ollama", {})
    index_raw = raw.get("index", {})

    ollama = OllamaSettings(
        base_url=validate_local_ollama_url(
            os.getenv(
                "OLLAMA_BASE_URL", ollama_raw.get("base_url", default_ollama.base_url)
            )
        ),
        chat_model=os.getenv(
            "OLLAMA_CHAT_MODEL", ollama_raw.get("chat_model", default_ollama.chat_model)
        ),
        embedding_model=os.getenv(
            "OLLAMA_EMBEDDING_MODEL",
            ollama_raw.get("embedding_model", default_ollama.embedding_model),
        ),
        timeout_seconds=int(
            ollama_raw.get("timeout_seconds", default_ollama.timeout_seconds)
        ),
        temperature=float(ollama_raw.get("temperature", default_ollama.temperature)),
    )
    index = IndexSettings(
        **{
            key: index_raw.get(key, getattr(IndexSettings(), key))
            for key in IndexSettings.__dataclass_fields__
        }
    )
    settings = AppSettings(
        project_root=root,
        documents_dir=_absolute(root, paths.get("documents_dir", "data/documents")),
        chroma_dir=_absolute(root, paths.get("chroma_dir", "data/chroma")),
        catalog_path=_absolute(root, paths.get("catalog_path", "data/catalog.json")),
        manifest_path=_absolute(
            root, paths.get("manifest_path", "data/index_manifest.json")
        ),
        conversations_dir=_absolute(
            root, paths.get("conversations_dir", "data/conversations")
        ),
        ollama=ollama,
        index=index,
    )
    for directory in (
        settings.documents_dir,
        settings.chroma_dir,
        settings.conversations_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    return settings

