"""Record free settling in 27 fixed development scenes, with no pickup or righting.

At reset (step zero) no fresh solver force exists. Observe five open-grip home
steps and keep that same action for steps 6..125 (two seconds at 60 Hz).
Capture both 30 Hz cameras at steps 5 and 125, frames 1 and 61. The audit
reports support and drift independently, without grading stacking success.

python scripts/diagnostics/house_fallen_start.py --headless --enable_cameras --out-dir outputs/advanced/fallen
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
from scripts.diagnostics import house_xy_yaw_reset as reset
from scripts.diagnostics.house_replay_data import BLOCKS, CONTACTS, digest
from scripts.diagnostics import house_fallen_pose as geo

SEED = 9317
FAMILIES = (0, 5, 10)
CONDITIONS = (
    ("upright", "red_upright", "green_upright"),
    ("red_left", "red_left", "green_upright"),
    ("red_right", "red_right", "green_upright"),
    ("red_ridge", "red_ridge", "green_upright"),
    ("green_left", "red_upright", "green_left"),
    ("green_right", "red_upright", "green_right"),
    ("green_upside_down", "red_upright", "green_upside_down"),
    ("both_left", "red_left", "green_left"),
    ("both_right", "red_right", "green_right"),
)


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def save(path, obj):
    with path.open("x", encoding="utf8") as stream:
        json.dump(obj, stream, allow_nan=False, indent=2, default=lambda value: value.tolist())
        stream.write("\n")


def specifications():
    families = reset.pilot.generate(SEED)["families"]
    for i in FAMILIES:
        family = families[i]
        original = next(v for v in family["variants"] if v["variant"] == "D")
        for label, red, green in CONDITIONS:
            goals = {}
            for color, mode in (("red", red), ("green", green)):
                goal = geo.target(mode, family[color + "_center_xy_m"], original[color + "_yaw_deg"])
                points = geo.world_vertices(color + "_block", goal["root_m"], goal["quat_wxyz"])
                check(abs(np.min(points[:, 2]) - 0.364) < 5.0e-6, f"{mode} surface height")
                check(
                    np.allclose(goal["center_m"][:2], family[color + "_center_xy_m"], atol=1e-8, rtol=0),
                    f"{mode} center shift",
                )
                goals[color + "_block"] = goal
            check(
                math.dist(goals["red_block"]["root_m"][:2], goals["green_block"]["root_m"][:2]) >= 0.09,
                "Original separation guard",
            )
            yield dict(
                name=f"{i:02d}-{label}",
                condition=label,
                family=i,
                family_seed=family["family_seed"],
                goals=goals,
            )


class Probes:
    """Read table normal forces, finger contacts and direct link-to-object/table contacts."""

    def __init__(self, env):
        self.env = env
        self.core = reset.replay.Contacts(env)
        self.dt = env.physics_dt
        view = env.sim.physics_sim_view
        (table,) = self.core.filters["table"]
        objects = [env.scene[k].root_physx_view.prim_paths[0] for k in BLOCKS]
        paths = [str(p) for p in np.asarray(env.scene["robot"].root_physx_view.link_paths, object).reshape(-1)]
        self.hand = {}
        targets = [table, *objects]
        for path in paths:
            name = path.split("/")[-1]
            if name in ("panda_hand", "panda_leftfinger", "panda_rightfinger"):
                monitor = view.create_rigid_contact_view(path, filter_patterns=targets)
                actual = [str(x) for x in np.asarray(monitor.filter_paths, object).reshape(-1)]
                check(set(actual) == set(targets) and monitor.sensor_count == 1, "Invalid hand bindings")
                self.hand[name] = monitor, [actual.index(p) for p in targets]
        check(len(self.hand) == 3, f"Incomplete hand measurements {list(self.hand)}")
        self.surface = {}
        for name, obj in zip(BLOCKS, objects, strict=True):
            probe = view.create_rigid_contact_view(obj, filter_patterns=[table], max_contact_data_count=64)
            check(probe.filter_count == probe.sensor_count == 1, "Bad contact bindings")
            self.surface[name] = probe

    def read(self):
        force = dict(
            zip((*CONTACTS, "roof_bridge_norm_N"), reset.read_forces(self.env, self.core), strict=True)
        )
        hand = {}
        for name, (view, order) in self.hand.items():
            raw = view.get_contact_force_matrix(dt=self.dt)[0].norm(dim=-1).tolist()
            hand[name] = {k: raw[i] for k, i in zip(("table", *BLOCKS), order, strict=True)}
        patches = {}
        for name, view in self.surface.items():
            force_mag, _, _, sep, count, offset = view.get_contact_data(dt=self.dt)
            n, begin = int(count.flatten()[0]), int(offset.flatten()[0])
            check(n < 64, "Table contact buffer full")
            patches[name] = dict(
                points=n,
                min_separation_mm=1000 * float(sep.flatten()[begin : begin + n].min()) if n else None,
                max_point_force_N=float(force_mag.flatten()[begin : begin + n].abs().max()) if n else 0.0,
            )
        return dict(forces_N=force, hand_N=hand, table_points=patches)


def axes(success):
    return dict(
        red_block=(success.RED_LONG_BASE_AXIS_R, success.RED_RIDGE_UP_AXIS_R),
        green_block=(success.GREEN_SPAN_AXIS_R, success.GREEN_FLAT_UP_AXIS_R),
    )


def state(env):
    result = {key: {} for key in ("object_position", "object_quat_wxyz", "object_lin_vel", "object_ang_vel")}
    for name in BLOCKS:
        body = env.scene[name].data
        result["object_position"][name] = (body.root_pos_w[0] - env.scene.env_origins[0]).tolist()
        result["object_quat_wxyz"][name] = body.root_quat_w[0].tolist()
        result["object_lin_vel"][name] = body.root_lin_vel_w[0].tolist()
        result["object_ang_vel"][name] = body.root_ang_vel_w[0].tolist()
    return result


def measure(snapshot, spec, basis):
    out = {}
    for name in BLOCKS:
        goal = spec["goals"][name]
        p, q = snapshot["object_position"][name], reset.unit(snapshot["object_quat_wxyz"][name])
        lin, omega = snapshot["object_lin_vel"][name], snapshot["object_ang_vel"][name]
        metrics = geo.errors(goal, p, q)
        long, up = [reset.apply(q, v) for v in basis[name]]
        out[name] = dict(
            metrics,
            root_m=p,
            quat_wxyz=q.tolist(),
            long_axis=long.tolist(),
            up_axis=up.tolist(),
            measured_yaw_deg=math.degrees(math.atan2(long[1], long[0])),
            linear_velocity_m_s=lin,
            angular_velocity_rad_s=omega,
            speed_mm_s=float(1000 * np.linalg.norm(lin)),
            omega_rad_s=float(np.linalg.norm(omega)),
        )
    return out


def images(env, directory, step):
    from PIL import Image

    result = {}
    check(int(env.episode_length_buf[0]) == step, "Camera step mismatch")
    for name in ("front", "wrist"):
        camera = env.scene[name]
        rgb = reset.paired._rgb(camera)
        frame = int(camera.frame[0])
        check(rgb.shape == (480, 640, 3) and rgb.dtype == np.uint8 and rgb.max() != rgb.min(), "Malformed RGB")
        check(
            frame == (step - 5) // 2 + 1 and math.isclose(camera.cfg.update_period, 1 / 30),
            "Sensor clock mismatch",
        )
        p = directory / f"step{step:03d}-{name}.png"
        with p.open("xb") as stream:
            Image.fromarray(rgb).save(stream, format="PNG")
        with Image.open(p) as image:
            check(np.array_equal(rgb, np.array(image)), "RGB/PNG mismatch")
        result[name] = dict(
            file=p.name,
            frame=frame,
            sha256=digest(p),
            time_after_start_s=(step - 5) / 60,
            pos_m=(camera.data.pos_w[0] - env.scene.env_origins[0]).tolist(),
            quat_wxyz=camera.data.quat_w_world[0].tolist(),
            intrinsics=camera.data.intrinsic_matrices[0].tolist(),
        )
    return result


def take(env, directory, spec, probes, startup, basis):
    directory.mkdir()
    samples = []

    def observe(current):
        step = len(samples) + 1
        check(int(current.episode_length_buf[0]) == step, "Missing physics step")
        samples.append(dict(step=step, blocks=measure(state(current), spec, basis), **probes.read()))

    case = dict(lighting=[5000.0, 5600.0], instruction=env.cfg.reference_text("name"))
    originals = {}
    try:
        for name in BLOCKS:
            value = env.scene[name].data.default_root_state
            originals[name] = value.clone()
            goal = spec["goals"][name]
            value[0, :7] = value.new_tensor([*goal["root_m"], *goal["quat_wxyz"]])
            case[name.split("_")[0] + "_xy"] = goal["root_m"][:2]
        start = startup.reset_case(env, case, seed=spec["family_seed"], on_step=observe)
    finally:
        for name, original in originals.items():
            env.scene[name].data.default_root_state.copy_(original)
    check(len(samples) == 5 and start["warmup_steps"] == 5, "Expected five warmup steps")
    startup.refresh_first_observation(env)
    first = images(env, directory, 5)
    initial = dict(
        step=0,
        blocks=measure(start["reset"], spec, basis),
        forces_N=None,
        hand_N=None,
        table_points=None,
        reason="No solver step at reset. Previous contact buffers are not evidence.",
    )
    for value in initial["blocks"].values():
        check(value["speed_mm_s"] < 0.001 and value["omega_rad_s"] < 1e-5, "Nonzero initial velocity")
    hold = startup.home_action(env)
    check(hold[0].tolist() == start["warmup_action"], "Hand target differs from warmup")
    for _ in range(120):
        _, _, done, timed, _ = env.step(hold)
        check(not bool((done | timed)[0]), "Unexpected termination")
        observe(env)
    last = images(env, directory, 125)
    save(
        directory / "observations.json",
        dict(
            spec=spec,
            step_zero=initial,
            snapshots=[initial, samples[4], samples[-1]],
            start=start,
            cameras={"5": first, "125": last},
            samples=samples,
            hold_command=hold[0].tolist(),
        ),
    )
    result = summarize(spec, samples, digest(directory / "observations.json"))
    print(
        "COMPLETE",
        spec["name"],
        [
            (result[k]["support_steps"], round(result[k]["peak_orientation_error_deg"], 3))
            for k in ("red_block", "green_block")
        ],
        flush=True,
    )
    return result


def summarize(spec, samples, sha256):
    """Keep the original 120-step support denominator and 30-step tail."""
    result = dict(name=spec["name"], sha256=sha256)
    for name, key in (("red_block", "roof_on_table_z_N"), ("green_block", "bridge_on_table_z_N")):
        result[name] = dict(
            support_steps=sum(s["forces_N"][key] > 0 for s in samples[5:]),
            step5_load_N=samples[4]["forces_N"][key],
            step125_load_N=samples[-1]["forces_N"][key],
            peak_orientation_error_deg=max(s["blocks"][name]["orientation_error_deg"] for s in samples),
            warmup_peak_N=max(s["forces_N"][key] for s in samples[:5]),
            min_gap_mm=min(s["blocks"][name]["bottom_gap_mm"] for s in samples),
            last30_peak_speed_mm_s=max(s["blocks"][name]["speed_mm_s"] for s in samples[-30:]),
        )
    return result


def main():
    from isaaclab.app import AppLauncher

    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", type=Path, required=True)
    AppLauncher.add_app_launcher_args(parser)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    check(
        not out.exists() and args.headless and args.enable_cameras,
        "Use --headless --enable_cameras and a new output directory",
    )
    specs = list(specifications())
    out.mkdir(parents=True)
    save(
        out / "plan.json",
        dict(
            seed=SEED,
            families=FAMILIES,
            step_hz=60,
            camera_hz=30,
            warmup=5,
            hold=120,
            specs=specs,
            source_sha256={
                Path(p).name: digest(Path(p))
                for p in (__file__, geo.__file__, reset.__file__, reset.pilot.__file__, reset.replay.__file__)
            },
        ),
    )
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(reset.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = SEED
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in ("front", "wrist"):
            sensor = getattr(cfg.scene, name)
            sensor.update_latest_camera_pose = True
            sensor.data_types = [*sensor.data_types, reset.INSTANCE]
            sensor.colorize_instance_id_segmentation = False
        env = gym.make(reset.paired.TASK, cfg=cfg).unwrapped
        try:
            check(env.step_dt == env.physics_dt == 1 / 60 and env.cfg.decimation == 1, "Wrong physical clock")
            env.reset(seed=SEED)
            probes = Probes(env)
            basis = axes(success)
            results = []
            for spec in specs:
                results.append(take(env, out / spec["name"], spec, probes, startup, basis))
            save(
                out / "summary.json",
                dict(
                    scope="Free settling without pickup or righting.",
                    results=results,
                    plan_sha256=digest(out / "plan.json"),
                    dt_s=env.step_dt,
                    task=reset.paired.TASK,
                    aa=env.sim.get_setting("/rtx/post/aa/op"),
                    startup_sha256=digest(Path(startup.__file__)),
                    geometry_sha256=digest(Path(success.__file__)),
                ),
            )
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
