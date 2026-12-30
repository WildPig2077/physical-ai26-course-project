"""CPU checks for the independent fixed upright split and coverage accounting."""
from __future__ import annotations

from decimal import Decimal

import numpy as np
import pytest

from scripts.advanced import audit_house_visual_il as audit
from scripts.advanced import house_heldout_results as results


def split(path):
    cases, meta = audit.evidence.read_cases(path)
    return dict(meta, complete=True, episodes=cases, valid_cases=len(cases), scene_seed=meta["seed"],
                planned_ids=[c["case_id"] for c in cases], missing_cases=0, invalid_cases=0)


@pytest.mark.parametrize("path", [results.HELDOUT, audit.evaluation.DEV])
def test_only_complete_explicit_frozen_split(path):
    s = split(path)
    assert audit._check_split(s, path) == s["episodes"]
    other = results.HELDOUT if path == audit.evaluation.DEV else audit.evaluation.DEV
    with pytest.raises(ValueError, match="unrecognized frozen split"):
        audit._check_split(s, other)
    for bad in (dict(complete=False), dict(episodes=s["episodes"][:18]), dict(episodes=s["episodes"]*2),
                dict(episodes=s["episodes"][::-1]), dict(episodes=[s["episodes"][0]]*len(s["episodes"])),
                dict(planned_ids=s["planned_ids"][::-1]), dict(invalid_cases=1), dict(missing_cases=1),
                dict(seed=s["seed"]+1), dict(manifest_sha256=""), dict(split_count=0)):
        with pytest.raises(ValueError):
            audit._check_split(dict(s, **bad), path)


def test_boundaries_use_higher_cell_and_inclusive_outer_edge():
    assert results._cell(Decimal("3.2199"), (3.22, 3.5), 4) is None
    assert results._cell(Decimal("3.22"), (3.22, 3.5), 4) == 0
    assert results._cell(Decimal("3.29"), (3.22, 3.5), 4) == 1
    assert results._cell(Decimal("3.50"), (3.22, 3.5), 4) == 3
    assert results._cell(Decimal("3.5001"), (3.22, 3.5), 4) is None


def test_coverage_uses_actual_roots_and_red_minus_green():
    abs_grid = dict(x_range=[3.22, 3.5], y_range=[.78, .94], min_episodes_per_cell=4)
    grids = [dict(abs_grid, counts=[[4, 4, 0, 0]]*2), dict(abs_grid, counts=[[0, 0, 4, 4]]*2),
             dict(dx_range=[-.24, .24], dy_range=[-.16, .16], min_episodes_per_cell=6,
                  counts=[[0, 0, 5, 6]]*2)]

    def flags(x, y):
        pos = dict(green_block=[x, .87, 0], red_block=[y, .88, 0])
        return results.coverage_flags(dict(category="in_dist_right", start=dict(object_position=pos)), grids)

    assert flags(3.22, 3.46)["both"]
    assert flags(3.35, 3.36)["object_pose"] and not flags(3.35, 3.36)["relative_pose"]
    assert flags(3.28, 3.51)["relative_pose"] and not flags(3.28, 3.51)["object_pose"]
    assert flags(3.44, 3.25)["outside"] and not flags(3.44, 3.25)["relative_pose"]


def test_combined_distribution_requires_the_same_runs_not_only_totals():
    rows = [dict(succeeded=True), dict(succeeded=False)]
    flags = [{k: bool(i) for k in (*results.KEYS, "object_pose", "both")} | {"outside": not i} for i in range(2)]
    metrics = dict(runs=2, successes=1, runs_in_distribution=1, successes_in_distribution=0,
                   inside_runs=[1], fully_covered=False)
    checks = [dict(metrics, spec=spec, aborted=0, errors=[],
                   axes=[dict(axis=spec, errors=[], run_covered={"0": False, "1": True})]) for spec in results.AXES]
    combined = dict(metrics, axes=list(results.AXES), specs=list(results.AXES), skipped=[])
    compare = dict(passed=True, comparisons=checks, combined=[combined])
    verified = results.coverage_check(compare, rows, flags)
    assert verified["both"] == dict(total=1, succeeded=0, rate=0)
    assert verified["outside"] == dict(total=1, succeeded=1, rate=1)
    combined["inside_runs"] = [0]
    with pytest.raises(ValueError, match="different both"):
        results.coverage_check(compare, rows, flags)


def test_terminal_diagnostics_never_count_support_as_a_speed_pass():
    t = {k: np.zeros(31) for k in audit.evaluation.paired.SCALARS}
    t.update(step=np.arange(31), up_offset_m=np.full(31, .036955),
             finger_open_sum_m=np.full(31, .08), tcp_clearance_m=np.full(31, .1))
    t["red_speed_m_s"][[0, 5, 9]] = .015
    t["green_speed_m_s"][9] = .017
    t["red_tilt_deg"][8] = 11.
    detail = results._terminal(t)
    assert detail["red_speed_violations"] == 2 and detail["green_speed_violations"] == 1
    assert detail["other_violations"] == 1 and detail["instant_pass_steps"] == 27
    assert t["red_speed_m_s"][9] == .015


def test_peak_speed_conversion_preserves_measured_float32_precision():
    t = {k: np.zeros(31, dtype=np.float32) for k in audit.evaluation.paired.SCALARS}
    t["step"] = np.arange(31)
    t["red_speed_m_s"][9] = .007325834
    t["green_speed_m_s"][9] = .000821844
    detail = results._terminal(t)
    for color in ("red", "green"):
        assert detail[color+"_speed_peak_mm_s"] == float(t[color+"_speed_m_s"][9])*1000
