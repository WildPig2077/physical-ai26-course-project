"""BlockIL release and experiment checks. No GPU, simulator or private data."""

import csv
import json
import statistics
from pathlib import Path

import numpy as np
import pytest

from scripts.blockil import run_public

ASSETS = Path(__file__).resolve().parents[1] / "docs/entry-level/blockil"


def records(name):
    with (ASSETS / name).open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def test_report_trials_and_coverage():
    trials = records("public50.csv")
    assert len(trials) == 50
    assert {(int(t["seed"]), int(t["episode"])) for t in trials} == {
        (s, i) for s in (271828, 314159) for i in range(25)
    }
    assert all(t["success"] == "1" and t["steps"] == "1522" for t in trials)
    assert sum(int(t["teacher_grid"]) for t in trials) == 24
    assert sum(int(t["public_grid"]) for t in trials) == 0
    cells = records("coverage.csv")
    for version, expected in [("manual10", (0, 0)), ("v1", (9, 0)), ("v2", (12, 1))]:
        for grid, minimum, total, passed in zip(
            ("teacher", "public"), (2, 5), (12, 27), expected
        ):
            group = [r for r in cells if r["grid"] == grid and r["dataset"] == version]
            assert len(group) == total
            assert all(int(r["required"]) == minimum for r in group)
            assert sum(int(r["starts"]) >= minimum for r in group) == passed


def test_position_ablation_summary():
    trials = records("paired12.csv")
    assert [int(r["episode"]) for r in trials] == list(range(12))
    assert all(r["seed"] == "443" and r["v1"] == r["v2"] == "succeeded" for r in trials)
    assert [int(r["episode"]) for r in trials if r["zero_xy"] == "succeeded"] == [1, 9, 11]


def test_box_evidence_and_links():
    trials = records("box54.csv")
    readme = (run_public.ROOT / "README.md").read_text(encoding="utf-8")
    assert len(trials) == len({r["view"] for r in trials}) == 54
    offsets = {(0, 0)} | {(x, 0) for x in (-6, -3, 3, 6)} | {(0, y) for y in (-6, -3, 3, 6)}
    assert {(r["layout"], (int(r["x_cm"]), int(r["y_cm"]))) for r in trials} == {
        (letter, xy) for letter in "ABCDEF" for xy in offsets
    }
    for r in trials:
        view = ASSETS / "views" / r["view"]
        assert view.is_file() and view.relative_to(run_public.ROOT).as_posix() in readme
        assert r["first_step"] == "1522" and r["last30_inside"] == "1"
        stable = (float(r["max_drift_mm"]) < 2 and float(r["min_finger_mm"]) >= 39
                  and r["open_command"] == "1")
        assert stable == bool(int(r["stable"]))
    assert {r["view"] for r in trials if r["stable"] == "0"} == {"A-center.jpg", "A-x-plus3.jpg"}
    for shift, expected in [(3, 0.256), (6, 0.229)]:
        values = [
            float(r[color + "_open_shift_mm"])
            for r in trials if abs(int(r["x_cm"])) + abs(int(r["y_cm"])) == shift
            for color in ("blue", "green", "red")
        ]
        assert len(values) == 72 and round(statistics.median(values), 3) == expected


def test_loader_wiring_fails_closed_on_drift():
    src = run_public.ROLLOUT.read_text(encoding="utf-8")
    standard = run_public.instrument(src)
    diagnostic = run_public.instrument(src, zero_xy=True)
    assert diagnostic.replace(", zero_xy=True", "") == standard
    compile(standard, "<blockil>", "exec")
    assert standard.count("env.step(actions)") == src.count("env.step(actions)") == 1
    assert "observer.before" in standard and "observer.finish" in standard
    with pytest.raises(ValueError):
        run_public.instrument(src.replace("env.step(actions)", "env.step(other)"))


def test_missing_or_conflicting_outcomes_are_not_failures(tmp_path):
    folder = tmp_path / "outputs/rollout"
    folder.mkdir(parents=True)
    header = dict(eval_sha256="test", episode_length_s=60, seed=42, num_envs=2)
    episodes = [header, dict(episode=0, status="failed"), dict(episode=1, status="succeeded")]
    (folder / "eval.jsonl").write_text("\n".join(map(json.dumps, episodes)))
    a = dict(episode=0, success=False, steps=3600)
    b = dict(episode=1, success=True, steps=1522)
    for entries in ([a], [a, dict(b, success=False)], [a, dict(b, steps=0)], [a, b]):
        (tmp_path / "steps.jsonl").write_text("\n".join(map(json.dumps, entries)))
        if entries != [a, b]:
            with pytest.raises(ValueError):
                run_public.summarize(tmp_path, 42, 2, "test")
        else:
            result = run_public.summarize(tmp_path, 42, 2, "test")
            assert result["rate"] == 0.5
            assert result["median_success_s"] == pytest.approx(1522 / 60)


def test_visual_feature_switch_and_reset(tmp_path):
    pytest.importorskip("cv2")
    from scripts.blockil.policy import VisualPolicy

    # A single synthetic blue object changes the horizontal feature in lane 1.
    path = tmp_path / "synthetic.npz"
    commands = np.zeros((3, 8), dtype=np.float32)
    commands[:, 7] = 1
    weights = np.zeros((3, 5, 8))
    weights[:, 0, 0] = 1
    np.savez(path, feature_version=3, mean_action=commands, steps=[[0]], ranges=[[0, 3]],
             loc=[[160, 300]], scale=[[80, 80]], bounds=[[[0, 0], [640, 480]]],
             weight=weights, bias=commands)
    q = np.zeros((2, 9))
    front = np.zeros((2, 480, 640, 3), dtype=np.uint8)
    front[0, 290:310, 142:179, 2] = 255
    front[1, 290:310, 222:259, 2] = 255
    full = VisualPolicy(path)
    ablated = VisualPolicy(path, zero_xy=True)
    expected = full.infer(q, front, None)
    assert expected.shape == (2, 8) and expected.dtype == np.float32
    assert expected[1, 0] > expected[0, 0]
    blank = ablated.infer(q, front, None)
    assert np.all(blank[:, :7] == 0) and np.all(blank[:, 7] == 1)
    full.reset()
    np.testing.assert_array_equal(full.infer(q, front, None), expected)
