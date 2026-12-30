"""Private diagnostic on six matched starts × nine box offsets. Never a public rollout."""

import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from run_public import HERE, ROLLOUT, ROOT, TASK, bind_policy, read_rows, sha

NAMES = ("green_block", "blue_block", "red_block", "storage_box")
OFFSETS = [(0, 0), (-3, 0), (3, 0), (0, -3), (0, 3), (-6, 0), (6, 0), (0, -6), (0, 6)]
MODEL = "312dd386ec6e43e71d45d89ddb18da03bd0bd9f41a20a6b54dadc0c0e1d80a8b"


def plan():
    head, *rows = read_rows(ROOT / "docs/entry-level/blockil/public-271828.jsonl")
    if head["seed"] != 271828 or len(rows) != 25:
        raise ValueError("Unexpected public sample")
    cases = [[], []]
    for layout, row in enumerate(rows[:6]):
        factors = row["factors"]
        xyz = [[*factors["object_position"][key][:2], 0.45] for key in NAMES[:3]]
        for i in range(9):
            x, y = OFFSETS[(i + layout * 4) % 9]
            cases[layout // 3].append(
                {
                    "layout": layout,
                    "cm": [x, y],
                    "xyz": xyz + [[3 + x / 100, 0.8 + y / 100, 0.36348]],
                    "light": factors["lighting"]["rect_light"],
                }
            )
    return cases


def reset_pair(env, env_ids):
    import torch
    from simulator.utils.scene_factors import env_prims

    ids = env_ids.tolist()
    if sorted(ids) != list(range(27)):
        raise ValueError("Unexpected reset")
    cases = plan()[env.box_batch]
    for j, key in enumerate(NAMES):
        asset = env.scene[key]
        s = asset.data.default_root_state[env_ids].clone()
        s[:, :3] = (
            torch.tensor([cases[i]["xyz"][j] for i in ids], device=env.device)
            + env.scene.env_origins[env_ids]
        )
        asset.write_root_pose_to_sim(s[:, :7], env_ids=env_ids)
        asset.write_root_velocity_to_sim(s[:, 7:], env_ids=env_ids)
    for i, light in zip(ids, env_prims(env.scene, "rect_light", ids), strict=True):
        intensity, temperature = cases[i]["light"]
        light.GetAttribute("inputs:intensity").Set(float(intensity))
        light.GetAttribute("inputs:colorTemperature").Set(float(temperature))
        env.object_reference_forms[i] = "name"


def install(cfg):
    from isaaclab.managers import EventTermCfg

    cfg.events.box_pair = EventTermCfg(func=reset_pair, mode="reset")
    cfg.terminations.success = None


class Recorder:
    def __init__(self, env, factors):
        import torch

        self.index = env.box_batch
        self.frames = []
        if abs(env.physics_dt - 1 / 60) > 1e-8:
            raise ValueError("Expected a 60 Hz scene")
        with torch.inference_mode():
            initial = torch.stack(
                [env.scene[k].data.root_state_w for k in NAMES], dim=1
            ).clone()
            initial[:, :, :3] -= env.scene.env_origins[:, None, :]
            state = initial.cpu().numpy()
            cases = plan()[self.index]
            np.testing.assert_allclose(
                state[:, :, :3], [c["xyz"] for c in cases], rtol=0, atol=1e-5
            )
            np.testing.assert_allclose(state[:, :, 7:], 0, atol=1e-5)
            for a in (
                state[:, :, 3:7],
                env.scene["robot"].data.joint_pos.cpu().numpy(),
                env.scene["robot"].data.joint_vel.cpu().numpy(),
            ):
                np.testing.assert_allclose(np.ptp(a, axis=0), 0, atol=1e-5)
            np.testing.assert_allclose(
                [f["lighting"]["rect_light"] for f in factors],
                [c["light"] for c in cases],
                rtol=1e-6,
            )

    def after(self, env, actions, terminated, truncated):
        import torch

        if (terminated | truncated).any():
            raise RuntimeError("Unexpected termination in the fixed-length diagnostic")
        pose = torch.stack(
            [env.scene[k].data.root_state_w[:, :7] for k in NAMES], dim=1
        )
        pose[:, :, :3] -= env.scene.env_origins[:, None, :]
        robot = env.scene["robot"].data
        tips = robot.body_link_pose_w[:, -2:, :3].mean(1) - env.scene.env_origins
        self.frames.append(
            tuple(
                v.cpu().numpy().copy() for v in (pose, robot.joint_pos, actions, tips)
            )
        )
        return len(self.frames) == 1615

    def finish(self):
        if len(self.frames) != 1615:
            raise ValueError("Truncated box trial")
        pose, q, cmd, tips = map(np.stack, zip(*self.frames))
        np.savez_compressed(
            f"batch-{self.index}.npz", pose=pose, q=q, cmd=cmd, tips=tips
        )


def instrument(source):
    source = bind_policy(source)

    def replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"Review the diagnostic hook at {old!r}")
        source = source.replace(old, new)

    def region(start, end, new):
        nonlocal source
        i = source.index(start)
        j = source.index(end, i)
        replace(source[i:j], new)

    replace(
        "    env_cfg.recorders = None",
        "    env_cfg.recorders = None\n    from run_box import install, Recorder\n    install(env_cfg)",
    )
    replace(
        "        obs_dict, _ = env.reset()\n        rollout_log = open_rollout_log(env_cfg, task_id, env)",
        "        env.box_batch = 0\n        obs_dict, _ = env.reset()",
    )
    replace(
        "                obs_dict, _ = env.reset()",
        "                env.box_batch += 1\n                obs_dict, _ = env.reset()",
    )
    region(
        "        done_mask = torch.zeros",
        "        while simulation_app.is_running():",
        "        recorder = Recorder(env,round_factors)\n",
    )
    region(
        "                newly_done =",
        "                if rate_limiter:",
        "                if recorder.after(env,actions,reset_terminated,reset_time_outs):\n                    break\n",
    )
    region(
        "        for e in range(batch):\n            status =",
        "    env.close()",
        "        recorder.finish()\n        episodes_done += batch\n",
    )
    compile(source, "box_rollout.py", "exec")
    return source


