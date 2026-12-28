"""Test the optional rollout trace with tensor buffers that reset in place, without launching Kit."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def measurement(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "packages/simulator/src"))
    from simulator.utils import toy_blocks_measurements

    return toy_blocks_measurements


def plan(tmp_path, count=3):
    path = tmp_path / "plan.json"
    path.write_text(
        json.dumps(
            {
                "run_id": "trial",
                "physics_version": "scene-a",
                "control_version": "control-a",
                "cases": [{"case_id": "layout", "repeat_id": i} for i in range(count)],
            }
        ),
        encoding="utf-8",
    )
    return path


class Scene(dict):
    env_origins = torch.tensor([[0.0, 0.0, 0.0], [15.0, 0.0, 0.0]])


@pytest.fixture
def env(measurement):
    scene = Scene()
    scene["robot"] = SimpleNamespace(
        data=SimpleNamespace(joint_pos=torch.zeros(2, 9), joint_vel=torch.zeros(2, 9)),
        joint_names=measurement.FRANKA_JOINT_NAMES,
    )
    for name in measurement.OBJECTS:
        state = torch.zeros(2, 13)
        state[:, 0] = torch.tensor([3.0, 19.0])
        state[:, 3] = 1.0
        scene[name] = SimpleNamespace(data=SimpleNamespace(root_state_w=state))
    return SimpleNamespace(
        scene=scene,
        num_envs=2,
        step_dt=1 / 60,
        episode_length_buf=torch.zeros(2, dtype=torch.long),
        recorder_manager=SimpleNamespace(active_terms=[]),
        termination_manager=SimpleNamespace(active_terms=["success", "time_out"]),
        cfg=SimpleNamespace(episode_length_s=60),
    )


def advance(rec, env, success=(), timeout=()):
    """Move, call the real pre-reset hook, then erase the terminated rows before returning flags."""
    env.episode_length_buf += 1
    robot = env.scene["robot"].data
    robot.joint_pos += 1
    robot.joint_vel += 2
    ids = sorted(set(success) | set(timeout))
    if ids:
        env.recorder_manager.record_pre_reset(torch.tensor(ids))
        robot.joint_pos[ids] = 0
        robot.joint_vel[ids] = 0
        env.episode_length_buf[ids] = 0
        env.scene["storage_box"].data.root_state_w[ids, 0] += 1
    flags = torch.zeros(2, 2, dtype=torch.bool)
    flags[list(success), 0] = True
    flags[list(timeout), 1] = True
    rec.after_step(env, torch.full((2, 8), 9.0), flags[:, 0], flags[:, 1])


def test_two_environments_finish_out_of_order_then_one_slot(measurement, env, tmp_path, monkeypatch):
    class EmptyRecorder:
        def __init__(self, cfg, owner):
            assert cfg is None and owner is env

        def record_pre_reset(self, env_ids, force_export_or_skip=None):
            pass

    monkeypatch.setitem(sys.modules, "isaaclab.managers", SimpleNamespace(RecorderManager=EmptyRecorder))
    rec = measurement.RolloutMeasurements(plan(tmp_path), 3, tmp_path)
    rec.install(env)
    env.recorder_manager.record_pre_reset(torch.arange(2))
    rec.begin(env, 0, [{"lighting": {"light": [100, 5000]}}] * 2, ["one", "two"])
    advance(rec, env)
    advance(rec, env, success=[1])
    advance(rec, env, timeout=[1])
    advance(rec, env, timeout=[0])
    first = rec.finish(0, "failed")
    second = rec.finish(1, "succeeded")
    assert first["end_step"] == 4 and first["first_success_step"] is None
    assert second["first_success_step"] == second["end_step"] == 2
    assert env.scene["green_block"].data.root_state_w[1, 0] == 19
    env.episode_length_buf.zero_()
    env.recorder_manager.record_pre_reset(torch.arange(2))
    rec.begin(env, 2, [{}], "last")
    advance(rec, env, success=[1])
    advance(rec, env, success=[0], timeout=[0])
    rec.finish(0, "succeeded")
    batch = json.loads(rec.export().read_text(encoding="utf-8"))
    a, b, c = batch["attempts"]
    assert batch["planned"] == 3
    assert [r["repeat_id"] for r in (a, b, c)] == [0, 1, 2]
    assert [r["env_id"] for r in (a, b, c)] == [0, 1, 0]
    assert [len(r["trace"]) for r in (a, b, c)] == [5, 3, 3]
    assert b["lighting"] == {"light": [100, 5000]} and b["instruction"] == "two"
    assert b["reset"]["storage_box"] == [4, 0, 0, 1] + [0] * 9
    assert b["trace"][0]["action"] is None
    assert b["trace"][1]["action"] == [9] * 8
    assert [s["phase"] for s in b["trace"]] == ["reset", "post_step", "pre_reset"]
    assert b["trace"][-1]["objects"]["storage_box"][0] == 4
    assert b["trace"][-1]["joint_pos"] == [2] * 7 and b["trace"][-1]["joint_vel"] == [4] * 7
    assert c["reset"]["storage_box"][0] == 4
    assert c["first_success_step"] == 2 and c["trace"][-1]["sim_time_s"] == 2 / 60
    assert c["timeout_at_end"] and c["end_reason"] == "success"
    for item in (a, b, c):
        assert json.loads((rec.directory / item["trace_ref"]).read_text(encoding="utf-8")) == item


def test_pairing_normalizes_rounded_quaternion_but_keeps_raw_reset_and_bad_data(measurement, env, tmp_path):
    rec = measurement.RolloutMeasurements(plan(tmp_path), 3, tmp_path)
    state = env.scene["green_block"].data.root_state_w
    state[0, 3:7] = torch.tensor([0.707, 0.0, 0.0, 0.707])
    state[0, 7:] = torch.arange(6)
    env.scene["storage_box"].data.root_state_w[0, 3] = 0.75
    rec.begin(env, 0, [{}], "pick")
    rec.finish(0, "aborted")
    row = json.loads(rec.export().read_text(encoding="utf-8"))["attempts"][0]
    assert row["trace"][0]["objects"]["green_block"] == state[0, :7].tolist()
    assert row["reset"]["green_block"][3:7] == pytest.approx([2**-0.5, 0, 0, 2**-0.5])
    assert row["reset"]["green_block"][7:] == list(range(6))
    assert row["trace"][0]["object_velocities"]["green_block"] == list(range(6))
    assert row["reset"]["storage_box"][3] == 0.75


def test_interruption_preserves_completed_attempt_and_unstarted_slot(measurement, env, tmp_path):
    rec = measurement.RolloutMeasurements(plan(tmp_path), 3, tmp_path)
    rec.begin(env, 0, [{}, {}], "move")
    env.episode_length_buf += 1
    rec.before_reset(env, torch.tensor([1]))
    rec.after_step(env, torch.ones(2, 8), torch.tensor([False, True]), torch.zeros(2, dtype=torch.bool))
    rec.finish(0, "aborted")
    rec.finish(1, "succeeded")
    out = json.loads(rec.export().read_text(encoding="utf-8"))
    assert out["planned"] == 3 and len(out["attempts"]) == 2
    a, b = out["attempts"]
    assert a["end_reason"] == "interrupted" and a["first_success_step"] is None
    assert a["end_step"] == 1 and b["first_success_step"] == 1


def test_refuses_post_reset_and_misaligned_clock(measurement, env, tmp_path):
    rec = measurement.RolloutMeasurements(plan(tmp_path), 3, tmp_path)
    env.episode_length_buf[:] = 2
    with pytest.raises(RuntimeError, match="reset boundary"):
        rec.begin(env, 0, [{}], "move")
    env.episode_length_buf.zero_()
    rec.begin(env, 0, [{}], "move")
    with pytest.raises(RuntimeError, match="pre-reset sample"):
        rec.after_step(env, torch.zeros(2, 8), torch.tensor([True, False]), torch.tensor([False, False]))


@pytest.mark.parametrize("invalid", ["count", "duplicate", "path", "version", "reuse", "missing"])
def test_plan_is_unambiguous_and_outputs_not_overwritten(measurement, tmp_path, invalid):
    path = plan(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if invalid == "duplicate":
        data["cases"][1] = data["cases"][0]
    elif invalid == "missing":
        del data["cases"][0]["case_id"]
    elif invalid == "path":
        data["run_id"] = "../bad"
    elif invalid == "version":
        del data["physics_version"]
    elif invalid == "reuse":
        measurement.RolloutMeasurements(path, 3, tmp_path)
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FileExistsError if invalid == "reuse" else ValueError):
        measurement.RolloutMeasurements(path, 2 if invalid == "count" else 3, tmp_path)


def test_old_reader_keeps_original_fields_and_ignores_optional_link(measurement, monkeypatch, tmp_path):
    from simulator.utils.rollout_log import RolloutLogWriter

    monkeypatch.syspath_prepend(str(ROOT / "packages/data_verification/src"))
    from data_verification.rollout_log import read_rollout_log

    path = tmp_path / "rollout.jsonl"
    writer = RolloutLogWriter(path, {})
    factors = {"object_position": {"green_block": [3.0, 0.0, 0.0]}}
    writer.write_episode(0, "succeeded", factors, "pick")
    writer.write_episode(1, "aborted", factors, "move", measurement={"trace_ref": "episode-000001.json"})
    writer.close()
    header, old, new = map(json.loads, path.read_text(encoding="utf-8").splitlines())
    assert header["version"] == 1
    assert old == {
        "type": "episode",
        "episode": 0,
        "status": "succeeded",
        "factors": factors,
        "instruction": "pick",
    }
    assert new["measurement"]["trace_ref"] == "episode-000001.json"
    a, b = read_rollout_log(path).runs
    assert a.succeeded and not b.finished
    assert a.factors == b.factors == factors and b.instruction == "move"
