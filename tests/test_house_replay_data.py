"""Synthetic LeRobot and CPU replay checks. No recorded dataset, Kit or GPU needed."""

from __future__ import annotations

import hashlib
import json
import sys
from types import SimpleNamespace as NS

import numpy as np
import pytest

from scripts.diagnostics import house_replay_data as data
from scripts.diagnostics import replay_house_assembly as replay


@pytest.fixture
def dataset(tmp_path):
    """Two tiny episodes split across shards, including a shard boundary inside EP 1."""
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    (tmp_path / "meta").mkdir()
    folder = tmp_path / "data/chunk-000"
    folder.mkdir(parents=True)
    meta = dict(fps=60, total_episodes=2, total_frames=8)
    tasks = [{"task_index": i, "__index_level_0__": f"stack {i}"} for i in range(2)]
    rows = [{
        "index": i, "episode_index": i // 4, "frame_index": i % 4, "timestamp": (i % 4) / 60,
        "task_index": i // 4, "lighting.rect_light": [5000.0 + i // 4, 5600.0],
        "action": [i / 100] * 7 + [-1. if i % 4 == 2 else 1.],
        "observation.state": [i / 10] * 9,
        "object_position.green_block": [3.28, .86, .40],
        "object_position.red_block": [3.45 - i / 1000, .85, .37],
    } for i in range(8)]

    def read():
        (tmp_path / "meta/info.json").write_text(json.dumps(meta), encoding="utf-8")
        pq.write_table(pa.Table.from_pylist(tasks), tmp_path / "meta/tasks.parquet")
        for part, chunk in enumerate((rows[:6], rows[6:])):
            pq.write_table(pa.Table.from_pylist(chunk), folder / f"part-{part}.parquet")
        return data.read_dataset(tmp_path)

    return NS(rows=rows, meta=meta, tasks=tasks, read=read, path=tmp_path)


def test_read_dataset_keeps_command_state_and_case_order(dataset):
    episodes, sources = dataset.read()
    assert list(episodes) == [0, 1]
    assert len(sources) == 4
    for name, checksum in sources.items():
        assert checksum == hashlib.sha256((dataset.path / name).read_bytes()).hexdigest()
    row = episodes[1]
    assert row["id"] == 1
    assert row["case"]["instruction"] == "stack 1"
    assert row["case"]["lighting"] == [5001., 5600.]
    assert row["case"]["red_xy"] == pytest.approx([3.446, .85])
    np.testing.assert_array_equal(row["action"], np.float32([r["action"] for r in dataset.rows[4:]]))
    np.testing.assert_array_equal(row["state"], np.float32([r["observation.state"] for r in dataset.rows[4:]]))


@pytest.mark.parametrize(("key", "wrong"), [
    ("index", 0), ("frame_index", 2), ("timestamp", 2 / 60), ("episode_index", 8),
    ("task_index", 1), ("lighting.rect_light", [4500., 5600.]),
    ("observation.state", [0.] * 8), ("action", [0.] * 7), ("action", [0.] * 8),
    ("action", [float("inf")] * 7 + [1.]), ("object_position.red_block", [3., .8, float("nan")]),
])
def test_malformed_demonstration_is_rejected(dataset, key, wrong):
    dataset.rows[1][key] = wrong
    with pytest.raises(ValueError):
        dataset.read()


@pytest.mark.parametrize(("key", "wrong"), [("fps", 30), ("total_frames", 9), ("total_episodes", 0),
                                          ("total_episodes", 1), ("total_episodes", 3)])
def test_inconsistent_metadata_is_rejected(dataset, key, wrong):
    dataset.meta[key] = wrong
    with pytest.raises(ValueError):
        dataset.read()


@pytest.mark.parametrize("fault", ["duplicate", "unknown", "empty", "fractional"])
def test_task_references_cannot_be_ambiguous_or_missing(dataset, fault):
    if fault == "duplicate":
        dataset.tasks.append({"task_index": 0, "__index_level_0__": "different"})
    elif fault == "unknown":
        dataset.tasks.pop()
    elif fault == "empty":
        dataset.tasks[0]["__index_level_0__"] = "  "
    else:
        for row in dataset.rows:
            row["task_index"] = float(row["task_index"]) + .5
    with pytest.raises(ValueError):
        dataset.read()


def test_missing_recorded_field_is_rejected(dataset):
    for row in dataset.rows:
        del row["object_position.green_block"]
    with pytest.raises(ValueError, match="green_block"):
        dataset.read()


