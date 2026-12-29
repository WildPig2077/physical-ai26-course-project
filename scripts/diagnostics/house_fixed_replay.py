"""Replay the two original D-gap action sequences. No replanning or early stop."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback
from types import SimpleNamespace

import numpy as np

from scripts.diagnostics import house_xy_yaw_rollout as run
from scripts.diagnostics.house_replay_data import BLOCKS, CONTACTS, digest, write_json

CASES = {
    19: (1200, "010ac932cdd902d0c2810d498def9047b4a34037c7b56491acd1f40ec0133968",
         "d971022ef25054157d7ed214f53371dcfceeb61df5db47d1a999d31bbe48c8bc"),
    23: (738, "b351c7f68905fcdb9c5b34ccfdcec294c1de83c6c02ae296c14cc1176f78ae56",
         "c0d4103b04aafd9cca06d7462bed5ae7d44373427c04d4a35aa76bb33bd8171d"),
}
CAP = 128
POINTS = ("normal_N", "x_m", "y_m", "z_m", "nx", "ny", "nz", "separation_m")


def archive(folder, i):
    path = folder/f"ep{i:03d}.npz"
    n, sha, action_sha = CASES[i]
    if digest(path) != sha:
        raise ValueError("Unrecognized source trace")
    with np.load(path, allow_pickle=False) as t:
        actions = t["action"]
        if (actions.dtype != np.float32 or actions.shape != (n, 8) or not np.isfinite(actions).all()
                or run.evidence.sha256(actions.tobytes()) != action_sha
                or not np.array_equal(actions, t["commands"][np.minimum(np.arange(n), 774)])
                or t["step_dt_s"].item() != 1/60 or not np.array_equal(t["episode_step"], np.arange(n+1)+5)):
            raise ValueError("Changed 60 Hz actions or timing")
    return actions


class ContactPoints:
    """One roof sensor and one bridge filter. Missing data is not a zero force."""
    def __init__(self, env):
        self.error = None
        self.counts, self.data = [], []
        try:
            green, red = [env.scene[k].root_physx_view.prim_paths[0] for k in ("green_block", "red_block")]
            self.view = env.sim.physics_sim_view.create_rigid_contact_view(
                red, filter_patterns=[green], max_contact_data_count=CAP)
            if (self.view.sensor_count, self.view.filter_count) != (1, 1):
                raise ValueError("contact pair count")
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"

    def observe(self, dt):
        import torch
        if not self.error:
            try:
                f, p, normal, sep, counts, starts = self.view.get_contact_data(dt)
                n = int(counts.item())
                if n < 0 or n >= CAP:
                    raise ValueError("contact buffer may be saturated")
                if n:
                    k = int(starts.item())
                    if k < 0 or k+n > CAP:
                        raise ValueError("invalid contact range")
                    values = torch.cat((f[k:k+n].reshape(n, 1), p[k:k+n], normal[k:k+n],
                                        sep[k:k+n].reshape(n, 1)), dim=1)
                    self.data.append(values.clone())
                self.counts.append(n)
                return
            except Exception as exc:
                self.error = f"{type(exc).__name__}: {exc}"
        self.counts.append(-1)

    def packed(self):
        import torch
        values = (torch.cat(self.data).cpu().numpy() if self.data
                  else np.empty((0, len(POINTS)), dtype=np.float32))
        return dict(point_count=np.asarray(self.counts, np.int32), point_data=values)


def episode(env, args, i, actions, contacts, startup, success):
    import torch
    from simulator.utils.rollout_log import asset_pose

    repeat = args.hz//60
    series = {}
    points = ContactPoints(env)

    def sample(target):
        robot = env.scene["robot"].data
        live = dict(target=target[0], q=robot.joint_pos[0], qdot=robot.joint_vel[0],
                    contacts=contacts.sample()[0], tick=env.episode_length_buf[0],
                    camera_frames=torch.stack([env.scene[k].frame[0] for k in run.evidence.CAMERAS]))
        for color in ("red", "green"):
            block = env.scene[color+"_block"].data
            live[color+"_position"] = block.root_pos_w[0] - env.scene.env_origins[0]
            live[color+"_quat_wxyz"] = block.root_quat_w[0]
            live[color+"_com"] = block.root_com_state_w[0]
        live.update({k:v[0] for k,v in success.house_stack_metrics(env).items()})
        for k, v in live.items():
            series.setdefault(k, []).append(v.clone())
        points.observe(env.physics_dt)

    def advance(target):
        _, _, stop, timeout, _ = env.step(target.clone())
        if (stop | timeout).any().item():
            raise RuntimeError("unexpected environment reset")
        sample(target)

    def warmup(env, case, *, seed, on_step):
        # Keep the original five home calls and measure every physics tick.
        # At 120 Hz, repeat the same home command once before the next callback.
        def after_home(env):
            target = startup.home_action(env)
            sample(target)
            if repeat == 2:
                advance(target)
            on_step(env)
        return startup.reset_case(env, case, seed=seed, on_step=after_home)

    adapter = SimpleNamespace(reset_case=warmup, refresh_first_observation=startup.refresh_first_observation)
    geometry = dict(green_block=(success.GREEN_CENTER_IN_ROOT, success.GREEN_SPAN_AXIS_R, 0.),
                    red_block=(success.RED_CENTER_IN_ROOT, success.RED_LONG_BASE_AXIS_R, 0.))
    spec = list(run.reset.cases(9403))[i]
    obs = run.reset.run_case(env, spec, i, args.out_dir, contacts, adapter, geometry)
    if len(series["tick"]) != 5*repeat:
        raise ValueError("bad warmup timing")
    start = obs["state"]
    start["robot_base"] = asset_pose(env.scene, "robot", 0)
    start["cameras"] = {k:{n:v for n,v in c.items() if n != "blocks"} for k,c in obs["cameras"].items()}
    frames = {name:run.paired._rgb(env.scene[name]) for name in run.evidence.CAMERAS}
    for name, rgb in frames.items():
        if run.evidence.sha256(rgb.tobytes()) != start["cameras"][name]["rgb_sha256"]:
            raise ValueError("changed first RGB")
    for command in torch.as_tensor(actions, device=env.device):
        for _ in range(repeat):
            advance(command.unsqueeze(0))
    arrays = {k:torch.stack(v).cpu().numpy() for k,v in series.items()}
    steps = (len(actions)+5)*repeat
    if not np.array_equal(arrays["tick"], np.arange(1, steps+1)):
        raise ValueError("incomplete physical trace")
    path = args.out_dir/f"ep{i:03d}.npz"
    np.savez_compressed(path, **arrays, **points.packed(), start_front_rgb=frames["front"],
                        start_wrist_rgb=frames["wrist"], warmup_forces=np.asarray(obs["forces_N"]))
    print("REPLAY", args.hz, i, len(actions), steps, "points", max(points.counts), "error", points.error, flush=True)
    return dict(index=i, family_seed=spec[0]["family_seed"], source_trace_sha256=CASES[i][1],
                action_sha256=CASES[i][2], control_steps=len(actions), physics_steps=steps,
                start=start, start_sha256=run.evidence.fingerprint(start), goals=obs["goals"],
                point_error=points.error, trace=path.name, sha256=digest(path))


def execute(env, args, actions, startup, success):
    import torch
    if env.physics_dt != 1/args.hz or env.step_dt != env.physics_dt:
        raise ValueError("wrong physics step")
    env.reset(seed=9403)
    contacts = run.reset.replay.Contacts(env)
    files = [Path(m.__file__) for m in (run, run.paired, run.reset, run.reset.pilot, run.reset.replay,
                                        run.replay, run.evidence, startup, success)]
    import inspect
    files += [Path(__file__), Path(inspect.getfile(type(env.cfg)))]
    summary = dict(rankable=False, seed=9403, hz=args.hz, control_hz=60, repeat=args.hz//60, warmup=5,
                   physics_dt=env.physics_dt, task=run.paired.TASK, device=torch.cuda.get_device_name(0),
                   camera_order=run.evidence.CAMERAS, camera_period=[env.scene[n].cfg.update_period
                                                                  for n in run.evidence.CAMERAS],
                   aa=env.sim.get_setting("/rtx/post/aa/op"), render_interval=env.cfg.sim.render_interval,
                   contacts=CONTACTS, max_points=CAP, point_fields=POINTS,
                   sources={p.name:digest(p) for p in files}, cases=[])
    for i in CASES:
        with torch.no_grad():
            row = episode(env, args, i, actions[i], contacts, startup, success)
        summary["cases"].append(row)
        write_json(args.out_dir/"summary.json", run.native(summary))


def main():
    from isaaclab.app import AppLauncher
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hz", type=int, choices=(60, 120), required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if not args.enable_cameras or not args.headless:
        parser.error("require headless cameras")
    actions = {i:archive(args.archive, i) for i in CASES}
    args.out_dir.mkdir(parents=True)
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(run.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = 9403
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        cfg.sim.dt = 1/args.hz
        cfg.decimation = 1
        for name in (*BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in run.evidence.CAMERAS:
            sensor = getattr(cfg.scene, name)
            sensor.update_latest_camera_pose = True
            sensor.data_types = [*sensor.data_types, run.reset.INSTANCE]
            sensor.colorize_instance_id_segmentation = False
        env = gym.make(run.paired.TASK, cfg=cfg).unwrapped
        try:
            execute(env, args, actions, startup, success)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
