"""Independent 230-step contact attribution, using the existing House Assembly scene.

Without --run only reconstitutes archived model actions. Does not score episodes.
Run from the Advanced project root. No policy or simulator code is patched.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import traceback

import numpy as np
from PIL import Image

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.advanced import house_visual_il as student
from scripts.advanced import verify_house_visual_il as verification
from scripts.advanced import eval_house_visual_il as ev
from scripts.advanced import house_assembly_evidence as evidence
from scripts.diagnostics import house_replay_data as replay

N = 230
PRE_V4_PROBE = "e9c3f032c5a87ea7497c86859a5b5d41d33a9a352ce18e576fd577e045bb6619"
ANCHORS = ["in_dist_right", "gap_closure_left", "diagonal_combo", "out_of_bounds"]
SCOPE = "house-approach-contact-230"
ORIGINAL_PROBE = "53c8b85d2d562d94dedee5066d007af34ac25b5c25c333957bddb4110a7fc20e"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def selected(kind):
    cases, split = evidence.read_cases(ev.DEV)
    if kind == "first":
        cases = cases[:1]
    if kind == "anchors":
        cases = [next(c for c in cases if c["category"] == k) for k in ANCHORS]
    return cases, split


def prepare(args):
    cases, split = selected(args.case_set)
    ref = json.loads((args.reference_dir / "summary.json").read_bytes())
    actor = student.VisualIL(args.model_dir, expected_version=args.version)
    verification.verify_reference(ref, actor.version, replay.digest(args.model_dir / "model.npz"))
    check(
        ref["cases_lf_sha256"] == split["cases_lf_sha256"]
        and ref["seed"] == ref["scene_seed"] == split["seed"]
        and ref["policy"] == "vision"
        and ref["action_horizon"] == 1
        and ref["step_dt_s"] == 1 / 60
        and ref["physics_dt_s"] == 1 / 60
        and ref["num_envs"] == 1,
        "Reference protocol",
    )
    items = []
    for case in cases:
        row = next(r for r in ref["episodes"] if r["case_id"] == case["case_id"])
        ep = row["episode"]
        path = args.reference_dir / f"ep{ep:03d}.npz"
        seed = evidence.case_seed(split["seed"], case["case_id"])
        check(
            replay.digest(path) == row["trace_sha256"]
            and row["case_seed"] == seed
            and row["start_sha256"] == evidence.validate_start(row["start"], case, seed),
            "Changed original evidence",
        )
        with np.load(path, allow_pickle=False) as z:
            check(z["case_id"].item() == row["case_id"] and z["case_seed"].item() == seed, "Foreign trace")
            t = {k: z[k] for k in ("joint_pos", "joint_vel", "action", "contacts", "step")}
        with Image.open(args.reference_dir / f"ep{ep:03d}_start_front.png") as im:
            img = np.array(im)
        check(
            evidence.sha256(img.tobytes()) == row["start"]["cameras"]["front"]["rgb_sha256"]
            and np.array_equal(t["joint_pos"][0], row["start"]["joint_pos"])
            and np.array_equal(t["step"][: N + 1], np.arange(N + 1)),
            "Reference prefix",
        )
        actor.reset()
        planned = np.stack([actor.predict(img, None, t["joint_pos"][k]) for k in range(N)])
        error = float(abs(planned - t["action"][:N]).max())
        check(error < 3e-6, "Archived commands not reproducible")
        items.append((case, row, t, error))
    return actor, ref, split, items


def paths(seq):
    return [str(x) for x in np.asarray(seq, object).reshape(-1)]


class Forces:
    """Observe each rigid link. Every pair is measured independently of the scoring channels."""

    def __init__(self, env, original):
        robot = env.scene["robot"]
        self.dt = env.physics_dt
        self.original = original
        view = env.sim.physics_sim_view
        links = paths(robot.root_physx_view.link_paths)
        names = [k.rsplit("/", 1)[-1] for k in links]
        check(len(links) == len(robot.body_names) and set(names) == set(robot.body_names), "Unmapped link")
        self.links = [links[names.index(k)] for k in robot.body_names]
        self.names = list(robot.body_names)
        scene = [
            *original.filters["table"],
            *[env.scene[k].root_physx_view.prim_paths[0] for k in replay.BLOCKS],
            *original.filters["walls"],
        ]
        self.targets = scene + self.links
        self.labels = ["table", "green_block", "red_block", "wall0", "wall1", "wall2"] + self.names
        self.parts = []
        self.order = []
        self.debug = []
        for i, link in enumerate(self.links):
            filters = [k for k in self.targets if k != link]
            monitor = view.create_rigid_contact_view(link, filter_patterns=filters)
            check(monitor.sensor_count == 1 and monitor.filter_count == len(filters), f"Bad view {link}")
            actual = paths(monitor.filter_paths)
            observed = paths(monitor.sensor_paths)
            check(
                observed == [link] and len(actual) == len(filters) and set(actual) == set(filters),
                f"Unexpected PhysX bindings {observed} {actual}",
            )
            self.parts.append(monitor)
            self.order.append([self.targets.index(k) for k in actual])
            self.debug.append(dict(sensor=observed, filters=actual))
        self.fingertips = []
        for key in ("panda_leftfinger", "panda_rightfinger"):
            p = self.links[self.names.index(key)]
            m = view.create_rigid_contact_view(p, filter_patterns=scene[:1], max_contact_data_count=32)
            check(m.sensor_count == m.filter_count == 1, "Missing fingertip/table channel")
            self.fingertips.append(m)
        self.metadata = dict(
            sensor_names=self.names,
            target_names=self.labels,
            link_paths=self.links,
            target_paths=self.targets,
            api_bindings=self.debug,
            pair_column_mapping=self.order,
            table_details=["panda_leftfinger", "panda_rightfinger"],
            table_patch_fields=["force_N", "x", "y", "z", "nx", "ny", "nz", "separation_m"],
            force_units="N, world axes, normal forces from rigid contact view",
            self_collision_config=getattr(robot.cfg.spawn.articulation_props, "enabled_self_collisions", None),
        )

    def sample(self):
        import torch

        forces = torch.stack([p.get_contact_force_matrix(dt=self.dt)[0] for p in self.parts])
        net = torch.stack([p.get_net_contact_forces(dt=self.dt)[0] for p in self.parts])
        detail = []
        for p in self.fingertips:
            force, point, normal, sep, count, offset = p.get_contact_data(dt=self.dt)
            buf = torch.cat(
                (force.reshape(-1, 1), point.reshape(-1, 3), normal.reshape(-1, 3), sep.reshape(-1, 1)), dim=1
            )
            idx = torch.arange(len(buf), device=buf.device)
            first = offset.reshape(-1)[0].to(torch.long)
            last = first + count.reshape(-1)[0].to(torch.long)
            mask = (first <= idx) & (idx < last)
            detail.append((torch.where(mask[:, None], buf, 0), count.reshape(-1)[0].to(torch.long).clone()))
        return dict(
            pair_raw_N=forces,
            net_N=net,
            table_patch=torch.stack([x[0] for x in detail]),
            table_count=torch.stack([x[1] for x in detail]),
            contacts=self.original.sample()[0].clone(),
        )

    def normalize(self, raw):
        out = np.zeros((len(raw), len(self.links), len(self.targets), 3), dtype=raw.dtype)
        for i, order in enumerate(self.order):
            out[:, i, order, :] = raw[:, i, :, :]
        return out


def first_nonzero(f):
    ix = np.flatnonzero(f > 0)
    return int(ix[0]) if len(ix) else None


def inspect_approach(t, ref, meta):
    names = meta["sensor_names"]
    columns = meta["target_names"]
    pair = t["pair_N"]
    check(
        pair.shape == (N + 1, len(names), len(columns), 3) and np.isfinite(pair).all(), "Incomplete force matrix"
    )
    check(
        np.isfinite(t["net_N"]).all() and np.isfinite(t["table_patch"]).all() and t["table_count"].max() < 32,
        "Nonfinite or saturated contact data",
    )
    force = np.linalg.norm(pair, axis=-1)
    check(
        np.array_equal(t["step"], np.arange(N + 1)) and np.array_equal(t["episode_step"], t["step"] + 5), "Clock"
    )
    # Old channels are independent views on red/green. A nonzero finger contact
    # after closing is a positive control for new link-to-roof mappings.
    components = np.stack([force[:, names.index(k), 2] for k in ("panda_leftfinger", "panda_rightfinger")], axis=1)
    cross = float(abs(components - t["contacts"][:, 3:5]).max())
    diff = float(abs(force[:, :, 3:6].max(axis=(1, 2)) - t["contacts"][:, -1]).max())
    fmax = float(components.max())
    tips = [names.index(k) for k in ("panda_leftfinger", "panda_rightfinger")]
    points = t["table_patch"]
    patch_total = (points[:, :, :, :1] * points[:, :, :, 4:7]).sum(axis=2)
    patch_diff = float(np.linalg.norm(patch_total - pair[:, tips, 0], axis=2).max())
    residual = np.linalg.norm(t["net_N"] - pair.sum(2), axis=-1)
    pre = slice(1, 216)

    def spike(dq):
        w = dq[145:171, 6]
        return 145 + int(abs(w).argmax())

    old = spike(ref["joint_vel"])
    peak = spike(t["joint_vel"])
    qerr = abs(t["joint_pos"] - ref["joint_pos"][: N + 1])
    verr = abs(t["joint_vel"] - ref["joint_vel"][: N + 1])
    aerr = abs(t["action"] - ref["action"][:N])
    candidate_pairs = []
    for i, j in zip(*np.nonzero(force[pre].max(axis=0) > 0)):
        f = force[:, i, j]
        candidate_pairs.append(
            dict(
                link=names[i],
                target=columns[j],
                first=first_nonzero(f),
                last=int(np.flatnonzero(f[:216] > 0)[-1]),
                peak_step=int(f[:216].argmax()),
                peak_N=float(f[:216].max()),
                at_peak_N=float(f[peak]),
                at_reference_spike_N=float(f[old]),
            )
        )
    table = force[:, :, 0].max(axis=1)
    same = old == peak and float(verr[144:172, 6].max()) < 0.01
    return dict(
        reference_peak_step=old,
        reference_J7_rad_s=float(ref["joint_vel"][old, 6]),
        peak_step=peak,
        peak_J7_rad_s=float(t["joint_vel"][peak, 6]),
        spike_reproduced=bool(same),
        peak_J7_disagreement_rad_s=float(verr[144:172, 6].max()),
        action_delta_max=float(aerr.max()),
        q_delta_max=float(qerr.max()),
        dq_delta_max=float(verr.max()),
        first_table_step=first_nonzero(table),
        preclose_table_peak_N=float(table[pre].max()),
        table_at_spike_N=float(table[peak]),
        preclose_self_peak_N=float(force[pre, :, 6:].max()),
        preclose_green_peak_N=float(force[pre, :, 1].max()),
        preclose_red_peak_N=float(force[pre, :, 2].max()),
        wall_peak_N=float(force[:, :, 3:6].max()),
        unmapped_net_residual_N=float(residual[pre].max()),
        original_finger_force_disagreement_N=cross,
        original_wall_force_disagreement_N=diff,
        table_points_disagreement_N=patch_diff,
        positive_control_N=fmax,
        contact_control_verified=bool(cross < 1e-3 and diff < 1e-3 and fmax > 0),
        preclose_contact_pairs=candidate_pairs,
    )


def episode(env, args, actor, item, sensors, startup, success):
    import torch
    from simulator.utils.rollout_log import asset_pose

    case, row, ref, old_error = item
    ep, seed = row["episode"], row["case_seed"]
    warm = []
    start = startup.reset_case(env, case, seed=seed, on_step=lambda e: warm.append(sensors.sample()))
    startup.refresh_first_observation(env)
    success.reset_stability_counter(env)
    start["robot_base"] = asset_pose(env.scene, "robot", 0)
    start["cameras"] = ev.paired._first_frames(env, args.out_dir, ep)
    fp = evidence.validate_start(start, case, seed)
    actor.reset()
    samples, actions, live = [], [], []

    def read(metrics):
        m = ev.paired._sample(env, metrics)
        m.update(sensors.sample())
        m["link_pos_m"] = (env.scene["robot"].data.body_pos_w[0] - env.scene.env_origins[0]).clone()
        m["link_quat_wxyz"] = env.scene["robot"].data.body_quat_w[0].clone()
        data = env.scene["ee_frame"].data
        m["frame_pos_m"] = (data.target_pos_w[0] - env.scene.env_origins[0]).clone()
        samples.append(m)

    with torch.no_grad():
        read(success.house_stack_metrics(env))
        for i in range(N):
            q = samples[-1]["joint_pos"].cpu().numpy().copy()
            cmd = actor.predict(ev.paired._rgb(env.scene["front"]), ev.paired._rgb(env.scene["wrist"]), q)
            live.append(np.asarray(cmd, dtype=np.float32).copy())
            target = ref["action"][i] if args.mode == "replay" else live[-1]
            act = torch.as_tensor(target, device=env.device, dtype=torch.float32).reshape(1, 8)
            actions.append(act[0].clone())
            _, _, done, timeout, _ = env.step(act)
            check(not bool(done[0]) and not bool(timeout[0]), "Unexpected episode boundary")
            success.update_house_stability(env, settle_steps=30)
            read(env._house_assembly_metrics)
    t = ev.paired._trace(samples, actions)
    t["live_action"] = np.stack(live)
    t["pair_N"] = sensors.normalize(t.pop("pair_raw_N"))
    t["warmup_pair_N"] = sensors.normalize(torch.stack([w["pair_raw_N"] for w in warm]).cpu().numpy())
    t["warmup_net_N"] = torch.stack([w["net_N"] for w in warm]).cpu().numpy()
    t["warmup_contacts"] = torch.stack([w["contacts"] for w in warm]).cpu().numpy()
    details = inspect_approach(t, ref, sensors.metadata)
    path = args.out_dir / f"ep{ep:03d}.npz"
    np.savez_compressed(
        path,
        **t,
        case_id=case["case_id"],
        episode=ep,
        case_seed=seed,
        sensor_names=sensors.names,
        target_names=sensors.labels,
        frame_names=env.scene["ee_frame"].data.target_frame_names,
        contact_order=replay.CONTACTS,
    )
    return dict(
        episode=ep,
        case_id=case["case_id"],
        seed=seed,
        start=start,
        start_sha256=fp,
        same_start=fp == row["start_sha256"],
        same_initial_rgb={
            k: start["cameras"][k]["rgb_sha256"] == row["start"]["cameras"][k]["rgb_sha256"] for k in ev.CAMERAS
        },
        reference_trace_sha256=row["trace_sha256"],
        reconstructed_reference_error_max=old_error,
        new_prediction_delta_max=float(abs(t["live_action"] - ref["action"][:N]).max()),
        trace_file=path.name,
        trace_sha256=replay.digest(path),
        **details,
    )


def run(env, args, bundle, startup, success):
    actor, ref, split, items = bundle
    env.reset(seed=split["seed"])
    original = ev.diagnostic.Contacts(env)
    sensors = Forces(env, original)
    header = ev._header(env, args, split, actor, original, startup, success)
    for name in (
        "step_dt_s",
        "physics_dt_s",
        "camera_period_s",
        "requested_aa",
        "actual_aa",
        "decimation",
        "render_interval",
        "settle_steps",
        "scene_seed",
        "action_horizon",
        "control",
        "solver_type",
        "model_sha256",
    ):
        check(header[name] == ref[name], f"Protocol mismatch {name}")
    header["policy_inputs"] = (
        "Frozen 8D commands with same-run visual prediction logged separately"
        if (args.mode == "replay")
        else "First RGB and measured initial q7 from a fresh reset"
    )
    header["comparison_limit"] = "Contact diagnostic only. No completion or ranking metric."
    summary = dict(
        **header,
        scope=SCOPE,
        training=False,
        official_denominator=0,
        mode=args.mode,
        steps=N,
        diagnostic_sha256=replay.digest(Path(__file__)),
        contact_metadata=sensors.metadata,
        reference_protocol_sha256=ref["protocol_sha256"],
        same_protocol=ref["protocol_sha256"] == header["protocol_sha256"],
        reference_summary_sha256=replay.digest(args.reference_dir / "summary.json"),
        planned_ids=[i[0]["case_id"] for i in items],
        episodes=[],
        complete=False,
    )
    path = args.out_dir / "contact_summary.json"
    replay.write_json(path, summary)
    for item in items:
        row = episode(env, args, actor, item, sensors, startup, success)
        summary["episodes"].append(row)
        summary["complete"] = len(summary["episodes"]) == len(items)
        replay.write_json(path, summary)
        print(
            row["case_id"],
            "J7",
            row["peak_step"],
            row["peak_J7_rad_s"],
            "repeated",
            row["spike_reproduced"],
            "table",
            row["first_table_step"],
            row["preclose_table_peak_N"],
            "self",
            row["preclose_self_peak_N"],
            "positive_control",
            row["contact_control_verified"],
            "pairs",
            row["preclose_contact_pairs"],
            flush=True,
        )


def audit(args, bundle):
    actor, ref, split, items = bundle
    root = args.audit_dir
    s = json.loads((root / "contact_summary.json").read_bytes())
    known = {replay.digest(Path(__file__)), ORIGINAL_PROBE}
    if actor.version <= 3:
        known.add(PRE_V4_PROBE)
    check(s["diagnostic_sha256"] in known, "Unrecognized probe")
    check(
        s["reference_summary_sha256"] == replay.digest(args.reference_dir / "summary.json")
        and s["reference_protocol_sha256"] == ref["protocol_sha256"]
        and s["model_sha256"] == ref["model_sha256"]
        and s["scope"] == SCOPE
        and s["steps"] == N
        and s["num_envs"] == 1
        and s["mode"] in ("live", "replay")
        and s["complete"]
        and not s["rankable"]
        and not s["training"]
        and not s["official_denominator"]
        and s["planned_ids"] == [i[0]["case_id"] for i in items],
        "Unexpected probe or reference",
    )
    verification.verify_reference(s, actor.version, ref["model_sha256"])
    for name in (
        "step_dt_s",
        "physics_dt_s",
        "camera_period_s",
        "requested_aa",
        "actual_aa",
        "decimation",
        "render_interval",
        "settle_steps",
        "scene_seed",
        "action_horizon",
        "control",
        "solver_type",
    ):
        check(s[name] == ref[name], f"Changed settings {name}")
    meta = s["contact_metadata"]
    sensors = meta["sensor_names"]
    check(
        meta["target_names"] == ["table", "green_block", "red_block", "wall0", "wall1", "wall2"] + sensors
        and len(set(sensors)) == len(sensors)
        and {"panda_leftfinger", "panda_rightfinger"} <= set(sensors),
        "Missing or unknown contact channels",
    )
    results = []
    for row, (case, baseline, archived, error) in zip(s["episodes"], items, strict=True):
        ep = baseline["episode"]
        seed = baseline["case_seed"]
        key = case["case_id"]
        path = root / f"ep{ep:03d}.npz"
        check(
            row["episode"] == ep
            and row["case_id"] == key
            and row["seed"] == seed
            and row["reference_trace_sha256"] == baseline["trace_sha256"]
            and evidence.validate_start(row["start"], case, seed) == row["start_sha256"]
            and row["same_start"] == (row["start_sha256"] == baseline["start_sha256"])
            and row["trace_file"] == path.name
            and row["trace_sha256"] == replay.digest(path),
            f"{key} trace",
        )
        with np.load(path, allow_pickle=False) as z:
            t = dict(z)
        check(
            t["sensor_names"].tolist() == sensors
            and t["target_names"].tolist() == meta["target_names"]
            and t["case_id"].item() == key
            and t["case_seed"].item() == seed
            and t["episode"].item() == ep
            and t["contact_order"].tolist() == list(replay.CONTACTS)
            and t["joint_pos"].shape == t["joint_vel"].shape == (N + 1, 9)
            and t["action"].shape == (N, 8)
            and np.array_equal(t["joint_pos"][0], row["start"]["joint_pos"])
            and np.array_equal(t["joint_vel"][0], row["start"]["joint_vel"]),
            f"{key} trace origin",
        )
        for camera in ev.CAMERAS:
            with Image.open(root / f"ep{ep:03d}_start_{camera}.png") as im:
                rgb = np.array(im)
            check(
                evidence.sha256(rgb.tobytes()) == row["start"]["cameras"][camera]["rgb_sha256"],
                f"{key} camera {camera}",
            )
            if camera == "front":
                verification.compare_commands(actor, rgb, t["joint_pos"][0], t["live_action"])
        target = archived["action"][:N] if s["mode"] == "replay" else t["live_action"]
        check(np.array_equal(target, t["action"]), f"{key} changed executed commands")
        expected = inspect_approach(t, archived, meta)
        for field, value in expected.items():
            check(
                value == row[field]
                or (isinstance(value, float) and np.isclose(value, row[field], rtol=1e-6, atol=1e-6)),
                f"{key} changed metric {field}",
            )
        results.append(dict(case_id=key, same_start=row["same_start"], **expected))
    return dict(
        scope=SCOPE,
        official_denominator=0,
        mode=s["mode"],
        version=actor.version,
        episodes=len(results),
        steps_per_episode=N,
        model_sha256=s["model_sha256"],
        probe_sha256=s["diagnostic_sha256"],
        audit_sha256=replay.digest(Path(__file__)),
        summary_sha256=replay.digest(root / "contact_summary.json"),
        repeated_J7_windows=sum(r["spike_reproduced"] for r in results),
        control_checks=sum(r["contact_control_verified"] for r in results),
        early_table_cases=sum(r["preclose_table_peak_N"] > 0 for r in results),
        early_self_cases=sum(r["preclose_self_peak_N"] > 0 for r in results),
        early_red_cases=sum(r["preclose_red_peak_N"] > 0 for r in results),
        early_green_cases=sum(r["preclose_green_peak_N"] > 0 for r in results),
        wall_cases=sum(r["wall_peak_N"] > 0 for r in results),
        records=results,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--mode", choices=["replay", "live"], default="replay")
    p.add_argument("--model-dir", type=Path, required=True)
    p.add_argument("--reference-dir", type=Path, required=True)
    p.add_argument("--version", type=int, choices=tuple(verification.FROZEN), required=True)
    p.add_argument("--audit-dir", type=Path, help="CPU verification of prior contact diagnostics")
    p.add_argument("--report", type=Path, help="Write a new audit JSON file")
    p.add_argument("--case-set", choices=["first", "anchors", "all"], default="first")
    p.add_argument("--out-dir", type=Path)
    if "--run" in sys.argv:
        from isaaclab.app import AppLauncher

        AppLauncher.add_app_launcher_args(p)
    args = p.parse_args()
    bundle = prepare(args)
    print(
        "Reproduced source predictions:",
        len(bundle[-1]),
        "x",
        N,
        "max error",
        max(i[-1] for i in bundle[-1]),
        flush=True,
    )
    if args.audit_dir:
        check(not args.run, "Use --audit-dir or --run separately")
        result = audit(args, bundle)
        text = json.dumps(result, indent=2, allow_nan=False)
        if args.report:
            with args.report.open("x", encoding="utf8") as stream:
                stream.write(text + "\n")
        print(text)
        return
    if not args.run:
        return
    check(args.enable_cameras and args.out_dir is not None, "Supply --enable_cameras and --out-dir")
    args.out_dir = args.out_dir.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=False)
    args.policy = "vision"
    args.action_horizon = 1
    args.episode_length_s = 20.0
    launcher = AppLauncher(vars(args))
    try:
        import gymnasium as gym
        import simulator.tasks  # noqa: F401
        from isaaclab_tasks.utils import parse_env_cfg
        from simulator.tasks.house_assembly import startup, success

        cfg = parse_env_cfg(ev.paired.TASK, device=args.device, num_envs=1)
        cfg.seed = bundle[2]["seed"]
        cfg.use_joint_position_actions()
        cfg.recorders = None
        cfg.terminations.success = cfg.terminations.time_out = None
        for name in (*replay.BLOCKS, "robot"):
            getattr(cfg.scene, name).spawn.activate_contact_sensors = True
        for name in ev.CAMERAS:
            getattr(cfg.scene, name).update_latest_camera_pose = True
        env = gym.make(ev.paired.TASK, cfg=cfg).unwrapped
        try:
            run(env, args, bundle, startup, success)
        finally:
            env.close()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        launcher.app.close()


if __name__ == "__main__":
    main()
