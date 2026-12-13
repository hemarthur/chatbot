from s8_assistant.retrieval import lexical_score, terms


def test_exact_s8_and_university_name_improve_lexical_score():
    relevant = (
        "Au S8 académique, une candidature fictive à l'Université McGill "
        "exige un justificatif de langue."
    )
    irrelevant = "Ce document fictif présente le menu de la cafétéria."
    question = "Quelles exigences pour le S8 à McGill ?"

    assert "s8" in terms(question)
    assert lexical_score(question, relevant) > lexical_score(question, irrelevant)
