from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ExtractionIssue:
    level: str
    message: str
    locator: str | None = None


@dataclass(slots=True)
class ExtractedUnit:
    text: str
    locator_type: str
    locator: str
    title: str | None = None
    unit_type: str = "text"


@dataclass(slots=True)
class ExtractionResult:
    path: Path
    units: list[ExtractedUnit] = field(default_factory=list)
    issues: list[ExtractionIssue] = field(default_factory=list)
    document_metadata: dict[str, str] = field(default_factory=dict)

    @property
    def usable(self) -> bool:
        return any(unit.text.strip() for unit in self.units)


@dataclass(slots=True)
class Passage:
    id: str
    document_id: str
    text: str
    metadata: dict[str, Any]


@dataclass(slots=True)
class SearchResult:
    passage_id: str
    text: str
    metadata: dict[str, Any]
    score: float
    semantic_distance: float | None = None

    @property
    def reference(self) -> str:
        name = self.metadata.get("source_name", "Document inconnu")
        locator = self.metadata.get("locator", "")
        return f"{name} — {locator}" if locator else str(name)


@dataclass(slots=True)
class Answer:
    text: str
    sources: list[SearchResult]
    retrieved: list[SearchResult]
    warning: str | None = None


def json_ready(value: Any) -> Any:
    """Convert dataclasses and paths to JSON-compatible values."""
    if hasattr(value, "__dataclass_fields__"):
        return {key: json_ready(item) for key, item in asdict(value).items()}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value