def test_out_of_order_whole_episodes_are_rejected(dataset):
    for row in dataset.rows:
        row["episode_index"] = 1 - row["episode_index"]
    with pytest.raises(ValueError, match="order"):
        dataset.read()


def _sample():
    """34 actions with a 5-step prefix outside the replay and a final 30-step hold."""
    n = 34
    actions = np.arange(n * 8, dtype=np.float32).reshape(n, 8) / 1000
    actions[:, 7] = 1
    actions[1:4, 7] = -1
    q = np.arange((n + 1) * 9, dtype=np.float32).reshape(n + 1, 9) / 100
    q[:, 7:9] = .04
    row = dict(id=7, state=q[:-1].copy(), action=actions.copy(), case={"instruction": "stack"})
    warmup = np.zeros((5, len(data.CONTACTS)), dtype=np.float32)
    warmup[1, -1] = 12.
    stable = np.maximum(0, np.arange(1, n + 1) - 4)
    t = dict(q=q, dq=np.zeros_like(q), action=actions, step=np.arange(1, n + 1),
             done=np.zeros(n, dtype=bool), success=stable >= 30, stable_steps=stable,
             warmup_contacts=warmup)
    for name in data.BLOCKS:
        t[name] = np.zeros((n, 13), dtype=np.float32)
        t[name][:, :4] = [3.25, .8, .36, 1.]
        t[name][:, 0] += np.arange(n) * .001
        if name == "red_block":
            t[name][2:, 2] += .04
        row[name] = t[name][:, :3].copy()
    for name in data.CONTACTS + data.MEASURES:
        t[name] = np.zeros(n, dtype=np.float32)
    t["measurement_valid"][:] = 1
    t["up_offset_m"][:] = .036955
    t["finger_open_sum_m"] = q[1:, 7:9].sum(axis=1)
    t["tcp_clearance_m"][4:] = .06
    t["rear_wall_N"][3] = 8.
    t["left_roof_N"][0:4] = .3
    t["right_roof_N"][1:4] = .4
    t["roof_on_bridge_z_N"][4:] = .98
    t["bridge_on_table_z_N"][4:] = 1.96
    return row, t


def _summary(row, trace):
    return data.summarize(row, trace, trace["warmup_contacts"][:, -1], 30, 1 / 60)


def test_pre_action_joints_post_action_objects_and_one_based_events(tmp_path):
    row, t = _sample()
    t["q"][-1, 2] += .5  # No recorded pre-action state exists after the final action.
    result = _summary(row, t)
    assert result["valid"] and result["final_sustained_ok"] and result["verified_physical_end"]
    assert result["first_sustained_step"] == 34
    assert result["first_sustained_s"] == pytest.approx(34 / 60)
    assert result["first_bilateral_step"] == 2 and result["bilateral_steps"] == 3
    assert result["first_lift_30mm_step"] == 3
    assert result["warmup_wall_peak_N"] == 12. and result["first_wall_step"] == 4
    assert result["q_mae_rad"] == 0. and result["max_q_error_rad"] == 0.
    assert result["red_block_error_mm"]["max"] == 0.
    assert result["action_sha256"] == hashlib.sha256(row["action"].astype("<f4").tobytes()).hexdigest()
    t["q"][4, 0] += .1
    t["q"][5, 0] += .2
    t["red_block"][-1, 1] += .007
    result = _summary(row, t)
    assert result["first_five_max_error_rad"] == pytest.approx(.1)
    assert result["max_q_error_rad"] == pytest.approx(.2)
    assert result["red_block_error_mm"]["end"] == pytest.approx(7., abs=1e-4)
    data.write_json(tmp_path / "summary.json", result)
    assert json.loads((tmp_path / "summary.json").read_bytes()) == result


@pytest.mark.parametrize(("field", "lost"), [
    ("roof_on_bridge_z_N", 0.), ("bridge_on_table_z_N", 0.), ("roof_on_table_z_N", .1),
    ("left_roof_N", .1), ("right_roof_N", .1), ("fingers_bridge_N", .1),
])
def test_one_bad_step_of_the_final_30_breaks_physical_support(field, lost):
    row, t = _sample()
    t[field][-30] = lost
    out = _summary(row, t)
    assert out["final_sustained_ok"]
    assert out["last_terminal_support_steps"] == 29
    assert not out["verified_physical_end"]


