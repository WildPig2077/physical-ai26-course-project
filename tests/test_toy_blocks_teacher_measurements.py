"""Exercise the T040 teacher observer with resettable CPU buffers and a T004 fixture."""

import csv
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[1]
convert = runpy.run_path(str(ROOT / "scripts/analysis/toy_blocks_teacher_batch.py"))["convert"]
CASES = [dict(case_id="A", repeat_id=0), dict(case_id="B", repeat_id=0)]


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "packages/simulator/src"))
    from simulator import FRANKA_JOINT_NAMES
    from simulator.utils.toy_blocks_measurements import OBJECTS
    from simulator.utils.toy_blocks_teacher_measurements import TeacherMeasurements

    class Scene(dict):
        env_origins = torch.tensor([[0.0, 0, 0], [15.0, 0, 0]])

    scene = Scene()
    scene["robot"] = SimpleNamespace(
        joint_names=FRANKA_JOINT_NAMES,
        data=SimpleNamespace(joint_pos=torch.zeros(2, 9), joint_vel=torch.zeros(2, 9)),
    )
    for i, name in enumerate(OBJECTS):
        state = torch.zeros(2, 13)
        state[:, 0] = torch.tensor([i, i + 16])
        state[:, 3:7] = torch.tensor([0.707, 0, 0, 0.707])
        state[:, 7:] = torch.arange(6) + i
        scene[name] = SimpleNamespace(data=SimpleNamespace(root_state_w=state))
    env = SimpleNamespace(
        scene=scene, step_dt=1 / 60, num_envs=2, episode_length_buf=torch.zeros(2, dtype=torch.long)
    )
    return env, TeacherMeasurements("run", "scene", "control", tmp_path)


def step(env, observer, flags):
    env.episode_length_buf += 1
    robot = env.scene["robot"].data
    robot.joint_pos += 1
    robot.joint_vel += 2
    robot.joint_vel[:, 7:] += 1
    action = torch.arange(16).reshape(2, 8).float()
    observer.after_step(env, action, flags)
    action.zero_()


def test_hit_before_recording_exit_reentry_and_independent_stop(setup):
    env, observer = setup
    observer.begin(env, 0, CASES)
    box = env.scene["storage_box"].data.root_state_w
    assert box[1, 0] == 19  # converting to local coordinates must not modify the scene
    step(env, observer, torch.tensor([False, True]))
    step(env, observer, [True, False])
    early = observer.finish(1, interrupted=True)
    assert early["attempt_status"] == "succeeded" and early["first_success_step"] == 1
    assert early["end_step"] == 2
    env.episode_length_buf[1] = 0
    env.scene["robot"].data.joint_pos[1] = 0
    box[:] = 0
    for hit in (False, True, False, False, False):
        step(env, observer, [hit, True])
    late = observer.finish(0)
    assert late["first_success_step"] == 2 and late["end_step"] == 7
    assert [s["step"] for s in late["trace"]] == list(range(8))
    assert late["trace"][-1]["sim_time_s"] == 7 / 60
    assert [s["goal_met"] for s in late["trace"][1:]] == [False, True, False, True, False, False, False]
    assert [s["phase"] for s in early["trace"]] == ["reset", "post_step", "pre_reset"]
    assert early["trace"][0]["action"] is None and early["trace"][0]["joint_pos"] == [0] * 7
    assert early["trace"][1]["action"] == list(range(8, 16))
    end = early["trace"][-1]
    assert end["joint_pos"] == [2] * 7 and end["joint_vel"] == [4] * 7
    assert end["finger_pos"] == [2, 2] and end["finger_vel"] == [6, 6]
    for i, name in enumerate(("green_block", "blue_block", "red_block", "storage_box")):
        body = early["reset"][name]
        assert body[:3] == [i + 1, 0, 0] and body[7:] == list(range(i, i + 6))
        assert end["objects"][name] == body[:7]
    env.episode_length_buf.zero_()
    observer.begin(env, 1, [dict(c, repeat_id=1) for c in CASES])
    step(env, observer, [False, False])
    assert observer.finish(0)["attempt_status"] == "failed"
    assert observer.finish(1, interrupted=True)["attempt_status"] == "aborted"
    rows = json.loads(observer.export().read_text(encoding="utf-8"))
    assert rows[:2] == [late, early] and [r["round_id"] for r in rows] == [0, 0, 1, 1]
    for row in rows:
        assert json.loads((observer.directory / row["trace_ref"]).read_text(encoding="utf-8")) == row


