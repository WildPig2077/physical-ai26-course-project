"""Check that contact evidence retains the measured link and target identity."""

import pytest

from simulator.utils.toy_blocks_contacts import nonzero_contact_pairs


def test_contact_preserves_link_and_target_axis_order():
    targets = [("rear_wall", "/scene/wall"), ("storage_box", "/scene/box")]
    links = ["panda_link3", "panda_rightfinger"]
    forces = [[[0.0, 10.0, 0.0], [0.0, 0.0, 0.0]], [[0.0, 0.0, 0.0], [-1.0, 0.0, 2.0]]]
    assert nonzero_contact_pairs(forces, links, targets) == [
        {"link": "panda_link3", "target": targets[0], "force_N": forces[0][0]},
        {"link": "panda_rightfinger", "target": targets[1], "force_N": forces[1][1]},
    ]


def test_missing_target_vector_is_rejected():
    with pytest.raises(ValueError):
        nonzero_contact_pairs([[]], ["panda_link3"], [("rear_wall", "/scene/wall")])


def test_invalid_contact_force_is_rejected():
    with pytest.raises(ValueError, match="Non-finite contact force"):
        nonzero_contact_pairs(
            [[[float("nan"), 0.0, 0.0]]], ["panda_link3"], [("rear_wall", "/scene/wall")]
        )
