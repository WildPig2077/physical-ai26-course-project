"""Camera-free contact check. No policy, scoring changes or retained split.

Drop the centered, aligned roof from a 3 mm gap over the bridge's upper face.
Keep the gripper open at home. Use the 12 yaw-development D bridge spacings.
Collect same-point centre-of-mass position and reported velocity at every tick.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scripts.diagnostics import house_xy_yaw_reset as reset
from scripts.diagnostics.house_replay_data import BLOCKS, CONTACTS, digest


def command(centre, yaw, initial_quat, offset, axis):
    quat = reset.unit(initial_quat)
    base = reset.apply(quat, axis)
    angle = yaw - np.degrees(np.arctan2(base[1], base[0]))
    q = reset.mul(reset.rotation((0, 0, 1), angle), quat)
    return np.r_[centre - reset.apply(q, offset), q]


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
    cfg.seed = 9317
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
        cases = list(reset.cases(cfg.seed))[:48]
        plan = dict(seed=cfg.seed, hz=hz, control="stationary open", gap_m=.003,
                    seconds=2, contacts=list(CONTACTS), dt=env.physics_dt,
                    device=torch.cuda.get_device_name(0),
                    program=digest(Path(__file__)), score=digest(Path(s.__file__)),
                    sources={Path(m.__file__).name:digest(Path(m.__file__))
                             for m in (reset,reset.pilot,reset.replay,startup)},
                    physic_flags={n:getattr(cfg.sim.physx,n,None) for n in
                                  ("solver_type","min_position_iteration_count","max_position_iteration_count",
                                   "min_velocity_iteration_count","max_velocity_iteration_count")},
                    cases=[])
        for n in range(3,48,4):
            f,_,_,yaw,_ = cases[n]
            env.reset(seed=f["family_seed"])
            gc = np.r_[f["green_center_xy_m"], .364+s.GREEN_HALF_HEIGHT_M]
            rc = gc + [0.,0.,s.NOMINAL_STACK_DZ_M+.003]
            goals = {"green_block":command(gc,yaw,s.GREEN_FLAT_TOP_ROT_WXYZ,
                                            s.GREEN_CENTER_IN_ROOT,s.GREEN_SPAN_AXIS_R),
                     "red_block":command(rc,yaw,s.RED_FLAT_BASE_ROT_WXYZ,
                                          s.RED_CENTER_IN_ROOT,s.RED_LONG_BASE_AXIS_R)}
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
            plan["cases"].append(dict(index=n,yaw_deg=yaw,seed=f["family_seed"],
                 targets={k:v.tolist() for k,v in goals.items()},trace=dest.name,sha256=digest(dest)))
            print("PASSIVE", hz,n,count,round(1000*float(v.max()),3),flush=True)
        with (out/"summary.json").open("x",encoding="utf-8") as fp:
            json.dump(plan, fp, indent=2,allow_nan=False)
    finally:
        env.close()


def main():
    from isaaclab.app import AppLauncher
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hz",type=int,choices=(60,120),required=True)
    parser.add_argument("--out-dir",type=Path,required=True)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    if args.enable_cameras or not args.headless:
        raise ValueError("Use headless physics only")
    args.out_dir.mkdir(parents=True)
    launcher = AppLauncher(vars(args))
    try:
        run(args,args.out_dir)
    finally:
        launcher.app.close()


if __name__=="__main__":
    main()
