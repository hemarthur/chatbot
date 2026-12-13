"""Implémentation locale muette de l'interface de télémétrie Chroma."""

from chromadb.telemetry.product import ProductTelemetryClient, ProductTelemetryEvent
from overrides import override


class NoopProductTelemetry(ProductTelemetryClient):
    """Ignore tous les événements : aucun appel ni identifiant de télémétrie."""

    @override
    def capture(self, event: ProductTelemetryEvent) -> None:
        return None
