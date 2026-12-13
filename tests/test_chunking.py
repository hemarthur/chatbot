from pathlib import Path

from s8_assistant.chunking import build_passages
from s8_assistant.models import ExtractedUnit, ExtractionResult


def test_passage_keeps_real_document_references(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    path = documents / "FICTIF_source.docx"
    path.touch()
    extraction = ExtractionResult(
        path=path,
        units=[
            ExtractedUnit(
                "Règle et condition fictives.", "paragraph", "paragraphes 2 à 3", "Titre"
            )
        ],
        document_metadata={"application": "test"},
    )

    passages = build_passages(
        extraction,
        documents,
        {"year": "TEST-2099", "curriculum": "FICTIF"},
        1000,
        100,
    )

    assert len(passages) == 1
    assert passages[0].metadata["source_name"] == "FICTIF_source.docx"
    assert passages[0].metadata["locator"] == "paragraphes 2 à 3"
    assert passages[0].metadata["year"] == "TEST-2099"
    assert len(passages[0].id) == 32
