"""Select front images for failed G4 cases and successes with measured bridge contact."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

STEM = "transfer55-a-g4-9324-9325"
INPUT = "99cb373011b49829e8dc08a8fae1441d16f2edcb959970adca192b521652e3f4"
MODEL = "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def bridge_contact(t):
    """Find any measured link-to-bridge force after the 440-step recovery phase."""
    names = list(t["sensor_names"])
    green = list(t["target_names"]).index("green_block")
    f = np.linalg.norm(t["pair_N"][:, :, green, :], axis=2)
    require(np.isfinite(f).all(), "Invalid bridge force")
    steps, links = np.where((f > 0) & (t["step"][:, None] > 440))
    if not len(steps):
        return None
    require(len(set(links)) == 1 and (np.diff(steps) == 1).all(), "Unexpected bridge-contact history")
    sensor = str(names[links[0]])
    require(sensor in ("panda_leftfinger", "panda_rightfinger"), "Unexpected bridge contact sensor")
    return dict(finger="left" if "left" in sensor else "right",
                first_contact_step=int(t["step"][steps[0]]), last_contact_step=int(t["step"][steps[-1]]),
                peak_contact_N=round(float(f[steps, links].max()), 6))


def select(row, log, trace):
    last = int(trace["step"][-1])
    available = sorted(int(k[4:8]) for k in log["frame_sha256"] if k.endswith("-front"))
    event = bridge_contact(trace)
    extra = dict(finger="", first_contact_step="", last_contact_step="", peak_contact_N="")
    if event:
        require(log["stacked"] is True and event["last_contact_step"] - event["first_contact_step"] + 1
                == int(row["candidate_v4_hazard_ticks"]), "Bridge contact count and scoring disagree")
        extra.update(event)
        later = min(n for n in available if n > event["last_contact_step"])
        return "bridge_contact_pass", later, "after_contact", extra
    if not log["push_started"]:
        if not log["plan"]["ok"]:
            require(log["termination"] == "plan_rejected", "Planning status mismatch")
            return "plan_rejected", None, None, extra
        require(log["gate"]["passed"] is False and log["termination"] == "no_visual_handoff",
                "Missing pre-push gate evidence")
        return "gate_blocked", None, None, extra
    if not log["executed_followup"]:
        require(last == 440 and log["righting"]["passed"] is False, "Not a failed recovery")
        return "failed_righting", 440, "recovery_end", extra
    require(log["termination"] == "stack_timeout" and last == max(available) == 1200, "Missing last observation")
    offset = float(trace["span_offset_m"][-1]) * 1000
    require(abs(offset) > 15 and (np.abs(trace["span_offset_m"][-30:]) > .015).all(), "Final geometry changed")
    return "span_out_of_bounds", last, "terminal_geometry", extra


def caption(stage, extra):
    if stage == "start":
        return "Front view after warmup and before the first command."
    if stage == "recovery_end":
        return "The roof remained on its side at the recovery check."
    if stage == "terminal_geometry":
        return "Last observation. The measured offset along the bridge span exceeded 15 mm."
    return ("First saved front view after contact. The " + extra["finger"] + " finger touched the bridge "
            f"on steps {extra['first_contact_step']}-{extra['last_contact_step']}. The contact itself is not shown.")


def jpeg(folder, log, row, scene, t, issue, step, stage, extra):
    key = f"step{step:04d}-front"
    path = folder / (key + ".png")
    with Image.open(path) as original:
        require(original.mode == "RGB" and original.size == (640, 480), "Unexpected archived image shape")
        data = np.asarray(original)
    raw_hash = sha(data.tobytes())
    require(log["frame_sha256"][key] == raw_hash, "Original pixel hash mismatch")
    frame = int(t["camera_frames"][step, list(t["camera_order"]).index("front")])
    require(frame == 1 + step // 2, "Unexpected camera timestamp")
    if step in (0, 440):
        camera = (scene["cameras"] if not step else log["new_cameras"])["front"]
        require(camera["frame"] == frame and camera["rgb_sha256"] == raw_hash, "Camera record mismatch")
    buf = io.BytesIO()
    Image.fromarray(data).save(buf, format="JPEG", quality=92, subsampling=0, optimize=True)
    jpg = buf.getvalue()
    with Image.open(io.BytesIO(jpg)) as image:
        require(image.size == (640, 480) and image.mode == "RGB" and not image.getexif()
                and not ({"exif", "xmp", "icc_profile", "comment"} & image.info.keys()), "JPEG metadata or size")
        pixels = np.asarray(image)
    err = np.abs(pixels.astype(np.int16) - data).mean()
    require(0 < err < 3 and sha(pixels.tobytes()) != raw_hash, "Unexpected JPEG loss")
    rec = dict(case=row["case"], filename=f"{row['case']}-step{step:04d}.jpg", view="front",
               observation=stage, step=step, source_camera_frame=frame, finding=issue, stacked=int(log["stacked"]),
               termination=log["termination"], push_started=int(log["push_started"]), **extra,
               caption=caption(stage, extra), width=640, height=480, encoding="lossy JPEG quality 92 4:4:4",
               pixels_identical=0, mean_abs_rgb8=round(float(err), 6), source_frame_key=key,
               original_rgb_sha256=raw_hash, png_sha256=sha(path.read_bytes()), jpeg_sha256=sha(jpg),
               jpeg_rgb_sha256=sha(pixels.tobytes()), trace_sha256=log["trace_sha256"])
    return rec, jpg


def run(runs, docs, out):
    audit = read(docs / (STEM + "-summary.json"))
    rows = table(docs / (STEM + ".csv"))
    source = docs / "side-transfer-inputs.csv"
    require(audit["n"] == len(rows) == 48 and audit["transfer_check"] is True and audit["seeds"] == [9324, 9325]
            and audit["model_sha256"] == MODEL and audit["input_sha256"] == INPUT
            and sha(source.read_bytes().replace(b"\r\n", b"\n")) == INPUT, "Transfer audit mismatch")
    require([(r["case"], r["family_seed"]) for r in rows] == [
        (r["pilot_seed"] + "-" + r["index"], r["family_seed"]) for r in table(source)], "Wrong case order")
    require(sum(r["candidate_stacked"] == "1" for r in rows) == 40
            and all(r["candidate_stacked"] == r["candidate_placed"] == r["control_stacked"]
                    == r["control_placed"] for r in rows), "Paired results changed")
    candidate_hash = {q["seed"]: q["candidate"] for q in audit["trial_sha256"]}
    chosen, files, batch = [], {}, {}
    for row in rows:
        seed, idx = map(int, row["case"].split("-"))
        base = runs / f"xt{seed % 100}"
        if seed not in batch:
            digest = sha((base / "trial.json").read_bytes())
            summary = read(base / "summary.json")
            require(summary["protocol_sha256"] == candidate_hash[seed] == digest, "Trial fingerprint mismatch")
            require(summary["seed"] == seed and [q["index"] for q in summary["episodes"]] == list(range(56, 80)),
                    "Incomplete batch")
            batch[seed] = summary["episodes"]
        folder = base / f"ep{idx:03d}"
        log = read(folder / "summary.json")
        require(log == batch[seed][idx - 56] and log["seed"] == int(row["family_seed"])
                and row["candidate_complete_launch"] == "1" and row["candidate_stacked"] == str(int(log["stacked"]))
                and log["termination"] == row["candidate_termination"] and log["trace_sha256"] == row["candidate_trace_sha256"],
                "Candidate row mismatch")
        if log["stacked"] and not int(row["candidate_v4_hazard_ticks"] or 0):
            continue
        chosen.append(row["case"])
        require(sha((folder / "trace.npz").read_bytes()) == log["trace_sha256"]
                and sha((folder / "reset.json").read_bytes()) == log["reset_sha256"], "Trace or reset mismatch")
        scene = read(folder / "reset.json")
        with np.load(folder / "trace.npz", allow_pickle=False) as t:
            require(np.array_equal(t["step"], np.arange(log["steps"]+1)), "Non-contiguous physics steps")
            issue, step, stage, extra = select(row, log, t)
            for n, tag in [(0, "start")] + ([(step, stage)] if step is not None else []):
                rec, payload = jpeg(folder, log, row, scene, t, issue, n, tag, extra)
                files[rec["filename"]] = (rec, payload)
    require(len(chosen) == 10 and len(files) == 14 and sum(q["candidate_stacked"] == "0" for q in rows) == 8,
            "Selection changed")
    out.mkdir(exist_ok=True, parents=True)
    if any((out / name).exists() for name in [*files, "mapping.csv"]):
        raise FileExistsError("Select a fresh folder.")
    for name, (record, data) in files.items():
        with (out / name).open("xb") as f:
            f.write(data)
        require(sha((out / name).read_bytes()) == record["jpeg_sha256"], "Written JPEG digest mismatch")
    with (out / "mapping.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(next(iter(files.values()))[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(record for record, _ in files.values())
    print(len(chosen), "cases", len(files), "images", sum(len(b) for _, b in files.values()), "bytes")
    print("mapping.csv SHA-256", sha((out / "mapping.csv").read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", required=True, type=Path, help="Folder with xt24 and xt25")
    parser.add_argument("--docs", required=True, type=Path, help="Folder with the frozen schedule and G4 transfer evidence")
    parser.add_argument("--out", required=True, type=Path, help="Folder for 14 front-view JPEGs and mapping.csv")
    args = parser.parse_args()
    run(args.runs, args.docs, args.out)
