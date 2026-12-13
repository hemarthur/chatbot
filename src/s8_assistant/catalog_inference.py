from __future__ import annotations

import re
import unicodedata


def _normalized(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def infer_catalog_metadata(relative_path: str) -> dict[str, str | None]:
    """Infer only metadata explicitly supported by a filename or directory name."""
    name = _normalized(relative_path.replace("\\", "/"))
    metadata: dict[str, str | None] = {
        "year": None,
        "curriculum": None,
        "document_type": None,
        "status": None,
    }

    year_match = re.search(r"(?<!\d)(20\d{2})[-_ ](20\d{2})(?!\d)", name)
    if year_match:
        metadata["year"] = f"{year_match.group(1)}-{year_match.group(2)}"

    if any(term in name for term in ("s8ip", "professionnel", "stage")):
        metadata["curriculum"] = "S8 international professionnel"
    elif any(
        term in name
        for term in ("academique", "learning agreement", "ects equivalent")
    ):
        metadata["curriculum"] = "S8 international académique"

    if "rapport" in name and ("sejour" in name or "séjour" in name):
        metadata["document_type"] = "rapport de séjour"
        metadata["status"] = "témoignage non normatif"
    elif "presentation" in name:
        metadata["document_type"] = "présentation"
    elif "formulaire" in name:
        metadata["document_type"] = "formulaire"
    elif "contrat" in name and "objectif" in name:
        metadata["document_type"] = "contrat d’objectifs"
    elif "mission" in name:
        metadata["document_type"] = "fiche mission"
    elif "learning agreement" in name:
        metadata["document_type"] = "procédure Learning Agreement"
    elif "bourse" in name:
        metadata["document_type"] = "information sur les bourses"
    elif "ects" in name:
        metadata["document_type"] = "équivalences ECTS"

    return metadata


def apply_inferred_metadata(catalog, path_prefix: str = "") -> int:
    """Fill blank catalog fields without replacing user-entered metadata."""
    updated = 0
    for relative_path, entry in catalog.data.items():
        if path_prefix and not relative_path.startswith(path_prefix):
            continue
        inferred = infer_catalog_metadata(relative_path)
        changed = False
        for field, value in inferred.items():
            if value and not entry.get(field):
                entry[field] = value
                changed = True
        if changed:
            updated += 1
    if updated:
        catalog.save()
    return updated
