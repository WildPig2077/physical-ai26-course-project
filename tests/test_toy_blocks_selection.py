"""T041 synthetic tests, including real T039 pairing and angle integration."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.analysis.toy_blocks_metrics import INTEGRAL, OBJECTS, RMS, evaluate
from scripts.analysis.toy_blocks_selection import select


def batch(offset, *, wins=0, losses=0, both_fail=0, saved=0, ratio=1.0):
    """Generate distinct matched layouts; candidate first. I ratio is independent of time."""
    def side(candidate):
        rows = []
        for i in range(30):
            case = offset + i
            reset = {key: [0, 0, 0, 1, 0, 0, 0] + [0] * 6 for key in OBJECTS}
            reset["green_block"][0] = case / 1000
            reset.update(joint_pos=[0] * 9, joint_vel=[0] * 9)
            fail = (wins <= i < wins + losses if candidate else i < wins) or i >= 30 - both_fail
            end = 70 - (saved if candidate else 0)
            row = dict(
                run_id="new" if candidate else "old",
                episode=case, case_id=case, repeat_id=0, reset=reset,
                physics_version="test", control_version="joint", instruction="collect",
                lighting={"dome": [1500, 6500]}, step_dt_s=1 / 60,
                start_step=0, end_step=end, attempt_status="failed" if fail else "succeeded",
            )
            if not fail:
                row["first_success_step"] = end
                row["trace"] = [
                    dict(step=j, sim_time_s=j / 60,
                         joint_pos=[(ratio if candidate else 1) * max(0, j - end + 1) / 3600] * 7)
                    for j in range(end + 1)
                ]
            rows.append(row)
        return dict(planned=30, attempts=rows)
    return side(True), side(False)


def test_wait_dilutes_only_rms_for_ideal_rest():
    for n in (9, 30):
        row = batch(0)[0]["attempts"][0]
        row.update(end_step=n - 1, first_success_step=n - 1, step_dt_s=1 / 8)
        row["trace"] = [dict(step=i, sim_time_s=i / 8, joint_pos=[min(i, 4) / 8] * 7,
                             joint_vel=[float(i < 4)] * 7) for i in range(n)]
        result = evaluate(dict(planned=1, attempts=[row]))["a"]["attempts"][0]
        assert result[RMS] == pytest.approx(64 * math.sqrt(2 / (n - 2)))
        assert result[INTEGRAL] == pytest.approx(16)


def test_first_batch_and_early_stop():
    assert select(batch(0, wins=5))["decision"] == "candidate"
    assert select(batch(0, losses=5))["decision"] == "baseline"
    assert select(batch(0, wins=6, losses=1))["decision"] == "extend"
    with pytest.raises(ValueError, match="Early stop"):
        select(batch(0, wins=5), batch(30))


@pytest.mark.parametrize("wins,losses,expected", [(2, 0, "candidate"), (0, 2, "baseline"),
                                                  (4, 2, "unresolved"), (1, 0, "unresolved")])
def test_success_first(wins, losses, expected):
    result = select(*(batch(i, wins=wins, losses=losses, saved=40, ratio=0.6) for i in (0, 30)))
    assert result["stage"] == "P1" and result["decision"] == expected


def test_conflicting_directions_and_uneven_successes():
    for first, second in [(batch(0, wins=7, losses=2), batch(30, losses=1)),
                          (batch(0, wins=2), batch(30, losses=2)),
                          (batch(0, wins=4, losses=4), batch(30, wins=4, losses=4))]:
        result = select(first, second)
        assert result["stage"] == "P1" and result["decision"] == "unresolved"


def test_compare_only_common_successes():
    assert select(batch(0, both_fail=16), batch(30))["decision"] == "too_few_SS"
    first = batch(0, wins=1, both_fail=14, saved=30)
    first[1]["attempts"].reverse()
    result = select(first, batch(30, losses=1, both_fail=14, saved=30))
    assert result["decision"] == "candidate" and result["stage"] == "P2"
    assert result["saved_steps"]["n"] == 30


def test_time_and_jerk_edges():
    def check(**kw):
        return select(batch(0, **kw), batch(30, **kw))
    assert check(saved=-30, ratio=0.5)["decision"] == "baseline"
    assert check(saved=29, ratio=0.90)["decision"] == "candidate"
    assert check(saved=29, ratio=0.91)["decision"] == "unresolved"
    assert check(ratio=1.2)["decision"] == "baseline"
    assert check(ratio=0)["decision"] == "missing"
    assert select(batch(0, saved=31), batch(30, saved=-1))["stage"] == "P2"


@pytest.mark.parametrize("n,expected", [(17, "unresolved"), (18, "candidate")])
def test_sixty_percent_support(n, expected):
    groups = []
    for i in (0, 30):
        group = batch(i, saved=30)
        group[0]["attempts"][n:] = batch(i)[0]["attempts"][n:]
        groups.append(group)
    assert select(*groups)["decision"] == expected


def test_missing_time_or_angle_does_not_buy_a_win():
    first = batch(0)
    first[0]["attempts"][0].pop("first_success_step")
    assert select(first, batch(30))["decision"] == "missing"
    first = batch(0, ratio=0.5)
    first[0]["attempts"][0]["trace"][-1]["reset"] = True
    assert select(first, batch(30, ratio=0.5))["decision"] == "missing"


@pytest.mark.parametrize("issue", ["case", "layout", "mismatch", "clock", "aborted", "planned"])
def test_invalid_comparisons(issue):
    group = batch(30)
    for side in group:
        row = side["attempts"][0]
        if issue == "case":
            row["case_id"] = 0
        elif issue == "layout":
            row["reset"]["green_block"][0] = 0
        elif issue == "clock":
            row["step_dt_s"] = 1 / 30
        elif issue == "planned":
            side["planned"] += 1
    if issue == "mismatch":
        group[0]["attempts"][0]["reset"]["storage_box"][0] = 0.01
    elif issue == "aborted":
        group[0]["attempts"][0].update(attempt_status="aborted", first_success_step=None)
    with pytest.raises(ValueError):
        select(batch(0), group)


def test_cli(tmp_path):
    args = [sys.executable, "-m", "scripts.analysis.toy_blocks_selection"]
    for i in (0, 30):
        args.append("--batch")
        for j, side in enumerate(batch(i, ratio=0.8)):
            path = tmp_path / f"{i}-{j}.json"
            path.write_text(json.dumps(side), encoding="utf-8")
            args.append(str(path))
    run = subprocess.run(args, cwd=Path(__file__).resolve().parents[1],
                         capture_output=True, text=True, check=True)
    result = json.loads(run.stdout)
    assert result["stage"] == "P3" and result["decision"] == "candidate"