def test_initial_success_does_not_hide_terminal_collapse():
    row, t = _sample()
    t["stable_steps"][:] = np.arange(1, 35)
    t["stable_steps"][-1] = 0
    t["success"] = t["stable_steps"] >= 30
    t["tcp_clearance_m"][:] = .06
    t["red_speed_m_s"][-1] = .03
    result = _summary(row, t)
    assert result["first_sustained_step"] == 30
    assert not result["final_sustained_ok"] and not result["verified_physical_end"]


def test_counter_can_restart_and_continue_past_threshold():
    row, t = _sample()
    t["stable_steps"][:] = [1, 2, 0, *range(1, 32)]
    t["success"] = t["stable_steps"] >= 30
    t["tcp_clearance_m"][:] = .06
    t["tcp_clearance_m"][2] = 0.
    result = _summary(row, t)
    assert result["first_sustained_step"] == 33
    assert result["final_stable_steps"] == result["max_stable_steps"] == 31
    assert result["verified_physical_end"]


@pytest.mark.parametrize(("field", "bad"), [
    ("span_offset_m", -.016), ("thick_offset_m", .013), ("up_offset_m", .046),
    ("support_gap_m", .002), ("lowest_gap_m", -.002), ("green_tilt_deg", 11.),
    ("red_tilt_deg", 11.), ("yaw_align_deg", 16.), ("finger_open_sum_m", .04),
    ("tcp_clearance_m", 0.), ("green_speed_m_s", .015), ("red_speed_m_s", .015),
])
def test_one_bad_measurement_cannot_hide_behind_a_valid_counter(field, bad):
    row, t = _sample()
    t[field][-15] = bad
    with pytest.raises(ValueError, match="stable-step"):
        _summary(row, t)


def test_missing_a_measured_hold_is_also_an_integrity_error():
    row, t = _sample()
    t["stable_steps"][:] = 0
    t["success"][:] = False
    with pytest.raises(ValueError, match="stable-step"):
        _summary(row, t)


@pytest.mark.parametrize("fault", ["start_at_threshold", "skip", "freeze", "negative"])
def test_impossible_history_even_with_matching_success_flags_is_rejected(fault):
    row, t = _sample()
    count = t["stable_steps"]
    if fault == "start_at_threshold":
        count[:] = np.arange(30, 64)
    elif fault == "skip":
        count[8:] += 1
    elif fault == "freeze":
        count[:] = np.minimum(np.arange(1, 35), 30)
    else:
        count[0] = -1
    t["success"] = count >= 30
    with pytest.raises(ValueError, match="stable-step"):
        _summary(row, t)


@pytest.mark.parametrize("field", ["step", "action", "dq", "done", "stable_steps", "success", "red_block",
                                   "green_block", "roof_on_bridge_z_N", "measurement_valid", "tcp_clearance_m"])
def test_short_arrays_cannot_broadcast_into_a_complete_replay(field):
    row, t = _sample()
    t[field] = t[field][:1]
    with pytest.raises(ValueError, match=field):
        _summary(row, t)


@pytest.mark.parametrize("fault", ["warmup_count", "warmup_value", "reset", "recorded_state", "recorded_object"])
def test_offline_validation_rejects_mismatched_or_interrupted_evidence(fault):
    row, t = _sample()
    wall = t["warmup_contacts"][:, -1].copy()
    if fault == "warmup_count":
        wall = wall[:-1]
    elif fault == "warmup_value":
        wall[1] = 0.
    elif fault == "reset":
        t["done"][-1] = True
    elif fault == "recorded_state":
        row["state"] = row["state"][:1]
    else:
        row["green_block"] = row["green_block"][:1]
    with pytest.raises(ValueError):
        data.summarize(row, t, wall, 30, 1 / 60)


@pytest.mark.parametrize(("hold", "dt"), [(0, 1/60), (1.5, 1/60), (30, 0.), (30, np.nan)])
def test_bad_hold_or_timebase_is_rejected(hold, dt):
    row, t = _sample()
    with pytest.raises(ValueError):
        data.summarize(row, t, t["warmup_contacts"][:, -1], hold, dt)


def test_nonfinite_counter_cannot_be_claimed_as_a_valid_hold():
    row, t = _sample()
    t["stable_steps"] = t["stable_steps"].astype(float)
    t["stable_steps"][20] = np.nan
    out = _summary(row, t)
    assert not out["valid"] and not out["verified_physical_end"]
    assert out["max_stable_steps"] is None and out["final_stable_steps"] is None
    json.dumps(out, allow_nan=False)


@pytest.mark.parametrize(("field", "value"), [("measurement_valid", 0.), ("support_gap_m", np.nan),
                                               ("rear_wall_N", np.nan)])
