"""CPU-only consistency checks for historical Entry diagnostics."""

import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/blockil"))
import run_box
import run_public

ASSETS = ROOT / "docs/entry-level/blockil"


def test_public_logs_match_report():
    with (ROOT / "docs/report/assets/entry-rollouts.csv").open(encoding="utf8") as f:
        expected = {
            (int(r["seed"]), int(r["episode"])): r
            for r in csv.DictReader(f)
            if r["seed"] in {"271828", "314159"}
        }
    assert len(expected) == 50
    for seed in (271828, 314159):
        head, *rows = run_public.read_rows(ASSETS / f"public-{seed}.jsonl")
        assert head["seed"] == seed and head["num_envs"] == len(rows) == 25
        assert head["eval_file"] == "eval/toy_blocks_collection_eval.py"
        assert head["checkpoint"] == "checkpoints/entry/blockil-v1/model.npz"
        for i, row in enumerate(rows):
            ref = expected[seed, i]
            scene = json.dumps(
                [row["factors"], row["instruction"]], sort_keys=True
            ).encode()
            assert hashlib.sha256(scene).hexdigest() == ref["scene_sha256"]
            assert row["episode"] == i and row["status"] == "succeeded"
            assert ref["succeeded"] == "1" and ref["fit"] == "v1"


def test_teacher_manifest():
    with (ASSETS / "teacher-attempts.csv").open(encoding="utf8") as f:
        attempts = list(csv.DictReader(f))
    assert len(attempts) == len({r["cmd_sha256"] for r in attempts}) == 29
    assert [
        sum(r["split"] == s for r in attempts)
        for s in ("train", "held_out", "excluded")
    ] == [24, 2, 3]
    assert all(
        x["run"] == "prod01" and x["batch"] == "trace1" and x["lane"] in {"3", "4"}
        for x in attempts
        if x["split"] == "held_out"
    )


def test_box_isolation_and_source_guard():
    source = run_public.ROLLOUT.read_text(encoding="utf8")
    test = run_box.instrument(source)
    assert "recorder.after" in test and "rollout_log.write_episode" not in test
    public = run_public.instrument(source)
    assert "run_box" not in public and "rollout_log.write_episode" in public
    with pytest.raises(ValueError):
        run_box.instrument(source.replace("env_cfg.recorders = None", ""))


def test_matched_offsets_and_terminal_window():
    plan = run_box.plan()
    assert [len(p) for p in plan] == [27, 27]
    for layout in range(6):
        rows = [r for batch in plan for r in batch if r["layout"] == layout]
        assert {tuple(r["cm"]) for r in rows} == set(run_box.OFFSETS)
        assert all(
            r["xyz"][:3] == rows[0]["xyz"][:3] and r["light"] == rows[0]["light"]
            for r in rows
        )
    shape = (1615, 27)
    pose = np.zeros((*shape, 4, 7))
    pose[:, :, :, 3] = 1
    pose[:, :, :3, 2] = 0.05
    q = np.full((*shape, 9), 0.04)
    cmd = np.ones((*shape, 8))
    cmd[[467, 991, 1515], :, 7] = -1
    tips = np.zeros((*shape, 3))
    pose[-30, 0, 0, 0] = 0.002
    q[-1, 1, 7] = 0.038
    pose[:, 2, 0, 0] = 0.1332
    results = list(run_box.analyze(plan[0], pose, q, cmd, tips))
    assert [r["stable"] for r in results[:4]] == [0, 0, 0, 1]
    assert results[2]["first_step"] is None
    cmd[467, 0, 7] = 1
    with pytest.raises(AssertionError):
        list(run_box.analyze(plan[0], pose, q, cmd, tips))
