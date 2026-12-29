"""Independent reset-only XY/yaw diagnostic. No policy, task scoring or retained split.

Use the simulation Python with --headless --enable_cameras --out-dir NEW_DIR.
The first image follows five open-grip home steps. Optional side tests continue
holding the same command for two seconds. Pixel counts do not imply pose accuracy.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from pathlib import Path

import numpy as np

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import eval_house_assembly_paired as paired
from scripts.advanced import house_xy_yaw_pilot as pilot
from scripts.diagnostics import replay_house_assembly as replay
from scripts.diagnostics.house_replay_data import BLOCKS, CONTACTS, digest

INSTANCE = "instance_id_segmentation_fast"


def unit(q):
    x = np.asarray(q, dtype=float)
    if x.shape != (4,) or not np.isfinite(x).all() or np.linalg.norm(x) < 1e-9:
        raise ValueError("Invalid wxyz quaternion")
    return x / np.linalg.norm(x)


def mul(q, p):
    a, b = q[1:], p[1:]
    return unit(np.r_[q[0]*p[0] - a@b, q[0]*b + p[0]*a + np.cross(a, b)])


def apply(q, point):
    v = q[1:]
    return np.asarray(point) + 2*np.cross(v, q[0]*np.asarray(point) + np.cross(v, point))


def rotation(axis, degrees):
    half = math.radians(degrees) / 2
    return unit(np.r_[math.cos(half), math.sin(half)*np.asarray(axis)])


def target(xy, yaw, roll, nominal_z, nominal_q, center, long_axis, dz=0.):
    """Specify a geometric center and directed long axis, then solve for the USD root."""
    q0 = unit(nominal_q)
    axis = apply(q0, long_axis)
    nominal_yaw = math.degrees(math.atan2(axis[1], axis[0]))
    q = mul(rotation((0, 0, 1), yaw-nominal_yaw), mul(rotation(axis, roll), q0))
    xyz = np.r_[xy, nominal_z + apply(q0, center)[2] + dz]
    return dict(center_m=xyz.tolist(), root_m=(xyz-apply(q, center)).tolist(),
                quat_wxyz=q.tolist(), yaw_deg=yaw, roll_deg=roll)


def errors(goal, pos, quat, center, long_axis):
    q = unit(quat)
    ref = unit(goal["quat_wxyz"])
    c = np.asarray(pos) + apply(q, center)
    axis = apply(q, long_axis)
    yaw = math.degrees(math.atan2(axis[1], axis[0]))
    delta = (c-np.asarray(goal["center_m"]))*1000
    # q and -q describe the same rotation. A physically rotated 180° asset
    # remains distinct here even if the downstream task treats its ends alike.
    angle = math.degrees(4*math.asin(min(1., min(np.linalg.norm(q-ref), np.linalg.norm(q+ref))/2)))
    return dict(center_m=c.tolist(), xy_error_mm=float(np.linalg.norm(delta[:2])),
                dz_mm=float(delta[2]), orientation_error_deg=angle,
                directed_yaw_error_deg=(yaw-goal["yaw_deg"]+180) % 360 - 180)


def cases(seed, side_sweep=False):
    families = pilot.generate(seed)["families"]
    for f in families:
        for v in f["variants"]:
            yield f, v["variant"], v["red_yaw_deg"], v["green_yaw_deg"], 0.
    fixed = dict(families[0], family_id="same_center")
    for yaw in (0, 45, 90, 135, 179, 180):
        yield fixed, "boundary", yaw, yaw, 0.
    for roll in (-90, 90):
        yield fixed, "triangle_end", 0., 0., roll
    if side_sweep:
        for f in families:
            d = next(v for v in f["variants"] if v["variant"] == "D")
            for roll in (-90, 90):
                yield f, "side_sweep", d["red_yaw_deg"], d["green_yaw_deg"], roll


def pixel_evidence(frame, labels, prim_path):
    """Only count exact prim paths and descendants, not nearby objects of the same color."""
    ids = [int(k) for k, path in labels.items() if isinstance(path, str)
           and (path == prim_path or path.startswith(prim_path+"/"))]
    y, x = np.nonzero(np.isin(frame, ids))
    bbox = [int(x.min()), int(y.min()), int(x.max()), int(y.max())] if x.size else None
    return dict(ids=sorted(ids), pixels=int(x.size), bbox_xyxy=bbox)


def observe_cameras(env, out, index):
    cameras = paired._first_frames(env, out, index)
    masks = {}
    for name, entry in cameras.items():
        sensor = env.scene[name].data
        frame = sensor.output[INSTANCE][0, ..., 0].cpu().numpy()
        # Isaac Lab TiledCamera keeps a dictionary for the entire render
        # product. A conventional Camera has one dictionary per environment.
        info = sensor.info if isinstance(sensor.info, dict) else sensor.info[0]
        labels = info[INSTANCE]["idToLabels"]
        if frame.shape != (480, 640) or entry["frame"] != 1 or not labels:
            raise RuntimeError(f"Missing or shifted {name} observation")
        entry["blocks"] = {}
        masks[name] = np.zeros_like(frame, dtype=np.uint8)
        for i, block in enumerate(BLOCKS, 1):
            path = env.scene[block].root_physx_view.prim_paths[0]
            entry["blocks"][block] = pixel_evidence(frame, labels, path)
            masks[name][np.isin(frame, entry["blocks"][block]["ids"])] = i
        if name == "front" and not any(v["ids"] for v in entry["blocks"].values()):
            raise RuntimeError(f"No labeled front instances: {path}, {list(labels.items())[:4]}")
    np.savez_compressed(out/f"ep{index:03d}_masks.npz", **masks, block_order=BLOCKS)
    return cameras


def read_forces(env, contacts):
    # Vertical force alone can miss lateral contact between the two bodies.
    matrix = contacts.views[0][0].get_contact_force_matrix(dt=env.physics_dt)
    return contacts.sample()[0].tolist() + [float(matrix[0, 0].norm())]


def hold_side(env, contacts, startup, goal, constants):
    history = []
    hold = startup.home_action(env)
    red = env.scene["red_block"].data
    for step in range(6, 126):
        _, _, terminated, truncated, _ = env.step(hold)
        if (terminated | truncated).any().item():
            raise RuntimeError("Unexpected termination during isolated hold")
        pos = (red.root_pos_w[0]-env.scene.env_origins[0]).tolist()
        quat = red.root_quat_w[0].tolist()
        history.append(dict(step=step, forces_N=read_forces(env, contacts),
                            speed_mm_s=1000*float(red.root_lin_vel_w[0].norm()),
                            omega_rad_s=float(red.root_ang_vel_w[0].norm()),
                            **errors(goal, pos, quat, *constants[:2])))
    return history


def run_case(env, spec, index, out, contacts, startup, constants):
    family, variant, red, green, roll = spec
    selected = dict(lighting=[5000., 5600.], instruction=env.cfg.reference_text("name"))
    goals, defaults, history = {}, {}, []
    min_distance = env.cfg.min_object_distance
    if math.dist(family["red_center_xy_m"], family["green_center_xy_m"]) < .090:
        raise ValueError("Too close in center coordinates")

    def sample(_):
        history.append(read_forces(env, contacts))

    # Limit the override to this isolated one-slot diagnostic. The existing
    # reset helper writes defaults BEFORE rendering. Restore them even on failure.
    try:
        offsets = 0.
        for block in BLOCKS:
            name = block.split("_")[0]
            center, axis, half_delta = constants[block]
            original = env.scene[block].data.default_root_state
            defaults[block] = original.clone()
            end = roll if name == "red" else 0.
            goal = target(family[name+"_center_xy_m"], red if name == "red" else green,
                          end, float(original[0, 2]), original[0, 3:7].tolist(), center, axis,
                          half_delta if end else 0.)
            goals[block] = goal
            selected[name+"_xy"] = goal["root_m"][:2]
            offsets += math.dist(selected[name+"_xy"], goal["center_m"][:2])
            original[0, :7] = original.new_tensor(goal["root_m"] + goal["quat_wxyz"])
        # The shared helper tests root distance. The center test above is
        # authoritative here. Use its triangle-inequality bound for roots.
        env.cfg.min_object_distance = max(0., .090 - offsets - 1e-7)
        state = startup.reset_case(env, selected, seed=family["family_seed"], on_step=sample)
    finally:
        env.cfg.min_object_distance = min_distance
        for block, prev in defaults.items():
            env.scene[block].data.default_root_state.copy_(prev)
    if len(history) != 5 or not np.isfinite(history).all():
        raise RuntimeError("Incomplete contact measurements")
    startup.refresh_first_observation(env)
    cameras = observe_cameras(env, out, index)
    tail = (hold_side(env, contacts, startup, goals["red_block"], constants["red_block"])
            if variant == "side_sweep" else [])
    measures = {}
    for stage, snapshot in (("reset", state["reset"]), ("step5", state)):
        measures[stage] = {k: errors(goals[k], snapshot["object_position"][k],
                                       snapshot["object_quat_wxyz"][k], *constants[k][:2]) for k in BLOCKS}
    return dict(index=index, family=family["family_id"], variant=variant, goals=goals,
                below_legacy_root_separation=math.dist(selected["red_xy"], selected["green_xy"]) < min_distance,
                measured=measures, state=state, forces_N=history, cameras=cameras,
                mask_sha256=digest(out/f"ep{index:03d}_masks.npz"), hold=tail)


def interior(block):
    box = block["bbox_xyxy"]
    return bool(box and min(box[:2]) > 0 and box[2] < 639 and box[3] < 479)


def summarize(rows):
    def peak(stage, metric):
        return max(abs(r["measured"][stage][b][metric]) for r in rows for b in BLOCKS)

    force = np.array([r["forces_N"] for r in rows])
    return dict(
        n=len(rows), would_fail_legacy_root_guard=sum(r["below_legacy_root_separation"] for r in rows),
        max_abs={stage: {k: peak(stage, k) for k in ("xy_error_mm", "dz_mm", "orientation_error_deg",
                                                        "directed_yaw_error_deg")} for stage in ("reset", "step5")},
        both_table_support_step5=int(np.all(force[:, -1, 1:3] > 0, axis=1).sum()),
        block_contact_any=int(np.any(force[:, :, -1] > 0, axis=1).sum()),
        finger_or_wall_contact_any=int(np.any(force[:, :, 3:7] > 0, axis=(1, 2)).sum()),
        both_interior={cam: sum(all(interior(r["cameras"][cam]["blocks"][b]) for b in BLOCKS)
                                for r in rows) for cam in ("front", "wrist")},
        visible_pixels={cam: {b: [r["cameras"][cam]["blocks"][b]["pixels"] for r in rows]
                              for b in BLOCKS} for cam in ("front", "wrist")},
    )


def main():
    from isaaclab.app import AppLauncher
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=9317)
    parser.add_argument("--side-sweep", action="store_true", help="Also hold 12 paired D poses on each end")
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    out = args.out_dir
    if not args.enable_cameras or (out.exists() and any(out.iterdir())):
        parser.error("Require --enable_cameras and a fresh output directory")
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success
        constants = dict(green_block=(success.GREEN_CENTER_IN_ROOT, success.GREEN_SPAN_AXIS_R, 0.),
                         red_block=(success.RED_CENTER_IN_ROOT, success.RED_LONG_BASE_AXIS_R,
                                    success.RED_HALF_WIDTH_M-success.RED_HALF_HEIGHT_M))
        out.mkdir(parents=True, exist_ok=True)
        cfg = parse_env_cfg(paired.TASK, device=args.device, num_envs=1)
        cfg.seed = args.seed
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in ("front", "wrist"):
            sensor = getattr(cfg.scene, name)
            sensor.update_latest_camera_pose = True
            sensor.data_types = [*sensor.data_types, INSTANCE]
            sensor.colorize_instance_id_segmentation = False
        env = gym.make(paired.TASK, cfg=cfg).unwrapped
        try:
            if env.step_dt != env.physics_dt or not math.isclose(env.step_dt, 1/60):
                raise RuntimeError("Diagnostic requires 60 Hz physics and control")
            env.reset(seed=args.seed)
            contacts = replay.Contacts(env)
            rows = []
            with (out/"observations.jsonl").open("x", encoding="utf8") as stream:
                for i, spec in enumerate(cases(args.seed, args.side_sweep)):
                    row = run_case(env, spec, i, out, contacts, startup, constants)
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
                    stream.flush()
                    rows.append(row)
                    print(i, row["family"], row["variant"], np.round(row["forces_N"][-1], 3), flush=True)
            result = dict(scope="Diagnostic resets only. No planner, policy, scoring, or righting attempt.",
                          seed=args.seed, task=paired.TASK, dt_s=env.step_dt, aa=env.sim.get_setting("/rtx/post/aa/op"),
                          source_sha256={Path(m).name: digest(Path(m)) for m in
                                         (__file__, pilot.__file__, startup.__file__, success.__file__,
                                          replay.__file__, paired.__file__)},
                          contact_order=(*CONTACTS, "roof_bridge_norm_N"), observations_sha256=digest(out/"observations.jsonl"),
                          pilot=summarize(rows[:48]), boundary=summarize(rows[48:54]), triangle_end=summarize(rows[54:56]))
            if args.side_sweep:
                result["side_sweep"] = {}
                for side, group in ((-90, rows[56::2]), (90, rows[57::2])):
                    post = [r["hold"] for r in group]
                    force = np.array([[t["forces_N"] for t in seq] for seq in post])
                    result["side_sweep"][side] = dict(
                        **summarize(group), support_all_120=int(np.all(force[:, :, 1:3]>0, axis=(1, 2)).sum()),
                        peak_orientation_error_deg=max(t["orientation_error_deg"] for seq in post for t in seq),
                        peak_last30_speed_mm_s=max(t["speed_mm_s"] for seq in post for t in seq[-30:]))
            with (out/"summary.json").open("x", encoding="utf8") as f:
                json.dump(result, f, indent=2, allow_nan=False)
            print("Completed", len(rows), "reset diagnostics", flush=True)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
