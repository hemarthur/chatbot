import pytest

from s8_assistant.config import validate_local_ollama_url
from s8_assistant.generation import AnswerGenerator
from s8_assistant.models import SearchResult


class NoCallOllama:
    def chat(self, messages):
        raise AssertionError("Le modèle ne doit pas être appelé sans source.")


class CitingOllama:
    def chat(self, messages):
        return "La règle fictive est confirmée [S1]. Référence inventée [S9]."


def test_question_without_source_gets_explicit_refusal():
    answer = AnswerGenerator(NoCallOllama()).answer("Question sans réponse", [])
    assert "ne permettent pas de répondre" in answer.text
    assert answer.sources == []


def test_only_retrieved_citations_are_accepted():
    source = SearchResult(
        "passage-fictif",
        "Texte fictif",
        {"source_name": "FICTIF.pdf", "locator": "page 1"},
        0.9,
    )
    answer = AnswerGenerator(CitingOllama()).answer("Question", [source])
    assert answer.sources == [source]
    assert "[S9]" not in answer.text
    assert answer.warning is not None


@pytest.mark.parametrize(
    "url",
    ["https://ollama.example.org", "http://192.168.1.20:11434", "file:///tmp/ollama"],
)
def test_non_local_ollama_url_is_rejected(url):
    with pytest.raises(ValueError):
        validate_local_ollama_url(url)


def test_loopback_ollama_urls_are_allowed():
    assert validate_local_ollama_url("http://127.0.0.1:11434")
    assert validate_local_ollama_url("http://localhost:11434")