def test_time_limit_scores_first_hit_without_cutting_off_late_observations(setup):
    env, observer = setup
    env.step_dt = 1.0
    observer.begin(env, 0, CASES)
    for tick in range(1, 62):
        step(env, observer, [tick == 60, tick == 61])
    on_time = observer.finish(0)
    late = observer.finish(1, interrupted=True)
    assert on_time["first_success_step"] == 60 and on_time["attempt_status"] == "succeeded"
    assert late["first_success_step"] is None and late["attempt_status"] == "failed"
    assert late["trace"][-1]["goal_met"] and late["end_step"] == on_time["end_step"] == 61


@pytest.mark.parametrize("decimation", [1, 2])
def test_control_samples_preserve_all_70_measured_values_and_actions(setup, decimation):
    env, observer = setup
    names = ("green_block", "blue_block", "red_block", "storage_box")
    env.physics_dt = env.step_dt / decimation
    observer.begin(env, 0, CASES)
    for _ in range(6):
        for name in names:
            env.scene[name].data.root_state_w[:, 7:] += 1
        step(env, observer, [False, True])
    for e in range(2):
        attempt = observer.finish(e)
        assert attempt["physics_steps_per_control"] == decimation
        assert attempt["physics_dt_s"] == 1 / (60 * decimation)
        assert len(attempt["trace"]) == 7  # 6 control steps even when 12 physics steps elapsed
        for k, s in enumerate(attempt["trace"]):
            assert (s["step"], s["sim_time_s"]) == (k, k * env.step_dt)
            assert s["joint_pos"] + s["finger_pos"] == [k] * 9
            assert s["joint_vel"] + s["finger_vel"] == [2 * k] * 7 + [3 * k] * 2
            assert s["action"] == (list(range(8 * e, 8 * e + 8)) if k else None)
            for i, name in enumerate(names):
                assert s["objects"][name] == attempt["reset"][name][:7]
                assert s["object_velocities"][name] == list(range(i + k, i + k + 6))


def test_invalid_peer_does_not_partially_advance_round(setup):
    env, observer = setup
    env.physics_dt = env.step_dt
    state = env.scene["red_block"].data.root_state_w
    state[1, 12] = float("inf")
    with pytest.raises(ValueError, match="reset state in environment 1"):
        observer.begin(env, 0, CASES)
    state[1, 12] = 0
    observer.begin(env, 0, CASES)
    env.episode_length_buf += 1
    commands = torch.zeros(2, 8)
    commands[1, 7] = float("nan")
    with pytest.raises(ValueError, match="environment 1 at step 1"):
        observer.after_step(env, commands, [True, False])
    commands.zero_()
    env.physics_dt /= 2
    with pytest.raises(RuntimeError, match="physics_dt_s"):
        observer.after_step(env, commands, [True, False])
    env.physics_dt *= 2
    observer.after_step(env, commands, [False, True])
    assert observer.finish(0)["attempt_status"] == "failed"
    assert observer.finish(1)["first_success_step"] == 1


