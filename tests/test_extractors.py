"""Documents entièrement fictifs, générés dans le répertoire temporaire de pytest."""

from docx import Document
from pptx import Presentation
from pptx.util import Inches
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from s8_assistant.extractors import extract_docx, extract_pdf, extract_pptx


def test_extracts_text_pdf_with_real_page_reference(tmp_path):
    path = tmp_path / "FICTIF_regles.pdf"
    document = canvas.Canvas(str(path))
    document.drawString(72, 750, "Regle fictive S8 : dossier avant le 15 janvier.")
    document.showPage()
    document.save()

    result = extract_pdf(path)

    assert result.usable
    assert "Regle fictive S8" in result.units[0].text
    assert result.units[0].locator == "page 1"


def test_blank_pdf_is_reported_as_unusable(tmp_path):
    path = tmp_path / "FICTIF_scan_vide.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with path.open("wb") as handle:
        writer.write(handle)

    result = extract_pdf(path)

    assert not result.usable
    assert any("OCR" in issue.message for issue in result.issues)
    assert any(issue.level == "error" for issue in result.issues)


def test_extracts_docx_paragraphs_and_table_without_fake_page(tmp_path):
    path = tmp_path / "FICTIF_conditions.docx"
    document = Document()
    document.add_heading("Candidature fictive", level=1)
    document.add_paragraph("Condition fictive : être inscrit en quatrième année.")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Destination"
    table.cell(0, 1).text = "Langue"
    table.cell(1, 0).text = "Université imaginaire"
    table.cell(1, 1).text = "B2 fictif"
    document.save(path)

    result = extract_docx(path)

    assert result.usable
    assert any(unit.locator_type == "paragraph" for unit in result.units)
    assert any(unit.locator == "tableau 1" for unit in result.units)
    assert all("page" not in unit.locator for unit in result.units)
    assert "Université imaginaire" in "\n".join(unit.text for unit in result.units)


def test_extracts_pptx_slide_and_table(tmp_path):
    path = tmp_path / "FICTIF_presentation.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[5])
    slide.shapes.title.text = "Calendrier fictif"
    textbox = slide.shapes.add_textbox(Inches(1), Inches(1.5), Inches(5), Inches(1))
    textbox.text = "Dépôt fictif en février"
    table = slide.shapes.add_table(1, 2, Inches(1), Inches(3), Inches(5), Inches(1)).table
    table.cell(0, 0).text = "Étape"
    table.cell(0, 1).text = "Date fictive"
    presentation.save(path)

    result = extract_pptx(path)

    assert result.usable
    assert result.units[0].locator == "diapositive 1"
    assert "Dépôt fictif" in result.units[0].text
    assert "Étape | Date fictive" in result.units[0].text
