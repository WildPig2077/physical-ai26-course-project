"""Fixed-case evaluator tests. CPU only, no application launch or policy rollout."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from scripts.advanced import eval_house_assembly_paired as paired
from scripts.advanced import house_assembly_evidence as evidence

ROOT = Path(__file__).resolve().parents[1]
SPLITS = ROOT / "docs/advanced-level/splits"
CASE = json.loads((SPLITS / "dev_cases.json").read_bytes())["cases"][0]


def state(case=CASE, seed=42):
    pos = {key: [*case[key.split("_")[0] + "_xy"], 0.40] for key in evidence.BLOCKS}
    return dict(
        joint_pos=[0.0]*9, joint_vel=[0.0]*9, object_position=pos, seed=seed,
        object_quat_wxyz={key: [1, 0, 0, 0] for key in pos},
        object_lin_vel={key: [0.0]*3 for key in pos}, object_ang_vel={key: [0.0]*3 for key in pos},
        lighting=list(case["lighting"]), light_color_rgb=[.75]*3, instruction=case["instruction"],
        reset={"object_position": copy.deepcopy(pos)}, warmup_steps=5,
        robot_base=dict(pos=[3.3, .35, .28], rot=[1, 0, 0, 0]),
        cameras={k: dict(frame=1, shape=[480, 640, 3], update_period_s=1/30, pos_m=[0.0]*3,
                         quat_wxyz=[1, 0, 0, 0], intrinsics=np.eye(3).tolist(), rgb_sha256="abc")
                 for k in evidence.CAMERAS},
    )


def test_frozen_case_identity_and_seeding(tmp_path):
    seeds = {}
    for name, count in (("dev_cases.json", 20), ("heldout_cases.json", 30)):
        cases, meta = evidence.read_cases(SPLITS / name)
        assert len(cases) == meta["split_count"] == count
        for case in reversed(cases):
            seeds[case["case_id"]] = evidence.case_seed(meta["seed"], case["case_id"])
        for case in cases:
            assert evidence.case_seed(meta["seed"], case["case_id"]) == seeds[case["case_id"]]
    assert len(set(seeds.values())) == 50
    path = tmp_path / "dev_cases.json"
    path.write_bytes((SPLITS / path.name).read_bytes().replace(b"\r\n", b"\n"))
    with pytest.raises(ValueError, match="manifest"):
        evidence.read_cases(path)
    (tmp_path / "sha256.json").write_bytes((SPLITS / "sha256.json").read_bytes())
    assert evidence.read_cases(path)[1]["cases_lf_sha256"] == evidence.read_cases(SPLITS/path.name)[1]["cases_lf_sha256"]
    path.write_bytes(path.read_bytes().replace(b"5000.0", b"5111.0"))
    with pytest.raises(ValueError, match="manifest"):
        evidence.read_cases(path)


@pytest.mark.parametrize("wrong", ["duplicate", "count", "nonfinite", "delta"])
def test_reject_malformed_cases(tmp_path, wrong):
    cases = json.loads((SPLITS / "dev_cases.json").read_bytes())
    if wrong == "duplicate":
        cases["cases"][0]["case_id"] = cases["cases"][1]["case_id"]
    elif wrong == "count":
        cases["count"] = 999
    elif wrong == "nonfinite":
        cases["cases"][0]["lighting"][0] = float("nan")
    else:
        cases["cases"][0]["delta_xy"][0] += 0.01
    path = tmp_path / "custom.json"
    path.write_text(json.dumps(cases))
    with pytest.raises(ValueError):
        evidence.read_cases(path)


def test_actual_start_separates_pixel_noise_and_physical_drift():
    start = state()
    baseline = evidence.validate_start(start, CASE, 42)
    start["cameras"]["front"]["rgb_sha256"] = "changed"
    assert evidence.validate_start(start, CASE, 42) == baseline
    start["joint_pos"][2] += .003
    assert evidence.validate_start(start, CASE, 42) != baseline
    start["joint_pos"][2] = 0.0
    start["object_position"]["red_block"][1] += .0002
    assert evidence.validate_start(start, CASE, 42) != baseline
    assert start["xy_drift_m"]["red_block"] == pytest.approx(.0002)
    start["reset"]["object_position"]["green_block"][0] += .001
    with pytest.raises(evidence.InvalidCase, match="reset XY"):
        evidence.validate_start(start, CASE, 42)


@pytest.mark.parametrize("bad", ["light", "instruction", "seed", "frame", "velocity"])
def test_bad_measurement_cannot_be_paired(bad):
    start = state()
    if bad == "light":
        start["lighting"][1] += 100
    elif bad == "instruction":
        start["instruction"] = "wrong"
    elif bad == "seed":
        start["seed"] += 1
    elif bad == "frame":
        start["cameras"]["wrist"]["frame"] = 0
    else:
        start["joint_vel"][0] = float("nan")
    with pytest.raises(evidence.InvalidCase):
        evidence.validate_start(start, CASE, 42)


def test_t039_includes_last_state_and_uses_separate_velocity_samples():
    dt = 1/60
    t = np.arange(31)[:, None]*dt
    trace = dict(step=np.arange(31), action=np.zeros((30, 8)),
                 joint_pos=np.tile(2*t**3/6, (1, 9)), joint_vel=np.tile(7*t**2/2, (1, 9)))
    trace["joint_pos"][:, -2:] = 100*np.sin(15*t)
    out = evidence.score_trace(trace, dt, success=True)
    assert out["rms_jerk_rad_s3"] == pytest.approx(7)
    assert out["cum_jerk_rad_s2"] == pytest.approx(2*28/60)
    assert out["completion_time_s"] == pytest.approx(.5)
    assert evidence.score_trace(trace, dt, success=False)["cum_jerk_rad_s2"] is None
    del trace["joint_vel"]
    missing = evidence.score_trace(trace, dt, success=True)
    assert missing["rms_jerk_rad_s3"] is None
    assert missing["cum_jerk_rad_s2"] == out["cum_jerk_rad_s2"]
    trace["step"][-1] = 29
    with pytest.raises(evidence.InvalidCase):
        evidence.score_trace(trace, dt, success=True)


def test_release_is_measured_and_not_assumed_from_command():
    trace = dict(step=np.arange(5), action=np.zeros((4, 8)), finger_open_sum_m=np.array([.08, .05, .05, .04, .07]),
                 red_position=np.zeros((5, 3)), green_position=np.zeros((5, 3)), planar_error_m=np.array([.2, .2, .1, .01, .01]),
                 green_tilt_deg=np.zeros(5), red_tilt_deg=np.zeros(5))
    trace["action"][:, 7] = [-1, -1, 1, 1]
    trace["red_position"][2:, 2] = .1
    events, reason = evidence.events(trace, .065, False)
    assert (events["first_lift"], events["first_reopen_command"], events["first_open_after_close"]) == (2, 3, 4)
    assert reason == "timeout_unresolved"
    trace["finger_open_sum_m"][-1] = .05
    assert evidence.events(trace, .065, False)[1] == "no_measured_reopening"


def test_invalid_never_counted_as_failure_or_a_complete_split():
    invalid = dict(status="invalid", case_id="1", category="left", succeeded=None)
    out = evidence.aggregate([invalid], 2, 3)
    assert (out["valid_cases"], out["invalid_cases"], out["missing_cases"]) == (0, 1, 1)
    assert not out["complete"] and out["success_rate"] is None and out["by_category"]["left"]["rate"] is None
    bad = dict(status="failed", case_id="2", category="right", succeeded=False, failure_mode="no_lift")
    assert evidence.aggregate([bad], 1, 2)["complete"] is False
    assert evidence.aggregate([invalid, bad], 2, 2)["success_rate"] == 0
    with pytest.raises(ValueError, match="Duplicate"):
        evidence.aggregate([invalid]*2, 2, 2)


def test_real_store_compare_accepts_measured_factors_and_skips_invalid(tmp_path, monkeypatch):
    dv = pytest.importorskip("data_verification")
    from data_verification.rollout_log import read_rollout_log
    from test_relative_pose_coverage import _write_house_dataset

    monkeypatch.syspath_prepend(str(ROOT / "packages/simulator/src"))
    cases, split = evidence.read_cases(SPLITS / "dev_cases.json")
    args = NS(model_dir=tmp_path, out_dir=tmp_path, rollout_log=tmp_path/"measured.jsonl",
              device="cpu", action_horizon=1, episode_length_s=20.0)
    env = NS(cfg=NS(decimation=1), step_dt=1/60, reset=lambda **kw: None)
    policy = NS(config=NS(chunk_size=100))
    monkeypatch.setattr(paired, "_load_policy", lambda *a: (policy, {}))
    monkeypatch.setattr(paired, "_header", lambda *a: dict(split, eval_file="test.py", eval_sha256="1"*64))

    def run(env, policy, stats, case, rec, *unused):
        if rec["episode"] == 2:
            raise evidence.InvalidCase("missing TCP")
        start = state(case, rec["case_seed"])
        start["object_position"]["red_block"][0] += 0.0001
        rec.update(start=start, start_sha256=evidence.validate_start(start, case, rec["case_seed"]))
        good = rec["episode"] == 0
        rec.update(status="succeeded" if good else "failed", succeeded=good, failure_mode=None if good else "no_lift",
                   termination_reason="sustained_stack" if good else "timeout")

    monkeypatch.setattr(paired, "_run_case", run)
    with pytest.raises(RuntimeError, match="Invalid measurements"):
        paired._evaluate(env, args, split, cases[:3], None, None)
    summary = json.loads((tmp_path / "summary.json").read_bytes())
    assert summary["valid_cases"] == 2 and summary["invalid_cases"] == 1
    assert not summary["complete"] and summary["success_rate"] == 0.5
    log = read_rollout_log(args.rollout_log)
    assert log.aborted == 1 and log.finished == 2 and log.successes == 1
    assert log.runs[0].object_positions["red_block"][0] == pytest.approx(CASE["red_xy"][0]+0.0001)
    assert log.runs[0].lighting["rect_light"] == tuple(CASE["lighting"])
    assert log.runs[0].instruction == CASE["instruction"]
    data = _write_house_dataset(tmp_path/"demo", [((3.25, .8), (3.40, .81))]*6)
    store, _ = dv.ingest_dataset(data, tmp_path/"stores", task=paired.TASK)
    specs = [ROOT/"docs/advanced-level/specs"/name for name in ("object_pose.ttl", "relative_pose.ttl")]
    result, = dv.compare_store(store, specs, [args.rollout_log]).combined
    assert not result.skipped and len(result.axes) == 2
    assert result.runs == 2 and result.successes == 1


def test_host_card_id_does_not_equate_matching_ordinals_or_expose_identifiers():
    token = paired._host_card_id("unit-test-host", "GPU-12345678")
    assert len(token) == 64 and "unit-test-host" not in token and "GPU-" not in token
    assert token == paired._host_card_id("unit-test-host", "12345678")
    assert token != paired._host_card_id("unit-test-host", "GPU-87654321")
    assert token != paired._host_card_id("other-host", "GPU-12345678")
    assert paired._host_card_id("", "GPU-12345678") is None
    assert paired._host_card_id("host", "GPU-0000-0000") is None
    assert paired._host_card_id("host", None) is None


@pytest.mark.parametrize("reject", [None, 0, 2])
def test_fake_env_preserves_first_and_last_states_and_action_clock(tmp_path, monkeypatch, reject):
    torch = pytest.importorskip("torch")
    monkeypatch.syspath_prepend(str(ROOT / "packages/simulator/src"))
    initial = state()

    class Scene(dict):
        env_origins = torch.zeros((1, 3))

    class Camera:
        def __init__(self):
            rgb = torch.zeros((1, 480, 640, 3), dtype=torch.uint8)
            rgb[0, 0, 0, 0] = 100
            self.cfg = NS(update_period=1/30)
            self.data = NS(output={"rgb": rgb}, pos_w=torch.zeros((1, 3)),
                           quat_w_world=torch.tensor([[1., 0., 0., 0.]]), intrinsic_matrices=torch.eye(3)[None])
            self.frame = torch.tensor([99])

        def reset(self):
            self.frame.zero_()

        def update(self, dt, force_recompute):
            assert dt == 0 and force_recompute
            self.frame += 1

    scene = Scene(front=Camera(), wrist=Camera())
    for name in evidence.BLOCKS:
        scene[name] = NS(data=NS(root_pos_w=torch.tensor([initial["object_position"][name]]),
                                 root_quat_w=torch.tensor([[1., 0., 0., 0.]])))
    robot = NS(joint_pos=torch.zeros((1, 9)), joint_vel=torch.zeros((1, 9)),
               root_pos_w=torch.tensor([[3.3, .35, .28]]), root_quat_w=torch.tensor([[1., 0., 0., 0.]]))
    scene["robot"] = NS(data=robot)
    metrics = {key: torch.zeros(1) for key in paired.SCALARS}
    metrics["measurement_valid"] = torch.tensor([True])
    env = NS(scene=scene, step_dt=1/60, episode_length_buf=torch.tensor([5]), sim=NS(render=lambda: None),
             _house_assembly_measurement_invalid=torch.tensor([False]), _house_assembly_metrics=metrics)

    def step(action):
        assert action.shape == (1, 8)
        env.episode_length_buf += 1
        robot.joint_pos += .01
        robot.joint_vel += .02
        return None, None, [False], [False], None

    env.step = step
    policy = NS(reset=lambda: None)
    success = NS(DEFAULT_SETTLE_STEPS=30, MIN_FINGER_OPEN_SUM_M=.065, reset_stability_counter=lambda e: None,
                 house_stack_metrics=lambda e: metrics, update_house_stability=lambda e, **kw: e.episode_length_buf == 35)
    def refresh(e):
        for key in evidence.CAMERAS:
            e.scene[key].reset()
            e.scene[key].update(0, force_recompute=True)

    startup = NS(reset_case=lambda *a, **kw: initial, refresh_first_observation=refresh)
    chunk = torch.arange(40).reshape(1, 5, 8).float()
    if reject is not None:
        chunk[0, reject, 1] = torch.nan
        chunk[0, reject, 7] = torch.inf
    monkeypatch.setattr(paired, "_infer", lambda *a: chunk)
    args = NS(action_horizon=4, out_dir=tmp_path)
    rec = dict(episode=7, case_seed=42)
    paired._run_case(env, policy, {}, CASE, rec, args, 1200, startup, success)
    if reject is not None:
        assert rec["status"] == "failed" and rec["termination_reason"] == "invalid_policy_action"
        assert rec["steps"] == reject == rec["events"]["terminal"]
        assert rec["first_success_step"] is rec["completion_time_s"] is None
        assert rec["rejected_channels"] == [1, 7] and rec["rejected_command_step"] == reject+1
        assert int(env.episode_length_buf[0]) == 5+reject
        with np.load(tmp_path/rec["trace_file"], allow_pickle=False) as trace:
            assert trace["action"].shape == (reject, 8) and np.isfinite(trace["action"]).all()
            assert trace["joint_pos"].shape == (reject+1, 9)
            np.testing.assert_array_equal(np.flatnonzero(trace["rejected_nonfinite"]), [1, 7])
        return
    assert rec["status"] == "succeeded" and rec["completion_time_s"] == .5 and rec["inferences"] == 8
    assert rec["total_sim_time_s"] == 35/60
    assert rec["start"]["cameras"]["wrist"]["frame"] == 1
    with np.load(tmp_path/rec["trace_file"], allow_pickle=False) as trace:
        assert trace["joint_pos"].shape == (31, 9) and trace["action"].shape == (30, 8)
        assert trace["joint_pos"][0, 0] == 0 and trace["joint_pos"][-1, 0] == pytest.approx(.3)
        assert trace["joint_vel"][-1, 0] == pytest.approx(.6)
        np.testing.assert_array_equal(trace["action"][:6, 0], [0, 8, 16, 24, 0, 8])
        np.testing.assert_array_equal(trace["step"], np.arange(31))
