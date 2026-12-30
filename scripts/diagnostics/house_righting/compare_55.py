"""Aggregate four development E launches for exactly one pinned v4 checkpoint.

Run as python -m scripts.diagnostics.house_righting.compare_55. First run
scripts/analysis/house_grasp_pairs.py on the original checkouts (A vs B,
A vs G2, A vs G4). This pass rechecks the paired audit files against local physics,
RGB hashes and trial manifests. --from-cases reproduces descriptive statistics
from the exported CSV only. It does not re-audit private trajectories.
Complete four-arm raw runs also export G2/G4 command differences.
Pass --demos 7 for PR #82. The default is the historical 55-demo checkpoint.
These are distinct policies and datasets, not a controlled data-size ablation.

The score is the original sustained_stack. Placement additionally describes
the final geometry, two loaded layers and robot clearance, without the speed
gates. Time is simulation time, excluding the five unscored warmup ticks.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from itertools import combinations
from pathlib import Path
from statistics import median

import numpy as np

from scripts.analysis.house_grasp_pairs import CHANGED, IDS, SEEDS, TRACK_FLAGS, TRACK_SOURCES, require
from . import audit, completion, gate_compare, strict_contacts, verify_saved

MODEL = {55: audit.yaw.FROZEN[4][0], 7: "8437a65b151e9adfd69d22da01d4994c4d0d5e87a1602eb85c7c054f07c528fc"}
ARMS = {"A": "a", "B": "b", "G2": "h", "G4": "t"}
# SHA-256 of the compact, sorted source_sha256 map from each cloud build.
# G1, G2 and G4 share rollout.py. This pins side_reposition.py and ridge_track.py too.
BUILDS = {55: {
    "A": "f4aef6fa4a112c251653b6f774c0576ecc4f96661651ef543142a6473a5bf960",
    "B": "c6884ba41101c3ec6e4d4765caee93e41ed9897cb41440dc02c6ebbfdefc74fe",
    "G2": "065dd6821a3a5f01309614d950ae098de57dd3b9d68d78df63eb4bbf4e88e1ad",
    "G4": "f27201852144b59886e35353f4a3f2df7f7e9eae7193be1b0f6379e2c2835efc",
}, 7: {
    # Same source maps, replacing only the checkpoint file's SHA-256.
    "A": "872828d0f590f10c54150f9dadbec575949be65bbf724d5e650b0f3208c0ddfa",
    "B": "762ac25e92e1440855519aca81b3b1c88dddd667cfcb73ea6bd4f96ebc7c2127",
    "G2": "5f740a0de709822b829d63d55e2c2b9f95df64ae36f8067c6dd12409f427b534",
    "G4": "069a4243de886b7fbbc7390c60695dd73657c917cded803a0f2680e642956bd1",
}}
MATCH = ("start", "prefix_command", "prefix_state", "front440")
COUNTS = ("stacked", "placed", "speed_only", "righted_at_440", "executed", "table_contact")
DIGEST = audit.yaw.replay.digest


def episode(folder, seed, row):
    """Independent end-state, force and chronological prefix checks."""
    scene = audit.load(folder/"reset.json")
    require(row == audit.load(folder/"summary.json") and
            DIGEST(folder/"reset.json") == row["reset_sha256"] and
            DIGEST(folder/"trace.npz") == row["trace_sha256"], "changed episode")
    with np.load(folder/"trace.npz", allow_pickle=False) as archive:
        t = dict(archive)
    audit.start(scene, row, t, row["index"], "vision", pilot_seed=seed)
    audit.check_samples(t, row, scene)
    audit.righted(row, t)
    _, images = verify_saved._frames(folder, row, scene, t)
    result = completion.measure(t, stacked=row["stacked"])
    contact = strict_contacts.classify(row, t)
    table_ticks = contact["prefix_table_ticks"] + (contact["v4_table_ticks"] or 0)
    peak = max(contact["prefix_table_N"], contact["v4_table_N"] or 0.)
    prefix = hashlib.sha256()
    before = hashlib.sha256(t["action"][:236].tobytes())
    for channel in gate_compare.CHANNELS:
        a = t[channel][:441]
        a = np.where(a == 0, 0, a)
        prefix.update(a.tobytes())
        before.update(a[:237].tobytes())
    slide = row.get("early_lift", {}).get("reason") == "pad_slide"
    return dict(case=f"{seed}-{row['index']}", family_seed=row["seed"],
                steps=row["steps"], termination=row["termination"],
                stacked=int(row["stacked"]), placed=result["placed"], speed_only=result["speed_only"],
                red_over_ticks=result["red_over_ticks"], green_over_ticks=result["green_over_ticks"],
                righted_at_440=int(row["righting"]["passed"]), executed=int(row["executed_followup"]),
                pad_slide=int(slide), pre236=before.hexdigest(), front236=row["frame_sha256"]["step0236-front"],
                table_contact=int(table_ticks > 0), table_ticks=table_ticks, table_peak_N=peak,
                zero_force_table_ticks=contact["prefix_zero_force_table_ticks"] +
                                      (contact["v4_zero_force_table_ticks"] or 0),
                verified_images=images, trace_sha256=row["trace_sha256"],
                start=row["initial_state_sha256"], prefix_command=row["command_sha256"],
                prefix_state=prefix.hexdigest(), front440=row["frame_sha256"]["step0440-front"])


def directory(arm, seed, demos):
    return ("v" if demos == 55 else "w") + ARMS[arm] + str(seed % 100)


def launch(root, arm, seed, expected, demos=55):
    trial, report = (audit.load(root/f"{name}.json") for name in ("trial", "summary"))
    require(root.name == directory(arm, seed, demos) and trial["seed"] == report["seed"] == seed,
            "directory / trial / summary seed mismatch")
    require(DIGEST(root/"trial.json") == report["protocol_sha256"] == expected, "trial mismatch")
    source = trial["source_sha256"]
    canonical = json.dumps(source, sort_keys=True, separators=(",", ":")).encode()
    require(source["model.npz"] == trial.get("expected_model_sha256", MODEL[55]) == MODEL[demos]
            and hashlib.sha256(canonical).hexdigest() == BUILDS[demos][arm], "wrong cloud build or model")
    require(trial["dt_s"] == report["physics_dt_s"] == 1/60 and trial["camera_hz"] == 30 and
            trial["warmup_steps"] == 5 and trial["prefix"] == 440 and trial["cap"] == 1200 and
            trial["window"] == [411, 440] and report["aa"] == 2, "wrong clocks or renderer")
    for cfg in (trial, report):
        require(cfg["indices"] == IDS and cfg["kind"] == "vision" and
                cfg["raise_mm"] == 3 and cfg["gate_trim"] and cfg["recovery"] and cfg["refined_handoff"]
                and cfg.get("ridge_extra_drop_mm", 0.) == (4. if arm == "B" else 0.)
                and all(cfg.get(k, False) is (arm in ("G2", "G4")) for k in
                        ("retry_ridge", "pixel_margin", "early_lift", "ridge_reseat", "ridge_track")),
                "wrong launch protocol")
    require([r["index"] for r in report["episodes"]] == IDS, "missing or reordered episodes")
    return [dict(arm=arm, trial_sha256=expected, model_sha256=MODEL[demos], build_sha256=BUILDS[demos][arm],
                 **episode(root/f"ep{r['index']:03d}", seed, r))
            for r in report["episodes"]]


def verify_pair(rows, report, left, right, seed, demos=55):
    """Tie score and prefix fields to one complete, ordered comparison."""
    require(report["model_sha256"] == MODEL[demos] and report["seeds"] == [seed] and report["indices"] == IDS
            and report["n"] == len(rows) == len(IDS), "wrong pair size, seed, indices or model")
    for i, pair, a, b in zip(IDS, rows, left, right, strict=True):
        require(pair["case"] == a["case"] == b["case"] == f"{seed}-{i}" and
                int(pair["family_seed"]) == a["family_seed"] == b["family_seed"], "wrong pair")
        for tag, arm in (("control_", a), ("candidate_", b)):
            require(pair[tag+"complete_launch"] == "1", "incomplete launch")
            if tag == "candidate_" and arm["arm"] in ("G2", "G4"):
                require((pair[tag+"early_lift_reason"] == "pad_slide") == bool(arm["pad_slide"]),
                        "wrong pad slide event")
            for k in ("trace_sha256", "verified_images", "steps", "termination", *COUNTS[:-1]):
                require(pair[tag+k] == str(arm[k]), f"mismatch {pair['case']} {tag}{k}")
        for k in MATCH:
            require(pair["same_"+k] == str(int(a[k] == b[k])), f"prefix mismatch {k}")
    for key in ("stacked", "placed"):
        changed = transitions(left, right, key)
        require(report[key] == changed, "pair summary mismatch "+key)
    for k in MATCH:
        missing = [r["case"] for r in rows if r["same_"+k] == "0"]
        require(report["prefix_mismatches"]["same_"+k] == missing, "prefix summary mismatch")


def verify_protocol(report, arm, tag, source):
    integrated = arm in ("G2", "G4")
    require(report["candidate_requested_extra_drop_mm"] == (0. if integrated else 4.)
            and report.get("candidate_retry_ridge", False) is integrated
            and report.get("candidate_pixel_margin", False) is integrated
            and report.get("candidate_push_flags", []) == (list(TRACK_FLAGS) if integrated else []),
            "wrong paired protocol")
    keys = set(CHANGED)
    if integrated:
        keys.add("side_reposition.py")
        if tag == "candidate":
            keys.update(TRACK_SOURCES)
    require(report[tag+"_code"] == {k:source[k] for k in keys}, "wrong reported sources")


def extract(evidence, raw, demos=55):
    """Absent pairs are missing. Never salvage a selection from an invalid batch."""
    if demos == 7:
        raw = raw/"team82"
    for seed in SEEDS:
        arms = {}
        for name, arm in ((f"cloud{demos}", "B"), (f"integrated{demos}-h", "G2"), (f"integrated{demos}-t", "G4")):
            stem = f"{name}-{seed}"
            path, manifest = evidence/(stem+".csv"), evidence/(stem+"-summary.json")
            if not path.exists() and not manifest.exists():
                continue
            report = audit.load(manifest)
            pin, = report["trial_sha256"]
            require(pin["seed"] == seed, "wrong pair trial")
            for label, tag in (("A", "control"), (arm, "candidate")):
                folder = raw/directory(label, seed, demos)
                verify_protocol(report, arm, tag, audit.load(folder/"trial.json")["source_sha256"])
                if label not in arms:
                    arms[label] = launch(folder, label, seed, pin[tag], demos)
                require(arms[label][0]["trial_sha256"] == pin[tag], "different A trials")
            with path.open(encoding="utf-8-sig", newline="") as f:
                verify_pair(list(csv.DictReader(f)), report, arms["A"], arms[arm], seed, demos)
        for group in arms.values():
            yield from group


def transitions(before, after, key):
    a = {r["case"] for r in before if r[key]}
    b = {r["case"] for r in after if r[key]}
    return dict(control=len(a), candidate=len(b), gained=sorted(b-a), lost=sorted(a-b))


def groups(rows, demos):
    data = {arm:{} for arm in ARMS}
    specs = {s:audit.case_specs(IDS, pilot_seed=s) for s in SEEDS}
    for row in rows:
        seed = int(row["case"].split("-")[0])
        require(seed in SEEDS and row["arm"] in ARMS, "unknown comparison")
        require(row["model_sha256"] == MODEL[demos] and row["build_sha256"] == BUILDS[demos][row["arm"]],
                "wrong published build or model")
        require(row["pad_slide"] in (0, 1) and (not row["pad_slide"] or row["arm"] == "G4"),
                "pad slide outside G4")
        for k in ("trial_sha256", "trace_sha256", "pre236", "front236", *MATCH):
            require(len(row[k]) == 64 and set(row[k]) <= set("0123456789abcdef"), "invalid hash "+k)
        over = [row[k+"_over_ticks"] for k in ("red", "green")]
        require(all(0 <= n <= 30 for n in over) and (not row["speed_only"] or any(over))
                and not (row["stacked"] and any(over)), "inconsistent terminal speed")
        require(math.isfinite(row["table_peak_N"]) and row["table_peak_N"] >= 0 and
                0 <= row["table_ticks"] + row["zero_force_table_ticks"] <= row["steps"]
                and min(row["table_ticks"], row["zero_force_table_ticks"]) >= 0, "bad table data")
        require(all(row[k] in (0, 1) for k in COUNTS) and
                row["stacked"] == (row["termination"] == "sustained_stack") and
                row["speed_only"] == (row["placed"] and not row["stacked"]) and
                row["table_contact"] == (row["table_ticks"] > 0) == (row["table_peak_N"] > 0),
                "inconsistent score or table contact")
        require((440 < row["steps"] <= 1200 if row["stacked"] else row["steps"] in (440, 1200))
                and row["executed"] == (row["steps"] > 440), "invalid episode length")
        # Two cameras at scheduled steps, plus start, handoff and optional recheck pairs.
        images = 2 * sum(i <= row["steps"] for i in verify_saved.STANDARD) + 4
        require(row["verified_images"] in (images, images + 2), "invalid image count")
        data[row["arm"]].setdefault(seed, []).append(row)
    for arm in ARMS:
        for seed, batch in data[arm].items():
            require([r["case"] for r in batch] == [f"{seed}-{i}" for i in IDS] and
                    len({r["trial_sha256"] for r in batch}) == 1, "incomplete or mixed batch")
            families = [specs[seed][i][0]["family_seed"] for i in IDS]
            require(seed in data["A"] and [r["family_seed"] for r in batch] == families,
                    "missing baseline or family mismatch")
    return data


def describe(data, expected):
    def coverage(seeds):
        missing = sorted(set(expected)-set(seeds))
        return dict(n=len(seeds)*len(IDS), missing_seeds=missing, complete=not missing)

    def arm_summary(batch, selected=expected):
        rows = [row for s in selected for row in batch.get(s, [])]
        successes = [r["steps"] for r in rows if r["stacked"]]
        return dict(**coverage([s for s in selected if s in batch]), audited=len(rows),
                    **{k:sum(r[k] for r in rows) for k in COUNTS},
                    verified_images=sum(r["verified_images"] for r in rows),
                    total_steps=sum(r["steps"] for r in rows),
                    median_success_steps=median(successes) if successes else None,
                    median_success_s=median(successes)/60 if successes else None,
                    table_cases=[r["case"] for r in rows if r["table_contact"]],
                    pad_slide=sum(r["pad_slide"] for r in rows),
                    pad_slide_cases=[r["case"] for r in rows if r["pad_slide"]],
                    speed_only_cases=[r["case"] for r in rows if r["speed_only"]])

    def paired(x, y):
        seeds = [s for s in expected if s in data[x] and s in data[y]]
        a,b = ([r for s in seeds for r in data[arm][s]] for arm in (x,y))
        durations = [j["steps"]-i["steps"] for i,j in zip(a,b) if i["stacked"] and j["stacked"]]
        indices = [k for k,(i,j) in enumerate(zip(a,b)) if
                   i["prefix_command"] == j["prefix_command"] and i["prefix_state"] == j["prefix_state"]]
        matched = dict(n=len(indices), same_front440=sum(a[k]["front440"] == b[k]["front440"] for k in indices))
        for key in ("stacked", "placed"):
            matched[key] = transitions([a[k] for k in indices], [b[k] for k in indices], key)
        result = dict(**coverage(seeds), **{k:transitions(a,b,k) for k in ("stacked","placed")},
                    **{"same_"+k:sum(i[k] == j[k] for i,j in zip(a,b)) for k in MATCH},
                    both_stacked=len(durations), matching_prefix=matched,
                    median_paired_delta_s=median(durations)/60 if durations else None)

        if (x, y) == ("G2", "G4"):
            aligned = [(i,j) for i,j in zip(a,b) if i["pre236"] == j["pre236"]]
            result["matching_236"] = dict(n=len(aligned),
                same_front236=sum(i["front236"] == j["front236"] for i,j in aligned),
                slide_cases=[j["case"] for i,j in aligned if j["pad_slide"]])
        return result

    def common(names):
        seeds = [s for s in expected if all(s in data[k] for k in names)]
        return dict(**coverage(seeds), arms={k:arm_summary(data[k], seeds) for k in names})

    core = common(("A", "B", "G2"))
    return dict(**{k:v for k,v in core.items() if k != "arms"}, common_arms=core["arms"],
                all_arms=common(ARMS), arms={k:arm_summary(v) for k,v in data.items()},
                pairs={x+"-"+y:paired(x,y) for x,y in combinations(ARMS,2)})


def summarize(rows, demos=55):
    data = groups(rows, demos)
    return dict(demos=demos, model_sha256=MODEL[demos], build_sha256=BUILDS[demos],
                scope="Cloud E development. Top level covers A/B/G2, all_arms includes G4. Each pair uses common seeds.",
                **describe(data, SEEDS), by_seed={str(s):describe(data,[s]) for s in SEEDS})


def command_delta(a, b):
    """First 1-based differing eight-channel float32 command on the shared interval."""
    n = min(len(a), len(b))
    changes = np.flatnonzero((a[:n].view(np.uint32) != b[:n].view(np.uint32)).any(axis=1))
    i = int(changes[0]) if changes.size else None
    return dict(common_steps=n, first_command_delta=None if i is None else i+1,
                first_arm_delta_rad=None if i is None else float(abs(a[i,:7].astype(float)-b[i,:7]).max()),
                first_grip_changed=None if i is None else int(a[i,7] != b[i,7]),
                same_full_action=int(i is None and len(a) == len(b)))


def read_command(raw, row, demos):
    """Read only from a trajectory and episode already verified in extract()."""
    seed, index = map(int, row["case"].split("-"))
    root = (raw/"team82" if demos == 7 else raw)/directory(row["arm"], seed, demos)
    folder = root/f"ep{index:03d}"
    record = audit.load(folder/"summary.json")
    require(DIGEST(folder/"trace.npz") == row["trace_sha256"] == record["trace_sha256"]
            and record == audit.load(root/"summary.json")["episodes"][index-IDS[0]], "changed command evidence")
    with np.load(folder/"trace.npz", allow_pickle=False) as t:
        action, tilt = t["action"], float(t["red_tilt_deg"][236])
    pose, event = record["input"], record["early_lift"]
    return dict(action=action, tilt=tilt, event=event, front0=record["frame_sha256"]["step0000-front"],
                pose=[pose[k] for k in audit.POSE] if pose["ok"] else None)


def command_rows(raw, rows, demos):
    """G2 and G4 share a task, not necessarily the same observations or motion."""
    data = groups(rows, demos)
    for seed in SEEDS:
        if seed not in data["G2"] or seed not in data["G4"]:
            continue
        for a,b in zip(data["G2"][seed], data["G4"][seed], strict=True):
            x,y = (read_command(raw, row, demos) for row in (a,b))
            obs = [item["event"].get("observation") for item in (x,y)]
            yield dict(case=a["case"], family_seed=a["family_seed"], demos=demos,
                       same_front0=int(x["front0"] == y["front0"]),
                       same_initial_pose=None if x["pose"] is None or y["pose"] is None else int(x["pose"] == y["pose"]),
                       **{"same_"+key:int(a[key] == b[key]) for key in (*MATCH, "pre236", "front236")},
                       same_observation236=None if None in obs else int(obs[0] == obs[1]),
                       red_tilt236_delta_deg=abs(x["tilt"]-y["tilt"]),
                       **command_delta(x["action"], y["action"]),
                       G2_event=x["event"]["reason"], G4_event=y["event"]["reason"],
                       G4_pad_slide=b["pad_slide"], G4_pad_shift_mm=y["event"].get("pad_shift_mm"),
                       **{row["arm"]+"_"+k:row[k] for row in (a,b) for k in ("stacked", "placed", "trace_sha256")})


def read_cases(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            for key in (*COUNTS, "pad_slide", "family_seed", "steps", "verified_images", "table_ticks",
                        "zero_force_table_ticks", "red_over_ticks", "green_over_ticks"):
                row[key] = int(row[key])
            row["table_peak_N"] = float(row["table_peak_N"])
            yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--evidence", type=Path, default=Path("docs/advanced-level/evidence"))
    p.add_argument("--raw", type=Path, default=Path("outputs/advanced/grasp-review"))
    p.add_argument("--from-cases", type=Path, help="Recompute statistics only from a published cases CSV")
    p.add_argument("--demos", type=int, choices=MODEL, default=55)
    p.add_argument("--out", type=Path, help="Defaults to <raw>/advanced55 or <raw>/advanced7")
    p.add_argument("--require-complete", action="store_true", help="Require A, B and G2 for all seeds")
    p.add_argument("--require-g4", action="store_true", help="Require all four arms for every seed")
    args = p.parse_args()
    name = f"advanced{args.demos}"
    out = args.out or args.raw/name
    rows = list(read_cases(args.from_cases) if args.from_cases else extract(args.evidence, args.raw, args.demos))
    require(rows, "no verified launch pairs")
    report = summarize(rows, args.demos)
    require(not args.require_complete or report["complete"], "missing launch pairs")
    require(not args.require_g4 or report["all_arms"]["complete"], "missing four-arm launch pairs")
    out.mkdir(parents=True, exist_ok=True)
    if not args.from_cases:
        tables = {"cases": rows}
        if report["all_arms"]["complete"]:
            tables["commands"] = list(command_rows(args.raw, rows, args.demos))
        for suffix, records in tables.items():
            with (out/f"{name}-{suffix}.csv").open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(records)
    text = json.dumps(report, allow_nan=False, indent=2)
    (out/f"{name}-summary.json").write_text(text+"\n", encoding="utf-8", newline="\n")
    for name, arm in report["arms"].items():
        print(name, "strict", arm["stacked"], "/", arm["n"], "placed", arm["placed"],
              "speed-only", arm["speed_only"], "table", arm["table_contact"], "missing", arm["missing_seeds"])


if __name__ == "__main__":
    main()
