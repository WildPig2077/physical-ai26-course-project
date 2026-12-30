"""Build the 15-page English report from local measurements and audited evidence.

Python 3.10+, reportlab, Pillow. All paths below are relative to the repository.
Use --export-assets <new folder> on the experiment host to stage the few inputs
that are outside Git. Reproduce on another host using --assets <that folder>.
An installed docs/report/assets bundle and docs/report/resources.json are used by
default, together with the heldout-v4 and advanced{55,7} evidence in docs.
No network, simulator, credentials, or inference are needed. No file is overwritten.

Anonymous review: python scripts/advanced/build_unified_report.py --public --out outputs/advanced/report/review.pdf
Local editable copy: use --school and a different --out outside the checkout or under outputs/.
Local filled copy: add --details <local.json> with {"members":[{"name":"...", "percent":...}, ...]}.
Use --details - to read the above JSON from standard input. An optional English role may be supplied.
For resource links use --resources <local.json> with repo, manual_data, entry_data, entry_dev_data,
entry_model, advanced_data, advanced_model, advanced7_data and advanced7_model.
Use team-restricted direct HTTPS links. This program does not grant access.
--final requires complete evidence and all direct resource links. To print a school
form for manual completion use --school --final --fillable without --details.
The form still needs both names and shares. Keep school copies out of version control.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import statistics as st
import sys
from collections import Counter
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/advanced"
REPORT = ROOT / "docs/report"
ADV = ROOT / "docs/advanced-level"
EV = ADV / "evidence"
ENTRY = ROOT / "docs/entry-level/blockil"
PIN_E = "312dd386ec6e43e71d45d89ddb18da03bd0bd9f41a20a6b54dadc0c0e1d80a8b"
PIN_A = "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"
PIN_SEVEN = "8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc"
PIN_SEVEN_TRAIN = "921f2c9973c6ce716fad8c176b75b22ea04bceac84316bdb7384c9abe082faa0"
PIN_TRAIN = "9b5e350873915274a8c64064347336c949ab22b88a05952a4c3a44a8a1d77167"
PIN_SPLIT_LF = "37685f1b6aeed26ce11fbf8ca785a986627fa5695cb17c79553476aa14c0b78c"
SEEDS = (9318, 9321, 9322, 9323)
ARMS = ("A", "B", "G2", "G4")
ROLES = (
    "Student models, visual control, independent audits, simulation studies, analysis and report preparation.",
    "Scene and recorder integration, teacher and manual collection, data reconstruction and grasp refinement.",
)
# Evidence keys remain stable across CSV audits, reruns and checkpoint links.
POLICY_NAMES = {
    "ACT": "ACT",
    "v1": "IK baseline",
    "v2": "Smoothed path",
    "v3": "Quintic descent",
    "v4": "Raised grasp (+5 mm)",
}
CONTROL_NAMES = {
    "A": "Baseline push",
    "B": "Deeper reach",
    "G2": "Slip tracking",
    "G4": "Adaptive pad shift",
}
RESOURCE_ROWS = (
    ("entry_data", "Entry", "IK teacher demonstrations", "10 and 24 demonstrations"),
    ("entry_dev_data", "Entry", "Fixed development pair", "2 development episodes"),
    ("manual_data", "Entry", "Manual recordings", "11 saved, 10 used for ACT"),
    ("entry_model", "Entry", "BlockIL, 10 demos", PIN_E[:16]),
    ("advanced_data", "Advanced", "House assembly", "55 demonstrations"),
    ("advanced_model", "Advanced", "VisualIL, 55 demos (+5 mm)", PIN_A[:16]),
    ("advanced7_data", "Advanced", "Independent rebuild", "7 demonstrations"),
    ("advanced7_model", "Advanced", "VisualIL, 7 demos (+5 mm)", PIN_SEVEN[:16]),
    ("repo", "Both", "Project repository", "Source and audit tables"),
)


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def total(records, field):
    values = [int(r[field]) for r in records]
    check(set(values) <= {0, 1}, f"Invalid binary observation in {field}")
    return sum(values)


def unique(records, n, *keys):
    check(len(records) == n == len({tuple(r[k] for k in keys) for r in records}),
          f"Expected {n} distinct records by {keys}")


def batches(records):
    check([int(r["update"]) for r in records] == list(range(1, 2001)), "Incomplete ACT training log")
    values = [float(r["loss"]) for r in records]
    check(all(math.isfinite(x) and x > 0 for x in values), "Invalid ACT loss")
    return [st.mean(values[i:i+100]) for i in range(0, 2000, 100)]


def verifier_grids(path, episodes=55):
    checks = read(path)["checks"]
    check([c["spec"] for c in checks] == ["object_pose", "relative_pose"] and
          all(c["num_episodes"] == episodes and not c["errors"] and not c["warnings"] for c in checks),
          f"Expected two clean {episodes}-episode verification inputs")
    grids = [grid for c in checks for grid in c["axes"][0]["coverage"]]
    check([g["min_episodes_per_cell"] for g in grids] == [4,4,6], "Grid requirements changed")
    check([len(c["violations"]) for c in checks] == {55:[8,4], 7:[16,8]}[episodes],
          "Unexpected coverage findings")
    return [g["counts"] for g in grids]


def pad_probe(folder, *, raw=False):
    """Cross-check the three targeted probes separately from the 96-case runs."""
    sample = read(folder / "diag-pt22.json")
    check(sample["strict_batch_pass"] is True and sample["verified_launch"] is True
          and sample["pilot_seed"] == 9322 and sample["accepted_success_count"] == sample["denominator"] == 3
          and sample["indices"] == [r["index"] for r in sample["rows"]] == [56, 57, 58]
          and all(r["audit_pass"] and r["accepted_success"] for r in sample["rows"]), "Incomplete targeted run")
    records = rows(folder / "edge-physics-pt22.csv")
    check(len({r["arm"] for r in records}) == len(records), "Duplicate pad probe")
    pad = {r["arm"]: r for r in records}
    check(sample["rows"][-1]["trace_sha256"] == pad["pt22"]["trace_sha256"], "Mismatched G4 trajectory")
    out = []
    for name in ("ph22", "pj22", "pt22"):
        r = pad[name]
        check(r["seed"] == "9322" and r["index"] == "58"
              and r["first_command_difference"] == ("" if name == "ph22" else "237")
              and r["status"] == ("sustained_stack" if name == "pt22" else "no_visual_handoff"),
              "Changed target, first divergence or outcome")
        if raw:
            check(digest(folder / name / "ep058/trace.npz") == r["trace_sha256"], "Changed probe trace")
        out.append([r[k] for k in ("first_command_difference", "highest_turn_deg", "peak_pad_N", "status")])
    check(float(pad["pt22"]["peak_pad_N"]) <= float(pad["ph22"]["peak_pad_N"]), "Review force comparison")
    return out


ACT_RUNS = ("entry_keyboard", "entry_teacher", "advanced_teacher")


def bridge_measurements(folder):
    """Keep the four intervention directions and observed openings from the v2 audit."""
    audit = read(folder / "bridge_full_audit.json")
    check(audit["verified"] == 12 and audit["all_rgb_inspected"]
          and audit["summary_sha256"] == digest(folder / "bridge_summary.json"), "Incomplete v2 probe")
    values = []
    for pair in audit["comparisons"]:
        sample = {"shift_mm": pair["commanded_green_shift_mm"]}
        for ep in audit["episodes"]:
            if ep["source_case_id"] == pair["source_case_id"]:
                check(ep["opened"]["step"] == 646, "Review v2 opening time")
                sample[ep["condition"]] = dict(supported=ep["verified_physical_end"],
                                                tcp_xy_m=ep["opened"]["tcp_m"][:2])
        values.append(sample)
    return values


def opening_shift(samples):
    check(len(samples) == 4 and {tuple(r["shift_mm"]) for r in samples} ==
          {(55,0), (-55,0), (0,55), (0,-55)}, "Unexpected bridge displacements")
    projections = []
    for row in samples:
        check(row["original"]["supported"] and row["moved"]["supported"]
              and not row["fixed_green"]["supported"], "Review bridge intervention")
        start = row["original"]["tcp_xy_m"]
        end = row["moved"]["tcp_xy_m"]
        projections.append(sum((b-a)*d*1000/55 for a,b,d in zip(start,end,row["shift_mm"],strict=True)))
    return st.median(projections)


def export_scores(folder, entry, advanced, errors):
    """Export only the numeric observations needed for pages 6 and 8."""
    with (folder / "act-loss.csv").open("x", encoding="utf8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["fit", "update", "l1", "kl", "loss"])
        for fit, base in zip(ACT_RUNS, (entry/"train", entry/"train/auto2k", advanced)):
            for r in rows(base / "train.csv"):
                out.writerow([fit, r["update"], r.get("l1", r.get("l1_loss")),
                              r.get("kl", r.get("kld_loss")), r["loss"]])
    (folder / "blockil-errors.csv").write_bytes(errors.read_bytes())
    launches = []
    for name, tag in (("public10-50b", "keyboard"), ("official-auto2k-42", "teacher"), ("v1paired", "v1"),
                      ("tenDev", "v1"), ("devMore", "v2"), ("devZero", "zero_xy"),
                      ("v1checkA", "v1"), ("v1checkB", "v1")):
        d = entry / "eval" / name
        receipt = read(d / "result.json")
        log, = (d / "outputs/rollout").glob("*.jsonl")
        check(digest(log) == receipt["log_sha256"], "Changed Entry rollout")
        head, *trials = map(json.loads, log.read_text(encoding="utf8").splitlines())
        check(len(trials) == receipt["n"] == head["num_envs"], "Incomplete Entry run")
        if tag in ("v1", "zero_xy"):
            check(receipt["checkpoint"]["model.npz"] == PIN_E, "Wrong v1 rollout weights")
        timings = rows(d/"episodes.csv") if (d/"episodes.csv").exists() else []
        batch = []
        for i, trial in enumerate(trials):
            scene = json.dumps([trial["factors"], trial["instruction"]], sort_keys=True).encode("utf8")
            check(trial["episode"] == i and trial["status"] in ("failed", "succeeded"), "Unexpected trial")
            if timings:
                check(timings[i]["status"] == trial["status"] and int(timings[i]["episode"]) == i, "Step mismatch")
            batch.append([tag, head["seed"], i, hashlib.sha256(scene).hexdigest(),
                          int(trial["status"] == "succeeded"), timings[i]["success_step"] if timings else ""])
        launches.append((receipt["start_time"], batch))
    with (folder / "entry-rollouts.csv").open("x", encoding="utf8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["order", "fit", "seed", "episode", "scene_sha256", "succeeded", "success_step"])
        for order, (_, batch) in enumerate(sorted(launches), 1):
            out.writerows([[order, *r] for r in batch])


def verify_scores(folder, data):
    training = rows(folder / "act-loss.csv")
    unique(training, 6000, "fit", "update")
    check(all(math.isclose(float(r["loss"]), float(r["l1"]) + 10*float(r["kl"]), rel_tol=2e-6)
              for r in training), "ACT objective mismatch")
    check([batches([r for r in training if r["fit"] == fit]) for fit in ACT_RUNS] == data["loss"],
          "ACT loss curves differ from the raw updates")
    scores = rows(folder / "blockil-errors.csv")
    unique(scores, 38, "fit", "split", "episode")
    for i, (fit, n) in enumerate((("v1", 10), ("v2", 24))):
        train, dev = [[r for r in scores if r["fit"] == fit and r["split"] == part] for part in ("train", "dev")]
        check([int(r["episode"]) for r in train] == list(range(n)) and [r["episode"] for r in dev] == ["0", "1"],
              "BlockIL demonstration split changed")
        means = [st.mean(float(r[field]) for r in sub)
                 for sub, field in ((train, "mae_deg"), (train, "loo_mae_deg"), (dev, "mae_deg"))]
        check(all(math.isclose(a, b, abs_tol=1e-7) for a, b in zip(means, data["errors"][i], strict=True)),
              "BlockIL mean error mismatch")
    tests = rows(folder / "entry-rollouts.csv")
    unique(tests, 92, "fit", "seed", "episode")
    orders = {}
    for seed, n, expected in [(42, 2, {"keyboard":0, "teacher":0, "v1":2}),
                              (443, 12, {"v1":12, "v2":12, "zero_xy":3}),
                              (271828, 25, {"v1":25}), (314159, 25, {"v1":25})]:
        layouts = []
        for tag, passed in expected.items():
            group = [r for r in tests if r["fit"] == tag and int(r["seed"]) == seed]
            check([int(r["episode"]) for r in group] == list(range(n)) and total(group, "succeeded") == passed
                  and all(r["success_step"] == ("1522" if r["succeeded"] == "1" else "") for r in group),
                  "Entry rollout result changed")
            layouts.append([r["scene_sha256"] for r in group])
            orders[seed, tag], = {int(r["order"]) for r in group}
        check(len(set(layouts[0])) == n and all(s == layouts[0] for s in layouts), "Mismatched Entry starts")
    check(orders[443, "v1"] < orders[271828, "v1"] < orders[314159, "v1"] < orders[443, "v2"],
          "Review BlockIL selection order")


def collect(args):
    """Reduce private inputs to anonymous counts, loss trajectories and selected frames."""
    e, a = args.entry_root, args.house_root
    er = e / "report_support"
    ai = a / "outputs/advanced/improve"
    act = ai / "evaluation/act-imagenet-55"
    model = ai / "vision/v4"
    train = read(model / "training.json")
    em = read(er / "teacher/metrics.json")
    c = em["collection"]
    check(digest(e / "deliverables/BlockIL/student/model.npz") == em["v1"]["model_sha256"] == PIN_E,
          "Unexpected Entry weights")
    check(digest(model / "model.npz") == train["model_sha256"] == PIN_A, "Unexpected Advanced weights")
    parquet = "data/chunk-000/file-000.parquet"
    check(digest(a / "datasets/local/house_assembly_iter1" / parquet) == train["source_sha256"][parquet] == PIN_TRAIN,
          "Unexpected Advanced dataset")
    check((train["episodes"], train["rows"], train["events"]) == (55, 42625, [215, 640]), "Advanced training split changed")
    check([c[k] for k in ("manual_attempts", "manual_saved", "manual_rows", "recorded", "saved",
                           "procedural_rows", "total_episodes", "total_rows")] == [28, 11, 22246, 29, 26, 41990, 37, 64236],
          "Entry collection changed")
    check(em["v1"]["lambda_BGR"] == [.1, 8, 1e6], "Entry model specification changed")
    base = read(act / "training.json")
    check([base[k] for k in ("num_episodes", "seed", "batch_size", "steps", "chunk_size")] == [55, 42, 12, 2000, 100],
          "ACT configuration changed")
    log = rows(er / "act/loss.csv")
    losses = [batches([r for r in log if r["run"] == name]) for name in ("Keyboard", "Automated")]
    losses.append(batches(rows(act / "train.csv")))
    curves = [
        [em[v]["train_mae_deg_with_blending"], em[v]["loo_mae_deg"], em[v]["dev_mae_deg"]["rgb"]]
        for v in ("v1", "v2")
    ]
    seven = read(args.seven_model / "training.json")
    check(digest(args.seven_model / "model.npz") == seven["model_sha256"] == PIN_SEVEN
          and seven["source_sha256"][parquet] == PIN_SEVEN_TRAIN and
          [seven["episodes"], seven["rows"], seven["events"]] == [7, 5425, [215, 640]], "Wrong seven-demo fit")
    chart = a / "stores/house_assembly_iter1/figures"
    dev = ai / "evaluation/vision-v4-dev20"
    images = {
        "green.png": chart / "object_pose__green_block.png",
        "red.png": chart / "object_pose__red_block.png",
        "relative.png": chart / "relative_pose__red_block_to_green_block.png",
        "initial.png": dev / "ep006_start_front.png",
        "final.png": dev / "ep006_end_front.png",
        "front.jpg": e / "boxshift/box54/release/batch-0000/env00-front-0034.jpg",
        "blue.jpg": e / "boxshift/box54/release/batch-0000/env00-front-0469.jpg",
        "green.jpg": e / "boxshift/box54/release/batch-0000/env00-front-0993.jpg",
        "drop.jpg": e / "boxshift/box54/release/batch-0000/env00-front-1517.jpg",
    }
    for v in ("v1", "v2"):
        for obj in ("green", "blue", "red"):
            images[f"{v}-{obj}.png"] = er / f"coverage/figures/{v}-teacher/teacher__{obj}_block.png"
    visualizer = {}
    for level, n, marks in (("entry", 1615, [318, 400, 468]), ("advanced", 775, [215, 400, 640])):
        values = read(args.recordings / f"{level}-data.json")
        check(len(values["opening_mm"]) == n and values["marks"] == marks, "Unexpected LeRobot export")
        visualizer[level] = values
        for cam in ("front", "wrist"):
            for t in marks:
                name = f"{level}-{cam}-{t}.jpg"
                images[name] = args.recordings / name
    pad_rows = pad_probe(OUT / "grasp-review", raw=True)
    match = read(args.subsets / "match.json")
    subsets = {k: match[k] for k in ("A", "B", "relative_counts", "green", "red")}
    for stem, passed in [("masked44", 3), ("matched44", 4)]:
        log_text = (args.subsets / (stem + ".txt")).read_text(encoding="utf8")
        check(f"covered {passed}/8 cells (>= 6 each)" in log_text and log_text.count("Episodes: 44") == 2,
              "Controlled coverage verification changed")
    verify = OUT / "heldout-v4-audit/verify.json"
    data = dict(pad=pad_rows, subsets=subsets, visualizer=visualizer, entry_model=PIN_E, advanced_model=PIN_A, seven_model=PIN_SEVEN, seven_fit=seven["train"], parquet=PIN_TRAIN,
                bridge_v2=bridge_measurements(ai / "evaluation/cloud/bridge55v2"),
                coverage=verifier_grids(verify), verify_sha256=digest(verify),
                coverage7=verifier_grids(args.seven_verify, 7), parquet7=PIN_SEVEN_TRAIN,
                loss=losses, errors=curves, fit=train["train"], images={k: digest(v) for k, v in images.items()},
                sources={p.name + "-" + label: digest(p) for p, label in [
                    (er / "act/loss.csv", "entry"), (er / "teacher/metrics.json", "entry"),
                    (model / "training.json", "advanced"), (act / "train.csv", "advanced")]})
    if args.export_assets:
        folder = args.export_assets
        folder.mkdir(exist_ok=False, parents=True)
        for name, source in images.items():
            (folder / name).write_bytes(source.read_bytes())
        export_scores(folder, e, act, args.blockil_errors)
        verify_scores(folder, data)
        (folder / "measurements.json").write_text(json.dumps(data, allow_nan=False, indent=2) + "\n", encoding="utf8")
    return data, images


def assets(args):
    if not args.assets and not args.export_assets and (REPORT / "assets/measurements.json").is_file():
        args.assets = REPORT / "assets"
    if args.assets:
        data = read(args.assets / "measurements.json")
        check((data["entry_model"], data["advanced_model"], data["seven_model"], data["parquet"]) == (PIN_E, PIN_A, PIN_SEVEN, PIN_TRAIN),
              "Incompatible asset bundle")
        images = {}
        for name, pin in data["images"].items():
            check(re.fullmatch(r"[\w-]+\.(jpg|png)", name) is not None, "Unexpected asset name")
            images[name] = args.assets / name
            check(digest(images[name]) == pin, f"Changed image {name}")
        check(len(data["loss"]) == 3 and all(len(x) == 20 for x in data["loss"]), "Incomplete curves")
        verify_scores(args.assets, data)
        return data, images
    return collect(args)


def entry_results():
    public, paired, box, grid = [rows(ENTRY / name) for name in
                                 ("public50.csv", "paired12.csv", "box54.csv", "coverage.csv")]
    unique(public, 50, "seed", "episode")
    unique(paired, 12, "seed", "episode")
    unique(box, 54, "layout", "x_cm", "y_cm")
    unique(grid, 117, "dataset", "grid", "block", "x_index", "y_index")
    check(Counter(r["seed"] for r in public) == {"271828": 25, "314159": 25}, "Unexpected Entry seeds")
    check(total(public, "success") == 50 and {r["steps"] for r in public} == {"1522"}, "Revisit Entry result")
    check((total(public, "teacher_grid"), total(public, "public_grid")) == (24, 0), "Revisit coverage split")
    p = [sum(r[k] == "succeeded" for r in paired) for k in ("v1", "v2", "zero_xy")]
    check(p == [12, 12, 3] and all(r["seed"] == "443" for r in paired), "Revisit paired ablation")
    coverage = []
    for key, label in [("manual10", "Keyboard, 10"), ("v1", "IK teacher, 10"), ("v2", "IK teacher, 24")]:
        sets = [[r for r in grid if r["dataset"] == key and r["grid"] == g] for g in ("teacher", "public")]
        coarse, fine = sets
        check(len(coarse) == 12 and len(fine) == 27 and
              all(int(r["required"]) == t for a, t in zip(sets, [2, 5]) for r in a), "Grid specification changed")
        coverage.append([label, f"{sum(int(r['starts']) >= 2 for r in coarse)} / 12",
                         f"{sum(int(r['starts']) > 0 for r in fine)} / 27",
                         f"{sum(int(r['starts']) >= 5 for r in fine)} / 27"])
    shifts = []
    for cm in (0, 3, 6):
        sub = [r for r in box if abs(int(r["x_cm"])) + abs(int(r["y_cm"])) == cm]
        n = len(sub)
        check(n == (6 if cm == 0 else 24) and total(sub, "last30_inside") == n, "Box evidence changed")
        check(all(int(r["stable"]) == int(int(r["open_command"]) == 1 and float(r["min_finger_mm"]) >= 39
                  and float(r["max_drift_mm"]) < 2) for r in sub), "Settling rule changed")
        tip = st.median(float(r[f"{b}_open_shift_mm"]) for r in sub for b in ("blue", "green", "red"))
        shifts.append([f"{cm} cm", f"{n} / {n}", f"{total(sub, 'stable')} / {n}",
                       f"{tip:.3f} mm" if cm else "Reference"])
    check(total(box, "stable") == 52 and {r["first_step"] for r in box} == {"1522"}, "Revisit box result")
    return coverage, shifts


def dev_results():
    batch = read(EV / "local-rebuild-batch08.json")
    smaller = read(EV / "local-rebuild-v4-dev20-summary.json")
    check(batch["provenance"]["attempts"] == 8 and batch["provenance"]["seed"] == 102 and
          batch["saved_episodes"] == len(batch["provenance"]["successful_end_judgements"]) == 7 and
          smaller["model_sha256"] == PIN_SEVEN and smaller["complete"] is True and
          smaller["verified"] == smaller["successes_with_physical_support"] == 20, "Seven-episode rebuild changed")
    d = rows(EV / "development.csv")
    unique(d, 180, "host", "model", "case_id")
    out = []
    for host, model in [("local", "act"), ("local", "v1"), ("local", "v2"), ("local", "v3"),
                        ("local", "v4"), ("cloud", "v3"), ("cloud", "v4")]:
        sub = [r for r in d if r["host"] == host and r["model"] == model]
        passed = [r for r in sub if int(r["success"])]
        check(len(sub) == 20 and (not passed or min(int(r["supported_last30_steps"]) for r in passed) >= 30),
              "Missing development support")
        def median(key, places):
            return f"{st.median(float(r[key]) for r in passed):.{places}f}" if passed else "-"
        out.append([host.title(), "ACT" if model == "act" else model, f"{len(passed)} / 20",
                    median("time_s", 3), median("angle_jerk_rad_s2", 2), median("terminal_center_mm", 2)])
    check([r[2] for r in out] == [f"{i} / 20" for i in (0, 20, 20, 20, 20, 19, 20)],
          "Development scores have changed")
    for name, key, host, counts in [("approach-contact", "table_peak_N", "cloud", [15, 0]),
                                    ("release-summary", "no_finger_no_support_steps_640_646", "local", [3, 15])]:
        records = rows(EV / f"{name}.csv")
        for version, count in zip(("v3", "v4"), counts):
            sub = [r for r in records if r["host"] == host and r["model"] == version]
            check(len(sub) == 20 and sum(float(r[key]) > 0 for r in sub) == count, f"Check {name}")
    return out


def yaw_results():
    evidence = rows(EV / "xy-yaw-d-coverage.csv")
    starts = [r for r in evidence if r["source"] == "D_rgb"]
    replay = [r for r in evidence if r["source"] == "train_replay"]
    gaps = rows(EV / "xy-yaw-gap-results.csv")
    unique(starts, 48, "seed", "index")
    unique(gaps, 21, "seed", "index")
    unique(replay, 55, "index")
    check(total(replay, "replay_success") == 53 and all(r["side"] == "right" for r in replay),
          "Review demonstrator replay")
    check([total(starts, key) for key in ("gt_success", "rgb_success", "contour_success")] == [44, 47, 43],
          "Revisit orientation diagnostics")
    check(total(gaps, "success") == 20 and total(gaps, "same_cell") == 21, "Unexpected gap tests")
    left = [r for r in starts if r["side"] == "left"]
    check(len(left) == total(left, "rgb_success") == 20 and
          sorted(Counter(r["turn_bin"] for r in starts).values()) == [8]*6, "Rotation cohorts changed")
    failed, = [r for r in gaps if not int(r["success"])]
    check((failed["seed"], failed["index"], failed["bilateral_steps"], failed["red_speed_fail_last30"]) ==
          ("9403", "19", "420", "15") and round(float(failed["turn_deg"]),2) == 4.70, "Changed gap timeout")
    def grid(records):
        return Counter((int(r["rel_xy"]), int(r["turn_bin"])) for r in records)
    initial, extra = grid(starts), grid(gaps)
    check(len(initial) == 27 and len(extra) == 21 and set(initial) | set(extra) ==
          {(r, c) for r in range(8) for c in range(6)}, "Gap coverage changed")
    return initial, {(int(r["rel_xy"]), int(r["turn_bin"])) for r in gaps if r["success"] == "0"}


def recovery_results():
    trials = []
    for seed in SEEDS:
        group = rows(EV / f"recovery-{seed}.csv")
        check({int(r["pilot_seed"]) for r in group} == {seed} and
              {int(r["index"]) for r in group} == set(range(56, 80)), "Invalid historical batch")
        trials.extend(group)
    unique(trials, 96, "pilot_seed", "index")
    check(sum(int(r["same_start"]) for r in trials) == 61 and total(trials, "strict") == 27 and
          total(trials, "same_front") == 0, "Historical matching changed")
    check(Counter((r["before_placed"], r["after_placed"]) for r in trials) ==
          {("1","1"):78, ("0","1"):11, ("1","0"):1, ("0","0"):6}, "Changed historical recovery pairs")
    out = []
    for mode, label in [("before", "Initial push"), ("after", "Reposition and retry")]:
        values = [total(trials, f"{mode}_{k}") for k in ("righted_at_440", "placed", "stacked", "speed_only")]
        out.append([label, *[str(v) for v in values]])
    check([r[1:] for r in out] == [["79", "79", "75", "4"], ["91", "89", "85", "4"]],
          "Revisit historical recovery batch")
    invalid = read(EV / "diag-wg18.json")
    check(invalid["strict_batch_pass"] is False and invalid["verified_launch"] is False
          and invalid["denominator"] == total(invalid["rows"], "raw_stacked") == len(invalid["rows"]) == 2
          and invalid["audit_pass_count"] == invalid["accepted_success_count"] == 1
          and {r["index"] for r in invalid["rows"] if r["audit_pass"]} == {56} and
          any(r["index"] == 68 and not r["audit_pass"] and r["raw_stacked"]
              and "clearance" in r["audit_error"] for r in invalid["rows"]), "Audit diagnostic changed")
    local = read(EV / "diag-fullwh22.json")
    check(local["strict_batch_pass"] is True and local["accepted_success_count"] == local["denominator"] == 24
          and local["pilot_seed"] == 9322, "Windows G2 changed")
    return out


BUILDS = {55: {
    "A": "f4aef6fa4a112c251653b6f774c0576ecc4f96661651ef543142a6473a5bf960",
    "B": "c6884ba41101c3ec6e4d4765caee93e41ed9897cb41440dc02c6ebbfdefc74fe",
    "G2": "065dd6821a3a5f01309614d950ae098de57dd3b9d68d78df63eb4bbf4e88e1ad",
    "G4": "f27201852144b59886e35353f4a3f2df7f7e9eae7193be1b0f6379e2c2835efc",
}, 7: {
    "A": "872828d0f590f10c54150f9dadbec575949be65bbf724d5e650b0f3208c0ddfa",
    "B": "762ac25e92e1440855519aca81b3b1c88dddd667cfcb73ea6bd4f96ebc7c2127",
    "G2": "5f740a0de709822b829d63d55e2c2b9f95df64ae36f8067c6dd12409f427b534",
    "G4": "069a4243de886b7fbbc7390c60695dd73657c917cded803a0f2680e642956bd1",
}}


def platform_check(g2):
    """Compare the same 96 case IDs across systems without pooling their outcomes."""
    raw = EV / "g2-platform-pairs.csv"
    summary = read(EV / "g2-platform-summary.json")
    records = rows(raw)
    unique(records, 96, "case")
    check(summary["pairs"] == 96 and summary["csv_sha256"] ==
          hashlib.sha256(raw.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), "Platform evidence changed")
    windows = {}
    for seed in SEEDS:
        stem = "fullwh22" if seed == 9322 else f"win-full{seed % 100}"
        batch = read(EV / f"diag-{stem}.json")
        check(batch["pilot_seed"] == seed and batch["strict_batch_pass"] and batch["verified_launch"]
              and batch["denominator"] == batch["audit_pass_count"] == len(batch["rows"]) == 24,
              "Missing Windows G2 audit")
        check(batch["accepted_success_count"] == total(batch["rows"], "accepted_success"),
              "Windows success count changed")
        for r in batch["rows"]:
            check(r["complete_launch"] and r["audit_pass"] and r["supported_30"]
                  and r["raw_stacked"] == r["accepted_success"], "Incomplete Windows G2 case")
            windows[f"{seed}-{r['index']}"] = r
    check(len(windows) == len(g2) == 96 and set(windows) == set(g2), "Unmatched cross-platform cases")
    for record in records:
        k = record["case"]
        check(k in windows and record["family_seed"] == g2[k]["family_seed"]
              and record["windows_trace_sha256"] == windows[k]["trace_sha256"]
              and record["linux_trace_sha256"] == g2[k]["trace_sha256"]
              and int(record["windows_stacked"]) == windows[k]["accepted_success"]
              and record["linux_stacked"] == g2[k]["stacked"], "Mismatched G2 trajectory")
    pairs = Counter((int(windows[k]["accepted_success"]), int(g2[k]["stacked"])) for k in windows)
    check(pairs == {(True, True):87, (True, False):3, (False, True):3, (False, False):3},
          "Review the Windows and Linux G2 outcomes")
    check(summary["pair_counts"] == {"both":87, "linux_only":3, "windows_only":3, "neither":3}
          and all(total(records, field) == summary["totals"][field] == expected for field, expected in
                  (("windows_supported30",96), ("linux_supported30",95), ("same_first_front",0),
                   ("same_first_wrist",0), ("same_prefix",0))), "Review G2 support and prefix comparisons")
    return summary


def command_check(path, count, g2, g4):
    """Link the 9322-58 account to the separately audited two-arm command comparisons."""
    records = rows(path)
    unique(records, 96, "case")
    check({r["case"] for r in records} == set(g2) == set(g4), "Wrong command pairs")
    for r in records:
        x, y = g2[r["case"]], g4[r["case"]]
        check(int(r["demos"]) == count and r["family_seed"] == x["family_seed"] == y["family_seed"]
              and int(r["common_steps"]) == min(int(x["steps"]), int(y["steps"]))
              and all(r[arm+"_"+key] == trial[key] for arm, trial in (("G2", x), ("G4", y))
                      for key in ("trace_sha256", "stacked", "placed")),
              "Command records and trials differ")
        check(all(int(r["same_"+key]) == (x[key] == y[key]) for key in
                  ("start", "pre236", "front236", "front440", "prefix_command", "prefix_state"))
              and int(r["G4_pad_slide"]) == int(y["pad_slide"]) == (r["G4_event"] == "pad_slide"),
              "Command matching changed")
    probe = next(r for r in records if r["case"] == "9322-58")
    check(probe["same_start"] == "1" and probe["same_front0"] == probe["same_front236"] == "0"
          and probe["G2_stacked"] == "0" and probe["G4_stacked"] == "1"
          and probe["first_grip_changed"] == "0", "Check cloud 9322-58")
    if count == 55:
        check(probe["G4_event"] == "pad_slide" and probe["same_pre236"] == "1"
              and int(probe["first_command_delta"]) == 237 and float(probe["red_tilt236_delta_deg"]) == 0,
              "Review the 55-demo intervention")
    else:
        check(probe["G4_event"] == "normal" and probe["same_pre236"] == "0"
              and int(probe["first_command_delta"]) == 1 and 0 < float(probe["first_arm_delta_rad"]) < 1e-6
              and 0 < float(probe["red_tilt236_delta_deg"]) <= 180, "Review the seven-demo intervention")
    return probe


def cloud_results(folder, count):
    pin = {55: PIN_A, 7: PIN_SEVEN}[count]
    report = folder / f"advanced{count}-summary.json"
    if not report.exists():
        return None
    data = read(report)
    check(data["demos"] == count and data["model_sha256"] == pin and
          data["build_sha256"] == BUILDS[count] and set(data["arms"]) == set(ARMS), "Mixed cloud versions")
    cases = rows(folder / f"advanced{count}-cases.csv")
    unique(cases, sum(r["n"] for r in data["arms"].values()), "arm", "case")
    check(len({(r["case"], r["family_seed"]) for r in cases}) == len({r["case"] for r in cases}),
          "Mismatched case families")
    complete = set(SEEDS)
    for key in ARMS:
        result = data["arms"][key]
        episodes = [r for r in cases if r["arm"] == key]
        included = set(SEEDS) - set(result["missing_seeds"])
        complete &= included
        check(result["n"] == result["audited"] == len(episodes) == 24 * len(included)
              and result["complete"] is (len(episodes) == 96), "Inconsistent cloud denominator")
        check({r["case"] for r in episodes} == {f"{seed}-{case}" for seed in included for case in range(56, 80)}
              and all(r["model_sha256"] == pin and r["build_sha256"] == BUILDS[count][key] for r in episodes),
              "Invalid cloud cases")
        for seed in included:
            sub = [r for r in episodes if r["case"].startswith(str(seed)+"-")]
            arm = data["by_seed"][str(seed)]["arms"][key]
            check(arm["n"] == arm["audited"] == 24 and arm["complete"] is True
                  and len({r["trial_sha256"] for r in sub}) == 1, "Unaudited cloud subgroup")
            for field in ("stacked", "placed", "table_contact", "speed_only", "righted_at_440"):
                check(total(sub, field) == arm[field], "Cloud subgroup mismatch")
        for field in ("stacked", "placed", "table_contact", "speed_only", "righted_at_440", "pad_slide"):
            check(total(episodes, field) == result[field], "Cloud observation count changed")
        passed = [int(r["steps"]) for r in episodes if r["stacked"] == "1"]
        check(result["median_success_s"] == (st.median(passed)/60 if passed else None), "Cloud time mismatch")
        for r in episodes:
            check(all(re.fullmatch(r"[0-9a-f]{64}", r[k]) for k in
                      ("start", "pre236", "trace_sha256", "trial_sha256", "front236")), "Missing cloud fingerprint")
            check(int(r["stacked"]) == (r["termination"] == "sustained_stack")
                  and 0 < int(r["steps"]) <= 1200
                  and int(r["table_contact"]) == (int(r["table_ticks"]) > 0), "Inconsistent trial log")
            check(int(r["speed_only"]) == int(r["placed"] == "1" and r["stacked"] == "0"), "Speed exclusion")
            check(not int(r["pad_slide"]) or key == "G4", "Wrong pad controller")
            over = [int(r[k+"_over_ticks"]) for k in ("red", "green")]
            check(all(0 <= k <= 30 for k in over) and (not int(r["stacked"]) or not any(over))
                  and (not int(r["speed_only"]) or any(over)), "Inconsistent speed diagnostic")
    all_arms = data.get("all_arms", {"n": 0, "complete": False})
    check(len(complete)*24 == all_arms["n"] and all_arms["complete"] is (all_arms["n"] == 96), "Cloud completeness")
    data["systems"] = data["turn58"] = None
    if count == 55 and data["arms"]["G2"]["complete"]:
        data["systems"] = platform_check({r["case"]:r for r in cases if r["arm"] == "G2"})
    if count == 55 and all_arms["complete"]:
        hits = [r for r in cases if int(r["table_contact"])]
        check(len(hits) == 1 and hits[0]["arm"] == "B" and hits[0]["case"] == "9322-70"
              and int(hits[0]["table_ticks"]) == int(hits[0]["stacked"]) == 1,
              "Review the 55-demo table contact")
        data["table_peak"] = float(hits[0]["table_peak_N"])
    if all_arms["complete"]:
        for key in ("A-B", "A-G2", "B-G2", "A-G4", "B-G4", "G2-G4"):
            pair = data["pairs"][key]
            before, after = key.split("-")
            check(pair["complete"] is True and pair["n"] == 96, "Invalid paired denominator")
            for field in ("stacked", "placed"):
                x, y = [{r["case"] for r in cases if r["arm"] == k and int(r[field])} for k in (before, after)]
                check(set(pair[field]["gained"]) == y-x and set(pair[field]["lost"]) == x-y, "Paired outcomes")
        x, y = [{r["case"]:r for r in cases if r["arm"] == k} for k in ("G2", "G4")]
        pair = data["pairs"]["G2-G4"]
        same = [k for k in x if x[k]["pre236"] == y[k]["pre236"]]
        check(all(x[k]["family_seed"] == y[k]["family_seed"] for k in x)
              and pair["same_start"] == sum(x[k]["start"] == y[k]["start"] for k in x)
              and pair["matching_236"]["n"] == len(same)
              and pair["matching_236"]["same_front236"] == sum(
                  x[k]["front236"] == y[k]["front236"] for k in same), "G2/G4 matching changed")
        commands = folder / f"advanced{count}-commands.csv"
        if commands.is_file():
            data["turn58"] = command_check(commands, count, x, y)
    return data


def transfer_diagnostics(path, cases):
    """Several failed checks can describe one trial. Count distinct cases at each stage."""
    details = rows(path)
    unique(details, 26, "case", "arm", "metric")
    index = {r["case"]:r for r in cases}
    peak = []
    check({r["arm"] for r in details} == {"A", "G4"}, "Missing transfer arm")
    for label, arm in (("A", "control"), ("G4", "candidate")):
        stages = {key:set() for key in ("plan", "push_gate", "righting", "terminal_geometry", "v4_contact")}
        for r in details:
            if r["arm"] != label:
                continue
            case, stage = r["case"], r["stage"]
            check(case in index and stage in stages and
                  all(r[k] == index[case][arm+"_"+k]
                      for k in ("termination", "trace_sha256", "stacked", "placed", "speed_only")),
                  "Transfer diagnostic does not match the audit")
            stages[stage].add(case)
            if stage == "terminal_geometry":
                check(r["metric"] == "span_offset" and r["hit_count"] == r["final_support_ticks"] == "30"
                      and r["geometry_30"] == "0" and float(r["max_hit"]) < -15, "Changed seating error")
                peak.append(abs(float(r["min_hit"])))
            elif stage == "v4_contact":
                check(r["metric"] == "green_bridge_force" and r["stacked"] == "1"
                      and r["link"] in ("panda_leftfinger", "panda_rightfinger")
                      and int(r["hit_count"]) == int(index[case][arm+"_v4_hazard_ticks"]) > 0,
                      "Changed bridge contact")
            else:
                check(int(r["pushed"]) == (stage == "righting"), "Changed push status")
        touches = stages.pop("v4_contact")
        failed = {r["case"] for r in cases if not int(r[arm+"_stacked"])}
        check(touches == {r["case"] for r in cases if int(r[arm+"_v4_hazard_ticks"] or 0)}
              and len(touches) == 2 and [len(ids) for ids in stages.values()] == [2,4,1,1]
              and len(failed) == 8 and set.union(*stages.values()) == failed, "Transfer failure breakdown")
    check(len(peak) == 2 and peak[0] == peak[1], "Unmatched span error")
    return peak[0]


def transfer_results(folder):
    """Independent two-seed A/G4 intervention, never included in the 96 development cases."""
    name = "transfer55-a-g4-9324-9325"
    path = folder / f"{name}-summary.json"
    csv_path = folder / f"{name}.csv"
    if not path.exists() and not csv_path.exists():
        return None
    check(path.is_file() and csv_path.is_file(), "Incomplete transfer evidence")
    audit = read(path)
    source = folder / "side-transfer-inputs.csv"
    observed = hashlib.sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    check(audit["transfer_check"] is True and audit["model_sha256"] == PIN_A and audit["n"] == 48
          and audit["seeds"] == [9324, 9325] and audit["indices"] == list(range(56, 80))
          and audit["input_sha256"] == observed == "99cb373011b49829e8dc08a8fae1441d16f2edcb959970adca192b521652e3f4"
          and audit["build_sha256"] == {
              "A": "3c49521cd1f0f7a3e5224463f3fcde3403d6e430f08e28e7da1eedc12322c93a",
              "G4": "d4eae6111d7e33999f72809e22cad568425ba8ad28cbd94fd9c08c07070548a5"},
          "Changed transfer schedule or source version")
    cases = rows(csv_path)
    unique(cases, 48, "case")
    check([(r["case"], r["family_seed"]) for r in cases] ==
          [(r["pilot_seed"]+"-"+r["index"], r["family_seed"]) for r in rows(source)],
          "Incorrect transfer pairing")
    unmatched = [r["case"] for r in cases if r["same_start"] == "0"]
    check(total(cases, "same_start") == 48 - len(unmatched)
          and unmatched == audit["prefix_mismatches"]["same_start"], "Transfer start mismatch")
    for arm in ("control", "candidate"):
        slides = [r["case"] for r in cases if r.get(arm+"_early_lift_reason") == "pad_slide"]
        check(slides == audit[arm]["pad_slide_cases"] and (arm == "candidate" or not slides),
              "Transfer pad mismatch")
        for r in cases:
            check(r[arm+"_complete_launch"] in ("1", "True") and
                  re.fullmatch(r"[a-f0-9]{64}", r[arm+"_trace_sha256"]), "Missing transfer trial")
            ok = int(r[arm+"_stacked"])
            speed = int(r[arm+"_speed_only"])
            over = [int(r[arm+"_"+color+"_over_ticks"]) for color in ("red", "green")]
            check(ok == (r[arm+"_termination"] == "sustained_stack")
                  and speed == (int(r[arm+"_placed"]) and not ok)
                  and 0 < int(r[arm+"_steps"]) <= 1200 and all(0 <= i <= 30 for i in over)
                  and not (ok and any(over)) and (not speed or any(over)), "Inconsistent transfer outcome")
        for metric in ("placed", "stacked"):
            check(audit[metric][arm] == total(cases, arm+"_"+metric), "Transfer total mismatch")
    for metric in ("placed", "stacked"):
        for label, state in (("gained", (0,1)), ("lost", (1,0)), ("both", (1,1)), ("neither", (0,0))):
            matching = [r["case"] for r in cases if
                        (int(r["control_"+metric]), int(r["candidate_"+metric])) == state]
            check(matching == audit[metric][label], "Transfer changes mismatch")
    changed = [r["case"] for r in cases if not int(r["same_full_action"])]
    check(not unmatched and total(cases, "same_full_action") == 43
          and changed == audit["execution_mismatches"]["same_full_action"]
          and not audit["candidate"]["pad_slide_cases"] and audit["placed"] == audit["stacked"]
          and len(audit["stacked"]["both"]) == 40 and len(audit["stacked"]["neither"]) == 8
          and set(changed).isdisjoint(audit["stacked"]["neither"]), "Check transfer conclusion")
    detail = folder / "transfer55-diagnostics.csv"
    audit["span_error"] = transfer_diagnostics(detail, cases) if detail.is_file() else None
    return audit


def upright_results(folder, raw):
    """Check the audit export. Raw trace validation remains in house_heldout_results.py."""
    file, csv_path = folder / "audit.json", folder / "episodes.csv"
    if not file.exists():
        file, csv_path = folder / "heldout-v4-summary.json", folder / "heldout-v4-episodes.csv"
    if not file.exists():
        return None
    a = read(file)
    split = ADV / "splits/heldout_cases.json"
    normalized = split.read_bytes().replace(b"\r\n", b"\n")
    check(hashlib.sha256(normalized).hexdigest() == PIN_SPLIT_LF, "Held-out manifest changed")
    pins = {hashlib.sha256(b).hexdigest() for b in (normalized, normalized.replace(b"\n", b"\r\n"))}
    check(a["cases_sha256"] in pins and a["model_sha256"] == PIN_A and a["train_parquet_sha256"] == PIN_TRAIN,
          "Wrong held-out split or model")
    check(a["complete"] is True and a["rankable"] is False and a["verified"] == a["trace_count"]
          == a["valid_cases"] == 30 and a["rgb_frames"] > 0, "Incomplete held-out audit")
    check(a["inspected_all_rgb"] is True and a["missing_cases"] == a["invalid_cases"] == 0
          and a["seed"] == 20261229, "Incomplete image audit, missing cases or changed seed")
    check(digest(csv_path) == a["episodes_csv_sha256"], "Changed held-out CSV")
    cases = rows(csv_path)
    unique(cases, 30, "case_id")
    expected = read(split)["cases"]
    for i, (row, target) in enumerate(zip(cases, expected)):
        check(int(row["episode"]) == i and all(row[k] == target[k] for k in ("case_id", "category")),
              "Held-out cases missing or reordered")
    def count(records, field):
        check(all(r[field] in ("True", "False", "0", "1") for r in records), f"Bad {field}")
        return sum(r[field] in ("True", "1") for r in records)
    succeeded = [r for r in cases if count([r], "succeeded")]
    check(len(succeeded) == a["succeeded"] and count(cases, "verified_physical_end") == a["verified_physical_end"]
          and sum(int(r["last_terminal_support_steps"]) == 30 for r in cases) == a["support_30"]
          and count(cases, "exact_commands") == a["commands_identical_cases"], "Held-out totals changed")
    check(all(count([r], "verified_physical_end") ==
              (count([r], "succeeded") and int(r["last_terminal_support_steps"]) == 30)
              for r in cases) and sum(int(r["steps"]) for r in cases) == a["total_steps"],
          "Physical support and original score are inconsistent")
    if succeeded:
        check(math.isclose(a["median_completion_time_s"], st.median(float(r["completion_time_s"]) for r in succeeded)),
              "Invalid held-out time")
    for key in ("both", "outside", "object_pose", "relative_pose"):
        subset = [r for r in cases if count([r], key)]
        check(len(subset) == a["coverage"][key]["total"] and count(subset, "succeeded") ==
              a["coverage"][key]["succeeded"], "Coverage mismatch")
    check(all(count([r], "both") + count([r], "outside") == 1 and
              count([r], "both") == count([r], "object_pose") * count([r], "relative_pose") for r in cases),
          "Invalid combined coverage")
    for file, pin in [(folder / "verify.json", "verify_sha256"), (folder / "compare.json", "compare_sha256")]:
        if file.exists():
            check(digest(file) == a[pin], "Coverage digest mismatch")
    if raw is not None:
        check(digest(raw / "summary.json") == a["summary_sha256"] and
              digest(raw / "rollout.jsonl") == a["rollout_sha256"], "Wrong raw audit source")
        for i, row in enumerate(cases):
            check(digest(raw / f"ep{i:03d}.npz") == row["trace_sha256"], "Changed physical trace")
    return a, cases


def links(path):
    data = read(path) if path else {}
    check(not data.pop("public", []), "All resources must remain team-restricted")
    available = {k for k, *_ in RESOURCE_ROWS}
    check(set(data) <= available, "Unknown resource keys")
    for key in set(data) & available:
        url = data[key]
        u = urlsplit(url)
        host = "github.com" if key == "repo" else "huggingface.co"
        check(u.scheme == "https" and u.netloc == host and u.path.strip("/") and not u.query and not u.fragment
              and not re.search(r"[\s\\]|hf_[A-Za-z0-9]{20,}", url) and not u.path.endswith(".pdf"),
              "Use a direct project link without query parameters, report links or credentials")
        if key.endswith("_data"):
            check(u.path.startswith("/datasets/") and re.search(r"/tree/[0-9a-f]{40}(?:/|$)", u.path),
                  "Use a revision-pinned dataset link")
        if key.endswith("_model"):
            check(not u.path.startswith("/datasets/") and re.search(r"/blob/[0-9a-f]{40}/.+/model\.npz$", u.path),
                  "Use a revision-pinned checkpoint link")
    check(len(set(data.values())) == len(data), "Each resource needs its own link")
    return data


def members(path):
    if not path:
        return []
    m = (json.load(sys.stdin) if str(path) == "-" else read(path))["members"]
    check(len(m) == 2 and all(isinstance(v["name"], str) and v["name"].strip()
          and v["name"].isprintable() for v in m), "Expected two nonempty names")
    check(m[0]["name"].strip() != m[1]["name"].strip(), "Enter two distinct names")
    pct = [Decimal(str(v["percent"])) for v in m]
    check(all(q.is_finite() and 0 <= q <= 100 for q in pct) and sum(pct) == 100,
          "Contribution percentages must total 100")
    check(all(q.as_tuple().exponent >= -4 for q in pct), "Use up to four decimal places")
    roles = [v.get("role", default).strip() for v, default in zip(m, ROLES)]
    check(all(t and t.isascii() and t.isprintable() for t in roles), "Enter each role in English")
    return [(v["name"].strip(), format(q, "f") + "%", role) for v, q, role in zip(m, pct, roles)]


W, H = A4
L, R = 43, W - 43
S = R - L
HALF = (S - 15) / 2
INK = "#152C3B"
BODY = "#213C4D"
MUTE = "#466171"
RULE = "#CBDBDE"
TEAL = "#006E68"
BLUE = "#265C98"
RUST = "#A63E1A"
WASH = "#EBF6F3"
PALE = "#F2F6F8"
WHITE = "#FFFFFF"
FONT, BOLD, SERIF = "Text", "TextBold", "Times-Bold"
M = pdfmetrics.stringWidth


def fonts(cjk):
    base = Path(reportlab.__file__).resolve().parent / "fonts"
    for label, src in [(FONT, "Vera.ttf"), (BOLD, "VeraBd.ttf")]:
        pdfmetrics.registerFont(TTFont(label, str(base / src)))
    if cjk:
        path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/msjh.ttc"
        check(path.exists(), "A local CJK font (msjh.ttc) is required for non-Latin names")
        pdfmetrics.registerFont(TTFont("Names", str(path), subfontIndex=0))


class Pages:
    """Use top-down page coordinates. Reject text that cannot fit its allotted area."""
    def __init__(self, buffer, args, data, images, people, resources):
        fonts(any(not person[0].isascii() for person in people))
        self.c = Canvas(buffer, pagesize=A4, pageCompression=1, invariant=1)
        self.c.setAuthor("Physical AI project team")
        self.c.setTitle("Visual imitation for block collection and house assembly")
        self.c.setSubject("Entry and Advanced Level | Robot Learning from Evaluation Feedback")
        self.args, self.data, self.images, self.people, self.resources = args, data, images, people, resources
        self.page = 0
        self.fitted = []
        self.touched = []

    def line(self, x0, y0, x1, y1, color=RULE, width=.6):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(width)
        self.c.line(x0, H-y0, x1, H-y1)

    def rect(self, x, y, w, h, color):
        self.c.setFillColor(HexColor(color))
        self.c.rect(x, H-y-h, w, h, fill=1, stroke=0)

    def txt(self, x, y, value, size=10, font=FONT, color=BODY, align="left", limit=None):
        value = str(value)
        w = M(value, font, size)
        check(limit is None or w <= limit+.1, f"p{self.page} label exceeds width by {w-(limit or 0):.1f} pt")
        origin = x - (w/2 if align == "center" else w if align == "right" else 0)
        check(origin >= 0 and origin+w <= W+.1 and 0 < y <= H-4, f"p{self.page} text out of bounds")
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        self.c.drawString(origin, H-y, value)

    def para(self, y, value, bottom, x=L, width=S, size=10.4, color=BODY, font=FONT, leading=1.40):
        # No arbitrary truncation or hidden text. The call sites reserve explicit vertical bounds.
        initial = size
        while True:
            lines = []
            for word in value.split():
                if not lines or M(lines[-1] + " " + word, font, size) > width:
                    lines.append(word)
                else:
                    lines[-1] += " " + word
            if y + size * (1.24 + (len(lines)-1)*leading) <= bottom:
                break
            size = round(size-.1, 2)
            check(size >= initial-.81, f"p{self.page} overflow at y={y} ({value[:24]}...)")
        if initial != size:
            self.fitted.append((self.page, y, round(size, 2)))
        for i, line in enumerate(lines):
            self.txt(x, y+size*(1+i*leading), line, size, font, color, limit=width)
        return y+size*(1.24 + (len(lines)-1)*leading)

    def small(self, y, value, bottom, x=L, width=S):
        self.para(y, value, bottom, x, width, 8.6, MUTE, leading=1.33)

    def head(self, y, label, x=L, width=S):
        self.txt(x, y+12, label, 12.4, BOLD, INK, limit=width)

    def label(self, y, label, x=L, color=TEAL, width=S):
        self.txt(x, y+8, label.upper(), 8.4, BOLD, color, limit=width)

    def fig(self, source, x, y, w, h):
        image = ImageReader(str(source))
        iw, ih = image.getSize()
        scale = min(w/iw, h/ih)
        self.c.drawImage(image, x+(w-scale*iw)/2, H-y-(h+scale*ih)/2, scale*iw, scale*ih, mask="auto")
        self.touched.append(source)

    def note(self, y, label, value, h, warn=False):
        color = RUST if warn else TEAL
        self.rect(L, y, S, h, "#FFF3EB" if warn else WASH)
        self.rect(L, y, 2.5, h, color)
        self.label(y+10, label, L+13, color)
        self.para(y+24, value, y+h-6, L+13, S-25, 10, INK, leading=1.35)

    def table(self, y, widths, data, step=24, size=9.2, left=(0,), bold=()):
        widths = [w * S / sum(widths) for w in widths]
        for i, row in enumerate(data):
            check(len(row) == len(widths), f"p{self.page} table size")
            top = y + i*step
            self.rect(L, top, S, step, INK if not i else WASH if i in bold else WHITE if i%2 else PALE)
            x = L
            for j, (label, width) in enumerate(zip(row, widths)):
                font = BOLD if i in bold or i==0 else FONT
                pt = size - (.6 if i==0 else 0)
                color = WHITE if i==0 else TEAL if i in bold else BODY
                while M(str(label), font, pt) > width-13 and pt > 8:
                    pt -= .1
                self.txt(x+7 if j in left else x+width-7, top+step/2 + pt*.355, label, pt, font, color,
                         "left" if j in left else "right", limit=width-13)
                x += width
            if i:
                self.line(L, top+step, R, top+step, RULE, .4)
        return y + step*len(data)

    def start(self, section, level, title, lead, source):
        if self.page:
            self.c.showPage()
        self.page += 1
        self.c.bookmarkPage("p"+str(self.page))
        self.c.addOutlineEntry(f"{self.page:02d}  {title}", "p"+str(self.page))
        self.txt(L, 32, "PHYSICAL AI    /    TAICA    /    FALL 2026", 8.2, BOLD, MUTE)
        edition = "SCHOOL" if self.args.school else "TEAM"
        suffix = "    /    REVIEW COPY" if not self.args.final else " FORM" if self.args.fillable else " COPY"
        self.txt(R, 32, edition + suffix, 8.2, BOLD,
                 TEAL if self.args.final else RUST, "right")
        self.line(L, 43, R, 43, INK, .9)
        self.label(55, section)
        self.txt(R, 63, level.upper(), 8.4, BOLD, BLUE, "right")
        typ = min(26, S/M(title, SERIF, 1))
        self.txt(L, 97, title, typ, SERIF, INK, limit=S)
        self.para(110, lead, 150, size=11.2, color=MUTE, leading=1.33)
        self.line(L, 782, R, 782, INK, .6)
        self.para(789, source, 819, L, S-67, 8.05, MUTE, leading=1.34)
        self.txt(R, 804, f"{self.page:02d}  /  15", 9, BOLD, INK, "right")

    def finish(self):
        check(self.page == 15, "The course requires at most 15 pages")
        self.c.save()


    def task(self, held):
        self.start("01   /   Task description", "Entry + Advanced", "From collecting blocks to building a house",
                   "Can a robot use a camera to choose where to let go? A wide box can hide an error in placement. A narrow bridge makes the same error visible.",
                   "Course project, sections 2 and 6.4. Task sources in packages/simulator, toy_blocks_collection and house_assembly. The Advanced task and thresholds are team designs.")
        for i, (level, title, im, body) in enumerate([
            ("Entry level", "Collect three blocks", "drop.jpg",
             "A Franka Panda picks a blue cylinder, a green bridge and a red prism. All three must enter the same box. We vary initial XY positions and keep the object geometry fixed."),
            ("Advanced level", "Build a two-piece house", "final.png",
             "The bridge becomes a movable base. The robot must center the red roof on the flat top, align it, open the fingers and withdraw. Later tests rotate both parts or tip the roof onto its side.")]):
            x = L+i*(HALF+15)
            self.label(160, level, x, TEAL if i==0 else BLUE)
            self.head(179, title, x, HALF)
            self.fig(self.images[im], x, 209, HALF, HALF*.75)
            self.para(403, body, 505, x, HALF, 10.1)
        self.small(512, "Figure 1. Front RGB from autonomous rollouts. Left, BlockIL at the red release command in a center-box diagnostic. Right, the raised-grasp policy after stacking the roof in an upright trial.", 543)
        self.line(L, 554, R, 554)
        self.label(571, "Two distinct tests")
        self.txt(L, 616, "50 / 50", 26, SERIF, TEAL)
        held_value = f"{held[0]['succeeded']} / 30" if held else "Pending"
        self.txt(L+HALF+15, 616, held_value, 26, SERIF, BLUE)
        self.para(625, "Entry, public scene. The evaluator stops at first containment. Release and settling are measured separately.", 698, L, HALF, 10.1)
        self.para(625, "Advanced, upright held-out split. We require 30 consecutive passing physics steps. Rotation and recovery tests are separate.", 698, L+HALF+15, HALF, 10.1)
        self.note(703, "Scope", "All experiments use Isaac Sim 5.1.0. These are team runs, including our own frozen split for Advanced. The course private evaluation remains outside this report.", 65)

    def rules(self):
        self.start("01   /   Task description", "Entry + Advanced", "What counts as a successful placement?",
                   "The Entry task checks whether three points are inside a box. Our Advanced task checks alignment, release and motion over time.",
                   "Course public evaluator. Advanced sources in house_assembly/success.py, house-assembly-protocol.md and scripts/diagnostics/house_righting/completion.py.")
        self.label(157, "Entry   /   Course rule")
        self.para(177, "The three object roots must simultaneously fall inside open bounds relative to the box. In metres, X lies in (-0.1425, 0.1332), Y in (-0.0959, 0.0932) and Z in (0, 0.110). We stop at the first qualifying step or at 60 s. A grasp can still be active when the test passes.", 240)
        self.label(255, "Advanced   /   Team rule", color=BLUE)
        self.para(274, "The 70.71 × 35.39 mm roof base rests on a 64.26 × 38.55 mm bridge. Asset origins are offset from the geometric centers. We rotate each mesh offset into world coordinates before measuring the separation in the bridge frame.", 338)
        self.table(345, [117, 392], [
            ["Test", "Requirements on every physics step"],
            ["Centering", "Absolute error at most 15 mm along the span and 12 mm across it."],
            ["Seating", "Height 30.955 to 44.955 mm. Base-center gap at most 1 mm."],
            ["Penetration", "No corner more than 1 mm below the extended bridge top plane."],
            ["Orientation", "Both tilts at most 10°. Long axes within 15° up to a half-turn."],
            ["Release", "Finger opening at least 65 mm. Tool center at least 40 mm above the apex."],
            ["Stillness", "Both linear speeds strictly below 15 mm/s for the same 30 steps."],
        ], step=25, left=(0, 1), size=9.0)
        self.para(533, "These are team tolerances. The narrower bridge axis allows less offset. Angle limits reject tipped or skewed roofs. The 1 mm check rules out hovering. At 15 mm/s a part could drift 7.5 mm in half a second. The first 30-step hold within 1,200 steps passes.", 594)
        self.head(607, "A second test asks what actually carries the load")
        self.para(630, "Open fingers and tool clearance reduce the risk of holding the roof in place. For the last 30 steps we check upward support from table to bridge and bridge to roof, with no direct table support under the roof. The upright audit also checks finger contact.", 692)
        self.note(702, "Side recovery   /   Separate outcomes", "Placement adds final geometry, withdrawal and zero robot contact with both parts to sustained support. The original score retains its speed test. We report both.", 67)

    def collection(self):
        self.start("02   /   Data collection", "Entry + Advanced", "Which demonstrations went into training?",
                   "We retained 37 Entry and 62 Advanced episodes, including two Entry development cases. Counts exclude pilots, repeated playback and stress tests.",
                   "Entry attempts in docs/entry-level/blockil/teacher-attempts.csv. See house-assembly-protocol.md and house-local-rebuild.md for Advanced recording and replay.")
        self.table(157, [108, 75, 97, 130, 99], [
            ["Recording set", "Saved", "Keyboard", "State machine¹", "Custom IK"],
            ["Entry", "37", "11  (29.7%)", "0", "26  (70.3%)"],
            ["Advanced", "55", "0", "55  (100%)", "0"],
            ["Adv. rebuild", "7", "0", "7  (100%)", "0"],
        ], step=23.5)
        self.small(259, "¹ We wrote the HouseAssemblyStateMachine for Advanced using the course framework. The unmodified Entry state machine contributed zero episodes. Each recording appears in exactly one method column.", 296)
        for i, (level, title, color) in enumerate([
                ("entry", "Entry   /   64,236 stored rows", TEAL),
                ("advanced", "Advanced   /   42,625 original rows", BLUE)]):
            x, w = L+i*(HALF+15), (HALF-6)/3
            self.label(298, title, x, color, HALF)
            values = self.data["visualizer"][level]
            for j, t in enumerate(values["marks"]):
                self.txt(x+j*(w+3)+w/2, 326, f"{t/60:.2f} s", 8, BOLD, MUTE, "center")
                for k, cam in enumerate(("front", "wrist")):
                    self.fig(self.images[f"{level}-{cam}-{t}.jpg"], x+j*(w+3), 332+k*62, w, w*.75)
            opening = values["opening_mm"]
            for tick in (0, 40, 80):
                y = 514-tick*.575
                self.line(x+18, y, x+HALF, y)
                self.txt(x+14, y+2.5, tick, 7.6, FONT, MUTE, "right")
            self.txt(x+18, 527, "0 s", 7.75, FONT, MUTE)
            self.txt(x+HALF, 527, f"{(len(opening)-1)/60:.2f} s", 7.75, FONT, MUTE, "right")
            path = self.c.beginPath()
            for j, gap in enumerate(opening):
                check(0 <= gap <= 81, "Invalid measured finger separation")
                px = x+18+(HALF-18)*j/(len(opening)-1)
                (path.lineTo if j else path.moveTo)(px, H-514+gap*.575)
            self.c.setStrokeColor(HexColor(color))
            self.c.setLineWidth(1.2)
            self.c.drawPath(path)
        self.small(540, "Figure 2. LeRobot visualizer exports of episode 0 in each recording. Front and wrist images show closure, transfer and release. Measured finger separation (mm) over each full episode reveals three grasps versus one. Both cameras sample at about 30 Hz. Commands and joint states use 60 Hz.", 581)
        self.label(592, "Entry", L)
        self.label(592, "Advanced", L+HALF+15, BLUE)
        self.para(611, "We saved 11/28 manual attempts (22,246 rows). Ten trained ACT. Object poses and damped inverse kinematics (IK) guided pickups. We retained 26/29 teacher runs (41,990 rows), reserved two and fitted BlockIL on 10 then 24. We restored state, rendered five times without physics and set LeRobot to skip zero steps instead of five. The first command was recorded. Initial wall contact did not disqualify a run.", 769, L, HALF, 9.65, leading=1.36)
        self.para(611, "Our state machine lifts the roof, aligns it over the measured bridge and withdraws. We saved 55 episodes of 775 rows. Eight-channel replay passed the terminal rule in 53/55. The original attempt count is unknown. A separate rebuild at seed 102 saved 7/8 attempts (5,425 rows). The upright evaluation gives the arm five unscored steps to settle before observing the scene.", 769, L+HALF+15, HALF, 9.65, leading=1.36)

    def policy_flow(self, y, stages):
        """Three processing stages with the learned part highlighted."""
        gap = 19
        width = (S - 2 * gap) / 3
        for j, (label, detail) in enumerate(stages):
            x = L + j * (width + gap)
            self.rect(x, y, width, 38, WASH if j == 1 else PALE)
            self.txt(x + width/2, y+14, label, 9.2, BOLD, TEAL if j == 1 else INK,
                     "center", limit=width-6)
            self.txt(x + width/2, y+28, detail, 8.5, FONT, BODY, "center", limit=width-6)
            if j:
                self.line(x-16, y+19, x-4, y+19, TEAL, 1)
                for dy in (-3, 3):
                    self.line(x-8, y+19+dy, x-4, y+19, TEAL, 1)

    def entry_training(self):
        self.start("03   /   Policy training", "Entry + Advanced", "A sequence model and a simpler alternative",
                   "The demonstrations repeat the same pickup order. We tested whether learning how position changes the joint trajectory was enough to solve Entry.",
                   "Methods in the BlockIL student loader and fit_dataset.py, scripts/advanced/train_house_assembly_act.py and LeRobot 0.4.4 ACT. All rates refer to simulated steps.")
        self.head(156, "ACT baseline for both tasks")
        self.para(180, "The Action Chunking Transformer (ACT) uses two 320 × 240 RGB views and nine joint readings. An ImageNet-initialized ResNet-18 feeds four encoder layers and one decoder layer. With width 512, eight heads and a 32-D latent code, ACT predicts 100 eight-dimensional commands.", 241)
        self.table(253, [123,386], [
            ["Setting", "Configuration"],
            ["Training data", "Entry, separate 10-episode manual and teacher fits. Advanced, 55 episodes."],
            ["Updates", "2,000 per fit, batch 12, random starts, masked padding, BF16."],
            ["Loss", "Mean absolute action error plus 10 times the KL divergence."],
            ["Optimizer", "AdamW. Weight decay 0.0001. Gradient norm capped at 10."],
            ["Learning rate", "Peak 0.00005, backbone 0.00001. Warm up for 80 steps, cosine to 15%."],
            ["Execution", "Replan after 50 steps in Entry or 20 in Advanced. No temporal averaging."],
        ], step=23, left=(0,1), size=8.95)
        self.label(433, "Entry   /   Selected model, BlockIL trained on 10 layouts")
        self.policy_flow(450, [
            ("Front RGB, 640 × 480", "Color masks and edges"),
            ("Learned regression", "Seven joint targets in radians"),
            ("Fixed schedule", "Pickup order and gripper timing"),
        ])
        self.para(494, "We use the median block center over four frames. The teacher can read simulator poses. The student sees only image features.", 528, size=9.6)
        self.table(531, [130,176,97,106], [
            ["Block", "Image rows, from 0", "Open step¹", "Quadratic cost"],
            ["Blue cylinder", "22, 26, 30, 34", "469", "0.1"],
            ["Green bridge", "526, 536, 546, 556", "993", "8"],
            ["Red prism", "1048, 1058, 1068, 1078", "1,517", "1,000,000"],
        ], step=22, left=(0,1))
        self.small(626, "¹ First positive command after closure, counting steps from one. Positive opens and negative closes.", 650)
        self.para(658, "For each block we regress time-indexed joint commands on standardized u, v, u², v² and uv. The linear penalty is 0.002. We select quadratic penalties by leave-one-layout-out arm error near closure, adding 0.15 times the worst fold. Each new segment blends in over 12 steps.", 719)
        self.para(726, "Missing centers default to the training mean. Between these image updates the policy runs open loop. The box position is absent from its features.", 772, size=9.9)

    def advanced_training(self):
        self.start("03   /   Policy training", "Advanced level", "Learning the pickup and the destination",
                   "VisualIL learns from upright demonstrations without reinforcement learning. The roof guides pickup and the bridge guides release. A controller adds turns and pushes.",
                   "Training in scripts/advanced/house_visual_il.py. See house-visual-il.md and house-visual-bridge.md. All fitting errors use demonstration targets, not measured contact positions.")
        self.fig(self.images["initial.png"], L, 155, HALF, 184)
        self.fig(self.images["final.png"], L+HALF+15, 155, HALF, 184)
        self.small(347, "Figure 3. Raised grasp on the local machine, initial and final views. This upright policy uses the first front image and measured starting joints. It receives no later image correction.", 385)
        self.head(394, "From image coordinates to hand motion")
        self.para(417, "Forward kinematics gives horizontal hand targets at closure and opening. We fit a five-parameter projective map separately for each object by least squares. We subtract (320, 310) pixels from the observed centroid to obtain u and v, then predict a target in the robot base frame.", 484)
        self.rect(L, 495, S, 42, WASH)
        self.txt((L+R)/2, 521, "x = (a + b v) / (1 + e v)          y = (c + d u) / (1 + e v)", 12.6, BOLD, TEAL, "center")
        self.para(550, "At each row we fit one scalar gain per object to move the mean hand path with the two predicted targets. We average rotations and project them onto valid rotations. A majority vote supplies the gripper sign. Damped IK converts each pose back to seven joint angles.", 611)
        self.head(625, "What changed in the decoder?")
        self.para(646, "We smoothed the IK baseline away from grasp and release events with a Gaussian filter (standard deviation of 4 steps). We then added a quintic descent with zero end velocity and acceleration. The raised grasp adds 5 mm over rows 107–215, holds through opening and returns to zero by row 774.", 716)
        self.policy_flow(723, [
            ("Front image and joints", "Roof and bridge centers"),
            ("Learned trajectory", "Targets, gains and timing"),
            ("Geometric control", "IK, plus yaw or push as needed"),
        ])


    def curves(self):
        self.start("04   /   Experimental results", "Entry + Advanced", "Better training loss did not guarantee a grasp",
                   "ACT training loss fell in all three runs. The closed-form students use a different objective, so we report their fit and validation errors in physical units.",
                   "Raw updates and per-layout errors in docs/report/assets/act-loss.csv and blockil-errors.csv. VisualIL fit statistics in each checkpoint’s training.json.")
        self.label(155, "ACT   /   Combined training loss, logarithmic vertical axis")
        for i, (label, color, curve) in enumerate(zip(
                ("Entry · keyboard", "Entry · teacher", "Advanced · teacher"), (RUST, TEAL, BLUE), self.data["loss"])):
            x, y = L+i*(S+13)/3, 212
            w, h = (S-26)/3, 122
            self.txt(x, y-21, label, 9.8, BOLD, color)
            for tick in (.2, 1, 5, 20):
                tick_y = y + (math.log10(20/tick)/2)*h
                self.txt(x+18, tick_y+2.6, f"{tick:g}", 7.8, FONT, MUTE, "right")
                self.line(x+23, tick_y, x+w-7, tick_y)
            path = self.c.beginPath()
            for k, value in enumerate(curve):
                px = x+23 + k*(w-30)/19
                py = y+math.log10(20/value)*h/2
                check(.2 <= value <= 20, "Adjust the loss range")
                (path.lineTo if k else path.moveTo)(px, H-py)
            self.c.setStrokeColor(HexColor(color))
            self.c.setLineWidth(1.9)
            self.c.drawPath(path)
            self.txt(x+23, y+h+14, "100", 8.3, FONT, MUTE)
            self.txt(x+w-7, y+h+14, "2,000", 8.3, FONT, MUTE, "right")
            self.txt(x+23, y+h+34, f"{curve[0]:.3f}  to  {curve[-1]:.3f}", 9.4, BOLD, color)
        self.small(384, "Figure 4. Each point averages 100 consecutive optimizer updates. The horizontal axis shows the final update of each window. All three panels use identical scales.", 421)
        self.para(429, "Loss declined fastest in the first 200 updates and continued to fall near the end. The two procedural fits ended near 0.26. Yet the Advanced ACT run timed out on all 20 development starts. The curves measure imitation on sampled windows and cannot test recovery after a tracking error.", 494)
        self.head(508, "Entry   /   Seven-joint mean absolute error in degrees")
        self.table(535, [129,112,136,132], [
            ["BlockIL fit", "Training", "Leave one layout out", "Two fixed dev layouts"],
            *[[name, *[f"{v:.5f}" for v in errors]] for name, errors in zip(("10 demonstrations", "24 demonstrations"), self.data["errors"])]
        ], step=23.5)
        self.para(616, "Adding 14 layouts reduced error on the same two demonstrations. Both tests supplied the recorded images. They measure how well each model imitates a teacher, while an autonomous rollout must also handle the consequences of its own actions.", 674)
        a, b = self.data["fit"], self.data["seven_fit"]
        self.note(687, "Advanced   /   Raised grasp trained on two separate datasets",
                  f"Mean horizontal fit error at closure and release was {a['close_mean_mm']:.3f} and {a['release_mean_mm']:.3f} mm for the 55-demo model, versus {b['close_mean_mm']:.3f} and {b['release_mean_mm']:.3f} mm for the seven-demo rebuild. The training sets and code revisions differ.", 79)

    def grid_panel(self, name, center, top, h, matrix, x_range, y_range, show_x):
        """Keep the verifier's original cells, enlarging labels on the PDF page only."""
        img = ImageReader(str(self.images[name]))
        check(img.getSize() == (770, 605), "Verifier figure dimensions changed")
        # Clip to the plot area of the archived export. Do not interpolate the bin counts.
        if name == "relative.png":
            x0, x1, y0 = 97, 607, 59
        elif name in ("red.png", "green.png"):
            x0, x1, y0 = 84, 606, 59
        else:
            x0, x1, y0 = 84, (605 if name in ("v2-green.png","v2-red.png") else 615), 57
        scale = h/(540-y0)
        w = (x1-x0)*scale
        x = center-w/2+6
        self.c.saveState()
        box = self.c.beginPath()
        box.rect(x, H-top-h, w, h)
        self.c.clipPath(box,stroke=0,fill=0)
        self.c.drawImage(img, x-x0*scale, H-top-(605-y0)*scale, 770*scale, 605*scale)
        self.c.restoreState()
        columns = len(matrix[0])
        check(len(matrix) == 2 and columns in (2,4), "Expected two rows of coverage cells")
        for i, row in enumerate(matrix):
            for j, num in enumerate(row):
                color = WHITE if num == max(map(max, matrix)) or (columns==4 and num >= 16) else "#071E24"
                self.txt(x+(j+.5)*w/columns, top+(1.5-i)*h/2+4, num, 11.5, BOLD, color, "center")
        for i in range(3):
            value = y_range[1] + i*(y_range[0]-y_range[1])/2
            self.txt(x-3, top+h*i/2+2.5, f"{value:.2f}", 7.7, FONT, MUTE, "right")
        if show_x:
            for i in range(columns+1):
                value = x_range[0] + i*(x_range[1]-x_range[0])/columns
                self.txt(x+w*i/columns, top+h+12, f"{value:.2f}", 7.7, FONT, MUTE, "center")

    def entry_coverage(self, coverage):
        self.start("04   /   Experimental results", "Entry level", "Where did the demonstrations start?",
                   "The course defines the public XY ranges. We chose two cell sizes and minimum counts to measure pilot coverage and denser coverage separately.",
                   "Entry evidence in docs/entry-level/blockil/coverage.csv and public50.csv. Course verification figures exported from report_support/coverage/figures.")
        self.para(156, "In local metres the public centers are green (3.45, 0.82), blue (3.33, 0.82) and red (3.39, 0.72), with ±3 cm per axis. We sampled teacher starts within ±4 cm and separated roots by at least 8 cm. We held shape, color and orientation fixed.", 216)
        starts = rows(ENTRY/"coverage.csv")
        for j,(obj,title,cx,cy) in enumerate([("green","Green bridge",3.45,.82),("blue","Blue cylinder",3.33,.82),
                                              ("red","Red prism",3.39,.72)]):
            center = L+30+(j+.5)*(S-30)/3
            self.txt(center+6, 226, title, 10.5, BOLD, INK, "center")
            for i,v in enumerate(("v1","v2")):
                matrix = [[None]*2 for _ in range(2)]
                for r in starts:
                    if (r["grid"],r["dataset"],r["block"]) == ("teacher",v,obj):
                        matrix[int(r["y_index"])][int(r["x_index"])] = int(r["starts"])
                check(sum(map(sum,matrix)) == (10 if i==0 else 24), "Wrong number of training starts")
                self.grid_panel(f"{v}-{obj}.png",center,237+i*104,93,matrix,(cx-.04,cx+.04),(cy-.04,cy+.04),i==1)
        self.txt(L, 289, "10", 11, BOLD, TEAL)
        self.txt(L, 393, "24", 11, BOLD, TEAL)
        self.para(460, "X increases rightward and Y upward, in metres. Green cells have at least two starts. Pink cells fall below two.", 491, size=9.7, font=BOLD, leading=1.25)
        self.small(494, "Figure 5. Top row, 10 demonstrations. Bottom row, 24 after adding 14 starts, five targeting higher red Y.", 513)
        self.table(522, [132,128,125,124], [
            ["Training data", "4 cm cells with 2+", "2 cm cells visited", "2 cm cells with 5+"], *coverage
        ], step=23)
        self.para(629, "We required two visits per quadrant in the ±4 cm teacher region to check repetition. The expansion filled the missing blue and upper red quadrants. In the ±3 cm public region, five visits per fine cell require 45 layouts per object. No set reached that density.", 691)
        self.note(698, "Coverage and public performance", "All three starts must qualify. The 10-demo model passed 24/24 covered and 26/26 uncovered trials on the coarse grid. The fine grid left all 50 uncovered, so it provides no covered comparison.", 71)

    def entry_tests(self, shifts):
        self.start("04   /   Experimental results", "Entry level", "The policy adapted pickups to the image",
                   "Removing measured block positions cost nine successes in twelve matched trials. Moving the box had little effect on the robot’s release position.",
                   "See docs/entry-level/paired-audit/paired.csv and blockil/{paired12,public50,box54}.csv. Timing excludes initialization.")
        self.head(155, "Development   /   What happens if position features are removed?")
        self.para(177, "We froze the 10-demo model after 12 successes at seed 443. After public testing, we reused those layouts to test the 24-demo model and the 10-demo model with zero position inputs.", 222)
        self.table(226, [162,200,147], [
            ["BlockIL training set", "Inputs to the regression", "Three roots inside"],
            ["10 demos", "Measured features", "12 / 12"],
            ["24 demos", "Measured features", "12 / 12"],
            ["10 demos", "All five position terms zero", "3 / 12"],
        ], step=20, left=(0,1))
        self.small(314, "Both full models passed at step 1,522. Zero inputs keep weights and timing fixed but force one path. At seed 42, both ACT fits failed on two layouts. The 10-demo model passed both.", 348)
        self.head(357, "Public scene   /   50 distinct layouts with the frozen 10-demo model")
        pairs = rows(ROOT / "docs/entry-level/paired-audit/paired.csv")
        check(len(pairs) == len({r["scene_sha256"] for r in pairs}) == 8
              and all(r["seed"] == "546281" for r in pairs)
              and {int(r["episode"]) for r in pairs} == set(range(8))
              and all(r[f"success_{n}"] == "1" and r[f"steps_{n}"] == "1522"
                      for n in (10, 24) for r in pairs)
              and [sum(int(r[f"covered_{n}"]) for r in pairs) for n in (10, 24)] == [5, 8],
              "Check the eight new paired starts")
        self.para(377, "On an RTX 4090, all 25 trials per seed (271828, 314159) passed at step 1,522 (25.37 s) using our loader. In eight separate paired starts (seed 546281), coarse coverage rose from 5/8 to 8/8 with more data. Both models passed 8/8 at the same step.", 422, size=9.8)
        for j, name in enumerate(("front", "blue", "green", "drop")):
            w = (S-15)/4
            self.fig(self.images[name+".jpg"], L+j*(w+5), 427, w, w*.75)
        self.small(527, "The 10-demo student in a separate fixed-box diagnostic. From left to right, step 34 and the release commands for blue, green and red at steps 469, 993 and 1,517.", 563)
        self.head(568, "Box shifts   /   Six reused layouts and nine positions each")
        self.table(590, [125,111,125,148], [
            ["Shift magnitude", "Inside at end", "Open and stable", "Median release shift"], *shifts
        ], step=19.2)
        self.para(679, "We shifted one axis at a time and continued to step 1,615. Stability required an open command, both fingers at least 39 mm open and all roots within 2 mm of their final positions for the last 30 steps. The red prism drifted twice on the same layout.", 728, size=9.7)
        self.para(735, "The gripper moved only 0.229 mm at release for 6 cm shifts, a median over 72 releases. The box tolerated the offsets with little evidence of tracking.", 771, size=9.55, color=TEAL, font=BOLD)

    def advanced_coverage(self):
        self.start("04   /   Experimental results", "Advanced level", "The demonstrations all put the roof on one side",
                   "A grid for each part can miss how the pair is arranged. We extended the course verifier to count the roof’s position relative to the bridge.",
                   "See docs/advanced-level/specs/{object_pose,relative_pose}.ttl, house-coverage.md and house-coverage-refit.md. Errors from evidence/coverage-refit.csv.")
        self.para(155, "We built separate RDF stores for 55 and seven upright demonstrations. Each uses the first stored root positions. The relative axis measures red minus green in local metres. We check rollout starts after warmup against the same grids.", 213)
        table = [["Grid", "Range in metres, X by Y", "Min. / cell", "55 demos", "7 demos"]]
        check(self.data["parquet7"] == PIN_SEVEN_TRAIN, "Unexpected seven-demo input")
        for i,(name,title) in enumerate((("green","Green bridge"),("red","Red roof"),("relative","Roof - bridge"))):
            center = L+(i+.5)*S/3
            self.txt(center+6, 221, title, 10.5, BOLD, INK, "center")
            matrix = self.data["coverage"][i]
            threshold = (4,4,6)[i]
            row = [title, "3.22–3.50 by 0.78–0.94" if i < 2 else "-0.24–0.24 by -0.16–0.16", str(threshold)]
            for grid, n, expected in ((matrix,55,4), (self.data["coverage7"][i],7,0)):
                values = [v for band in grid for v in band]
                met = sum(v >= threshold for v in values)
                check([len(band) for band in grid] == [4,4] and min(values) >= 0
                      and sum(values) == n and met == expected, "Unexpected upright heatmap")
                row.append(f"{met} / 8")
            table.append(row)
            self.grid_panel(name+".png", center, 232, 115, matrix, (-.24,.24) if i==2 else (3.22,3.50),
                            (-.16,.16) if i==2 else (.78,.94), True)
        self.para(371, "X increases rightward and Y upward, in metres. Green means at least four starts per object cell or six per relative cell. Pink marks a shortfall.", 400, size=9.7, font=BOLD, leading=1.25)
        self.small(404, "Figure 6. The roof began to the right of the bridge in all 55 demonstrations (positive relative X).", 421)
        self.table(425, [113,158,78,80,80], table, left=(0,1), step=23)
        self.para(531, "We required four starts per object cell and six for relative position, where both parts vary. A balanced set of 55 can meet both targets. With seven demos no cell qualified, yet the model passed 20/20 development trials. Coverage alone cannot predict success.", 596)
        m = self.data["subsets"]
        check(len(set(m["A"])) == len(set(m["B"])) == 44 and len(set(m["A"]) & set(m["B"])) == 38
              and [v[6] for v in m["relative_counts"]] == [0, 6] and
              [sum(k>=6 for k in v) for v in m["relative_counts"]] == [3,4], "Controlled subset mismatch")
        path = EV / "coverage-refit.csv"
        check(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              == "1be49ed5be07645986db84277379d33f40b1ec5c32ccfb8e0354491f8f039b10",
              "Review paired refit results")
        omitted = [r for r in rows(path) if r["split"] == "omitted5"]
        check(len(omitted) == 5 and all(r["relative_cell"] == "6" for r in omitted)
              and {int(r["episode"]) for r in omitted} == set(range(55)) - set(m["A"]) - set(m["B"]),
              "Refit evaluation overlaps training")
        def errors(group):
            return "/".join(f"{st.mean(float(r[group+'_'+event+'_mm']) for r in omitted):.3f}"
                            for event in ("close", "release"))
        self.para(598, "Two 44-demo fits shared 38 starts and matched every single-object cell count. "
                  "Swapping six demos filled a near-right gap (0 to 6), raising relative coverage from 3/8 to 4/8. "
                  f"On five starts excluded from both fits, mean close/release XY errors went from {errors('empty')} "
                  f"to {errors('filled')} mm. This small offline test found no reliable gain.", 668, size=9.9)
        self.note(674, "What would close the training gap?", "The four empty relative cells need at least 24 additional demonstrations. Even a covered cell can fail. In the cloud, quintic descent passed 3/4 covered and 16/16 uncovered starts. The covered failure exceeded the roof speed limit.", 86)


    def upright(self, development, held):
        self.start("04   /   Experimental results", "Advanced level", "Upright assembly with a frozen model",
                   "Development trials led us to select the 55-demo raised grasp. The separate 30-case evaluation uses that one model and the original rule on page 2.",
                   "Development in development.csv, approach-contact.csv and release-summary.csv. Held-out audit in house_heldout_results.py and store.py compare.")
        self.label(154, "Development   /   Same 20 cases per row")
        self.table(175, [58,124,68,66,96,97], [
            ["Machine", "Policy", "Success", "Time (s)", "Jerk (rad/s²)", "Center (mm)"],
            *[[host, POLICY_NAMES[model], *metrics] for host, model, *metrics in development]
        ], step=19, left=(0,1), size=9.0, bold=(5,7))
        self.small(336, "Local RTX 5070 Ti Laptop and cloud RTX 4090. Medians use successes. Jerk sums seven-joint third-difference norms divided by the square root of seven and the squared time step. The IK baseline and smoothed path each passed 20/20 in the cloud. The seven-demo rebuild also passed 20/20.", 386)
        self.para(390, "Raising the grasp by 5 mm reduced pre-close fingertip contact with the table from 15/20 to 0/20 in separate cloud approach replays. The tradeoff appeared at release. From steps 640 to 646, cases with a gap in both finger force and support rose from 3/20 to 15/20 locally.", 455)
        self.label(471, "Frozen evaluation   /   Team held-out split", color=BLUE)
        if held:
            a, details = held
            def rate(value):
                return f"{value['succeeded']} / {value['total']}" if value["total"] else "None sampled"
            def category(key):
                group = [r for r in details if r["category"] == key]
                return f"{sum(r['succeeded'] in ('True','1') for r in group)} / {len(group)}"
            self.table(493, [145, 135, 124, 105], [
                ["Start stratum", "Original score", "Measured grid", "Original score"],
                *[[title, category(k), label, rate(a["coverage"][c])] for title, k, label, c in [
                    ("Right", "in_dist_right", "Both axes", "both"),
                    ("Left", "gap_closure_left", "Outside either", "outside"),
                    ("Diagonal", "diagonal_combo", "Absolute XY", "object_pose"),
                    ("Beyond bounds", "out_of_bounds", "Relative XY", "relative_pose")]]
            ], step=21, left=(0,2), size=9.2)
            self.small(605, "We balanced left and right to test transfer, then varied the diagonal and range to probe extrapolation. The last two grid rows overlap. Coverage uses measured roots. No test start was within 10 mm of a training layout on both objects.", 646)
            elapsed = f"{a['median_completion_time_s']:.3f} s" if a["succeeded"] else "unavailable"
            slow = sum(max(float(r[f"{part}_speed_peak_mm_s"]) for part in ("red", "green")) < 10
                       for r in details)
            self.note(653, f"Original score   /   {a['succeeded']} of 30",
                      f"Median success time was {elapsed}. The score and support audit agreed on {a['verified_physical_end']}/30 passes. We checked {a['rgb_frames']:,} frames and matched commands in {a['commands_identical_cases']}/30 runs. Only {slow}/30 recorded final windows would clear a stricter 10 mm/s speed limit. We did not rerun with that rule.", 90)
        else:
            self.note(496, "Awaiting the complete independent run", "The split contains nine right, nine left, six diagonal and six beyond-bounds starts. A full run, matched episode manifest, physical audit and both coverage comparisons are required before reporting any held-out score.", 92, True)
            self.para(611, "We exclude an interrupted earlier run from the result. The replacement starts at the first case. Development numbers above use their own 20 layouts. They cannot substitute for this evaluation.", 690)
        self.small(751, "This is a team evaluation of one frozen policy. The evaluator marks it ineligible for ranking.", 775)

    def yaw(self, grid):
        self.start("04   /   Experimental results", "Advanced level", "Can the robot turn the roof to match the bridge?",
                   "The upright model learned position corrections from right-side starts. A geometric planner adds wrist rotation from the initial image when both objects turn.",
                   "Evidence in xy-yaw-d-coverage.csv, xy-yaw-gap-selection.csv and xy-yaw-gap-results.csv. The 48 initial cases use seeds 9317 to 9320. See house-xy-yaw-coverage.md for definitions.")
        self.para(156, "We use geometric centers here. A half-turn leaves the long axis unchanged, so the signed turn lies in [-90°, 90°). We split it into six 30° intervals. This diagnostic uses different positions and grid edges from the root-based training check on page 9.", 219)
        self.table(232, [169,108,232], [
            ["Pose source", "Original score", "Role in the test"],
            ["Front RGB", "47 / 48", "Main estimate, 20/20 on left starts"],
            ["Visible contour", "43 / 48", "Alternative image estimate"],
            ["Simulator pose", "44 / 48", "Diagnostic reference only"],
        ], left=(0,2), step=21.5)
        self.para(332, "Each object pair appears once per method. Pose changes affect the plan and physical contact. These trials cannot establish that image estimates are more accurate than simulator measurements.", 385)
        self.label(389, "Figure 7   /   Observed starts by relative position and turn")
        x0, y0, dx, dy = L, 435, 37, 22
        original, failures = grid
        map_x = x0+91
        for j in range(6):
            self.txt(map_x+(j+.5)*dx, y0-9, f"{j*30-90}°", 8.4, BOLD, MUTE, "center")
        self.txt(x0, y0-9, "X band    Y sign", 8.2, BOLD, MUTE)
        for i in range(8):
            self.txt(x0+1, y0+i*dy+15, ("-280 to -140", "-140 to 0", "0 to 140", "140 to 280")[i%4], 8.45)
            self.txt(x0+75, y0+i*dy+15, "-" if i<4 else "+", 9.1, BOLD)
            for j in range(6):
                v = original[i,j]
                fill = BLUE if v else RUST if (i,j) in failures else WASH
                self.rect(map_x+j*dx, y0+i*dy, dx-2, dy-2, fill)
                txt = str(v) if v else "T" if (i,j) in failures else "+"
                self.txt(map_x+(j+.5)*dx-1, y0+i*dy+14, txt, 9.5, BOLD,
                         WHITE if fill != WASH else TEAL, "center")
        x = L+332
        self.para(427, "Blue counts show the 48 initial RGB tests. Although every turn interval had eight examples, only 27 of the 48 joint cells had any observations.", 531, x, S-332, 9.6)
        self.para(537, "We ran one new case in each empty cell. Green + marks a pass. T marks the single timeout among the 21 additions.", 621, x, S-332, 9.6)
        self.small(630, "Bands use red minus green in mm. Negative Y runs from -160 to 0, the upper band from 0 to 160. Headings give the lower edge of each turn interval. The blue counts include the first test’s single timeout.", 674)
        self.note(684, "Targeted follow-up   /   20 of 21", "The timeout required a turn of only 4.70°. Both fingers held for 420 steps. In the final 30 steps, roof speed reached at least 15 mm/s on 15 steps. We kept the timeout. One visit per added cell cannot establish reliability.", 84)

    def side(self, historical):
        self.start("04   /   Experimental results", "Advanced level", "Righting the roof before grasping it",
                   "A roof resting on a triangular end cannot use the upright pickup directly. We give the robot up to 440 of its 1,200 steps to right the roof and decide whether to proceed.",
                   "Earlier development results in recovery-9318.csv, recovery-9321.csv, recovery-9322.csv and recovery-9323.csv. Images e-side, e-turn, e-upright and e-stack. See house-side-recovery.md.")
        for j, (im, txt) in enumerate([("side", "1    Side start"), ("turn", "2    Push"), ("upright", "3    Check pose"), ("stack", "4    Assemble")]):
            w = (S-15)/4
            x = L+j*(w+5)
            self.fig(EV/f"e-{im}.png", x, 160, w, w*.75)
            self.txt(x, 270, txt, 8.8, BOLD, INK)
        self.small(284, "Figure 8. The second image shows the wrist view at step 240. The front camera shows the start, the check at step 440 and the final stack. A frame alone cannot establish contact support.", 320)
        self.para(329, "Each of four seeds supplies 12 families with two opposite side starts per family. The bridge stays upright. An early rejection remains a failure. If the bridge obstructs the push, the recovery controller can first move the roof away and observe it again. A new grasp search and release correction follow.", 402)
        self.label(410, "Historical development comparison   /   96 attempts in each row")
        self.table(432, [156,88,83,90,92], [
            ["Configuration", "Upright", "Placed", "Original", "Speed only"], *historical
        ], step=23)
        self.small(511, "Placed requires final seating, two loaded layers and zero contact between robot and parts. Speed only counts placements rejected on linear speed. The original score remains unchanged.", 551)
        self.head(560, "Which failures did the controller recover?")
        self.para(581, "The later system gained 11 placements and lost one. Five roofs still failed to turn and two grasp plans were rejected. Only 61 of 96 pairs shared identical initial state hashes. In 27 pairs, physical state and commands also agreed through step 174. None had identical initial image pixels.", 653)
        self.note(668, "Why repeat the comparison?", "The 89/96 result belongs to a historical controller. We ran complete batches again with pinned code and model files to compare subsequent changes. We keep earlier successes and later trials in separate tables.", 89)


    def comparison(self, clouds):
        self.start("04   /   Experimental results", "Advanced level", "Four controllers for side-lying roofs",
                   "All variants target the same 96 case IDs on GlowsAI. Physical states can differ after reset. We count a seed only after all 24 trials pass audit.",
                   "Sources in advanced55 and advanced7 case and command tables, audited using compare_55.py. Targeted probes in edge-physics-pt22.csv. Each seed uses a fresh process per variant.")
        self.para(153, "The baseline pushes the roof upright. Deeper reach widens the ridge search and allows 4 mm more descent, unused in all 96 seven-demo trials. Slip tracking retries grasps at the original height and corrects the push from images. Adaptive pad shift adds a sideways pad motion if the turn stalls.", 221)
        table = [["Fit", "Controller", "Audited", "Placed", "Original", "Speed only", "Table", "Time (s)"]]
        notes = []
        for count, data in clouds.items():
            arms = data["arms"] if data else {}
            for key in ARMS:
                arm = arms.get(key)
                n = arm["n"] if arm else 0
                if n:
                    duration = arm["median_success_s"]
                    vals = [f"{n}/96", f"{arm['placed']}/{n}", f"{arm['stacked']}/{n}",
                            str(arm["speed_only"]), str(arm["table_contact"]),
                            f"{duration:.2f}" if duration is not None else "-"]
                else:
                    vals = ["Pending", "-", "-", "-", "-", "-"]
                table.append([str(count), CONTROL_NAMES[key], *vals])
            if data and data["all_arms"]["complete"]:
                pair = data["pairs"]["G2-G4"]
                g = pair["stacked"]
                m = pair["matching_236"]
                gains = len(g["gained"])
                images = m["same_front236"] or "none"
                notes.append(f"{count} demos. Adaptive pad shift gained {gains} "
                             f"and lost {len(g['lost'])} vs slip tracking. The pad moved in {arms['G4']['pad_slide']}/96. "
                             f"Starts matched in {pair['same_start']}/96. Commands and states matched "
                             f"through step 236 in {m['n']}/96. "
                             + (f"Of those, {images} had identical front images." if m['n'] else ""))
            else:
                detail = []
                for key in ARMS:
                    if key in arms and arms[key]["n"]:
                        seeds = [str(x) for x in SEEDS if x not in arms[key]["missing_seeds"]]
                        detail.append(f"{CONTROL_NAMES[key]} ({', '.join(seeds)})")
                notes.append(f"{count} demos. " + ("Audited seed batches include " + ", ".join(detail) + "."
                             if detail else "Awaiting verified batches."))
        self.table(229, [36,107,57,57,62,68,50,72], table, step=21, left=(0,1), size=8.9)
        caution = ("Partial rows cover different seeds and cannot be compared directly." if
                   not all(d and d.get("all_arms", {}).get("complete") for d in clouds.values()) else
                   "All four versions reused the same development layouts. See page 14 for new starts. "
                   f"With 55 demos, deeper reach passed once despite one step of table contact ({clouds[55]['table_peak']:.2f} N).")
        self.small(427, "Fit counts demonstrations. Table counts trials with robot–table contact force. Time is the median for original successes. " + caution, 471)
        for i, line in enumerate(notes):
            self.para(478+i*34, line, 509+i*34, size=9.65, leading=1.3)
        self.head(551, "Did shifting the pad rescue a stalled turn?")
        if all(d and d["turn58"] for d in clouds.values()):
            angle = float(clouds[7]["turn58"]["red_tilt236_delta_deg"])
            detail = ("In one stalled-turn case, slip tracking failed and adaptive pad shift passed with both fits. With 55 demos the pad moved and commands "
                      "first differed at step 237. With seven demos, the first command differed by less than one "
                      f"microradian. Roof tilt differed by {angle:.2f}° at step 236. The pad never shifted. "
                      "We cannot attribute both gains to pad motion.")
        else:
            detail = ("In separate probes, the first command change came at step 237. Wrist rotation alone "
                      "left the roof on its side. A pad shift carried it upright without increasing the measured "
                      "peak pad force. These probes are excluded from the table above.")
        self.para(576, detail, 633, size=10.0)
        lines = [["Separate 55-demo probe", "Peak turn", "Peak pad force", "Outcome"]]
        for label, (first, turn, force, status) in zip(("Reseat finger", "Rotate wrist", "Shift finger pad"), self.data["pad"]):
            lines.append([label, f"{float(turn):.2f}°", f"{float(force):.3f} N",
                          "Stacked" if status=="sustained_stack" else "No handoff"])
        self.table(644, [154,92,116,147], lines, step=21.5)
        self.small(741, "The pad-shift controller passed all three targeted checks. We selected them after earlier failures and excluded them from the main counts. They cannot establish a new success rate.", 775)

    def discussion(self, held):
        self.start("05   /   Discussion", "Entry + Advanced", "What the experiments establish",
                   "The strongest evidence comes from changing a single observation or inspecting the physical trajectory. High success alone leaves several explanations open.",
                   "See house-side-transfer.md, house-visual-bridge.md, diag-wg18.json and g2-platform-pairs.csv. Reproduction details in docs/report and the Advanced checklist.")
        self.head(151, "The goal needs its own visual cue")
        shift = opening_shift(self.data["bridge_v2"])
        self.para(173, f"Entry tolerated box motion without tracking it. With the smoothed VisualIL path, moving the bridge 55 mm shifted the opening point by a median {shift:.2f} mm along that direction. All four original and four shifted layouts passed. Using the original bridge feature on shifted scenes gave 0/4.", 219, size=9.8)
        new = self.data["transfer"]
        old = self.data["dev55"]
        self.head(225, "The development gain did not carry over" if new and old else
                  "Does the controller transfer to new side starts?")
        protocol = ("On one L40S with the 55-demo fit, we tested both roof tip directions "
                    "in 24 new layouts from seeds 9324 and 9325. ")
        if new:
            if old:
                check(old["G4"]["stacked"] > old["A"]["stacked"], "Review development comparison")
                protocol = (f"The baseline push and adaptive pad shift scored {old['A']['stacked']}/96 "
                            f"and {old['G4']['stacked']}/96 in development. " + protocol)
            self.para(246, protocol + "Each met the original and placement criteria on the same 40/48. "
                      "Commands matched on 43/48, including all eight failures. The pad never shifted.",
                      302, size=9.75)
            if (offset := new["span_error"]) is not None:
                self.para(304, "Each version rejected two push plans and timed out before pushing in four cases. "
                          "One push failed to right the roof. One roof remained supported but sat "
                          f"{offset:.2f} mm off center, beyond the 15 mm limit. In two passes per version, "
                          "a finger briefly touched the bridge.", 348, size=9.7)
        else:
            self.para(246, "Seeds 9324 and 9325 supply 24 new layouts, each with two tip directions. "
                      "We withhold results until all four batches pass the paired audit.", 320, size=9.8)
        self.head(352, "Why check individual trials?")
        systems = ("With 55 demos, slip tracking scored 90/96 on both Windows and Linux. Six outcomes differed, "
                   "three each way. Support held for 30 steps in 96/96 and 95/96, respectively."
                   if self.data["systems"] else
                   "A separate Windows slip-tracking batch passed 24/24 at seed 9322. It cannot replace a cloud run.")
        self.para(373, "Two Windows trials passed the original rule, but one failed hand clearance. "
                  "Only one individual trace cleared audit, so we excluded the batch. " + systems, 416, size=9.7)
        if held:
            self.para(420, self.repeat_note(held[0]), 492, size=9.8)
        else:
            self.para(420, "An earlier upright run stopped after 18 cases. The replacement reruns all 30 from the beginning. We keep earlier evidence for repeatability checks and exclude it from the reported score.", 490, size=9.8)
        self.head(501, "Reproduction checklist")
        self.para(524, "Entry. Fit BlockIL on ten layouts. Use our adapter, the course stop rule and 25 parallel environments per seed at 271828 and 314159. The manual baseline uses a compound bridge, while procedural and public runs use the original collider.", 577, size=9.7)
        self.para(583, "Advanced. Fit VisualIL with a raised grasp on 55 and seven demos separately. Only the 55-demo fit enters the upright held-out evaluation. Use seed 20261229 for 20 development and 30 held-out cases. Start joint 2 at -34°, hold open for five unscored steps and redraw once with FXAA. Use 60 Hz control and physics with two 30 Hz cameras.", 649, size=9.6)
        self.note(660, "Limits of the comparison", "Development seeds were 9318, 9321, 9322 and 9323. Data and code both changed across fits. The transfer test varied several controls together. On hardware, camera drift can shift color masks and friction changes can spoil a push. Check calibration and slip before closing, then verify support with force sensing before withdrawal.", 105)

    def repeat_note(self, audit):
        raw = self.args.heldout / "overlap18.json"
        pair = read(raw if raw.exists() else self.args.heldout / "heldout-v4-overlap.json")
        check(pair["new_sha256"] == audit["summary_sha256"] and pair["prior_cases"] == 18 and
              pair["prior_succeeded"] == 17 and pair["updated_overlap_succeeded"] == 18 and
              pair["counts"]["start_match"] == 18 and pair["counts"]["front_exact"] == 0 and
              pair["split_distances"]["heldout_to_train"]["within_10mm"] == 0,
              "Repeated cases differ from the held-out run")
        changed, = [r for r in pair["rows"] if not r["status_equal"]]
        check(changed["episode"] == 13 and changed["prior"]["support_steps"] == 30 and
              changed["prior"]["red_speed_violations"] == 10 and changed["new"]["steps"] == 738,
              "Unexpected discrepancy on the interrupted run")
        return ("An interrupted upright run passed 17/18. The full rerun passed those same 18. All starting state "
                "hashes matched, but every first RGB frame differed. In the earlier timeout the roof had support yet "
                "exceeded the speed threshold in 10 of 30 final steps. It passed at step 738 in the rerun. "
                "Only the complete rerun enters the score.")

    def endmatter(self):
        self.start("06   /   Work distribution", "Entry + Advanced", "Team contributions and project resources",
                   "The team shared experiment design and review. The responsibilities below cover both the course collection task and the custom assembly task.",
                   "Course Project, Robot Learning from Evaluation Feedback, Fall 2026, sections 2, 5 and 6.4. Software references in the linked repository.")
        col = [128, 294, S-422]
        top = 153
        self.rect(L, top, S, 22, INK)
        for x, title in [(L+8, "Contributor"), (L+col[0]+5, "Responsibilities"), (L+422+8, "Share")]:
            self.txt(x, top+15, title, 8.8, BOLD, WHITE)
        for i, default in enumerate(ROLES):
            tasks = self.people[i][2] if self.people else default
            y = top+22+i*52
            self.rect(L, y, S, 52, PALE if not i else WHITE)
            self.line(L, y+52, R, y+52)
            self.para(y+9, tasks, y+48, L+col[0]+5, col[1]-18, 9.1, leading=1.3)
            if self.people:
                name, percentage, _ = self.people[i]
                font = "Names" if not name.isascii() else FONT
                check(all(ord(ch) in pdfmetrics.getFont(font).face.charToGlyph for ch in name), "Unsupported name glyph")
                size = min(10.0, 115/M(name, font, 1))
                check(size >= 7.5, "Member name too long for the report")
                self.txt(L+8, y+30, name, size, font)
                self.txt(L+430, y+30, percentage, 10, BOLD, INK, limit=S-437)
            elif self.args.school:
                for key, x, width in [("name", L+6, 113), ("percent", L+428, S-448)]:
                    self.c.acroForm.textfield(
                        name=f"member_{i+1}_{key}", tooltip=f"Contributor {i+1} {key}",
                        x=x, y=H-y-37, width=width, height=22, value="", maxlen=38 if key=="name" else 6,
                        fontName="Helvetica", fontSize=9.5, textColor=HexColor(INK),
                        fillColor=HexColor(WHITE), borderColor=HexColor(TEAL), borderWidth=.6, forceBorder=True)
                self.txt(R-18, y+30, "%", 9)
            else:
                self.txt(L+8, y+30, f"Member {i+1}", 9.4, BOLD, INK)
                self.txt(L+430, y+30, "Withheld", 9.1, FONT, MUTE)
        instruction = ("The two contributions sum to 100%." if self.people else
                       "Enter both names and shares before submitting. The two contributions must sum to 100%."
                       if self.args.school else "This team copy omits names and individual contribution percentages.")
        self.small(290, instruction, 321)
        self.line(L, 326, R, 326)
        self.label(340, "07   /   Resources")
        self.head(361, "Datasets, selected checkpoints and source code")
        data = [["Level", "Resource link", "Count or SHA-256 prefix", "Access"]]
        for key, level, label, desc in RESOURCE_ROWS:
            url = self.resources.get(key)
            status = "Restricted" if url else "Pending"
            data.append([level, label if not url else "", desc, status])
        start = 389
        step = 20.5
        self.table(start, [86,163,158,S-407], data, step=step, size=8.85, left=(0,1,2,3))
        for i, (key, _, label, _) in enumerate(RESOURCE_ROWS):
            if url := self.resources.get(key):
                y = start+(i+1.5)*step+3
                x = L+93
                width = M(label, BOLD, 8.75)
                self.txt(x, y, label, 8.75, BOLD, TEAL, limit=151)
                self.line(x, y+1.5, x+width, y+1.5, TEAL, .5)
                self.c.linkURL(url, (x, H-y-3, x+width, H-y+11), relative=0, thickness=0)
        self.para(604, "Section 6.4 calls for publicly accessible links. Our GitHub and Hugging Face resources are private and require authorization. The team handles instructor and TA access separately. The links in this report do not grant access.", 661, size=9.75)
        self.head(677, "Sources and disclosure")
        self.para(700, "We used the TAICA course specification and verifier, LeRobot 0.4.4 ACT, and our own simulation logs. AI assistants helped implement software, coordinate experiments, inspect traces and prepare the report. All scores refer to the recorded experiments described here.", 767, size=9.65)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--public", action="store_true", help="Anonymous team PDF (default)")
    mode.add_argument("--school", action="store_true", help="School-only PDF in local outputs")
    p.add_argument("--fillable", action="store_true",
                   help="With --school --final only, leave the names and shares for manual completion")
    p.add_argument("--details", type=Path, help="Local members JSON or - for stdin")
    p.add_argument("--resources", type=Path, default=REPORT/"resources.json" if (REPORT/"resources.json").is_file() else None)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--final", action="store_true")
    asset = p.add_mutually_exclusive_group()
    asset.add_argument("--export-assets", type=Path)
    asset.add_argument("--assets", type=Path)
    p.add_argument("--entry-root", type=Path, default=ROOT.parent / "deadline")
    p.add_argument("--blockil-errors", type=Path, default=REPORT/"assets/blockil-errors.csv",
                   help="Per-layout data from scripts/blockil/report_errors.py for --export-assets")
    p.add_argument("--house-root", type=Path, default=ROOT.parent / "advanced-house-assembly")
    p.add_argument("--seven-model", type=Path, default=OUT / "grasp-review/team82/vision/v4")
    p.add_argument("--seven-verify", type=Path, default=OUT / "report/review/coverage7/verify.json",
                   help="Two-axis verifier output for the separate seven-episode training set, for --export-assets")
    p.add_argument("--subsets", type=Path, default=ROOT.parent / "Advanced-House-Assembly-review")
    p.add_argument("--recordings", type=Path, default=OUT / "report/review/recording")
    p.add_argument("--heldout", type=Path, default=EV if (EV/"heldout-v4-summary.json").exists() else OUT/"heldout-v4-audit")
    p.add_argument("--raw-heldout", type=Path)
    for n in (55, 7):
        base = EV if (EV/f"advanced{n}-summary.json").is_file() else OUT/f"grasp-review/advanced{n}"
        p.add_argument(f"--cloud{n}", type=Path, default=base)
    args = p.parse_args()
    check(not args.fillable or (args.school and args.final and not args.details),
          "Use --fillable only with --school --final and no --details")
    check(not args.details or args.school, "Use --school for a personalized copy")
    if args.school:
        target = args.out.resolve()
        check(not target.is_relative_to(ROOT) or target.is_relative_to((ROOT/"outputs").resolve()),
              "Keep school copies outside the checkout or in local outputs/")
    check(args.out.suffix.lower() == ".pdf" and not args.out.exists(), "Choose a new PDF filename")
    check(all(x.exists() for x in (EV, ENTRY)), "Run from a project checkout")
    people = members(args.details)
    resources = links(args.resources)
    clouds = {55: cloud_results(args.cloud55, 55), 7: cloud_results(args.cloud7, 7)}
    held = upright_results(args.heldout, args.raw_heldout)
    if args.final:
        check(held and all(data and data.get("all_arms", {}).get("complete") is True
                           and data["turn58"] for data in clouds.values()),
              "Final report requires complete independent and cloud audits")
        check(all(key in resources for key, *_ in RESOURCE_ROWS), "Final report requires direct resource links")
        check(not args.school or people or args.fillable, "Complete the local contribution details")
    coverage, shifts = entry_results()
    development, yaw, historical = dev_results(), yaw_results(), recovery_results()
    data, images = assets(args)
    data["systems"] = clouds[55] and clouds[55]["systems"]
    data["dev55"] = clouds[55]["arms"] if clouds[55] and clouds[55]["all_arms"]["complete"] else None
    check(data["pad"] == pad_probe(EV), "The archived pad probe and report figures differ")
    data["transfer"] = transfer_results(EV)
    if args.final:
        check(data["transfer"] and data["transfer"]["span_error"] is not None,
              "Final report requires complete transfer evidence and diagnostics")
    if held:
        check(held[0]["verify_sha256"] == data["verify_sha256"], "Training grids and held-out coverage disagree")
    buffer = BytesIO()
    pdf = Pages(buffer, args, data, images, people, resources)
    pdf.task(held)
    pdf.rules()
    pdf.collection()
    pdf.entry_training()
    pdf.advanced_training()
    pdf.curves()
    pdf.entry_coverage(coverage)
    pdf.entry_tests(shifts)
    pdf.advanced_coverage()
    pdf.upright(development, held)
    pdf.yaw(yaw)
    pdf.side(historical)
    pdf.comparison(clouds)
    pdf.discussion(held)
    pdf.endmatter()
    pdf.finish()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("xb") as stream:
        stream.write(buffer.getvalue())
    print("Built 15 pages.", "Held-out audit included:", bool(held))
    print("Cloud audited trials:", {n: {k:v["n"] for k, v in d["arms"].items()} if d else None
                                    for n, d in clouds.items()})
    print("Text fit adjustments (page, y, font size):", pdf.fitted)
    print("PDF SHA-256:", digest(args.out))


if __name__ == "__main__":
    main()
