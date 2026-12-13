from urbansim_app.map_data import schematic_height_metres


def test_schematic_heights_are_fixed_by_id_not_processing_order():
    expected = {
        "open_building:215": 10,
        "open_building:216": 12,
        "open_building:217": 4,
    }
    assert {identifier: schematic_height_metres(identifier) for identifier in expected} == expected
    assert {identifier: schematic_height_metres(identifier) for identifier in reversed(expected)} == expected
