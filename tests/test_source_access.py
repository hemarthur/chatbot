from s8_assistant.source_access import document_mime_type, resolve_source_path


def test_source_path_must_stay_inside_documents_root(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    source = documents / "FICTIF_source.pdf"
    source.write_bytes(b"fictif")
    outside = tmp_path / "secret.txt"
    outside.write_text("hors corpus", encoding="utf-8")

    assert resolve_source_path(documents, "FICTIF_source.pdf") == source.resolve()
    assert resolve_source_path(documents, "../secret.txt") is None
    assert resolve_source_path(documents, "absent.pdf") is None


def test_document_mime_types():
    from pathlib import Path

    assert document_mime_type(Path("source.pdf")) == "application/pdf"
    assert "wordprocessingml" in document_mime_type(Path("source.docx"))
    assert "presentationml" in document_mime_type(Path("source.pptx"))
