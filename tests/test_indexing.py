import hashlib

from docx import Document
import pytest

from s8_assistant.config import AppSettings, IndexSettings, OllamaSettings
from s8_assistant.indexing import EmbeddingModelMismatch, IndexManager


class FakeLocalOllama:
    """Déterministe et sans réseau ; ne prétend pas valider un vrai modèle Ollama."""

    def embed(self, texts):
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vectors.append([byte / 255 for byte in digest[:12]])
        return vectors


class FakeCollection:
    """Sous-ensemble de l'API Chroma pour tester la logique de synchronisation."""

    def __init__(self):
        self.items = {}

    def count(self):
        return len(self.items)

    def delete(self, where):
        source_path = where.get("source_path")
        self.items = {
            key: value
            for key, value in self.items.items()
            if value[1].get("source_path") != source_path
        }

    def add(self, ids, documents, metadatas, embeddings):
        for values in zip(ids, documents, metadatas, embeddings):
            passage_id, document, metadata, embedding = values
            if passage_id in self.items:
                raise ValueError("duplicate id")
            self.items[passage_id] = (document, metadata, embedding)

    def get(self, include=None, **kwargs):
        return {
            "ids": list(self.items),
            "documents": [value[0] for value in self.items.values()],
            "metadatas": [value[1] for value in self.items.values()],
        }


class FakeChromaClient:
    def __init__(self):
        self.collection = FakeCollection()

    def get_or_create_collection(self, name, metadata):
        return self.collection

    def delete_collection(self, name):
        self.collection = FakeCollection()


def settings_for(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    return AppSettings(
        project_root=tmp_path,
        documents_dir=documents,
        chroma_dir=tmp_path / "chroma",
        catalog_path=tmp_path / "catalog.json",
        manifest_path=tmp_path / "manifest.json",
        conversations_dir=tmp_path / "conversations",
        ollama=OllamaSettings(embedding_model="MODELE-FICTIF"),
        index=IndexSettings(chunk_size=500, chunk_overlap=50),
    )


def write_fictive_docx(path, text):
    document = Document()
    document.add_heading("Document de test fictif", level=1)
    document.add_paragraph(text)
    document.save(path)


def test_sync_add_modify_remove_without_duplicates(tmp_path):
    settings = settings_for(tmp_path)
    path = settings.documents_dir / "FICTIF_regles.docx"
    write_fictive_docx(path, "Première règle fictive.")
    manager = IndexManager(settings, FakeLocalOllama(), FakeChromaClient())

    first = manager.sync()
    assert first.indexed == ["FICTIF_regles.docx"]
    assert manager.collection.count() == 1

    second = manager.sync()
    assert second.unchanged == ["FICTIF_regles.docx"]
    assert manager.collection.count() == 1

    write_fictive_docx(path, "Deuxième règle fictive, après modification.")
    third = manager.sync()
    assert third.indexed == ["FICTIF_regles.docx"]
    assert manager.collection.count() == 1
    assert "Deuxième règle" in manager.collection.get(include=["documents"])["documents"][0]

    path.unlink()
    fourth = manager.sync()
    assert fourth.removed == ["FICTIF_regles.docx"]
    assert manager.collection.count() == 0


def test_unusable_document_is_not_presented_as_indexed(tmp_path):
    settings = settings_for(tmp_path)
    path = settings.documents_dir / "FICTIF_vide.docx"
    Document().save(path)
    manager = IndexManager(settings, FakeLocalOllama(), FakeChromaClient())

    report = manager.sync()

    assert "FICTIF_vide.docx" in report.failed
    assert manager.collection.count() == 0
    assert manager.catalog.data["FICTIF_vide.docx"]["processing_status"] == "inexploitable"


def test_embedding_model_change_requires_rebuild(tmp_path):
    settings = settings_for(tmp_path)
    path = settings.documents_dir / "FICTIF_modele.docx"
    write_fictive_docx(path, "Règle fictive indexée avec le premier modèle.")
    client = FakeChromaClient()
    IndexManager(settings, FakeLocalOllama(), client).sync()
    settings.ollama.embedding_model = "AUTRE-MODELE-FICTIF"

    with pytest.raises(EmbeddingModelMismatch):
        IndexManager(settings, FakeLocalOllama(), client).sync()


def test_real_chroma_ephemeral_integration_when_available(tmp_path):
    chromadb = pytest.importorskip("chromadb", reason="Chroma natif indisponible sur cet environnement")
    from chromadb.config import Settings

    settings = settings_for(tmp_path)
    path = settings.documents_dir / "FICTIF_integration.docx"
    write_fictive_docx(path, "Règle fictive pour le test Chroma réel.")

    manager = IndexManager(
        settings,
        FakeLocalOllama(),
        chromadb.EphemeralClient(
            settings=Settings(
                anonymized_telemetry=False,
                chroma_product_telemetry_impl=(
                    "s8_assistant.telemetry.NoopProductTelemetry"
                ),
            )
        ),
    )
    report = manager.sync()

    assert report.indexed == ["FICTIF_integration.docx"]
    assert manager.collection.count() == 1
