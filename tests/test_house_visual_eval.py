"""No renderer needed. Verify command timing, force semantics and raw RGB integrity."""

from __future__ import annotations

import json
from types import SimpleNamespace as NS

import numpy as np
import pytest
from PIL import Image

from scripts.advanced import audit_house_visual_il as audit
from scripts.advanced import eval_house_visual_il as live
from test_house_assembly_paired import ROOT, state


def test_wall_and_support_report_separates_warmup_and_unscored_start():
    warm = np.zeros((5, 7))
    warm[2, 6] = 9
    forces = np.zeros((31, 7))
    forces[0, 6] = 8
    forces[1:, :2] = (1, 2)
    result = live.contact_report(forces, warm, True)
    assert result["verified_physical_end"] and result["last_terminal_support_steps"] == 30
    assert result["action_wall_steps"] == 0 and result["warmup_wall_peak_N"] == 9
    assert not live.contact_report(forces, warm, False)["verified_physical_end"]
    assert not live.contact_report(forces[:-1], warm, True)["verified_physical_end"]
    for column in range(2, 6):
        forces[30, column] = .01
        result = live.contact_report(forces, warm, True)
        assert result["last_terminal_support_steps"] == 29 and not result["verified_physical_end"]
        forces[30, column] = 0
    forces[3:6, 6] = .5
    result = live.contact_report(forces, warm, True)
    assert (result["first_wall_step"], result["action_wall_steps"], result["peak_wall_N"]) == (3, 3, .5)
    forces[15, 6] = np.nan
    with pytest.raises(live.InvalidCase):
        live.contact_report(forces, warm, False)


