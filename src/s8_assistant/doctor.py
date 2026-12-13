from __future__ import annotations

import platform
import sys

from .config import load_settings
from .ollama_client import OllamaClient, OllamaError


def main() -> int:
    settings = load_settings()
    print(f"Python : {sys.version.split()[0]} ({platform.platform()})")
    print(f"Documents : {settings.documents_dir}")
    print(f"Chroma : {settings.chroma_dir}")
    print(f"Ollama : {settings.ollama.base_url}")
    try:
        client = OllamaClient(settings.ollama)
        models = client.models()
        print("Modèles installés : " + (", ".join(sorted(models)) or "aucun"))
        missing = client.check_required_models()
        if missing:
            print("Modèles requis manquants : " + ", ".join(missing))
            return 2
        print("Prérequis Ollama : OK")
        return 0
    except OllamaError as exc:
        print(f"Prérequis Ollama : ÉCHEC — {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