def analyze(cases, pose, q, cmd, tips):
    """Score one batch after stepping. The box is free to move and rotate."""
    if [x.shape for x in (pose, q, cmd, tips)] != [
        (1615, 27, 4, 7),
        (1615, 27, 9),
        (1615, 27, 8),
        (1615, 27, 3),
    ] or not all(np.isfinite(a).all() for a in (pose, q, cmd, tips)):
        raise ValueError("Malformed diagnostic trace")
    delta = pose[:, :, :3, :3] - pose[:, :, 3:4, :3]
    w = pose[:, :, 3:4, 3:4]
    v = -pose[:, :, 3:4, 4:]
    np.testing.assert_allclose(
        np.linalg.norm(pose[:, :, 3, 3:], axis=-1), 1.0, atol=0.001
    )
    uv = 2 * np.cross(v, delta)
    local = delta + w * uv + np.cross(v, uv)
    inside = ((local > [-0.1425, -0.0959, 0]) & (local < [0.1332, 0.0932, 0.11])).all(
        (2, 3)
    )
    drift = (
        np.linalg.norm(pose[-30:, :, :3, :3] - pose[-1, :, :3, :3], axis=-1).max((0, 2))
        * 1000
    )
    opening = (cmd[1:, :, 7] > 0) & (cmd[:-1, :, 7] < 0)
    expected = np.zeros_like(opening)
    expected[[469 - 2, 993 - 2, 1517 - 2]] = True
    np.testing.assert_array_equal(opening, expected)
    fingers = (q[-30:, :, 7:] * 1000).min((0, 2))
    released = (cmd[-30:, :, 7] > 0).all(0)
    for i, c in enumerate(cases):
        j = next(
            j
            for j, p in enumerate(cases)
            if p["layout"] == c["layout"] and p["cm"] == [0, 0]
        )
        shift = (
            np.linalg.norm(tips[:, i, :2] - tips[:, j, :2], axis=1)[[468, 992, 1516]]
            * 1000
        )
        stable = (
            inside[-30:, i].all() and released[i] and fingers[i] >= 39 and drift[i] < 2
        )
        yield {
            "layout": "ABCDEF"[c["layout"]],
            "x_cm": c["cm"][0],
            "y_cm": c["cm"][1],
            "first_step": int(np.argmax(inside[:, i])) + 1
            if inside[:, i].any()
            else None,
            "last30_inside": int(inside[-30:, i].all()),
            "open_command": int(released[i]),
            "min_finger_mm": fingers[i],
            "max_drift_mm": drift[i],
            "stable": int(stable),
            "blue_open_shift_mm": shift[0],
            "green_open_shift_mm": shift[1],
            "red_open_shift_mm": shift[2],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    model = args.checkpoint.resolve()
    if sha(model) != MODEL:
        raise ValueError("Use the frozen BlockIL model trained on 10 demonstrations")
    folder = args.output.resolve()
    script = folder / "box_rollout.py"
    source = instrument(ROLLOUT.read_text(encoding="utf8"))
    folder.mkdir(parents=True, exist_ok=False)
    script.write_text(source, encoding="utf8")
    (folder / "plan.json").write_text(
        json.dumps(
            {
                "cases": plan(),
                "model": MODEL,
                "seed": 7261,
                "task": sha(TASK),
                "script": sha(script),
                "adapter": sha(HERE / "visual_adapter.py"),
                "policy": sha(HERE / "policy.py"),
            }
        ),
        encoding="utf8",
    )
    if args.prepare_only:
        return
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(
            None,
            [str(HERE), str(ROOT / "packages/simulator/src"), env.get("PYTHONPATH")],
        )
    )
    env.update(
        PYTHONUTF8="1",
        HF_HUB_OFFLINE="1",
        PRIVACY_CONSENT="N",
        HF_HUB_DISABLE_TELEMETRY="1",
    )
    cmd = [
        sys.executable,
        "-B",
        str(script),
        f"--task={TASK}",
        "--policy_type=local-visual-il",
        f"--policy_checkpoint_path={model}",
        "--device=cuda:0",
        "--headless",
        "--enable_cameras",
        "--eval_rounds=54",
        "--num_envs=27",
        "--seed=7261",
    ]
    if sys.platform == "win32":
        cmd.append(
            "--kit_args=--/app/vulkan=false --d3d12 --/renderer/multiGpu/enabled=false"
        )
    with (folder / "run.log").open("wb") as log:
        subprocess.run(
            cmd, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT, check=True
        )
    rows = []
    for i, cases in enumerate(plan()):
        with np.load(folder / f"batch-{i}.npz", allow_pickle=False) as trace:
            rows.extend(analyze(cases, **trace))
    with (folder / "results.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(
        "54 paired trials, ever inside",
        sum(r["first_step"] is not None for r in rows),
        "stable",
        sum(r["stable"] for r in rows),
    )


if __name__ == "__main__":
    main()