def test_archive_retains_each_new_rgb_and_rejects_intervening_frame_damage(tmp_path, monkeypatch):
    path = tmp_path / "ep000_rgb.npz"
    archive = live.RGBArchive(path)
    scene = {name: NS(frame=[1]) for name in live.CAMERAS}
    monkeypatch.setattr(live.paired, "_rgb", lambda cam: np.full((480, 640, 3), cam.frame[0], np.uint8))
    with archive.file:
        for i in (1, 1, 2, 2, 3):
            for c in scene.values():
                c.frame[0] = i
            archive.capture(scene)
    row = dict(episode=0, start={"cameras": {}}, **archive.metadata())
    for name in scene:
        row["start"]["cameras"][name] = dict(rgb_sha256=live.evidence.sha256(np.ones((480, 640, 3), np.uint8)))
        Image.fromarray(archive.frames[name]).save(tmp_path/f"ep000_end_{name}.png")
    frames = np.repeat((np.arange(5)//2 + 1)[:, None], 2, axis=1)
    assert audit.verify_rgb(tmp_path, row, frames) == 6
    with np.load(path, allow_pickle=False) as data:
        changed = dict(data)
    changed["wrist_0002"][0, 1, 2] += 1
    np.savez(path, **changed)
    with pytest.raises(ValueError, match="stream digest"):
        audit.verify_rgb(tmp_path, row, frames)
    del changed["wrist_0002"]
    np.savez(path, **changed)
    with pytest.raises(ValueError, match="missing"):
        audit.verify_rgb(tmp_path, row, frames)


@pytest.mark.parametrize("kind", ["vision", "act"])
def test_live_and_offline_follow_identical_step_and_observation_clock(kind, tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.syspath_prepend(str(ROOT / "packages/simulator/src"))
    cases, split = live.evidence.read_cases(live.DEV)
    case = cases[0]
    seed = live.evidence.case_seed(split["seed"], case["case_id"])
    start = state(case, seed)
    start["joint_pos"][7:] = [.04, .04]
    start["reset"]["joint_pos"] = start["joint_pos"].copy()
    start["warmup_action"] = [0.]*7 + [1.]

    class Scene(dict):
        env_origins = torch.zeros(1, 3)

    scene = Scene()
    for name in live.CAMERAS:
        rgb = torch.zeros(1, 480, 640, 3, dtype=torch.uint8)
        rgb[0, 0, 0, :] = 1
        scene[name] = NS(frame=torch.tensor([1]), cfg=NS(update_period=1/30),
                         data=NS(output={"rgb": rgb}, pos_w=torch.zeros(1, 3),
                                 quat_w_world=torch.tensor([[1., 0., 0., 0.]]), intrinsic_matrices=torch.eye(3)[None]))
    for name in live.evidence.BLOCKS:
        scene[name] = NS(data=NS(root_pos_w=torch.tensor([start["object_position"][name]], dtype=torch.float64),
                                 root_quat_w=torch.tensor([[1., 0., 0., 0.]])))
    q = torch.tensor([start["joint_pos"]], dtype=torch.float64)
    scene["robot"] = NS(data=NS(joint_pos=q, joint_vel=torch.zeros_like(q), root_pos_w=torch.zeros(1, 3),
                                 root_quat_w=torch.tensor([[1., 0., 0., 0.]])))
    env = NS(device="cpu", scene=scene, step_dt=1/60, episode_length_buf=torch.tensor([5]),
             _house_assembly_measurement_invalid=torch.tensor([False]))
    metrics = {k: torch.zeros(1) for k in live.paired.SCALARS}
    metrics.update(measurement_valid=torch.tensor([True]), up_offset_m=torch.tensor([.036955]),
                   finger_open_sum_m=torch.tensor([.08]), tcp_clearance_m=torch.tensor([.05]))
    env._house_assembly_metrics = metrics
    forces = NS(sample=lambda: torch.tensor([[1., 2., 0., 0., 0., 0., 0.]]))

    def reset(*a, **kwargs):
        for _ in range(5):
            kwargs["on_step"](env)
        return start

    def step(command):
        assert command.shape == (1, 8)
        env.episode_length_buf += 1
        i = int(env.episode_length_buf[0])-5
        q[:, 0] = i/100
        if i % 2 == 0:
            for name in live.CAMERAS:
                scene[name].frame += 1
                scene[name].data.output["rgb"][0, 0, 0, :] += 1
        return None, None, [False], [False], None

    calls = []

    def vision(front, wrist, joints):
        assert front.shape == wrist.shape == (480, 640, 3) and joints.shape == (9,)
        calls.append((float(joints[0]), int(front[0, 0, 0])))
        return np.zeros(8, np.float32)

    def infer(*args):
        calls.append((float(q[0, 0]), int(scene["wrist"].frame[0])))
        return torch.zeros(1, 100, 8)

    env.step = step
    monkeypatch.setattr(live.paired, "_infer", infer)
    args = NS(policy=kind, out_dir=tmp_path, action_horizon=1 if kind == "vision" else 20)
    startup = NS(reset_case=reset, refresh_first_observation=lambda env: None)
    success = NS(MIN_FINGER_OPEN_SUM_M=.065, reset_stability_counter=lambda env: None,
                 house_stack_metrics=lambda env: metrics, update_house_stability=lambda env, **kw: env.episode_length_buf == 35)
    row = dict(**case, episode=0, case_seed=seed)
    live._run(env, args, row, NS(reset=lambda: None, predict=vision), {}, forces, startup, success)
    assert row["steps"] == 30 and row["succeeded"] and row["completion_time_s"] == .5
    assert row["verified_physical_end"] and row["total_sim_time_s"] == 35/60
    assert calls == [(i/100, 1+i//2) for i in range(0, 30, args.action_horizon)]
    s = dict(split, action_horizon=args.action_horizon, step_dt_s=1/60, policy=kind, settle_steps=30,
             episode_length_s=20, camera_period_s={k: 1/30 for k in scene if k in live.CAMERAS})
    log = dict(type="episode", episode=0, status=row["status"], instruction=start["instruction"],
               factors=dict(object_position=start["object_position"], lighting={"rect_light": start["lighting"]}))
    result = audit._verify_row(tmp_path, s, row, case, log, 0, False)
    assert result["frames_verified"] == 32
    assert result["inferred_from_frames"] == ([[1, 1]] if kind == "vision" else [[1, 1], [11, 11]])
    json.dumps(result, allow_nan=False)
