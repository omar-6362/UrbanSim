from uuid import uuid4

import pytest

pytest.importorskip("geopandas")
pytest.importorskip("networkx")
pytest.importorskip("pyogrio")
pytest.importorskip("shapely")
from shapely.geometry import Point

from urbansim.economy import EconomyConfig, initialize_economy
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


def test_target_population_has_no_implicit_spatial_assignments():
    state = initialize_economy(EconomyConfig(
        population=10_000, firm_count=500, positions_per_firm=20, months=24, seed=2026,
    )).state
    spatial = load_south_study_area()
    for entities in (state.individuals, state.households, state.firms):
        assert entities
        assert all(spatial.location_for_entity(identifier) is None for identifier in entities)




def test_initialized_entity_locations_are_explicit_and_preserve_economic_state():
    config = EconomyConfig(seed=17)
    first = initialize_economy(config)
    repeated = initialize_economy(config)
    assert set(first.state.individuals) == set(repeated.state.individuals)
    assert set(first.state.households) == set(repeated.state.households)

    individual_id = sorted(first.state.individuals, key=str)[0]
    household_id = sorted(first.state.households, key=str)[0]
    initialized_ids = set(first.state.individuals) | set(first.state.households)
    spatial = load_south_study_area()
    explicit_test_building_id = str(spatial.buildings_in_ward(1).iloc[0]["spatial_id"])
    references = (
        EntityLocationReference(individual_id, 1, building_id=explicit_test_building_id),
        EntityLocationReference(household_id, 2),
    )

    individuals_before = dict(first.state.individuals)
    households_before = dict(first.state.households)
    memberships_before = dict(first.state.memberships)
    posted_before = first.ledger.posted_transactions
    balances_before = dict(first.ledger.balances_paise())
    rng_states_before = dict(first.rng_states)

    spatial.associate_initialized_entity_locations(initialized_ids, references)
    spatial.associate_initialized_entity_locations(initialized_ids, references)

    assert all(spatial.location_for_entity(reference.entity_id) == reference for reference in references)
    assert first.state.individuals == individuals_before
    assert first.state.households == households_before
    assert first.state.memberships == memberships_before
    assert first.ledger.posted_transactions == posted_before
    assert dict(first.ledger.balances_paise()) == balances_before
    assert dict(first.rng_states) == rng_states_before
    first.ledger.assert_invariants()


def test_initialized_entity_location_batch_rejects_unknown_ids_without_partial_updates():
    initial = initialize_economy(EconomyConfig(seed=23))
    spatial = load_south_study_area()
    known_id = next(iter(initial.state.individuals))
    unknown_id = uuid4()
    initialized_ids = set(initial.state.individuals) | set(initial.state.households)
    valid_reference = EntityLocationReference(known_id, 1)
    unknown_entity_reference = EntityLocationReference(unknown_id, 2)

    with pytest.raises(ValueError, match="not present in initialized entities"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (valid_reference, unknown_entity_reference),
        )
    assert spatial.location_for_entity(known_id) is None
    assert spatial.location_for_entity(unknown_id) is None


def test_initialized_entity_location_batch_validates_ward_and_building_references():
    initial = initialize_economy(EconomyConfig(seed=29))
    spatial = load_south_study_area()
    entity_id = next(iter(initial.state.individuals))
    initialized_ids = set(initial.state.individuals) | set(initial.state.households)
    ward_one_building = str(spatial.buildings_in_ward(1).iloc[0]["spatial_id"])

    with pytest.raises(KeyError, match="Unknown study-area ward"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (EntityLocationReference(entity_id, 999),),
        )
    with pytest.raises(ValueError, match="associated with ward_id"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (EntityLocationReference(entity_id, 2, building_id=ward_one_building),),
        )
    with pytest.raises(ValueError, match="not present in the road graph"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (EntityLocationReference(entity_id, 1, road_node_id="unknown-node"),),
        )
    assert spatial.location_for_entity(entity_id) is None



def test_initialized_entity_location_batch_rejects_duplicate_references_atomically():
    initial = initialize_economy(EconomyConfig(seed=31))
    spatial = load_south_study_area()
    entity_id = next(iter(initial.state.individuals))
    initialized_ids = set(initial.state.individuals) | set(initial.state.households)

    with pytest.raises(ValueError, match="only once"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (EntityLocationReference(entity_id, 1), EntityLocationReference(entity_id, 2)),
        )
    with pytest.raises(TypeError, match="entity_id must be a UUID"):
        spatial.associate_initialized_entity_locations(
            initialized_ids,
            (EntityLocationReference("malformed-uuid", 1),),
        )
    assert spatial.location_for_entity(entity_id) is None


def test_initialized_entity_location_batch_rejects_conflicting_reassignment():
    initial = initialize_economy(EconomyConfig(seed=37))
    spatial = load_south_study_area()
    entity_id = next(iter(initial.state.individuals))
    initialized_ids = set(initial.state.individuals) | set(initial.state.households)
    original = EntityLocationReference(entity_id, 1)
    conflicting = EntityLocationReference(entity_id, 2)
    another_entity_id = sorted(set(initial.state.individuals) - {entity_id}, key=str)[0]
    pending = EntityLocationReference(another_entity_id, 3)

    spatial.associate_initialized_entity_locations(initialized_ids, (original,))
    with pytest.raises(ValueError, match="different location reference"):
        spatial.associate_initialized_entity_locations(initialized_ids, (pending, conflicting))

    assert spatial.location_for_entity(entity_id) == original
    assert spatial.location_for_entity(another_entity_id) is None
