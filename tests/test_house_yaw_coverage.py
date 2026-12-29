"""Independent boundary and public-table checks. No private trajectories needed."""
from pathlib import Path

import pytest
from scripts.diagnostics import house_yaw_coverage as c


def pose(red, green):
    return c.features(3.30, .80, 3.40, .84, red, green)


def test_period_sign_and_exact_ties():
    assert pose(179, 1)["turn_deg"] == 2
    assert pose(1, 179)["turn_deg"] == -2
    assert pose(180, 0) == pose(0, 180) == pose(0, 0)
    for pair in ((0, 90), (90, 0)):
        f = pose(*pair)
        assert f["turn_deg"] == -90 and f["turn_bin"] == 0
    assert pose(0, 30)["green_bin"] == 1 and pose(0, 30)["turn_bin"] == 4
    assert pose(0, 0)["side"] == "left"
    with pytest.raises(ValueError):
        pose(float("nan"), 30)


def test_position_bounds_and_no_clipping():
    assert c.cell(3.22, .78, c.ABS) == 0
    assert c.cell(3.29, .86, c.ABS) == 5
    assert c.cell(3.50, .94, c.ABS) == 7
    assert c.cell(3.50001, .94, c.ABS) == -1
    assert c.cell(-.28, -.16, c.REL) == 0
    assert c.cell(0., 0., c.REL) == 6
    assert c.cell(-.281, 0., c.REL) == -1


def test_derived_values_on_decimal_and_periodic_boundaries():
    f = c.features(3.36, .78, 3.22, .78, 0, 0)
    assert f["dx_m"] == .14 and f["rel_xy"] == 7
    assert pose(-1e-15, 0)["red_bin"] == 0
    assert pose(0, 89.99999999999999)["turn_bin"] == 5
    assert pose(0, 90.00000000000001)["turn_bin"] == 0
    assert pose(79, 19)["turn_bin"] == 1
    assert pose(79, 49)["turn_bin"] == 2


def test_full_marginals_can_hide_missing_turns():
    together = [pose(i, i) for i in range(0, 180, 30)]
    assert {r["red_bin"] for r in together} == {r["green_bin"] for r in together} == set(range(6))
    assert {r["turn_bin"] for r in together} == {3}


def test_published_counts_and_duplicate_rejection():
    table = Path(__file__).resolve().parents[1] / "docs/advanced-level/evidence/xy-yaw-d-coverage.csv"
    rows = c.read_csv(table)
    stats = c.summary(rows)
    assert stats["replay_left"] == 0
    assert stats["D_by_side"]["left"] == dict(n=20, gt=19, rgb=20, contour=19)
    assert stats["D_by_side"]["right"] == dict(n=28, gt=25, rgb=27, contour=24)
    assert stats["D_joint_nonempty"] == {"red_xy*red_bin": 31, "green_xy*green_bin": 32,
                                        "red_bin*green_bin": 26, "rel_xy*turn_bin": 27}
    assert all(bins == [1]*12 for bins in stats["D_signed_15_deg_by_seed"].values())
    with pytest.raises(ValueError, match="duplicate"):
        c.summary(rows[:-1] + [rows[-2]])
    with pytest.raises(ValueError, match="missing outcome"):
        c.summary(rows[:-1] + [dict(rows[-1], rgb_success="")])