def test_incomplete_sensor_data_is_invalid_and_json_safe(field, value):
    row, t = _sample()
    t[field][-1] = value
    result = _summary(row, t)
    assert not result["valid"] and result["first_sustained_step"] is None
    assert result["final_sustained_ok"] is None and not result["verified_physical_end"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("fault", ["missing_step", "duplicate_step", "command", "reordered", "missing_q", "status"])
def test_replay_integrity_errors_raise(fault):
    row, t = _sample()
    if fault == "missing_step":
        t["step"][8:] += 1
    elif fault == "duplicate_step":
        t["step"][8] = 8
    elif fault == "command":
        t["action"][7, 2] += 1e-5
    elif fault == "reordered":
        t["action"][[3, 4]] = t["action"][[4, 3]]
    elif fault == "missing_q":
        t["q"] = t["q"][:-1]
    else:
        t["success"][-1] = False
    with pytest.raises(ValueError):
        _summary(row, t)


@pytest.mark.parametrize("eps", [[0, 0], [0, 4], []])
def test_common_rejects_duplicate_unknown_or_empty_episodes(eps):
    with pytest.raises(ValueError):
        replay._batches(NS(start="common", episodes=eps, num_envs=1), {0: {}, 1: {}})


def test_historical_keeps_empty_slot_without_reusing_a_saved_demo():
    args = NS(start="historical", attempts=4, seed=123, num_envs=2, episodes=None)
    samples = replay.order.light_sequence(123, 4)
    rows = {i: {"id": i, "case": {"lighting": samples[k]}} for i, k in enumerate([0, 2, 3])}
    assert replay._batches(args, rows) == [[rows[0], None], [rows[1], rows[2]]]
    with pytest.raises(ValueError):  # entire second round missing
        replay._batches(args, {0: rows[0]})
    with pytest.raises(ValueError):  # duplicate observation
        replay._batches(args, {0: rows[0], 1: rows[0]})
    with pytest.raises(ValueError):  # order of saved scenes disagrees with reset order
        replay._batches(args, {0: rows[1], 1: rows[0]})


@pytest.mark.parametrize("mismatch", [None, "xy", "text", "lighting"])
def test_historical_prefix_only_runs_for_a_matching_scene(monkeypatch, mismatch):
    torch = pytest.importorskip("torch")
    row, _ = _sample()
    row["case"]["lighting"] = [5100., 5600.]
    scene = type("Scene", (dict,), {"env_origins": torch.tensor([[0., 4., 0.]])})()
    for key in data.BLOCKS:
        pos = torch.from_numpy(row[key][:1]) + scene.env_origins
        scene[key] = NS(data=NS(root_pos_w=pos))
    if mismatch == "xy":
        scene["green_block"].data.root_pos_w[0, 1] += .001
    calls = []
    text = "other" if mismatch == "text" else "stack"
    lights = [5100., 5500. if mismatch == "lighting" else 5600.]
    env = NS(num_envs=1, scene=scene, cfg=NS(task_text=lambda *_: text),
             reset=lambda: calls.append("reset"), step=lambda _: calls.append("step"))
    teacher = NS(reset=lambda: calls.append("teacher"), advance=lambda: calls.append("advance"),
                 get_action=lambda _: torch.full((1, 8), calls.count("advance")))
    contacts = NS(sample=lambda: torch.zeros(1, len(data.CONTACTS)))
    success = NS(reset_stability_counter=lambda _: calls.append("score_reset"))
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly", NS(startup=NS(WARMUP_STEPS=5),
                                                                         success=success))
    monkeypatch.setitem(sys.modules, "simulator.utils.scene_factors", NS(light_values=lambda *_: [lights]))
    if mismatch:
        with pytest.raises(RuntimeError, match="mismatch"):
            replay._start(env, [row], "historical", 123, teacher, contacts)
        assert calls == ["reset", "teacher"]
        return
    states, warm = replay._start(env, [row], "historical", 123, teacher, contacts)
    assert calls == ["reset", "teacher"] + ["step", "advance"] * 5 + ["score_reset"]
    assert warm.shape == (5, 1, len(data.CONTACTS))
    assert states[0]["reset_to_saved_xy_mm"] < .001
    assert states[0]["diagnostic_prefix"] == [[k] * 8 for k in range(5)]


