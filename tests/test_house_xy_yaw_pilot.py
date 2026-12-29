"""Standalone geometric candidates only. No existing split is loaded."""
import math
from collections import Counter

import pytest

from scripts.advanced.house_xy_yaw_pilot import generate, relative_yaw


@pytest.mark.parametrize("seed", [0, 9317, 2147483647])
def test_paired_geometry(seed):
    pilot = generate(seed)
    assert pilot == generate(seed) and pilot != generate(seed + 1)
    assert "cases" not in pilot and pilot["scope"].startswith("geometry_only")
    families = pilot["families"]
    assert len(families) == len({f["family_id"] for f in families}) == 12
    assert len({f["family_seed"] for f in families}) == 12
    signed, magnitude = [], []
    for family in families:
        red, green = family["red_center_xy_m"], family["green_center_xy_m"]
        assert math.dist(red, green) >= .09
        assert all(3.22 <= x <= 3.50 and .78 <= y <= .94 for x, y in (red, green))
        variants = family["variants"]
        assert [v["variant"] for v in variants] == list("ABCD")
        d = variants[-1]
        r, g = d["red_yaw_deg"], d["green_yaw_deg"]
        assert 0 <= r < 180 and 0 <= g < 180
        assert [(v["red_yaw_deg"], v["green_yaw_deg"]) for v in variants] == [(0, 0), (r, 0), (0, g), (r, g)]
        for v in variants:
            assert v["signed_turn_deg"] == pytest.approx(relative_yaw(v["red_yaw_deg"], v["green_yaw_deg"]))
            assert v["shortest_turn_deg"] == abs(v["signed_turn_deg"])
        signed.append(int((d["signed_turn_deg"] + 90) // 30))
        magnitude.append(int(d["shortest_turn_deg"] // 15))
    assert Counter(signed) == Counter(magnitude) == {i: 2 for i in range(6)}


def test_undirected_axes_wrap_and_tie():
    assert [relative_yaw(*p) for p in [(179, 1), (1, 179), (0, 180), (0, 90)]] == [2, -2, 0, -90]
