"""Offline Windows/Linux G2 comparison. The official end labels always come from each frozen run."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image

SEEDS = (9318, 9321, 9322, 9323)
IDS = list(range(56, 80))
# The full trial (including all 43 source, asset and model SHA values), canonicalized with seed=0.
TRIAL = {"windows": "15738dfcbb2bf669127ad35a71cf3107c0f102ebd26e0214ca39ecbde842d5b9",
         "linux": "152e6d5d4f7f0fdf3b9e3e77f3b88c3cc88901de21a42f3a7f1d779aeb3a141f"}
PROBE = "46f9508dad0ddda9ecd3ec79f911f731ffc181dbe2be6de7a63e9b626aa1f3b6"
CAMERAS = ("front", "wrist")
BLOCKS = ("red_block", "green_block")


def require(ok, subject, message):
    if not ok:
        raise ValueError(f"{subject}: {message}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def read(path):
    return json.loads(path.read_bytes())


def load_batch(folder, platform, seed):
    trial = read(folder / "trial.json")
    batch = read(folder / "summary.json")
    require(trial["seed"] == batch["seed"] == seed and trial["indices"] == batch["indices"] == IDS,
            folder.name, "wrong seed or incomplete case set")
    require(canonical(dict(trial, seed=0)) == TRIAL[platform],
            folder.name, "trial configuration or source manifest mismatch")
    require(canonical(read(folder / "probe.json")) == PROBE,
            folder.name, "sensor probe configuration mismatch")
    require(batch["protocol_sha256"] == sha((folder / "trial.json").read_bytes()),
            folder.name, "trial digest mismatch")
    require(batch["physics_dt_s"] == trial["dt_s"] and batch["aa"] == 2,
            folder.name, "timing or anti-aliasing mismatch")
    for name in ("success", "startup"):
        require(batch[name + "_source_sha256"] == trial["source_sha256"][name + ".py"],
                folder.name, "success or startup digest mismatch")
    rows = [json.loads(line) for line in (folder / "episodes.jsonl").read_bytes().splitlines()]
    require(rows == batch["episodes"] and [row["index"] for row in rows] == IDS,
            folder.name, "episode list is incomplete, reordered or inconsistent with the batch")
    return rows, trial["source_sha256"]


def validate_pair(repo, win, lin):
    # Recreate both literal digests from the same text. Never accept an arbitrary hash mismatch.
    paths = ("tasks/template/single_arm_franka_cfg.py", "assets/scenes/living_room.py")
    require(len(win) == len(lin) == 43 and win.keys() == lin.keys(),
            "source", "expected 43 source entries on each platform")
    require({k for k in win if win[k] != lin[k]} == {Path(p).name for p in paths},
            "source", "unexpected source differences")
    for rel in paths:
        p = repo / "packages/simulator/src/simulator" / rel
        lf = p.read_bytes().replace(b"\r\n", b"\n")
        require(sha(lf) == win[p.name] and sha(lf.replace(b"\n", b"\r\n")) == lin[p.name],
                "source", "source is not identical after LF/CRLF normalization")


def inputs(folder, row, probe, stacked, measures):
    ep = folder / f"ep{row['index']:03d}"
    flags = (row["righting"]["passed"], row["executed_followup"], row["stacked"], row["early_lift"]["applied"])
    require(all(type(flag) is bool for flag in flags), ep.name, "expected strict Boolean outcomes")
    require(read(ep / "summary.json") == row,
            f"{folder.name}/{ep.name}", "episode summary differs from batch")
    require(sha((ep / "reset.json").read_bytes()) == row["reset_sha256"],
            f"{folder.name}/{ep.name}", "reset digest mismatch")
    scene = read(ep / "reset.json")
    state = scene["state"]
    require(scene["index"] == row["index"] and scene["variant"] == "E" and state["seed"] == row["seed"],
            f"{folder.name}/{ep.name}", "wrong scene, variant or seed")
    require(canonical(state) == row["initial_state_sha256"] and state["warmup_steps"] == 5,
            f"{folder.name}/{ep.name}", "initial state or warmup mismatch")
    images = {}
    for cam in CAMERAS:
        key = "step0000-" + cam
        with Image.open(ep / (key + ".png")) as im:
            rgb = np.asarray(im)
        require(rgb.shape == (480, 640, 3) and rgb.dtype == np.uint8,
                f"{folder.name}/{ep.name}", "invalid start image format")
        require(sha(rgb.tobytes()) == row["frame_sha256"][key] == scene["cameras"][cam]["rgb_sha256"],
                f"{folder.name}/{ep.name}", "RGB digest mismatch")
        images[cam] = rgb.astype(np.int16)
    path = ep / "trace.npz"
    require(sha(path.read_bytes()) == row["trace_sha256"],
            f"{folder.name}/{ep.name}", "trajectory digest mismatch")
    with np.load(path, allow_pickle=False) as z:
        keys = set(measures) | {"step", "step_dt_s", "episode_step", "contacts", "red_position",
                                 "red_quat_wxyz", "green_position", "green_quat_wxyz"}
        trace = {k: z[k] for k in keys if k in z.files}
        commands, actions = z["commands"], z["action"]
        require(commands.shape == (440, 8) and commands.dtype == np.float32,
                f"{folder.name}/{ep.name}", "invalid prefix shape or dtype")
        require(actions.shape == (row["steps"], 8) and np.array_equal(commands, actions[:440]),
                f"{folder.name}/{ep.name}", "prefix does not match executed actions")
        require(np.isfinite(commands).all() and sha(commands.tobytes()) == row["command_sha256"],
                f"{folder.name}/{ep.name}", "invalid command data or digest")
        require(trace["step"][-1] == row["steps"] and trace["step"][0] == 0 and z["case_seed"].item() == row["seed"],
                f"{folder.name}/{ep.name}", "timing or case seed mismatch")
        center = z["red_center_m"][-31:].astype(float) * 1000
    # The last 30 speeds correspond to intervals spanning 31 poses.
    m = {k: trace[k] for k in measures if k != "measurement_valid"}
    result = probe(trace)
    speed = m["red_speed_m_s"][-30:]
    require(np.isfinite(center).all() and center.shape == (31, 3),
            f"{folder.name}/{ep.name}", "invalid final red center poses")
    require(bool(result["original"][-1]) == row["stacked"] == (row["termination"] == "sustained_stack"),
            f"{folder.name}/{ep.name}", "original success predicate disagrees with recorded outcome")
    require(bool(result["supported"][-1]) == (row["support"]["last_terminal_support_steps"] == 30),
            f"{folder.name}/{ep.name}", "terminal support mismatch")
    # Diagnostic counterfactual only. These values never modify an episode's scoring.
    without_red_speed = stacked(dict(m, red_speed_m_s=np.zeros_like(m["red_speed_m_s"])))
    diag = dict(righted=int(row["righting"]["passed"]), executed=int(row["executed_followup"]),
                stacked=int(row["stacked"]), termination=row["termination"], steps=row["steps"],
                early_lift=int(row["early_lift"]["applied"]), supported30=int(result["supported"][-1]),
                only_red_speed_blocks30=int(not row["stacked"] and without_red_speed[-30:].all()),
                red_speed_ge15_steps=int(np.count_nonzero(speed >= .015)),
                red_speed_min_mm_s=float(speed.min()) * 1000, red_speed_peak_mm_s=float(speed.max()) * 1000,
                red_speed_integral_mm=float(speed.astype(float).sum()) * 1000 / 60,
                red_center_path_mm=np.linalg.norm(np.diff(center, axis=0), axis=1).sum(),
                red_center_net_mm=np.linalg.norm(center[-1] - center[0]),
                marker_diameter_mm=result["diameter_mm"][-1], marker_path_mm=result["path_mm"][-1],
                prefix_sha256=row["command_sha256"], trace_sha256=row["trace_sha256"])
    return scene, commands, images, diag


def quat_gap(x, y):
    # Sign-invariant geodesic distance. The chord form is stable near zero.
    q = np.array([x, y], dtype=float)
    require(q.shape == (2, 4) and np.isfinite(q).all() and np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-3),
            "initial orientation", "expected two finite unit quaternions")
    q /= np.linalg.norm(q, axis=1)[:, None]
    return np.degrees(4 * np.arcsin(min(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[0] + q[1])) / 2))


def pair(seed, case, left, right):
    p, c1, i1, w = left
    q, c2, i2, l = right
    x, y = p["state"], q["state"]
    require(p["family"] == q["family"] and x["seed"] == y["seed"],
            f"{seed}-{case}", "layout family or seed mismatch")
    frozen = ("joint_pos", "joint_vel", "warmup_steps", "warmup_action", "lighting", "light_color_rgb", "instruction")
    require(all(x[k] == y[k] for k in frozen),
            f"{seed}-{case}", "initial robot, lighting or task differs")
    for block in BLOCKS:
        keys = {"center_m", "root_m", "quat_wxyz", "yaw_deg", "roll_deg"}
        require(p["goals"][block].keys() == q["goals"][block].keys() == keys,
                f"{seed}-{case}", f"missing or extra {block} goal fields")
        for key in sorted(keys):
            left_goal = np.asarray(p["goals"][block][key])
            right_goal = np.asarray(q["goals"][block][key])
            require(left_goal.shape == right_goal.shape and np.isfinite(left_goal).all()
                    and np.allclose(left_goal, right_goal, rtol=0, atol=1e-12),
                    f"{seed}-{case}", f"nominal {block} {key} differs")
    data = dict(case=f"{seed}-{case}", family_seed=x["seed"], nominal_pair=1,
                same_warm_state=int(canonical(x) == canonical(y)))
    for stage in ("reset", "step5"):
        data[stage + "_max_center_gap_mm"] = 1000 * max(
            np.linalg.norm(np.array(p["measured"][stage][b]["center_m"]) - q["measured"][stage][b]["center_m"])
            for b in BLOCKS)
    data["step5_max_orientation_gap_deg"] = max(quat_gap(x["object_quat_wxyz"][b], y["object_quat_wxyz"][b])
                                               for b in BLOCKS)
    for cam in CAMERAS:
        data["same_first_" + cam] = int(np.array_equal(i1[cam], i2[cam]))
        data["first_" + cam + "_mae_rgb8"] = np.abs(i1[cam] - i2[cam]).mean()
    diff = np.abs(c1[:, :7].astype(float) - c2[:, :7])
    first = np.flatnonzero(diff.max(axis=1) > 1e-6)
    data.update(same_prefix=int(w["prefix_sha256"] == l["prefix_sha256"]),
                same_prefix_grip=int(np.array_equal(c1[:, 7], c2[:, 7])),
                first_gt_1e_6_rad=int(first[0] + 1) if len(first) else "",
                peak_arm_1_236_rad=diff[:236].max(), peak_arm_237_440_rad=diff[236:].max(),
                peak_arm_step=int(np.argmax(diff.max(axis=1)) + 1),
                result={(1, 1): "both", (1, 0): "windows_only", (0, 1): "linux_only", (0, 0): "neither"}
                [w["stacked"], l["stacked"]])
    for platform, metrics in (("windows", w), ("linux", l)):
        data.update({platform + "_" + k: value for k, value in metrics.items()})
    return data


def run(repo, runs, out):
    csv_path, json_path = out / "g2-platform-pairs.csv", out / "g2-platform-summary.json"
    if csv_path.exists() or json_path.exists():
        raise FileExistsError("Use a new output directory.")
    require(runs.is_dir(), "runs", "missing frozen batch directory")
    for rel, expected in (
        ("scripts/diagnostics/house_replay_data.py", "265e9161e7d1b15e65941aa53375a86a8521c51ce71e72e2665bedf6f10656e6"),
        ("scripts/advanced/house_stability_probe.py", "04b80bf7dfc888dac4524cd3ee75aeaf08d53ecde3b15408d4a444f86bef8b12"),
    ):
        require(sha((repo / rel).read_bytes().replace(b"\r\n", b"\n")) == expected,
                rel, "frozen scoring helper changed")
    sys.path.insert(0, str(repo.resolve()))
    try:
        from scripts.advanced.house_stability_probe import probe
        from scripts.diagnostics.house_replay_data import MEASURES, stacked
    finally:
        sys.path.pop(0)
    rows, sources = [], {}
    for seed in SEEDS:
        win = runs / ("fullwh22" if seed == 9322 else f"win-full{seed % 100}")
        lin = runs / f"vh{seed % 100}"
        a, src_a = load_batch(win, "windows", seed)
        b, src_b = load_batch(lin, "linux", seed)
        validate_pair(repo, src_a, src_b)
        evidence = repo / f"docs/advanced-level/evidence/integrated55-h-{seed}.csv"
        with evidence.open(encoding="utf-8-sig", newline="") as f:
            linux = list(csv.DictReader(f))
        audit = read(runs / f"diag-{win.name}.json")
        require(audit["strict_batch_pass"] is True and audit["verified_launch"] is True,
                win.name, "Windows audit did not pass or launch was not verified")
        require(audit["indices"] == IDS and audit["pilot_seed"] == seed and audit["audit_pass_count"] == 24,
                win.name, "incomplete or wrong Windows diagnostic batch")
        for name in ("trial", "summary", "probe", "episodes"):
            path = win / (name + (".jsonl" if name == "episodes" else ".json"))
            require(sha(path.read_bytes()) == audit[name + "_sha256"],
                    win.name, "Windows diagnostic file digest mismatch")
        sources[seed] = dict(windows_summary=sha((win / "summary.json").read_bytes()),
                             windows_diag_canonical=canonical(audit),
                             linux_summary=sha((lin / "summary.json").read_bytes()),
                             linux_candidate_csv_lf=sha(evidence.read_bytes().replace(b"\r\n", b"\n")))
        for idx, u, v, wt, lt in zip(IDS, a, b, audit["rows"], linux, strict=True):
            require(idx == wt["index"] and wt["complete_launch"] == 1 and wt["audit_pass"] is True,
                    f"{seed}-{idx}", "Windows audit row missing, invalid or out of order")
            require(wt["accepted_success"] is wt["raw_stacked"] is u["stacked"],
                    f"{seed}-{idx}", "Windows candidate verdict mismatch")
            require(u["trace_sha256"] == wt["trace_sha256"],
                    f"{seed}-{idx}", "Windows candidate trajectory mismatch")
            require(lt["case"] == f"{seed}-{idx}" and int(lt["family_seed"]) == u["seed"] == v["seed"],
                    f"{seed}-{idx}", "candidate case or family seed mismatch")
            require(lt["candidate_complete_launch"] == "1" and lt["candidate_trace_sha256"] == v["trace_sha256"],
                    f"{seed}-{idx}", "Linux candidate launch or trajectory mismatch")
            require(lt["candidate_termination"] == v["termination"] and int(lt["candidate_steps"]) == v["steps"],
                    f"{seed}-{idx}", "Linux termination or duration mismatch")
            require(str(int(v["righting"]["passed"])) == lt["candidate_righted_at_440"],
                    f"{seed}-{idx}", "Linux righting label mismatch")
            require(str(int(v["executed_followup"])) == lt["candidate_executed"],
                    f"{seed}-{idx}", "Linux handoff label mismatch")
            require(str(int(v["stacked"])) == lt["candidate_stacked"],
                    f"{seed}-{idx}", "Linux original result mismatch")
            left = inputs(win, u, probe, stacked, MEASURES)
            right = inputs(lin, v, probe, stacked, MEASURES)
            row = pair(seed, idx, left, right)
            require(row["windows_supported30"] == int(wt["supported_30"]),
                    f"{seed}-{idx}", "Windows physical support mismatch")
            require(row["linux_only_red_speed_blocks30"] == int(lt["candidate_speed_only"]),
                    f"{seed}-{idx}", "Linux speed-only annotation mismatch")
            require(abs(row["linux_red_speed_peak_mm_s"] - float(lt["candidate_final_peak_red_mm_s"])) < 1e-5,
                    f"{seed}-{idx}", "Linux terminal speed mismatch")
            rows.append(row)
        print(seed, "paired", len(a), flush=True)
    require(len(rows) == len({r["case"] for r in rows}) == 96,
            "pairs", "expected 96 distinct paired cases")
    out.mkdir(exist_ok=True, parents=True)
    with csv_path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            require(all(np.isfinite(v) for v in row.values() if isinstance(v, (float, np.floating))),
                    row["case"], "non-finite output value")
            writer.writerow({k: format(v, ".10g") if isinstance(v, (float, np.floating)) else v for k, v in row.items()})
    metrics = ("step5_max_center_gap_mm", "step5_max_orientation_gap_deg",
               "first_front_mae_rgb8", "first_wrist_mae_rgb8", "peak_arm_1_236_rad", "peak_arm_237_440_rad")
    summary = dict(scope="G2 development E, paired nominal scenes, no identical observation or command requirement",
                   pairs=len(rows), pair_counts=dict(Counter(r["result"] for r in rows)),
                   totals={k: sum(r[k] for r in rows) for k in rows[0] if k.startswith("same_") or
                           k.endswith(("_righted", "_stacked", "_supported30", "_only_red_speed_blocks30"))},
                   differences={k: dict(median=float(np.median([r[k] for r in rows])),
                                        maximum=float(max(r[k] for r in rows)),
                                        maximum_case=max(rows, key=lambda r: r[k])["case"]) for k in metrics},
                   source_fingerprints=sources, canonical_trials_zero_seed=TRIAL,
                   csv_sha256=sha(csv_path.read_bytes()))
    with json_path.open("x", encoding="utf-8", newline="\n") as f:
        print(json.dumps(summary, sort_keys=True, indent=2, allow_nan=False), file=f)
    print(summary["pair_counts"], summary["csv_sha256"])


def main():
    parser = argparse.ArgumentParser(
        description="Verify and compare four complete G2 Windows/Linux development batches (96 nominal scene pairs).",
        epilog="Requires NumPy, Pillow, trusted project sources and local evidence. CPU only. "
               "Original outcomes are preserved. Outputs are UTF-8 CSV and JSON; existing files are never overwritten.",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd(), metavar="ROOT",
                        help="Trusted project checkout containing scripts and docs/advanced-level/evidence "
                             "(default: current directory).")
    parser.add_argument("--runs", type=Path, required=True, metavar="ARCHIVE",
                        help="Batch root with win-full18, win-full21, fullwh22, win-full23, four Windows "
                             "diag-*.json audits and Linux vh18, vh21, vh22, vh23.")
    parser.add_argument("--out", type=Path, required=True, metavar="DIR",
                        help="Directory for g2-platform-pairs.csv and g2-platform-summary.json.")
    args = parser.parse_args()
    try:
        run(args.repo, args.runs, args.out)
    except (OSError, ValueError, TypeError, KeyError, ImportError, IndexError, csv.Error) as exc:
        parser.error(f"verification failed: {exc}")


if __name__ == "__main__":
    main()
