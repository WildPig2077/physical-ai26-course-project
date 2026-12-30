"""Only a named, single clearance refusal can attempt the original fallback."""

import numpy as np
import pytest

from scripts.diagnostics.house_righting import grasp_dwell as gd


def refused():
    pose = dict(
        red=dict(xy_m=np.array([0.0, 0.0]), yaw_deg=0.0),
        green=dict(xy_m=np.array([0.04, 0.06]), yaw_deg=90.0),
    )
    return (
        pose,
        None,
        dict(
            ok=False, violations=["approach_bridge_gap"], selected_yaw_deg=[0.0, 90.0]
        ),
        dict(narrow=False, open_gap_mm=-2.0),
    )


@pytest.mark.parametrize(
    "failure",
    [
        "disabled",
        "no_pose",
        "other",
        "mixed",
        "no_gap",
        "nonfinite",
        "no_wrist",
        "no_open",
    ],
)
def test_unrelated_failures_stay_terminal(monkeypatch, failure):
    prior = refused()
    if failure == "no_pose":
        prior[0]["red"] = None
    if failure == "other":
        prior[2]["violations"] = ["joint_limit_or_saturation"]
    if failure == "mixed":
        prior[2]["violations"].append("joint_target_rate")
    if failure == "no_gap":
        prior[3].pop("open_gap_mm")
    if failure == "nonfinite":
        prior[3]["open_gap_mm"] = float("nan")
    if failure == "no_wrist":
        prior[2].pop("selected_yaw_deg")
    if failure == "no_open":
        prior[3]["open_gap_mm"] = 5.0
    monkeypatch.setattr(gd, "_original", lambda *a: prior)
    monkeypatch.setattr(
        gd.base.planner, "plan", lambda *a: pytest.fail("unexpected alternative")
    )
    assert gd.plan(None, None, None, None, 0.0, refine=failure != "disabled") is prior


@pytest.mark.parametrize(
    "hazard", ["bridge", "roof", "table", "branch", "rejected", "none"]
)
def test_original_full_sweep_and_first_safe_selection(monkeypatch, hazard):
    prior = refused()
    monkeypatch.setattr(gd, "_original", lambda *a: prior)
    seen, checks = [], []

    def propose(model, q, red, green, gr, gg):
        seen.append(round(float(red[0]) * 1000))
        cmd = np.ones((775, 8), np.float32)
        cmd[215:640, 7] = -1
        return cmd, dict(
            ok=hazard != "rejected",
            selected_yaw_deg=([180.0, 270.0] if hazard == "branch" else [gr, gg]),
        )

    def sweep(q, cmd, pose, gr):
        checks.append(cmd.copy())
        return [
            5.499 if hazard == "bridge" else 5.5,
            4.999 if hazard == "roof" else 5.0,
            4.999 if hazard == "table" else 5.0,
        ]

    monkeypatch.setattr(gd.base.planner, "plan", propose)
    monkeypatch.setattr(gd, "sweep", sweep)
    result = gd.plan(None, None, None, None, 0.0, refine=True)
    if hazard == "none":
        assert seen == [-2] and len(checks) == 1 and result[3]["ridge_shift_mm"] == -2
        assert result[3]["narrow"] is False and result[3]["switches"] == 2
    else:
        assert result is prior and set(seen) == set(range(-18, 19, 2)) - {0}
        assert len(checks) == (0 if hazard in ("branch", "rejected") else 64)
