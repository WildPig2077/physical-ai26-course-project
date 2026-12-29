"""Passive 2 x 2 sensitivity check at the 9403-19 bridge. No rankable attempt.

The nominal XY and yaw effects use the original final 30 geometric poses.
Using the same horizontal 3 mm drop does not recreate the gripper release.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import traceback

import numpy as np

from scripts.diagnostics import house_passive_stack as passive
from scripts.diagnostics import house_xy_yaw_reset as reset
from scripts.diagnostics.house_replay_data import BLOCKS, CONTACTS, digest

TRACE = "010ac932cdd902d0c2810d498def9047b4a34037c7b56491acd1f40ec0133968"
FAMILY = 833807956
BRIDGE_XY = (3.2786283402961582, .7876015185260534)
BRIDGE_DEG = 139.1936367138743
OFFSET_XY = (-.005500716413548604, .001039563881902835)
OFFSET_DEG = -3.652431643176619
ORDER = ("aligned", "yaw", "offset", "both")


def placement(condition):
    if condition not in ORDER:
        raise ValueError("Unknown placement")
    dx, dy = OFFSET_XY if condition in ("offset", "both") else (0., 0.)
    yaw = OFFSET_DEG if condition in ("yaw", "both") else 0.
    return dx, dy, yaw


def run(args, out):
    import gymnasium as gym
    import torch
    import simulator.tasks  # noqa: F401
    from isaaclab_tasks.utils import parse_env_cfg
    from simulator.tasks.house_assembly import startup, success as s

    hz = args.hz
    cfg = parse_env_cfg(reset.paired.TASK, device=args.device, num_envs=1)
    cfg.use_joint_position_actions()
    cfg.terminations.success = cfg.terminations.time_out = None
    cfg.recorders = None
    cfg.seed = 9403
    cfg.scene.wrist = cfg.scene.front = None
    cfg.observations.policy.wrist = cfg.observations.policy.front = None
    for name in (*BLOCKS, "robot"):
        getattr(cfg.scene, name).spawn.activate_contact_sensors = True
    cfg.sim.dt = 1/hz
    cfg.decimation = 1
    env = gym.make(reset.paired.TASK, cfg=cfg).unwrapped
    try:
        if not env.physics_dt == env.step_dt == 1/hz:
            raise RuntimeError("Physics and sensor timing mismatch")
        env.reset(seed=cfg.seed)
        probes = reset.replay.Contacts(env)
        robot = env.scene["robot"]
        fixed = startup.home_action(env).clone()
        plan = dict(seed=cfg.seed, source_trace_sha256=TRACE, rankable=False, reverse=args.reverse,
                    hz=hz, control="stationary open", gap_m=.003,
                    seconds=2, contacts=list(CONTACTS), dt=env.physics_dt,
                    device=torch.cuda.get_device_name(0),
                    program=digest(Path(__file__)), score=digest(Path(s.__file__)),
                    sources={Path(m.__file__).name:digest(Path(m.__file__))
                             for m in (passive,reset,reset.pilot,reset.replay,startup)},
                    physic_flags={n:getattr(cfg.sim.physx,n,None) for n in
                                  ("solver_type","min_position_iteration_count","max_position_iteration_count",
                                   "min_velocity_iteration_count","max_velocity_iteration_count")},
                    cases=[])
        for n, condition in enumerate(reversed(ORDER) if args.reverse else ORDER):
            dx, dy, angle = placement(condition)
            env.reset(seed=FAMILY)
            gc = np.r_[BRIDGE_XY, .364+s.GREEN_HALF_HEIGHT_M]
            rc = gc + [dx,dy,s.NOMINAL_STACK_DZ_M+.003]
            goals = {
                "green_block": passive.command(gc, BRIDGE_DEG, s.GREEN_FLAT_TOP_ROT_WXYZ,
                                               s.GREEN_CENTER_IN_ROOT, s.GREEN_SPAN_AXIS_R),
                "red_block": passive.command(rc, BRIDGE_DEG + angle, s.RED_FLAT_BASE_ROT_WXYZ,
                                             s.RED_CENTER_IN_ROOT, s.RED_LONG_BASE_AXIS_R),
            }
            for name, goal in goals.items():
                body = env.scene[name]
                pose = torch.tensor(goal,device=env.device,dtype=torch.float32).view(1,7)
                pose[:,:3] += env.scene.env_origins
                body.write_root_pose_to_sim(pose)
                body.write_root_velocity_to_sim(torch.zeros((1,6), device=env.device))
            values = {}
            for tick in range(1, 2*hz+1):
                _,_,done,timed,_ = env.step(fixed)
                if bool((done|timed)[0]):
                    raise RuntimeError("unexpected reset")
                rec = dict(contacts=probes.sample()[0], q=robot.data.joint_pos[0],
                           red=env.scene["red_block"].data.root_com_state_w[0],
                           green=env.scene["green_block"].data.root_com_state_w[0])
                for color in ("red", "green"):
                    body = env.scene[color + "_block"].data
                    rec[color + "_position"] = body.root_pos_w[0]
                    rec[color + "_quat_wxyz"] = body.root_quat_w[0]
                rec.update({k:v[0] for k,v in s.house_stack_metrics(env).items()})
                for k,v in rec.items():
                    values.setdefault(k,[]).append(v.clone())
            arrays = {k:torch.stack(rows).cpu().numpy() for k,rows in values.items()}
            if not all(np.isfinite(a).all() for a in arrays.values()):
                raise RuntimeError("non-finite state")
            dest = out/f"ep{n:03d}.npz"
            np.savez_compressed(dest, **arrays,step=np.arange(1,2*hz+1),target=fixed[0].cpu().numpy())
            win = slice(-hz//2, None)
            v = arrays['red_speed_m_s'][win]
            count = int((v >= .015).sum())
            plan["cases"].append(dict(index=n,condition=condition,seed=FAMILY,
                 targets={k:v.tolist() for k,v in goals.items()},trace=dest.name,sha256=digest(dest)))
            print("OFFCENTER", hz,condition,count,round(1000*float(v.max()),3),flush=True)
        with (out/"summary.json").open("x",encoding="utf-8") as fp:
            json.dump(plan, fp, indent=2,allow_nan=False)
    finally:
        env.close()


def main():
    from isaaclab.app import AppLauncher
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hz",type=int,choices=(60,120),required=True)
    parser.add_argument("--out-dir",type=Path,required=True)
    parser.add_argument("--reverse", action="store_true")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if args.enable_cameras or not args.headless:
        raise ValueError("Use headless physics only")
    args.out_dir.mkdir(parents=True)
    launcher = AppLauncher(vars(args))
    try:
        run(args,args.out_dir)
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__=="__main__":
    main()
