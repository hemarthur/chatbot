from s8_assistant.catalog_inference import (
    apply_inferred_metadata,
    infer_catalog_metadata,
)


def test_infers_explicit_academic_metadata_only():
    metadata = infer_catalog_metadata(
        "ECTS équivalents pour S8 international académique hors UE 2024-2025.pdf"
    )
    assert metadata["year"] == "2024-2025"
    assert metadata["curriculum"] == "S8 international académique"
    assert metadata["document_type"] == "équivalences ECTS"


def test_marks_stay_report_as_non_normative_without_inventing_year():
    metadata = infer_catalog_metadata(
        "Rapport_de_sejour_P2020/Rapport_sejours_P2020_Exemple.pdf"
    )
    assert metadata["year"] is None
    assert metadata["document_type"] == "rapport de séjour"
    assert metadata["status"] == "témoignage non normatif"


def test_distinguishes_professional_documents():
    metadata = infer_catalog_metadata(
        "Formulaire_Candidature_S8IP_2025-2026.docx"
    )
    assert metadata["year"] == "2025-2026"
    assert metadata["curriculum"] == "S8 international professionnel"
    assert metadata["document_type"] == "formulaire"


def test_applies_inference_without_overwriting_user_metadata():
    class FakeCatalog:
        def __init__(self):
            self.data = {
                "ChatBot/Formulaire_Candidature_S8IP_2025-2026.docx": {
                    "year": "campagne personnalisée",
                    "curriculum": None,
                    "document_type": None,
                    "status": None,
                }
            }
            self.saved = False

        def save(self):
            self.saved = True

    catalog = FakeCatalog()
    assert apply_inferred_metadata(catalog, "ChatBot/") == 1
    entry = next(iter(catalog.data.values()))
    assert entry["year"] == "campagne personnalisée"
    assert entry["curriculum"] == "S8 international professionnel"
    assert catalog.saved
