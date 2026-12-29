"""Offline replay checks. Compare on the original 60 Hz command clock and at every physics tick."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.diagnostics import house_fixed_replay as experiment
from scripts.diagnostics import house_passive_stack_audit as passive
from scripts.diagnostics import house_xy_yaw_audit as audit

run, require = experiment.run, audit.require


def load_npz(path):
    with np.load(path, allow_pickle=False) as f:
        return dict(f)


def phase(speed, repeat):
    """Every tick and separately every command end, both over the last half second."""
    result = {}
    for prefix, samples in (("physics", speed), ("control", speed[repeat-1::repeat])):
        require(len(samples) == (30*repeat if prefix == "physics" else 30), "wrong time window")
        result[prefix+"_odd_mm_s"] = samples[::2].astype(float).mean()*1000
        result[prefix+"_even_mm_s"] = samples[1::2].astype(float).mean()*1000
        result[prefix+"_crossings"] = int(np.count_nonzero(np.diff(samples >= .015)))
        result[prefix+"_speed_fail_ticks"] = int((samples >= .015).sum())
    return result


def centre(points):
    """Use every strictly positive scalar normal force, independent of the point order."""
    active = points[points[:, 0] > 0].astype(float)
    if len(active) == 0:
        return None
    return np.average(active[:, 1:4], axis=0, weights=active[:, 0])


def lag(centres, i, distance):
    if i < distance or centres[i] is None or centres[i-distance] is None:
        return None
    return float(np.linalg.norm(centres[i] - centres[i-distance])*1000)


def contact_rows(t, hz, index, error):
    counts, points = t["point_count"], t["point_data"]
    n, window = len(t["tick"]), hz//2
    require(counts.shape == (n,) and np.issubdtype(counts.dtype, np.integer)
            and (counts >= -1).all() and (counts < experiment.CAP).all()
            and bool(error) == bool(np.any(counts == -1)), "missing or truncated contact metadata")
    require(points.shape == (int(np.maximum(counts, 0).sum()), 8)
            and np.isfinite(points).all(), "point records")
    chunks = np.split(points.astype(float), np.cumsum(np.maximum(counts, 0))[:-1])
    aggregate = np.array([np.dot(x[:, 0], x[:, 6]) for x in chunks])
    valid = counts >= 0
    err = np.abs(aggregate[valid] - t["contacts"][valid, 0])
    require(np.allclose(aggregate[valid], t["contacts"][valid, 0], rtol=1e-5, atol=1e-5),
            "contact normals do not reproduce matrix load")
    stats = dict(capacity=experiment.CAP, missing_ticks=int((~valid).sum()),
                 peak_point_count=int(counts.max()) if valid.any() else None,
                 max_load_error_N=err.max() if err.size else None)
    centres, rows = [], []
    for j in range(n-window, n):
        k = j+1-5*(hz//60)
        a = chunks[j]
        p = centre(a) if valid[j] else None
        centres.append(p)
        com = t["red_com"][j]
        row = dict(index=index, hz=hz, tick=k, time_s=k/hz, control=(k-1)//(hz//60)+1,
                   point_count=int(counts[j]) if valid[j] else None,
                   positive_count=int((a[:, 0] > 0).sum()) if valid[j] else None,
                   zero_count=int((a[:, 0] == 0).sum()) if valid[j] else None,
                   normal_sum_N=np.maximum(a[:, 0], 0).sum() if valid[j] else None,
                   largest_share=a[:, 0].max()/np.maximum(a[:, 0], 0).sum() if p is not None else None,
                   roof_bridge_z_N=t["contacts"][j, 0], bridge_table_z_N=t["contacts"][j, 1],
                   red_speed_mm_s=float(t["red_speed_m_s"][j])*1000)
        for axis, name in enumerate("xyz"):
            row["centre_"+name+"_m"] = p[axis] if p is not None else None
            row["com_"+name+"_m"] = com[axis]
            row["com_v"+name+"_mm_s"] = float(com[7+axis])*1000
        for d in (1, 2):
            row[f"centre_lag{d}_mm"] = lag(centres, len(centres)-1, d)
        rows.append(row)
    for d in (1, 2):
        values = [r[f"centre_lag{d}_mm"] for r in rows if r[f"centre_lag{d}_mm"] is not None]
        stats[f"pairs_lag{d}"] = len(values)
        stats[f"mean_centre_lag{d}_mm"] = np.mean(values) if values else None
    return rows, stats


def compare(t, old, record, original, hz, geometry):
    repeat = hz//60
    aligned = slice(5*repeat-1, None, repeat)
    require(len(t["tick"][aligned]) == len(old["step"]), "unaligned control clocks")
    row = dict(index=record["index"], hz=hz, reset_exact=record["start"]["reset"] == original["start"]["reset"])
    fields = {"q": "joint_pos", "qdot": "joint_vel", "contacts": "contacts"}
    for color in ("red", "green"):
        def pose(trace):
            return run.actual(trace[color+"_position"], trace[color+"_quat_wxyz"], geometry[color+"_block"])
        centres, yaw = pose(t)
        old_centres, old_yaw = pose(old)
        dist = np.linalg.norm(centres[aligned]-old_centres, axis=1)*1000
        angle = np.abs((yaw[aligned]-old_yaw+90) % 180-90)
        quat = color+"_quat_wxyz"
        a, b = t[quat][aligned].astype(float), old[quat].astype(float)
        a /= np.linalg.norm(a, axis=1, keepdims=True)
        b /= np.linalg.norm(b, axis=1, keepdims=True)
        b[np.sum(a*b, axis=1) < 0] *= -1
        rotation = np.degrees(4*np.arctan2(np.linalg.norm(a-b, axis=1), np.linalg.norm(a+b, axis=1)))
        for suffix in ("_position", "_quat_wxyz", "_speed_m_s"):
            fields[color+suffix] = color+suffix
        row.update({color+"_start_mm":dist[0], color+"_max_mm":dist.max(), color+"_end_mm":dist[-1],
                    color+"_start_axis_deg":angle[0], color+"_max_axis_deg":angle.max(),
                    color+"_max_rotation_deg":rotation.max()})
    row["control_state_exact"] = all(np.array_equal(t[k][aligned], old[v]) for k, v in fields.items())
    arm = np.abs(t["q"][aligned, :7] - old["joint_pos"][:, :7])
    speed = np.abs(t["red_speed_m_s"][aligned]-old["red_speed_m_s"])*1000
    row.update(arm_start_rad=arm[0].max(), arm_max_rad=arm.max(), red_speed_max_delta_mm_s=speed.max(),
               max_contact_delta_N=np.abs(t["contacts"][aligned]-old["contacts"]).max(),
               warmup_force_delta_N=np.abs(t["warmup_forces"][:, :7]-old["warmup_contacts"]).max())
    for c in run.evidence.CAMERAS:
        key = "start_"+c+"_rgb"
        row[c+"_rgb_exact"] = np.array_equal(t[key], old[key])
    return row


def checked_trial(folder, record, archive, source, hz):
    index, repeat = record["index"], hz//60
    n, src_sha, cmd_sha = experiment.CASES[index]
    length, warmup = (n+5)*repeat, 5*repeat
    actions = experiment.archive(archive, index)
    original, = [r for r in source["episodes"] if r["episode"] == index]
    require(original["trace_sha256"] == record["source_trace_sha256"] == src_sha
            and record["action_sha256"] == cmd_sha and record["control_steps"] == n
            and record["physics_steps"] == length and record["family_seed"] == original["case_seed"],
            "source and clocks")
    old = audit.verify_trace(archive, original)
    path = folder/f"ep{index:03d}.npz"
    require(record["trace"] == path.name and experiment.digest(path) == record["sha256"], "trace digest")
    t = load_npz(path)
    require(np.array_equal(t["tick"], np.arange(1, length+1)) and t["measurement_valid"].all(),
            "missing physics steps")
    dims = dict(q=9, qdot=9, target=8, contacts=7, camera_frames=2, red_com=13, green_com=13,
                red_position=3, green_position=3, red_quat_wxyz=4, green_quat_wxyz=4)
    for key, width in dims.items():
        require(t[key].shape == (length, width) and np.isfinite(t[key]).all(), key)
    for key in run.replay.MEASURES:
        require(t[key].shape == (length,) and np.isfinite(t[key]).all(), key)
    for color in ("red", "green"):
        require(np.allclose(np.linalg.norm(t[color+"_com"][:,7:10], axis=1), t[color+"_speed_m_s"],
                            rtol=1e-6, atol=1e-7), "COM speed readback")
    start = record["start"]
    hold = np.tile(np.asarray(start["warmup_action"], dtype=np.float32), (5, 1))
    require(t["target"].dtype == np.float32 and
            np.array_equal(t["target"], np.repeat(np.vstack((hold, actions)), repeat, axis=0))
            and run.evidence.sha256(t["target"][warmup::repeat].tobytes()) == cmd_sha, "command stream")
    require(t["warmup_forces"].shape == (5,8) and np.array_equal(
            t["warmup_forces"][:, :7], t["contacts"][repeat-1:warmup:repeat]), "home contact timing")
    geometry, thresholds = audit.constants()
    spec = list(run.reset.cases(9403))[index]
    audit.verify_start(original, old, spec, geometry, thresholds)
    view = {k:t[k][warmup-1:] for k in ("red_position", "green_position", "red_quat_wxyz", "green_quat_wxyz")}
    view.update(joint_pos=t["q"][warmup-1:], joint_vel=t["qdot"][warmup-1:])
    audit.verify_start(dict(original, **record), view, spec, geometry, thresholds)
    frames = t["camera_frames"][warmup:]
    expected = (np.arange(1, n*repeat+1)//(2*repeat)+1)[:, None]
    require(np.array_equal(frames, np.repeat(expected, 2, axis=1)), "camera timing")
    for c in run.evidence.CAMERAS:
        rgb = t["start_"+c+"_rgb"]
        meta = start["cameras"][c]
        with Image.open(folder/f"ep{index:03d}_start_{c}.png") as image:
            require(meta["frame"] == 1 and meta["update_period_s"] == 1/30
                    and rgb.dtype == np.uint8 and rgb.shape == (480,640,3)
                    and np.array_equal(image, rgb)
                    and meta["rgb_sha256"] == run.evidence.sha256(rgb.tobytes()), c+" image")
    deviation = compare(t, old, record, original, hz, geometry)
    deviation.update(warmup_ticks=warmup, warmup_s=warmup/hz, actions=n, action_s=n/60,
                     target_sha256=run.evidence.sha256(t["target"].tobytes()),
                     last_front=int(frames[-1,0]), last_wrist=int(frames[-1,1]), action_sha256=cmd_sha,
                     source_sha256=src_sha, trace_sha256=record["sha256"])
    contact, detail = contact_rows(t, hz, index, record["point_error"])
    w = hz//2
    v = t["red_com"][-w:, 7:10].astype(float)
    c = t["contacts"][-w:]
    free = (c[:, :2] > 0).all(axis=1) & (c[:, 2:6] == 0).all(axis=1)
    speed = t["red_speed_m_s"][-w:]
    stats = dict(index=index, hz=hz, supported_free_ticks=int(free.sum()), window_ticks=w,
                 peak_mm_s=float(speed.max())*1000,
                 **phase(speed, repeat), opposing_velocity_pairs=int((np.sum(v[1:]*v[:-1], axis=1) < 0).sum()),
                 **passive.motion(t["red_com"][-w-1:, :3], hz),
                 odd_load_N=c[::2, 0].astype(float).mean(), even_load_N=c[1::2, 0].astype(float).mean(), **detail)
    return stats, deviation, contact


# The first run's launcher differed only by an unused "import json".
# Accept that run only against the exact cleaned release. Other code and assets
# retain the regular per-file SHA-256 check, including checkout line endings.
_ARCHIVED_LAUNCHER = "5c7cb52619b6a19a27c273481b3835081cd90f66916033a6e4e123873035530f"
_CLEAN_LAUNCHER = "ff1afe9a91cb206bfcff64fba0d0d44da309a92257a5fc2ce3e1e16ed0bb4ec3"


def verify_source(path, recorded):
    if path.name == "house_fixed_replay.py" and recorded == _ARCHIVED_LAUNCHER:
        passive.source(path, _CLEAN_LAUNCHER)
    else:
        passive.source(path, recorded)


def verify(root, archive):
    src = json.loads((archive/"summary.json").read_bytes())
    require(src["seed"] == 9403 and src["mode"] == "rgb" and src["complete"] and
            src["indices"][:2] == list(experiment.CASES), "reference run")
    audit.sources(src["source_sha256"], "rgb")
    rows, deltas, contacts = [], [], []
    for hz in (60, 120):
        folder = root / f"hz{hz}"
        data = json.loads((folder/"summary.json").read_bytes())
        require(data["task"] == run.paired.TASK and data["seed"] == 9403 and data["hz"] == hz
                and data["control_hz"] == 60 and data["repeat"] == hz//60 and data["physics_dt"] == 1/hz
                and data["warmup"] == 5 and data["device"] == src["device_name"] and data["rankable"] is False
                and data["camera_period"] == [1/30, 1/30] and data["camera_order"] == list(run.evidence.CAMERAS)
                and data["aa"] == 2 and data["render_interval"] == 1
                and data["contacts"] == list(run.replay.CONTACTS) and data["max_points"] == experiment.CAP
                and data["point_fields"] == list(experiment.POINTS)
                and [r["index"] for r in data["cases"]] == list(experiment.CASES), "replay protocol")
        files = [Path(m.__file__) for m in (experiment,run,run.paired,run.reset,run.reset.pilot,run.reset.replay,
                                            run.replay,run.evidence)]
        files += [audit.SIM/name for name in ("startup.py","success.py","house_assembly_env_cfg.py")]
        require(data["sources"].keys() == {p.name for p in files}, "source names")
        for p in files:
            verify_source(p, data["sources"][p.name])
        for r in data["cases"]:
            summary, delta, samples = checked_trial(folder, r, archive, src, hz)
            rows.append(summary)
            deltas.append(delta)
            contacts.extend(samples)
    return {"paired-summary.csv": rows, "paired-deviation.csv": deltas, "paired-centres.csv": contacts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    outputs = verify(args.root, args.archive)
    args.out.mkdir(parents=True, exist_ok=True)
    require(not any((args.out/name).exists() for name in outputs), "use new file names")
    for name, rows in outputs.items():
        path = args.out/name
        with path.open("x", encoding="utf8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(name, len(rows), experiment.digest(path))


if __name__ == "__main__":
    main()
