"""Build one static contact sheet per G4 transfer case from audited front-camera PNGs."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, features

STEM = "transfer55-a-g4-9324-9325"
SCHEDULE = "99cb373011b49829e8dc08a8fae1441d16f2edcb959970adca192b521652e3f4"
MODEL = "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"
WIDTH, HEIGHT, COLS, QUALITY = 480, 360, 3, 86


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read(path):
    return json.loads(path.read_bytes())


def batch(folder, seed, fingerprint):
    trial = folder / "trial.json"
    spec = read(trial)
    log = read(folder / "summary.json")
    require(digest(trial.read_bytes()) == log["protocol_sha256"] == fingerprint
            and spec["seed"] == log["seed"] == seed, f"{seed} trial mismatch")
    require(spec["dt_s"] == log["physics_dt_s"] == 1 / 60 and spec["camera_hz"] == 30
            and spec["warmup_steps"] == 5, f"{seed} timing mismatch")
    require([ep["index"] for ep in log["episodes"]] == spec["indices"] == list(range(56, 80)),
            f"{seed} incomplete episode list")
    return {ep["index"]: ep for ep in log["episodes"]}


def sheet(folder, row, episode):
    name = row["case"]
    last = int(row["candidate_steps"])
    seed = int(row["family_seed"])
    trace = folder / "trace.npz"
    reset = folder / "reset.json"
    require(episode == read(folder / "summary.json") and episode["steps"] == last
            and episode["seed"] == seed and row["candidate_complete_launch"] == "1"
            and episode["termination"] == row["candidate_termination"]
            and int(episode["stacked"]) == int(row["candidate_stacked"]), f"{name} result mismatch")
    require(digest(trace.read_bytes()) == row["candidate_trace_sha256"] == episode["trace_sha256"]
            and digest(reset.read_bytes()) == episode["reset_sha256"], f"{name} archive mismatch")
    hashes = episode["frame_sha256"]
    paths = sorted(folder.glob("step*-front.png"))
    require([p.stem for p in paths] == sorted(k for k in hashes if k.endswith("-front")),
            f"{name} missing or additional front frames")
    steps = [int(p.stem[4:8]) for p in paths]
    require(6 <= len(paths) <= 9 and steps[0] == 0 and 440 in steps and steps[-1] <= last
            and steps == sorted(set(steps)), f"{name} invalid step sequence")
    with np.load(trace, allow_pickle=False) as t:
        require(int(t["case_seed"]) == seed and float(t["step_dt_s"]) == 1 / 60
                and np.array_equal(t["step"], np.arange(last + 1))
                and np.array_equal(t["episode_step"], t["step"] + 5), f"{name} trace clock mismatch")
        ids = t["camera_frames"][:, list(t["camera_order"]).index("front")]
        require(np.array_equal(ids, t["step"] // 2 + 1), f"{name} camera clock mismatch")
        frames = ids[steps].tolist()

    cameras = {0: read(reset)["cameras"]["front"], 440: episode["new_cameras"]["front"]}
    image = Image.new("RGB", (COLS * WIDTH, ((len(steps) + COLS - 1) // COLS) * HEIGHT), "#f3f5f7")
    source_hashes = []
    for i, (path, step, frame) in enumerate(zip(paths, steps, frames, strict=True)):
        require(path.stem == f"step{step:04d}-front", f"{name} invalid frame name")
        with Image.open(path) as source:
            require(source.format == "PNG" and source.mode == "RGB" and source.size == (640, 480),
                    f"{name} invalid image at {step}")
            rgb_hash = digest(source.tobytes())
            require(rgb_hash == hashes[path.stem], f"{name} original pixel mismatch at {step}")
            source_hashes.append(rgb_hash)
            if step in cameras:
                camera = cameras[step]
                require(camera["rgb_sha256"] == rgb_hash and camera["frame"] == frame
                        and camera["update_period_s"] == 1 / 30, f"{name} camera record mismatch at {step}")
            cell = source.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
            image.paste(cell, (i % COLS * WIDTH, i // COLS * HEIGHT))

    out = io.BytesIO()
    image.save(out, format="WEBP", quality=QUALITY, method=4)
    payload = out.getvalue()
    with Image.open(io.BytesIO(payload)) as check:
        require(check.n_frames == 1 and check.size == image.size and check.mode == "RGB"
                and not ({"exif", "icc_profile", "xmp"} & check.info.keys()), f"{name} invalid sheet")
        error = np.abs(np.asarray(check, np.int16) - np.asarray(image, np.int16)).mean()
        require(error < 3, f"{name} high compression error")
    record = dict(steps=steps, camera_frames=frames, capture_steps=[(n - 1) * 2 for n in frames],
                  end_step=last, sha256=digest(payload), source_rgb_sha256=source_hashes,
                  trace_sha256=episode["trace_sha256"])
    return payload, record


def run(runs: Path, docs: Path, out: Path):
    spec = read(docs / (STEM + "-summary.json"))
    schedule = docs / "side-transfer-inputs.csv"
    rows = table(docs / (STEM + ".csv"))
    require(spec["transfer_check"] is True and spec["model_sha256"] == MODEL
            and spec["seeds"] == [9324, 9325] and len(rows) == spec["n"] == 48
            and digest(schedule.read_bytes().replace(b"\r\n", b"\n")) == spec["input_sha256"] == SCHEDULE,
            "Unexpected transfer evidence")
    require([(r["case"], r["family_seed"]) for r in rows] ==
            [(r["pilot_seed"] + "-" + r["index"], r["family_seed"]) for r in table(schedule)],
            "Case order or family seed changed")
    require(not (out / "index.json").exists() and not any(out.glob("*.webp")), "Use an unused output folder")
    trials = {t["seed"]: t["candidate"] for t in spec["trial_sha256"]}
    cases, files, batches = {}, {}, {}
    for row in rows:
        seed, i = map(int, row["case"].split("-"))
        folder = runs / f"xt{seed % 100}"
        if seed not in batches:
            batches[seed] = batch(folder, seed, trials[seed])
        files[row["case"]], cases[row["case"]] = sheet(folder / f"ep{i:03d}", row, batches[seed][i])
    count = sum(len(case["steps"]) for case in cases.values())
    require(len(cases) == 48 and count == 371, "Unexpected G4 sample count")
    index = dict(width=WIDTH, height=HEIGHT, columns=COLS, cases=cases, step_hz=60, camera_hz=30,
                 webp_quality=QUALITY, libwebp=features.version("webp"), schedule_sha256=SCHEDULE,
                 model_sha256=MODEL, trial_sha256=trials)
    out.mkdir(exist_ok=True, parents=True)
    for name, payload in files.items():
        target = out / (name + ".webp")
        with target.open("xb") as f:
            f.write(payload)
        require(digest(target.read_bytes()) == cases[name]["sha256"], f"{name} output hash mismatch")
    with (out / "index.json").open("x", encoding="utf-8", newline="\n") as f:
        print(json.dumps(index, indent=2, allow_nan=False), file=f)
    print(len(files), "cases,", count, "images,", sum(map(len, files.values())), "WebP bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runs", required=True, type=Path, help="G4 archive folder containing xt24 and xt25")
    cli.add_argument("--docs", required=True, type=Path, help="Project docs/advanced-level/evidence folder")
    cli.add_argument("--out", required=True, type=Path, help="New folder for 48 static WebP sheets and index.json")
    args = cli.parse_args()
    run(args.runs, args.docs, args.out)