@pytest.mark.parametrize("mode", ["common", "first-state"])
def test_start_never_consumes_an_extra_physics_step(monkeypatch, mode):
    torch = pytest.importorskip("torch")
    row, t = _sample()
    calls = []

    def reset_cases(env, cases, seed, on_step):
        assert cases == [row["case"]] and seed == 123
        for _ in range(5):
            calls.append("home")
            on_step(env)
        return [{}]

    class Scene(dict):
        def write_data_to_sim(self):
            calls.append("write")

    def override(q, dq):
        np.testing.assert_array_equal(q.numpy(), row["state"][:1])
        assert not dq.any()
        calls.append("override")

    robot = NS(write_joint_state_to_sim=override, set_joint_position_target=lambda _: None,
               set_joint_velocity_target=lambda _: None)
    env = NS(device="cpu", scene=Scene(robot=robot), sim=NS(forward=lambda: calls.append("forward")))
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly", NS(startup=NS(reset_cases=reset_cases)))
    contacts = NS(sample=lambda: torch.zeros(1, len(data.CONTACTS)))
    states, warm = replay._start(env, [row], mode, 123, None, contacts)
    assert warm.shape == (5, 1, len(data.CONTACTS))
    expected = ["home"] * 5
    if mode == "first-state":
        expected += ["override", "write", "forward"]
        np.testing.assert_array_equal(states[0]["diagnostic_q_override"], t["q"][0])
    else:
        assert "diagnostic_q_override" not in states[0]
    assert calls == expected


@pytest.mark.parametrize("fault", [None, "tick_gap", "reset", "command_changed", "interruption"])
def test_replay_loop_checks_executed_command_and_terminal_state(monkeypatch, tmp_path, fault):
    """Exercise the actual CPU logging loop with mutable simulator-style buffers."""
    torch = pytest.importorskip("torch")
    row, trace = _sample()
    buf = {key: torch.as_tensor(v) for key, v in trace.items()}
    robot = NS(joint_pos=buf["q"][:1].clone(), joint_vel=buf["dq"][:1].clone())
    env = NS(num_envs=1, device="cpu", episode_length_buf=torch.tensor([5]), step_dt=1/60,
             scene={"robot": NS(data=robot)}, action_manager=NS(action=torch.zeros(1, 8)), frame=-1)
    env.scene = type("Scene", (dict,), {"env_origins": torch.zeros(1, 3)})(env.scene)

    def step(action):
        env.frame += 1
        j = env.frame
        env.episode_length_buf += 2 if fault == "tick_gap" and j == 4 else 1
        env.action_manager.action.copy_(action)
        if fault == "command_changed" and j == 7:
            env.action_manager.action[0, 1] += 0.01
        robot.joint_pos.copy_(buf["q"][j+1])
        for name in data.BLOCKS:
            obj = buf[name][j:j+1]
            env.scene[name] = NS(data=NS(root_pos_w=obj[:, :3], root_quat_w=obj[:, 3:7],
                                         root_lin_vel_w=obj[:, 7:10], root_ang_vel_w=obj[:, 10:13]))
        return None, None, torch.tensor([fault == "reset" and j == 9]), torch.tensor([False]), {}

    def score(env):
        j = env.frame
        env._house_assembly_stable_steps = buf["stable_steps"][j:j+1]
        env._house_assembly_metrics = {k: buf[k][j:j+1] for k in data.MEASURES}
        return buf["success"][j:j+1]

    env.step = step
    monkeypatch.setitem(sys.modules, "simulator.tasks.house_assembly",
                        NS(success=NS(update_house_stability=score, DEFAULT_SETTLE_STEPS=30)))
    monkeypatch.setattr(replay, "_start", lambda *args: ([{}], buf["warmup_contacts"][:, None, :]))
    app = NS(is_running=lambda: not (fault == "interruption" and env.frame == 3))
    contacts = NS(sample=lambda: torch.stack([buf[k][env.frame] for k in data.CONTACTS])[None])
    run = replay._run_batch(env, app, [row], "common", 123, None, contacts, tmp_path, False)
    if fault:
        error = RuntimeError if fault in ("reset", "interruption") else ValueError
        with pytest.raises(error):
            list(run)
        assert not list(tmp_path.glob("*.npz"))
        return
    result, = list(run)
    assert result["verified_physical_end"] and result["first_sustained_step"] == 34
    saved = tmp_path / result["trace_file"]
    assert data.digest(saved) == result["trace_sha256"]
    with np.load(saved, allow_pickle=False) as actual:
        for key, expected in trace.items():
            np.testing.assert_array_equal(actual[key], expected)
