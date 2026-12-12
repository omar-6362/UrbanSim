"""Small Qt WebChannel surface for validated feature lookup and search."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal, Slot

from urbansim_app.feature_repository import GeoFeatureRepository


class GeoFeatureBridge(QObject):
    """Expose only feature inspection, bounded search and selection clearing."""

    feature_inspected = Signal(object)
    selection_cleared = Signal()

    def __init__(self, repository: GeoFeatureRepository, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repository = repository

    @Slot(str, str, result=bool)
    def inspectFeature(self, layer: str, feature_id: str) -> bool:  # noqa: N802 - WebChannel API name.
        """Validate a layer/ID pair and send one Python-owned record to Qt."""
        record = self._repository.inspect(layer, feature_id)
        if record is None:
            self.selection_cleared.emit()
            return False
        payload = {key: value for key, value in record.items() if key != "search_terms"}
        self.feature_inspected.emit(payload)
        return True

    @Slot(str, result="QVariantList")
    def searchFeatures(self, query: str) -> list[dict[str, Any]]:  # noqa: N802 - WebChannel API name.
        """Return a bounded list of navigation hits, never source geometries."""
        return self._repository.search(query, limit=10)

    @Slot(result=bool)
    def clearSelection(self) -> bool:  # noqa: N802 - WebChannel API name.
        self.selection_cleared.emit()
        return True
