from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .models import ExtractedUnit, ExtractionIssue, ExtractionResult

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx"}
LEGACY_EXTENSIONS = {".doc", ".ppt"}


class UnsupportedDocumentError(ValueError):
    pass


def _clean(text: str | None) -> str:
    if not text:
        return ""
    lines = (" ".join(line.split()) for line in text.replace("\x00", "").splitlines())
    return "\n".join(line for line in lines if line).strip()


def extract_document(path: str | Path) -> ExtractionResult:
    path = Path(path)
    extension = path.suffix.lower()
    if extension == ".pdf":
        return extract_pdf(path)
    if extension == ".docx":
        return extract_docx(path)
    if extension == ".pptx":
        return extract_pptx(path)
    if extension in LEGACY_EXTENSIONS:
        raise UnsupportedDocumentError(
            f"Le format {extension} doit être converti localement en "
            f"{extension}x (par exemple avec LibreOffice)."
        )
    raise UnsupportedDocumentError(f"Format non pris en charge : {extension or 'sans extension'}")


def extract_pdf(path: Path) -> ExtractionResult:
    from pypdf import PdfReader

    result = ExtractionResult(path=path)
    try:
        reader = PdfReader(str(path))
        metadata = reader.metadata or {}
        result.document_metadata = {
            "version": _clean(str(metadata.get("/Version", ""))),
            "application": _clean(str(metadata.get("/Producer", ""))),
            "title": _clean(str(metadata.get("/Title", ""))),
        }
        for number, page in enumerate(reader.pages, start=1):
            try:
                text = _clean(page.extract_text())
            except Exception as exc:  # a corrupt page must not hide the other pages
                result.issues.append(
                    ExtractionIssue("error", f"Extraction impossible : {exc}", f"page {number}")
                )
                continue
            if not text:
                result.issues.append(
                    ExtractionIssue(
                        "warning",
                        "Aucun texte extractible ; la page est peut-être un scan et nécessite un OCR.",
                        f"page {number}",
                    )
                )
                continue
            result.units.append(
                ExtractedUnit(text=text, locator_type="page", locator=f"page {number}")
            )
    except Exception as exc:
        result.issues.append(ExtractionIssue("error", f"PDF illisible : {exc}"))
    if not result.usable:
        result.issues.append(
            ExtractionIssue("error", "Le PDF ne contient aucun texte exploitable.")
        )
    return result


def _iter_docx_blocks(document) -> Iterable[tuple[str, object]]:
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P

    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield "paragraph", Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield "table", Table(child, document)


def extract_docx(path: Path) -> ExtractionResult:
    from docx import Document

    result = ExtractionResult(path=path)
    try:
        document = Document(str(path))
        props = document.core_properties
        result.document_metadata = {
            "version": "",
            "application": "Microsoft Word / format DOCX",
            "title": _clean(props.title),
        }
        paragraph_number = 0
        table_number = 0
        section_title: str | None = None
        buffer: list[tuple[int, str]] = []

        def flush_paragraphs() -> None:
            if not buffer:
                return
            start, end = buffer[0][0], buffer[-1][0]
            locator = (
                f"paragraphe {start}"
                if start == end
                else f"paragraphes {start} à {end}"
            )
            result.units.append(
                ExtractedUnit(
                    text="\n".join(text for _, text in buffer),
                    locator_type="paragraph",
                    locator=locator,
                    title=section_title,
                )
            )
            buffer.clear()

        for block_type, block in _iter_docx_blocks(document):
            if block_type == "paragraph":
                paragraph_number += 1
                text = _clean(block.text)
                if not text:
                    continue
                style_name = (getattr(block.style, "name", "") or "").lower()
                if style_name.startswith(("heading", "titre")):
                    flush_paragraphs()
                    section_title = text
                    buffer.append((paragraph_number, text))
                else:
                    buffer.append((paragraph_number, text))
                if sum(len(item[1]) for item in buffer) >= 900:
                    flush_paragraphs()
            else:
                flush_paragraphs()
                table_number += 1
                rows: list[str] = []
                for row in block.rows:
                    cells = [_clean(cell.text) for cell in row.cells]
                    if any(cells):
                        rows.append(" | ".join(cells))
                if rows:
                    result.units.append(
                        ExtractedUnit(
                            text="\n".join(rows),
                            locator_type="table",
                            locator=f"tableau {table_number}",
                            title=section_title,
                            unit_type="table",
                        )
                    )
                else:
                    result.issues.append(
                        ExtractionIssue(
                            "warning", "Tableau vide ou inexploitable.", f"tableau {table_number}"
                        )
                    )
        flush_paragraphs()
    except Exception as exc:
        result.issues.append(ExtractionIssue("error", f"DOCX illisible : {exc}"))
    if not result.usable:
        result.issues.append(
            ExtractionIssue("error", "Le document Word ne contient aucun texte exploitable.")
        )
    return result


def extract_pptx(path: Path) -> ExtractionResult:
    from pptx import Presentation

    result = ExtractionResult(path=path)
    try:
        presentation = Presentation(str(path))
        props = presentation.core_properties
        result.document_metadata = {
            "version": "",
            "application": "Microsoft PowerPoint / format PPTX",
            "title": _clean(props.title),
        }
        for number, slide in enumerate(presentation.slides, start=1):
            parts: list[str] = []
            title = _clean(slide.shapes.title.text) if slide.shapes.title else None
            for shape in slide.shapes:
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        cells = [_clean(cell.text) for cell in row.cells]
                        if any(cells):
                            parts.append(" | ".join(cells))
                elif getattr(shape, "has_text_frame", False):
                    text = _clean(shape.text)
                    if text:
                        parts.append(text)
            try:
                notes = _clean(slide.notes_slide.notes_text_frame.text)
                if notes:
                    parts.append(f"Notes : {notes}")
            except (AttributeError, ValueError):
                pass
            text = "\n".join(dict.fromkeys(parts))
            if not text:
                result.issues.append(
                    ExtractionIssue(
                        "warning",
                        "Aucun texte extractible sur cette diapositive.",
                        f"diapositive {number}",
                    )
                )
                continue
            result.units.append(
                ExtractedUnit(
                    text=text,
                    locator_type="slide",
                    locator=f"diapositive {number}",
                    title=title,
                )
            )
    except Exception as exc:
        result.issues.append(ExtractionIssue("error", f"PPTX illisible : {exc}"))
    if not result.usable:
        result.issues.append(
            ExtractionIssue("error", "La présentation ne contient aucun texte exploitable.")
        )
    return result
