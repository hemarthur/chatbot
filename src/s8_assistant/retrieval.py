from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter

from .config import AppSettings
from .models import SearchResult
from .ollama_client import OllamaClient

TOKEN_PATTERN = re.compile(r"[\wÀ-ÿ-]+", re.UNICODE)
STOPWORDS = {
    "a", "au", "aux", "avec", "ce", "ces", "dans", "de", "des", "du", "elle",
    "en", "et", "est", "il", "je", "la", "le", "les", "mais", "ou", "par",
    "pas", "pour", "que", "qui", "se", "sur", "un", "une", "y",
}


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def terms(text: str) -> list[str]:
    return [
        token
        for token in TOKEN_PATTERN.findall(_normalize(text))
        if token not in STOPWORDS and len(token) > 1
    ]


def lexical_score(query: str, document: str) -> float:
    query_terms = Counter(terms(query))
    document_terms = Counter(terms(document))
    if not query_terms or not document_terms:
        return 0.0
    matched = sum(min(count, document_terms.get(token, 0)) for token, count in query_terms.items())
    coverage = matched / sum(query_terms.values())
    exact_bonus = 0.0
    normalized_document = _normalize(document)
    for token in query_terms:
        if (token.isupper() or any(char.isdigit() for char in token)) and token in normalized_document:
            exact_bonus += 0.08
    phrase = " ".join(terms(query))
    if len(phrase) >= 5 and phrase in normalized_document:
        exact_bonus += 0.15
    return min(1.0, coverage + exact_bonus)


def build_where(filters: dict[str, str] | None) -> dict | None:
    active = [{key: value} for key, value in (filters or {}).items() if value]
    if not active:
        return None
    return active[0] if len(active) == 1 else {"$and": active}


class Retriever:
    def __init__(self, settings: AppSettings, ollama: OllamaClient, collection):
        self.settings = settings
        self.ollama = ollama
        self.collection = collection

    def search(
        self, question: str, filters: dict[str, str] | None = None
    ) -> list[SearchResult]:
        count = self.collection.count()
        if count == 0:
            return []
        where = build_where(filters)
        candidates = min(self.settings.index.retrieval_candidates, count)
        embedding = self.ollama.embed([question])[0]
        query_args = {
            "query_embeddings": [embedding],
            "n_results": candidates,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            query_args["where"] = where
        semantic = self.collection.query(**query_args)
        merged: dict[str, SearchResult] = {}
        for passage_id, text, metadata, distance in zip(
            semantic.get("ids", [[]])[0],
            semantic.get("documents", [[]])[0],
            semantic.get("metadatas", [[]])[0],
            semantic.get("distances", [[]])[0],
        ):
            sem_score = 1.0 / (1.0 + max(float(distance), 0.0))
            lex_score = lexical_score(question, text)
            merged[passage_id] = SearchResult(
                passage_id,
                text,
                metadata,
                score=0.72 * sem_score + 0.28 * lex_score,
                semantic_distance=float(distance),
            )

        get_args = {"include": ["documents", "metadatas"]}
        if where:
            get_args["where"] = where
        lexical = self.collection.get(**get_args)
        lexical_ranked = sorted(
            zip(lexical.get("ids", []), lexical.get("documents", []), lexical.get("metadatas", [])),
            key=lambda item: lexical_score(question, item[1]),
            reverse=True,
        )[:candidates]
        for passage_id, text, metadata in lexical_ranked:
            lex_score = lexical_score(question, text)
            if lex_score <= 0:
                continue
            if passage_id in merged:
                item = merged[passage_id]
                sem_score = 1.0 / (1.0 + max(item.semantic_distance or 0.0, 0.0))
                item.score = 0.72 * sem_score + 0.28 * lex_score
            else:
                merged[passage_id] = SearchResult(
                    passage_id, text, metadata, score=0.28 * lex_score
                )

        accepted = [
            item
            for item in merged.values()
            if item.score >= self.settings.index.min_hybrid_score
            and (
                item.semantic_distance is None
                or item.semantic_distance <= self.settings.index.max_semantic_distance
                or lexical_score(question, item.text) >= 0.5
            )
        ]
        accepted.sort(key=lambda item: (-item.score, item.passage_id))
        return accepted[: self.settings.index.top_k]
