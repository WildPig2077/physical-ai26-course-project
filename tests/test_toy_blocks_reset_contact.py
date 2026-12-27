"""Offline T018 checks for paired resets and the projected collision profile."""

import numpy as np
import pytest

from scripts.diagnostics.toy_blocks_reset_contact import cases, profile_gap, summarize


def test_pose_pair_and_sweep():
    seq = dict(cases(10, 120))
    assert seq["official"].shape == (11, 8)
    np.testing.assert_array_equal(np.flatnonzero(seq["candidate"][0] != seq["official"][0]), [1])
    np.testing.assert_allclose(seq["candidate"][0, :2], np.deg2rad([0., -35.]))
    sweep = seq["sweep"]
    assert len(sweep) == 141 and np.all(np.diff(sweep[:, 0]) >= 0)
    np.testing.assert_array_equal(sweep[:11], seq["left"])
    np.testing.assert_array_equal(sweep[-11:], seq["right"])
    assert np.all(sweep[:, 1:] == seq["candidate"][0, 1:])


def test_frame_intersection_between_vertices():
    edges = np.array([[0, 1]])
    pts = np.array([[3.3, .158, .74], [3.3, .158, .81]])
    surfaces = [.150, .160, .155]
    assert profile_gap(pts, edges, surfaces) == pytest.approx(-.002)
    pts[:, 1] += .003
    assert profile_gap(pts, edges, surfaces) == pytest.approx(.001)


def test_missing_wall_evidence_never_counts_as_clear():
    cam = dict(shape=[480, 640, 3], std=20.)
    records = [dict(case=f"{name}_{i}", initial={}, reset={}, front=cam, wrist=cam,
                    first_contact={"normal_y_N": 10.} if name == "official" else None)
               for i in range(2) for name, _ in cases(10, 120)]
    meta = dict(cases=records, initialized={}, steps=10, sweep_steps=120, links=["link3"],
                filter_counts=[3], status="pretest_only")
    summarize(meta)
    assert meta["positive_control_detected"] and meta["status"] == "pretest_only"
    records[0]["first_contact"] = None
    summarize(meta)
    assert not meta["positive_control_detected"] and meta["status"] == "incomplete"
