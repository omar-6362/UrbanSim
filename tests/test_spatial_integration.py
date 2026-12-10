from uuid import uuid4

import pytest

pytest.importorskip("geopandas")
pytest.importorskip("networkx")
pytest.importorskip("pyogrio")
pytest.importorskip("shapely")
from shapely.geometry import Point

from urbansim.geography import EntityLocationReference, load_south_study_area


def test_eight_ward_south_spatial_layers_load_with_stable_associations():
    data = load_south_study_area()

    assert sorted(data.wards["ward_id"].astype(int).tolist()) == [1, 2, 3, 4, 5, 6, 46, 47]
    assert len(data.roads) == 1906
    assert len(data.buildings) == 26615
    assert len(data.osm_landuse) == 349
    assert set(data.ward_indicators) == {1, 2, 3, 4, 5, 6, 46, 47}
    assert data.road_graph.number_of_edges() == 6340
    assert data.routing_graph.number_of_edges() == 12181

    for frame in (data.wards, data.roads, data.buildings, data.osm_landuse):
        assert frame["spatial_id"].is_unique
    assert data.buildings["ward_id"].notna().all()
    assert all(isinstance(ids, tuple) for ids in data.roads["ward_ids"])
    assert all(isinstance(ids, tuple) for ids in data.osm_landuse["ward_ids"])
    assert all(isinstance(attrs["ward_ids"], tuple) for _, attrs in data.road_graph.nodes(data=True))


def test_spatial_queries_and_entity_location_registry():
    data = load_south_study_area()
    ward_geometry = data.wards.loc[data.wards["ward_id"] == 1].geometry.iloc[0]
    point = ward_geometry.representative_point()

    assert data.find_ward(point)["ward_id"] == 1
    buildings = data.buildings_in_ward(1)
    assert len(buildings) == data.indicators_for_ward(1)["building_count_representative_point"]
    assert data.indicators_for_ward(1)["ward_name"]
    nearest = data.nearby_road_nodes(point, radius_m=1000, limit=5)
    assert nearest
    assert nearest == sorted(nearest, key=lambda item: (item["distance_m"], item["node_id"]))

    building_id = str(buildings.iloc[0]["spatial_id"])
    node_id = nearest[0]["node_id"]
    entity_id = uuid4()
    reference = EntityLocationReference(entity_id, 1, building_id, node_id)
    data.associate_entity_location(reference)
    assert data.location_for_entity(entity_id) == reference

