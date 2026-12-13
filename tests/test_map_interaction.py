"""M7.3 feature inspection stays bounded and source-backed."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("geopandas")
pytest.importorskip("pyproj")

from PySide6.QtWidgets import QApplication

from urbansim.geography import load_south_study_area
from urbansim_app.feature_bridge import GeoFeatureBridge
from urbansim_app.feature_repository import GeoFeatureRepository


@pytest.fixture(scope="module")
def repository():
    return GeoFeatureRepository(load_south_study_area())


def test_repository_inspects_all_four_layers_and_states_building_limits(repository):
    assert repository.feature_count == 28878
    ward = repository.inspect("wards", "ward:1")
    road_id = next(iter(repository._features["roads"]))
    road = repository.inspect("roads", road_id)
    landuse = next(iter(repository._features["landuse"]))
    building_id = next(iter(repository._features["buildings"]))
    building = repository.inspect("buildings", building_id)

    assert ward and any(item["label"] == "Area from boundary geometry" for item in ward["attributes"])
    assert road and any(item["label"] == "Mapped geometry length" for item in road["attributes"])
    assert repository.inspect("landuse", landuse)["source"].startswith("OpenStreetMap")
    assert building and "schematic heights" in building["limitations"].casefold()
    assert "measured height, floor count and occupancy are unavailable" in building["limitations"].casefold()
    assert "height" not in " ".join(item["label"].lower() for item in building["attributes"])


def test_search_is_capped_and_prioritizes_numeric_ward_id(repository):
    ward_hits = repository.search("1", limit=10)
    assert ward_hits[0]["layer"] == "wards"
    assert ward_hits[0]["label"].lower().startswith("ward 1")
    road_id = next(iter(repository._features["roads"]))
    numeric_road_id = road_id.rsplit(":", 1)[-1]
    assert repository.search(numeric_road_id)[0]["feature_id"] == road_id
    assert len(repository.search("road", limit=1000)) <= 20
    assert repository.search("x" * 101) == []
    assert repository.search("ward", limit="invalid") == []


def test_bridge_accepts_only_valid_layer_and_stable_id(repository):
    app = QApplication.instance() or QApplication([])
    del app
    bridge = GeoFeatureBridge(repository)
    inspected: list[dict] = []
    cleared: list[bool] = []
    bridge.feature_inspected.connect(inspected.append)
    bridge.selection_cleared.connect(lambda: cleared.append(True))

    assert bridge.inspectFeature("wards", "ward:1") is True
    assert inspected[-1]["feature_id"] == "ward:1"
    assert "search_terms" not in inspected[-1]
    assert bridge.inspectFeature("../../", "ward:1") is False
    assert bridge.inspectFeature("buildings", "missing") is False
    assert cleared == [True, True]
    assert len(bridge.searchFeatures("ward")) <= 10
    assert bridge.clearSelection() is True
    assert len(cleared) == 3
