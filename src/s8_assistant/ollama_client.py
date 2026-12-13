from __future__ import annotations

from typing import Iterable

import requests

from .config import OllamaSettings, validate_local_ollama_url


class OllamaError(RuntimeError):
    pass


class OllamaUnavailable(OllamaError):
    pass


class OllamaModelMissing(OllamaError):
    pass


class OllamaClient:
    """Minimal client that can only contact a loopback Ollama server."""

    def __init__(self, settings: OllamaSettings):
        self.settings = settings
        self.base_url = validate_local_ollama_url(settings.base_url)
        self.session = requests.Session()
        self.session.trust_env = False  # never route local document traffic through a proxy

    def _request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        try:
            response = self.session.request(
                method,
                f"{self.base_url}{endpoint}",
                timeout=self.settings.timeout_seconds,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise OllamaUnavailable(
                f"Ollama est indisponible sur {self.base_url}. Démarrez-le avec `ollama serve`."
            ) from exc
        if response.status_code == 404 and endpoint != "/api/tags":
            detail = response.text.strip()
            raise OllamaModelMissing(detail or "Modèle Ollama introuvable.")
        try:
            response.raise_for_status()
        except requests.RequestException as exc:
            raise OllamaError(f"Erreur Ollama ({response.status_code}) : {response.text}") from exc
        return response

    def models(self) -> set[str]:
        payload = self._request("GET", "/api/tags").json()
        return {model.get("name", "") for model in payload.get("models", [])}

    def check_required_models(self) -> list[str]:
        available = self.models()
        missing = []
        for required in (self.settings.chat_model, self.settings.embedding_model):
            base = required.removesuffix(":latest")
            if required not in available and base not in available:
                missing.append(required)
        return missing

    def embed(self, texts: Iterable[str], model: str | None = None) -> list[list[float]]:
        inputs = list(texts)
        if not inputs:
            return []
        chosen_model = model or self.settings.embedding_model
        response = self._request(
            "POST", "/api/embed", json={"model": chosen_model, "input": inputs}
        )
        embeddings = response.json().get("embeddings", [])
        if len(embeddings) != len(inputs):
            raise OllamaError(
                f"Ollama a renvoyé {len(embeddings)} embeddings pour {len(inputs)} textes."
            )
        return embeddings

    def chat(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.settings.chat_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.settings.temperature},
        }
        response = self._request("POST", "/api/chat", json=payload).json()
        content = response.get("message", {}).get("content", "").strip()
        if not content:
            raise OllamaError("Ollama a renvoyé une réponse vide.")
        return content
