"""Replay deterministic commands on an isolated Franka with the project's action terms."""

import argparse
import hashlib
import json
import runpy
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[2]
BATCHES = (
    "first",
    "roll_0",
    "roll_1",
    "roll_2",
    "roll_3",
    "native_0",
    "demo_0",
    "aligned_0",
    "coldbase_0",
    "coldoverride_0",
)


def run(mode, out, compound):
    import isaaclab.sim as sim
    import numpy as np
    import torch
    from isaaclab.assets import RigidObjectCfg
    from isaaclab.managers import ActionManager
    from isaaclab.scene import InteractiveScene, InteractiveSceneCfg
    from isaaclab.utils import configclass
    from pxr import Usd, UsdGeom
    from scipy.spatial.transform import Rotation

    ev = runpy.run_path(str(SRC / "eval/toy_blocks_collection_eval.py"), run_name="cfg_only")
    cfg = ev["ToyBlocksCollectionEvalEnvCfg"]()
    cfg.use_joint_position_actions()
    assert not cfg.dynamic_reset_gripper_effort_limit and cfg.decimation == 1
    assert cfg.actions.arm_action.scale == 1 and not cfg.actions.arm_action.use_default_offset
    from simulator.tasks.toy_blocks_collection.toy_blocks_collection_env_cfg import (
        ToyBlocksCollectionEnvCfg,
    )

    demo_cfg = ToyBlocksCollectionEnvCfg()
    demo_cfg.use_teleop_device("keyboard")
    assert not demo_cfg.dynamic_reset_gripper_effort_limit
    assert demo_cfg.scene.robot.init_state.joint_pos == cfg.scene.robot.init_state.joint_pos
    assert demo_cfg.sim.dt == cfg.sim.dt and demo_cfg.decimation == cfg.decimation
    for name in ("panda_shoulder", "panda_forearm", "panda_hand"):
        assert vars(cfg.scene.robot.actuators[name]) == vars(demo_cfg.scene.robot.actuators[name])
    assert not any("datagen.state_machine" in m for m in sys.modules)
    print("CFG", cfg.sim.dt, cfg.scene.robot.spawn.usd_path, flush=True)
    cfg.sim.device = "cuda:0"
    ctx = sim.SimulationContext(cfg.sim)
    cfg.scene.robot.init_state.pos = (0.0, 0.0, 0.0)
    cfg.scene.robot.init_state.rot = (1.0, 0.0, 0.0, 0.0)

    def body(path, shape):
        return RigidObjectCfg(
            prim_path="{ENV_REGEX_NS}/" + path,
            spawn=shape,
            init_state=RigidObjectCfg.InitialStateCfg(
                pos=(0.8, {"Plate": -0.6, "Cube": -0.3, "Hull": 0.0, "Eight": 0.3}[path], 0.3)
            ),
        )

    def block(path):
        return sim.UsdFileCfg(
            usd_path=str(path), mass_props=sim.MassPropertiesCfg(mass=0.1), activate_contact_sensors=True
        )

    @configclass
    class Bench(InteractiveSceneCfg):
        robot = cfg.scene.robot
        plate = body(
            "Plate",
            sim.CuboidCfg(
                size=(0.17, 0.17, 0.02),
                collision_props=sim.CollisionPropertiesCfg(),
                rigid_props=sim.RigidBodyPropertiesCfg(kinematic_enabled=True),
            ),
        )
        cube = body(
            "Cube",
            sim.CuboidCfg(
                size=(0.04, 0.04, 0.04),
                collision_props=sim.CollisionPropertiesCfg(),
                rigid_props=sim.RigidBodyPropertiesCfg(),
                mass_props=sim.MassPropertiesCfg(mass=0.1),
                activate_contact_sensors=True,
            ),
        )
        hull = body("Hull", block(cfg.scene.green_block.spawn.usd_path))
        if compound:
            eight = body("Eight", block(compound))

    n = 4
    scene = InteractiveScene(Bench(num_envs=n, env_spacing=4.0, replicate_physics=True))
    ctx.reset()
    rb = scene["robot"]
    view = rb.root_physx_view
    dt = ctx.get_physics_dt()
    assert abs(dt - 1 / 60) < 1e-7
    names = ["cube", "hull"] + (["eight"] if compound else [])
    hand = rb.body_names.index("panda_hand")
    print("BODIES", rb.body_names, rb.joint_names, flush=True)
    assert rb.joint_names == ["panda_joint" + str(i + 1) for i in range(7)] + [
        "panda_finger_joint1",
        "panda_finger_joint2",
    ]

    def tensor(v):
        return torch.as_tensor(v, dtype=torch.float32, device="cuda:0")

    def arr(v):
        return v.detach().cpu().numpy().copy()

    origin = scene.env_origins
    q = rb.data.default_joint_pos.clone()
    print("HOME", q[0], origin, flush=True)
    meta = dict(
        mode=mode,
        dt=dt,
        origins=arr(origin),
        joints=rb.joint_names,
        arm_path=cfg.scene.robot.spawn.usd_path,
        home=arr(q[0]),
        audit={},
        cases={},
        assets={},
    )
    for name in names[1:]:
        meta["assets"][name] = hashlib.sha256(Path(scene[name].cfg.spawn.usd_path).read_bytes()).hexdigest()

    def save():
        (out / "meta.json").write_text(json.dumps(meta, indent=1, default=lambda a: a.tolist()))

    def audit(label):
        d = {}
        for key in (
            "dof_dampings",
            "dof_stiffnesses",
            "dof_max_velocities",
            "dof_max_forces",
            "dof_limits",
            "dof_armatures",
            "disable_gravities",
            "dof_friction_properties",
        ):
            d[key] = arr(getattr(view, "get_" + key)())
        meta["audit"][label] = d
        print("AUDIT", label, d["dof_dampings"][:, [0, -1]].tolist(), flush=True)
        save()

    audit("startup")
    sensors = {}
    for k in names:
        s = ctx.physics_sim_view.create_rigid_contact_view(
            "/World/envs/env_*/" + k.capitalize(),
            filter_patterns=[
                "/World/envs/env_*/Robot/panda_" + side + "finger" for side in ("left", "right")
            ],
        )
        print("CONTACT", k, s.sensor_count, s.filter_count)
        assert (s.sensor_count, s.filter_count) == (n, 2)
        sensors[k] = s

    def place(name, xyz, wxyz=(1.0, 0.0, 0.0, 0.0)):
        state = scene[name].data.default_root_state.clone()
        state[:, :3] = origin + tensor(xyz)
        state[:, 3:7] = tensor(wxyz)
        state[:, 7:] = 0.0
        scene[name].write_root_state_to_sim(state)

    env = SimpleNamespace(scene=scene, sim=ctx, device="cuda:0", num_envs=n, cfg=cfg)
    am = ActionManager(demo_cfg.actions if mode.startswith(("demo", "aligned")) else cfg.actions, env)
    assert am.total_action_dim == 8

    def reset():
        scene.reset()
        am.reset()
        rb.write_joint_state_to_sim(q.clone(), torch.zeros_like(q))
        rb.set_joint_position_target(q.clone())
        rb.set_joint_velocity_target(torch.zeros_like(q))
        for i, k in enumerate(names + ["plate"]):
            place(k, [0.85, -0.65 + 0.28 * i, -0.2])

    def step(target):
        actions = torch.cat([target[:, :7], torch.where(target[:, 7:8] > 0.0, 1.0, -1.0)], dim=1)
        am.process_action(actions)
        am.apply_action()
        scene.write_data_to_sim()
        ctx.step(render=False)
        scene.update(dt)
        return actions

    reset()
    for i in range(90):
        step(q)
    audit("settled")
    data = {}
    home = arr(q[0]).astype(float)

    def park(qtar, count):
        return np.tile(qtar, (count, 1))

    def ramp(a, b, count):
        s = np.arange(1, count + 1)[:, None] / count
        return a + (b - a) * (10 * s**3 - 15 * s**4 + 6 * s**5)

    def step_test(j):
        target = home.copy()
        target[j] += 0.10
        return np.vstack([park(home, 15), park(target, 120), park(home, 120)])

    def wave():
        t = np.arange(360) / 60
        a = park(home, len(t))
        a[:, 0] += 0.12 * np.sin(2 * np.pi * 0.5 * t)
        a[:, 1] += 0.08 * np.sin(2 * np.pi * 0.5 * t)
        a[:, 3] -= 0.10 * np.sin(2 * np.pi * 0.5 * t)
        a[:, 5] += 0.18 * np.sin(2 * np.pi * 0.5 * t)
        return np.vstack([park(home, 15), a, park(home, 90)])

    def pick(duration):
        closed = home.copy()
        closed[7:] = 0
        up = closed.copy()
        up[3] += 0.235
        up[5] -= 0.235
        carry = up.copy()
        carry[0] += 0.35
        opened = carry.copy()
        opened[7:] = 0.04
        return np.vstack(
            [
                park(home, 15),
                park(closed, 42),
                ramp(closed, up, duration),
                park(up, 45),
                ramp(up, carry, duration),
                park(carry, 60),
                park(opened, 36),
            ]
        )

    # Four cross-over batches rotate all damping pairs through the same physical slots.
    shift = int(mode[-1]) if mode.startswith("roll_") else 0
    group = np.roll(np.array([[4.0, 100.0], [10.0, 100.0], [4.0, 10.0], [10.0, 10.0]]), shift, axis=0)
    cold = mode.startswith("cold")
    native = mode in ("native_0", "aligned_0")
    if native or cold:
        group[:] = [10, 10] if mode == "coldoverride_0" else [4, 100]
    damp = tensor(np.repeat(group, [7, 2], axis=1))
    meta["groups"] = group
    # Emulate the legacy write here only. No task controller is imported.
    if not native and not cold:
        rb.write_joint_damping_to_sim(damping=10.0)
        audit("scalar_write")
        step(q)
        reset()
        audit("after_scene_reset")
        rb.write_joint_damping_to_sim(damping=damp)
    if not cold:
        audit("assigned")
        assert torch.equal(view.get_dof_dampings().cpu(), damp.cpu())
    # The visual bridge's thickness axis runs from vertex 39 to 78.
    u = Usd.Stage.Open(cfg.scene.green_block.spawn.usd_path)
    mesh = UsdGeom.Mesh.Get(u, "/Xform/bridge")
    v = np.array(mesh.GetPointsAttr().Get(), float)
    v = (np.c_[v, np.ones(len(v))] @ np.array(mesh.ComputeLocalToWorldTransform(0)))[:, :3]
    y = v[78] - v[39]
    y[2] = 0
    y /= np.linalg.norm(y)
    B = np.array([np.cross(y, [0, 0, 1]), y, [0, 0, 1]]).T
    w = v @ B
    offset = (w.min(0) + w.max(0)) / 2
    orientation = np.roll(Rotation.from_matrix(B.T).as_quat(), 1)
    meta["offset"] = offset
    meta["basis"] = B
    center = np.array([0.3068906, 0.0, 0.5902819 - 0.103])

    def record(k):
        hand_pose = rb.data.body_link_pose_w[:, hand].clone()
        hand_pose[:, :3] -= origin
        pieces = [rb.data.joint_pos, rb.data.joint_vel, hand_pose, rb.data.joint_pos_target]
        if k:
            obj = scene[k].data.root_link_pose_w.clone()
            obj[:, :3] -= origin
            force = sensors[k].get_contact_force_matrix(dt=dt).reshape(n, 2, 3).norm(dim=-1)
            pieces += [obj, force, scene[k].data.root_vel_w]
        return torch.cat(pieces, dim=-1).clone()

    def trial(label, cmd, k=None, dx=0.0):
        reset()
        if k:
            c = center + np.array([dx, 0.0, 0.0])
            half = 0.02 if k == "cube" else (w.max(0)[2] - w.min(0)[2]) / 2
            place("plate", center - [0.0, 0.0, half + 0.010])
            if k == "cube":
                place(k, c + [0.0, 0.0, 0.00005])
            else:
                place(k, c + [0.009, 0.0, 0.00005] - offset, orientation)
        for i in range(60):
            step(q)
        if not cold and not torch.equal(view.get_dof_dampings().cpu(), damp.cpu()):
            raise ValueError(label)
        samples = [record(k)]
        commands = []
        targets = tensor(cmd).unsqueeze(1).repeat(1, n, 1)
        for count, target in enumerate(targets):
            if cold and count == 15:
                audit("before_close")
                rb.write_joint_damping_to_sim(damping=damp)
                audit("assigned")
            if mode.startswith("demo"):
                rb.write_joint_damping_to_sim(damping=damp)
            commands.append(step(target))
            samples.append(record(k))
        trace = arr(torch.stack(samples))
        assert np.isfinite(trace).all()
        assert np.array_equal(trace[1:, :, 25:34], arr(targets))
        assert np.max(abs(trace[0, :, :9] - home)) < 2e-5
        data[label] = trace
        data[label + "_cmd"] = arr(targets[:, 0])
        recorded = arr(torch.stack(commands))
        assert np.all(recorded == recorded[:, :1])
        data[label + "_8d"] = recorded[:, 0]
        meta["cases"][label] = {
            "object": k,
            "dx": dx,
            "steps": len(cmd),
            "command_sha": hashlib.sha256(data[label + "_cmd"].tobytes()).hexdigest(),
        }
        print("Recorded", label, len(cmd), flush=True)

    if cold:
        trial("eight60", pick(60), "eight")
    else:
        for j in range(7):
            trial("joint" + str(j + 1), step_test(j))
        trial("wave", wave())
        for d in (60, 24):
            cmd = pick(d)
            for k in [None] + names:
                trial((k or "empty") + str(d), cmd, k)
            if d == 60:
                for dx in (-0.003, 0.003):
                    for k in ("cube", "eight"):
                        if k in names:
                            trial(k + "_" + str(round(dx * 1000)), cmd, k, dx)
    audit("final")
    np.savez_compressed(out / "traces.npz", **data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Parent directory for new per-batch results")
    parser.add_argument("batch", choices=BATCHES)
    parser.add_argument("--compound", type=Path, help="Optional BridgeCompound.usda alongside its Bridge.usd")
    args = parser.parse_args()
    if args.batch.startswith("cold") and args.compound is None:
        parser.error("The two cold-start batches require --compound.")
    compound = args.compound.resolve(strict=True) if args.compound else None
    if compound:
        official = SRC / "packages/simulator/assets/scenes/living_room/objects/Bridge/Bridge.usd"
        if (
            compound.name != "BridgeCompound.usda"
            or compound.with_name("Bridge.usd").read_bytes() != official.read_bytes()
        ):
            parser.error("Use the PR #15 compound asset with the same original bridge.")
    out = args.output.resolve() / args.batch
    out.mkdir(parents=True, exist_ok=False)
    sys.argv = sys.argv[:1]
    from isaaclab.app import AppLauncher

    kit_args = "--/renderer/multiGpu/enabled=false"
    if sys.platform == "win32":
        kit_args = "--/app/vulkan=false --d3d12 " + kit_args
    app = AppLauncher(headless=True, device="cuda:0", kit_args=kit_args).app
    try:
        import torch

        with torch.inference_mode():
            run(args.batch, out, compound)
        print("ALL_DONE", flush=True)
    except Exception:
        traceback.print_exc()
        raise
    finally:
        app.close(skip_cleanup=True)


if __name__ == "__main__":
    main()
