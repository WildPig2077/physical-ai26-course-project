"""Synthetic CPU checks for command clocks and contact-centre measurements."""
from pathlib import Path

import numpy as np
import pytest

from scripts.diagnostics import house_fixed_replay_audit as audit


def test_launcher_provenance_rejects_changes_to_either_version(tmp_path):
    launcher = tmp_path / "house_fixed_replay.py"
    source = Path(audit.experiment.__file__).read_bytes().replace(b"\r\n", b"\n")
    original = source.replace(b"import argparse\n", b"import argparse\nimport json\n", 1)
    assert audit.run.evidence.sha256(original) == audit._ARCHIVED_LAUNCHER
    launcher.write_bytes(source)
    for digest in (audit._ARCHIVED_LAUNCHER, audit._CLEAN_LAUNCHER):
        audit.verify_source(launcher, digest)
    with pytest.raises(ValueError):
        audit.verify_source(launcher, "0" * 64)
    launcher.write_bytes(source + b"# changed\n")
    for digest in (audit._ARCHIVED_LAUNCHER, audit._CLEAN_LAUNCHER):
        with pytest.raises(ValueError):
            audit.verify_source(launcher, digest)


def test_force_centre_ignores_order_and_zero_impulse_points():
    a = np.asarray([[1, 0, 0, 0, 0, 0, 1, 0], [3, .004, 0, 0, 0, 0, 1, 0],
                    [0, 9, 9, 9, 0, 0, 1, 0]], float)
    for order in ([0, 1, 2], [2, 0, 1], [1, 2, 0]):
        np.testing.assert_allclose(audit.centre(a[order]), [.003, 0, 0])
    assert audit.centre(a[2:]) is None


def test_clock_distinguishes_alternation_from_command_end_samples():
    v = np.tile([.015, .006], 30)
    r = audit.phase(v, 2)
    assert r["physics_crossings"] == 59 and r["control_crossings"] == 0
    assert r["physics_speed_fail_ticks"] == 30 and r["control_speed_fail_ticks"] == 0
    assert r["physics_odd_mm_s"] == pytest.approx(15.)
    assert r["control_odd_mm_s"] == pytest.approx(6.)
    assert audit.phase(v[:30], 1)["control_crossings"] == 29


def contacts():
    points = np.tile([1., 0, 0, 0, 0, 0, 1., 0], (30, 1))
    points[::2, 1] = .004
    return dict(tick=np.arange(6, 36), point_count=np.ones(30, int), point_data=points,
                contacts=np.ones((30, 7)), red_com=np.ones((30, 13)), red_speed_m_s=np.ones(30))


def test_alternating_contact_lags_and_missing_data():
    t = contacts()
    samples, stats = audit.contact_rows(t, 60, 19, None)
    assert (stats["pairs_lag1"], stats["pairs_lag2"]) == (29, 28)
    assert stats["mean_centre_lag1_mm"] == pytest.approx(4.)
    assert stats["mean_centre_lag2_mm"] == 0
    assert samples[0]["centre_lag1_mm"] is None and samples[1]["centre_lag2_mm"] is None
    t["point_count"][5] = -1
    t["point_data"] = np.delete(t["point_data"], 5, axis=0)
    samples, stats = audit.contact_rows(t, 60, 19, "unavailable")
    assert stats["missing_ticks"] == 1 and stats["pairs_lag1"] == 27
    assert samples[5]["normal_sum_N"] is None and samples[6]["centre_lag1_mm"] is None


def test_reject_force_matrix_mismatch():
    t = contacts()
    t["contacts"][-1, 0] = 2.
    with pytest.raises(ValueError, match="load"):
        audit.contact_rows(t, 60, 23, None)
