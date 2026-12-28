"""Offline tests for the fixed-command pilot and its paired readbacks."""

import json

import numpy as np
import pytest

from scripts.diagnostics.toy_blocks_control_alignment import BLOCKS, PARAMS, commands, compare


def test_commands(tmp_path):
    seq, centers = commands(None, 30, -26)
    assert seq.shape == (30, 8)
    np.testing.assert_allclose(seq[:, 1], np.deg2rad(-26))
    assert (seq[:, 7] == 1).all()
    start = np.zeros((1, 83))
    start[0, 18:21] = [18.3, -7.15, .28]
    for k, xyz in enumerate(centers):
        start[0, 31 + k * 13:34 + k * 13] = np.array(xyz) + [15., -7.5, 0.]
    path = tmp_path / "trial.npz"
    np.savez(path, actions=seq[:, None], start=start)
    replay, xyz = commands(path, 30)
    np.testing.assert_allclose(xyz, centers)
    np.testing.assert_array_equal(seq, replay)
    with pytest.raises(ValueError):
        commands(path, 31)


def test_compare(tmp_path):
    p = {k: [4.] * 9 for k in PARAMS}
    dirs = [tmp_path / side for side in ("demo", "rollout")]
    rows = [dict(step=i, q=[0.] * 9, dq=[0.] * 9, command=[1.] * 8,
                 target=[1.] * 7 + [.04, .04], net_N=[0.] * 11) for i in range(2)]
    initial = {k: [0.] * 13 for k in ("robot", *BLOCKS, "storage_box")}
    for path in dirs:
        path.mkdir()
        meta = dict(side=path.name, legacy=False, seed=17, dt=1/60, initial=initial, joints=list(range(9)),
                    links=list(range(9)) + ["panda_leftfinger", "panda_rightfinger"], replay=None, initialized=p, reset=p, first_action=p, next_reset=p)
        (path / "summary.json").write_text(json.dumps(meta))
        (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    assert not compare(*dirs)["exclude_empty"]
    rows[1]["net_N"][3] = 1.
    (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    assert compare(*dirs)["exclude_empty"]
    rows[1]["command"][0] = .01
    (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    with pytest.raises(ValueError):
        compare(*dirs)
    rows[1]["command"][0] = 1.
    rows[1]["target"][7] = 0.
    (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    with pytest.raises(ValueError, match="targets"):
        compare(*dirs)

    rows[1].update(command=[1.] * 7 + [-1.], target=[1.] * 7 + [0., 0.])
    for path in dirs:
        legacy = path.name == "demo"
        meta.update(side=path.name, legacy=legacy, replay="loaded.npz")
        force = np.zeros((11, 3))
        if not legacy:
            force[-2:, 0] = 1.
            meta["grasp"] = dict(step=1, params=p)
        rows[1]["block_force_N"] = force.tolist()
        (path / "summary.json").write_text(json.dumps(meta))
        (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    result = compare(*dirs)
    assert result["status"] == "incomplete" and result["missing"] == ["demo.grasp"]
    assert "first_action" in result["parameter_differences"]
    rows[1]["block_force_N"][-1] = [0., 1., 0.]
    (path / "trace.jsonl").write_text("\n".join(map(json.dumps, rows)))
    with pytest.raises(ValueError, match="bilateral"):
        compare(*dirs)
