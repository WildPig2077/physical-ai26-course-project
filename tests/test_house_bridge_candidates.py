"""Exercise the complete offline enumeration without running a robot."""
import csv
from pathlib import Path

import numpy as np
import pytest

from scripts.analysis import house_bridge_candidates as report


def ordered(monkeypatch, sweep, *, planned=True, wrist=True):
    pose = dict(red=dict(xy_m=[0., 0.], yaw_deg=0.), green=dict(xy_m=[.1, 0.], yaw_deg=0.))
    cmd = np.ones((775, 8), np.float32)
    cmd[215:640, 7] = -1.
    mock = (cmd, dict(ok=planned, selected_yaw_deg=[0., 0. if wrist else 90.]))
    monkeypatch.setattr(report.gd.base.planner, "plan", lambda *a: mock)
    monkeypatch.setattr(report.gd, "sweep", lambda *a: sweep)
    return list(report.candidates(None, None, pose, [0., 0.]))


def test_enumerate_after_first_feasible_and_match_order(monkeypatch):
    rows = ordered(monkeypatch, (5.5, 5., 5.))
    assert len(rows) == sum(row["eligible"] for row in rows) == 64
    keys = [(row["shift_mm"], row["begin"], row["dwell"]) for row in rows]
    assert len(set(keys)) == 64
    assert keys[0] == (-2., 215, 0)
    assert keys[56] == (-18., 205, 3)
    assert [i for i, row in enumerate(rows) if row["first_eligible"]] == [0]


@pytest.mark.parametrize("gaps", [(5.499, 5., 5.), (5.5, 4.999, 5.), (5.5, 5., 4.999)])
def test_all_original_clearances_required(monkeypatch, gaps):
    rows = ordered(monkeypatch, gaps)
    assert not any(r["eligible"] or r["first_eligible"] for r in rows)


@pytest.mark.parametrize("flag", ["planned", "wrist"])
def test_infeasible_plan_leaves_gaps_unmeasured(monkeypatch, flag):
    rows = ordered(monkeypatch, None, **{flag: False})
    assert all(not r["eligible"] and r["bridge_mm"] is None for r in rows)


def test_archived_inventory():
    path = Path(__file__).resolve().parents[1]/"docs/advanced-level/evidence/approach-candidates.csv"
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 128
    for seed, index, count in [("9323", "62", 4), ("9322", "70", 0)]:
        batch = [r for r in rows if (r["pilot_seed"], r["index"]) == (seed, index)]
        assert [int(r["candidate"]) for r in batch] == list(range(1, 65))
        valid = [r for r in batch if int(r["eligible"])]
        assert len(valid) == count
        assert [r for r in batch if int(r["first_eligible"])] == valid[:1]
        if count:
            assert valid[0]["candidate"] == "57"
        else:
            assert max(float(r["bridge_mm"]) for r in batch if r["bridge_mm"]) == pytest.approx(4.190597, abs=1e-5)