def test_converter_joins_by_identity_and_preserves_legacy_input(setup, tmp_path):
    env, observer = setup
    observer.begin(env, 0, CASES)
    step(env, observer, [None, False])
    step(env, observer, [True, False])
    for e in range(2):
        observer.finish(e)
    evidence = json.loads(observer.export().read_text(encoding="utf-8"))
    meta = dict(
        schema="attempt-record/v1", run_id="run", started_round_count=1, num_envs=2, step_dt_s=1 / 60
    )
    (tmp_path / "batch.json").write_text(json.dumps(meta), encoding="utf-8")
    scenes, rows = [], []
    for e in range(2):
        key = dict(run_id="run", round_id=0, env_id=e, scene_ref=str(e))
        objects = {}
        for name in ("green_block", "blue_block", "red_block", "storage_box"):
            body = env.scene[name].data.root_state_w[e].clone()
            body[:3] -= env.scene.env_origins[e]
            objects[name] = dict(pos=body[:3].tolist(), rot=body[3:7].tolist())
            if name != "storage_box":
                objects[name].update(
                    linear_velocity_m_s=body[7:10].tolist(), angular_velocity_rad_s=body[10:].tolist()
                )
        reset = dict(
            step=0,
            robot=dict(joint_pos=[0] * 9, joint_vel=[0] * 9),
            storage_box=objects.pop("storage_box"),
            objects=objects,
            lighting={"lamp": [100, 5000]},
            instruction="pick",
        )
        scenes.append(json.dumps(dict(**key, reset=reset)))
        rows.append(dict(**key, start_step=0, end_step=2, first_success_step="", attempt_status="unknown"))
    (tmp_path / "scenes.jsonl").write_text("\n".join(scenes), encoding="utf-8")
    with (tmp_path / "attempts.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    original = convert(tmp_path, planned=4)
    assert all(r["trace"] is None and r["reset"]["storage_box"] is None for r in original["attempts"])
    converted = convert(tmp_path, planned=4, evidence=reversed(evidence))
    a, b = converted["attempts"]
    assert converted["planned"] == 4 and [a["case_id"], b["case_id"]] == ["A", "B"]
    assert a["attempt_status"] == "succeeded" and a["first_success_step"] is None
    assert "first_success_step" in a["missing_reasons"] and b["attempt_status"] == "failed"
    assert b["trace"] == evidence[1]["trace"] and b["reset"]["storage_box"][7:] == list(range(3, 9))
    assert b["reset"]["storage_box"][3] == pytest.approx(2**-0.5)
    assert b["trace"][0]["objects"]["storage_box"][3] == pytest.approx(0.707)
    assert (b["physics_version"], b["control_version"], b["repeat_id"]) == ("scene", "control", 0)
    assert original == convert(tmp_path, planned=4)


def test_reject_stale_reset_or_invalid_sample_before_advancing_any_clock(setup):
    env, observer = setup
    env.episode_length_buf[:] = 1
    with pytest.raises(RuntimeError, match="reset boundary"):
        observer.begin(env, 0, CASES)
    env.episode_length_buf.zero_()
    observer.begin(env, 0, CASES)
    action = torch.zeros(2, 8)
    env.episode_length_buf[0] = 1
    with pytest.raises(RuntimeError, match="pre-reset"):
        observer.after_step(env, action, [True, False])
    env.episode_length_buf[1] = 1
    with pytest.raises(ValueError, match="gripper"):
        observer.after_step(env, action[:, :7], [True, True])
    with pytest.raises(ValueError, match="boolean"):
        observer.after_step(env, action, [True, 1])
    observer.after_step(env, action, [False, True])
    with pytest.raises(RuntimeError, match="pre-reset"):
        observer.after_step(env, action, [True, False])
    assert observer.finish(0)["attempt_status"] == "failed"
    assert observer.finish(1)["first_success_step"] == 1


def test_reject_reuse_and_ambiguous_keys(setup, tmp_path):
    env, observer = setup
    with pytest.raises(FileExistsError):
        type(observer)("run", "scene", "control", tmp_path)
    with pytest.raises(ValueError):
        type(observer)("../bad", "scene", "control", tmp_path)
    with pytest.raises(ValueError, match="Duplicate"):
        observer.begin(env, 0, [CASES[0]] * 2)
    observer.begin(env, 0, CASES)
    with pytest.raises(RuntimeError):
        observer.export()
    with pytest.raises(RuntimeError):
        observer.begin(env, 1, CASES)
    assert observer.finish(0, interrupted=True)["trace"][0]["phase"] == "reset"
    with pytest.raises(ValueError):
        observer.finish(0)
    observer.finish(1, interrupted=True)
    with pytest.raises(ValueError, match="Duplicate"):
        observer.begin(env, 1, CASES)
    with pytest.raises(RuntimeError):
        observer.begin(env, 0, CASES)
    observer.export()
    with pytest.raises(RuntimeError):
        observer.export()
