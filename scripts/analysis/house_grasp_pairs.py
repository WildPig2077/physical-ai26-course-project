"""Compare complete refined-handoff runs from two trusted source checkouts.

Use the exact checkout that produced each arm, never an input trace directory
as code. Each checkout audits its own commands, scheduled RGB and physics.
Supply one directory per seed per arm in the requested order. The default
covers all 24 cases of each seed. --indices is for whole targeted launches,
not for dropping cases after the fact. All pairs are descriptive. gap_retry_executed
means a rejected approach was attempted, regardless of eventual placement.
Lift is peak roof centre height during sustained close relative to step 440.
--transfer-check is an independent A/G4 comparison of the preregistered
9324 and 9325 launches. Each requested seed requires the entire ordered 24.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

import numpy as np

SEEDS = (9318, 9321, 9322, 9323)
TRANSFER_SEEDS = (9324, 9325)
TRANSFER_MODEL = "db42e1aff668968ddee5a1b78780ea186867db9920cefd3dcc3ff388f6b1e1a1"
TRANSFER_INPUTS = Path(__file__).resolve().parents[2]/"docs/advanced-level/evidence/side-transfer-inputs.csv"
TRANSFER_INPUT_SHA = "99cb373011b49829e8dc08a8fae1441d16f2edcb959970adca192b521652e3f4"
# Sorted canonical source maps of #78 and G4 with only PILOT_SEEDS extended.
TRANSFER_BUILDS = {
    "A": "3c49521cd1f0f7a3e5224463f3fcde3403d6e430f08e28e7da1eedc12322c93a",
    "G4": "d4eae6111d7e33999f72809e22cad568425ba8ad28cbd94fd9c08c07070548a5",
}
IDS = list(range(56, 80))
CHANGED = ("rollout.py", "grasp_dwell.py", "house_yaw_commands.py")
TRACK_FLAGS = ("early_lift", "ridge_reseat", "ridge_track")
TRACK_SOURCES = ("early_lift.py", "roof_observer.py", "ridge_reseat.py", "ridge_track.py")
TRACK_ACTIONS = ("early_lift_applied", "ridge_reseat_applied", "ridge_track_enabled")
CONTACTS = ("preclose_roof_ticks", "before_sustained_roof_ticks", "lift_bridge_ticks",
            "turn_bridge_ticks", "finger_self_ticks", "v4_hazard_ticks")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def selection(seeds, indices, transfer_check):
    if transfer_check:
        require(tuple(seeds) in ((9324,), (9325,), TRANSFER_SEEDS), "invalid transfer seeds")
        require(list(indices) == IDS, "transfer requires ordered indices 56 through 79")
    else:
        require(seeds and len(set(seeds)) == len(seeds) and set(seeds) <= set(SEEDS), "invalid seeds")
        require(indices and len(set(indices)) == len(indices) and set(indices) <= set(IDS), "invalid indices")


def transfer_inputs():
    content = TRANSFER_INPUTS.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(content).hexdigest() == TRANSFER_INPUT_SHA, "changed transfer inputs")
    return {(int(r["pilot_seed"]), int(r["index"])): int(r["family_seed"])
            for r in csv.DictReader(content.decode("utf-8").splitlines())}


def transfer_build(run):
    require(not run["common"].keys() & run["code"].keys(), "duplicate source name")
    sources = {**run["common"], **run["code"]}
    encoded = json.dumps(sources, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def grip(trace, close):
    """Bilateral positive normal force during sustained close, not a stability label."""
    if close is None:
        return dict(closed_ticks=None, bilateral_ticks=None, finger_self_ticks=None, lift_mm=None)
    released = np.flatnonzero(trace["action"][close-1:, 7] > 0)
    require(len(released), "missing release")
    stop = close + int(released[0])
    pairs = trace["pair_N"][441:]
    mutual = (pairs[:, 9, 16] != 0) | (pairs[:, 10, 15] != 0)
    z = trace["red_center_m"][:, 2].astype(float)
    return dict(closed_ticks=stop-close,
                bilateral_ticks=int((trace["contacts"][close:stop, 3:5] > 0).all(axis=1).sum()),
                finger_self_ticks=int(mutual.any(axis=1).sum()),
                lift_mm=float(1000 * (z[close:stop].max() - z[440])))


def intervention(row, trace, folder, model, requested):
    """A requested height need not have been used. Check the original rejection locally."""
    from scripts.diagnostics.house_righting import grasp_dwell as dwell, verify_saved

    guard = row.get("grasp_guard", {})
    shift = guard.get("ridge_shift_mm")
    drop = guard.get("ridge_drop_mm")
    extra = guard.get("extra_drop_mm", 0.)
    recovered = False
    if row["executed_followup"] and guard.get("nominal_gap_mm") is not None:
        cam = row["new_cameras"]["front"]
        img = verify_saved._rgb(folder/"step0440-front.png", cam["rgb_sha256"])
        _, cmd, plan, _ = dwell._original(model, trace["joint_pos"][440], img, cam, dwell.reference(row))
        recovered = cmd is None and plan.get("violations") == ["approach_bridge_gap"]
    if drop is not None:
        require(recovered and abs(shift) in (18.5, 19., 19.5) and guard["begin"] == 211
                and guard["preclose_ticks"] == 4 and extra == requested
                and drop == abs(shift)-18+extra, "unexpected lowered grasp")
    else:
        require(not extra, "extra descent without lowered grasp")
    rejected = row.get("followup_plan", {}).get("violations") == ["approach_bridge_gap"]
    return dict(gap_rejected=int(rejected), gap_retry_executed=int(recovered), ridge_shift_mm=shift,
                total_drop_mm=drop, extra_drop_applied_mm=extra)


def episode(root, checked, model, requested):
    from scripts.diagnostics.house_righting import audit, completion, early_contacts, gate_compare
    from scripts.diagnostics.house_righting import strict_contacts, verify_saved

    folder = root/f"ep{checked['index']:03d}"
    row = audit.load(folder/"summary.json")
    path = folder/"trace.npz"
    require(row["trace_sha256"] == audit.yaw.replay.digest(path), "trace changed after audit")
    with np.load(path, allow_pickle=False) as data:
        trace = dict(data)
    frames = verify_saved.verify(folder, row, trace, model)
    placed = completion.measure(trace, stacked=row["stacked"])
    timing = early_contacts.audit(row, trace)
    hazards = strict_contacts.classify(row, trace)
    # Match gate_compare's measured channels, now through step 440 inclusive.
    prefix = hashlib.sha256()
    for key in gate_compare.CHANNELS:
        a = trace[key][:441]
        prefix.update(np.where(a == 0, 0, a).tobytes())  # normalize signed zero
    result = {key: checked[key] for key in (
        "index", "pilot_seed", "steps", "complete_launch", "termination", "righted_at_440",
        "executed", "stacked")}
    if "pixel_margin_selected" in checked:
        result["pixel_margin_selected"] = checked["pixel_margin_selected"]
    if "ridge_track_enabled" in checked:
        for key in (*TRACK_ACTIONS, "active_peak_N", "early_lift_reason"):
            result[key] = checked[key]
    # Promote before unit conversion so NumPy 1.x and 2.x report the same peaks.
    for color in ("red", "green"):
        result[f"final_peak_{color}_mm_s"] = 1000 * float(trace[f"{color}_speed_m_s"][-30:].max())
    if checked["pilot_seed"] in TRANSFER_SEEDS:
        # Score only steps 1 through termination, keeping zero-force records separate.
        result.update(table_ticks=hazards["prefix_table_ticks"] + (hazards["v4_table_ticks"] or 0),
                      table_peak_N=max(hazards["prefix_table_N"], hazards["v4_table_N"] or 0.),
                      zero_force_table_ticks=hazards["prefix_zero_force_table_ticks"] +
                                             (hazards["v4_zero_force_table_ticks"] or 0),
                      prefix_hazard_ticks=hazards["prefix_hazard_ticks"],
                      red_over_ticks=placed["red_over_ticks"], green_over_ticks=placed["green_over_ticks"],
                      front0=row["frame_sha256"]["step0000-front"],
                      front236=row["frame_sha256"]["step0236-front"],
                      full_action=hashlib.sha256(trace["action"].tobytes()).hexdigest(),
                      saved_rgb=row["frame_sha256"])
    return dict(**result, family_seed=row["seed"], trace_sha256=row["trace_sha256"],
                start=row["initial_state_sha256"], prefix_command=row["command_sha256"],
                prefix_state=prefix.hexdigest(), front440=row["frame_sha256"]["step0440-front"],
                verified_images=frames, placed=placed["placed"], speed_only=placed["speed_only"],
                v4_hazard_ticks=hazards["v4_hazard_ticks"], **{k:timing["v4_"+k] for k in CONTACTS[:4]},
                **grip(trace, timing["v4_sustained_close_first"]),
                **intervention(row, trace, folder, model, requested))


def audit_launch(root, seed, weight, pin, drop, retry=False, pixel_margin=False, tracked=False,
                 transfer_check=False):
    from scripts.diagnostics.house_righting import audit, rollout

    selection([seed], IDS, transfer_check)
    if transfer_check:
        require(pin in (None, TRANSFER_MODEL) and drop == 0 and retry is pixel_margin is tracked,
                "wrong transfer protocol")
        require(audit.load(root/"trial.json")["indices"] == IDS, "partial transfer launch")
    options = dict(raise_mm=3, gate_trim=True, recovery=True)
    if tracked:
        options.update(dict.fromkeys(TRACK_FLAGS, True))
    # Old checkouts predate both optional parameters and only support frozen v4.
    extra = {}
    if pin is not None and pin != audit.yaw.FROZEN[4][0]:
        extra["model_sha256"] = pin
    if drop:
        extra["ridge_extra_drop_mm"] = drop
    if retry:
        extra["retry_ridge"] = True
    if pixel_margin:
        extra["pixel_margin"] = True
    checked = audit.batch(root, "vision", weight, pilot_seed=seed, refined_handoff=True, **options, **extra)
    trial = audit.load(root/"trial.json")
    source = trial["source_sha256"]
    expected = audit.yaw.FROZEN[4][0] if pin is None else pin
    require(source["model.npz"] == expected, "wrong model pin")
    require(trial.get("ridge_extra_drop_mm", 0.) == drop, "wrong height")
    require(trial.get("retry_ridge", False) is retry, "wrong ridge retry")
    require(trial.get("pixel_margin", False) is pixel_margin, "wrong pixel margin")
    require(all(trial.get(flag, False) is tracked for flag in TRACK_FLAGS), "wrong push tracking protocol")
    # Compare canonical sources across LF/CRLF checkouts after manifest authentication.
    common = {}
    for p in rollout.source_files(weight, **options):
        if p.name not in CHANGED:
            common[p.name] = (hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                              if p.suffix == ".py" else source[p.name])
    require(set(common) == source.keys()-set(CHANGED), "unexpected source inventory")
    model = audit.yaw.student.VisualIL(weight, expected_version=4).model
    return dict(common=common, code={k:source[k] for k in CHANGED}, indices=trial["indices"],
                trial_sha256=audit.yaw.replay.digest(root/"trial.json"),
                rows=[episode(root, r, model, drop) for r in checked])


def audited(code, roots, seeds, weight, pin, drop, retry=False, pixel_margin=False, tracked=False,
            transfer_check=False):
    """Run trusted checkout-specific audits in isolated interpreters, never from the archive."""
    require((code/"scripts/diagnostics/house_righting/audit.py").is_file(), "need trusted checkout")
    payload = dict(roots=[str(p.resolve()) for p in roots], seeds=seeds,
                   weight=str(weight.resolve()), pin=pin, drop=drop, retry=retry, pixel_margin=pixel_margin,
                   tracked=tracked, transfer_check=transfer_check)
    result = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--worker"],
                            input=json.dumps(payload), stdout=subprocess.PIPE, cwd=code, check=True, text=True)
    return json.loads(result.stdout)


def worker():
    sys.path.insert(0, str(Path.cwd()))
    args = json.load(sys.stdin)
    runs = [audit_launch(Path(p), s, Path(args["weight"]), args["pin"], args["drop"], args["retry"],
                         args.get("pixel_margin", False), args.get("tracked", False), args.get("transfer_check", False))
            for p, s in zip(args["roots"], args["seeds"], strict=True)]
    print(json.dumps(runs, allow_nan=False, default=np.generic.item))


def compare(before, after, seeds, indices, *, transfer_check=False):
    """Retain every pair, including unmatched physical prefixes and failed pickups."""
    selection(seeds, indices, transfer_check)
    require(len(before) == len(after) == len(seeds), "one launch per arm per seed")
    common = before[0]["common"]
    if transfer_check:
        families = transfer_inputs()
        require(common["model.npz"] == TRANSFER_MODEL, "transfer requires frozen 55-demo v4")
        require(transfer_build(before[0]) == TRANSFER_BUILDS["A"] and
                transfer_build(after[0]) == TRANSFER_BUILDS["G4"], "transfer requires #78 A vs G4")
    rows = []
    for seed, a, b in zip(seeds, before, after, strict=True):
        require(a["common"] == b["common"] == common, "different scene, model or shared sources")
        require(a["code"] == before[0]["code"] and b["code"] == after[0]["code"], "mixed builds")
        for run in (a, b):
            require(run["indices"] == [r["index"] for r in run["rows"]] == indices,
                    "missing, duplicate or reordered cases")
        for x, y in zip(a["rows"], b["rows"], strict=True):
            if transfer_check:
                require(x["family_seed"] == families[seed,x["index"]], "wrong transfer family")
            require(x["pilot_seed"] == y["pilot_seed"] == seed and x["family_seed"] == y["family_seed"]
                    and x["complete_launch"] and y["complete_launch"], "wrong seed or incomplete launch")
            match = ("start", "prefix_command", "prefix_state", "front440")
            if transfer_check:
                match += ("front0", "front236", "full_action", "saved_rgb")
            pair = dict(case=f"{seed}-{x['index']}", family_seed=x["family_seed"],
                        **{"same_"+k: int(x[k] == y[k]) for k in match})
            for label, row in (("control", x), ("candidate", y)):
                pair.update({label+"_"+k: v for k, v in row.items()
                             if k not in (*match, "family_seed", "pilot_seed", "index")})
            rows.append(pair)
    report = dict(scope="Paired development launches only. Prefix differences retained.",
                  model_sha256=common["model.npz"], seeds=seeds, indices=indices, n=len(rows),
                  trial_sha256=[dict(seed=s, control=a["trial_sha256"], candidate=b["trial_sha256"])
                                for s, a, b in zip(seeds, before, after, strict=True)],
                  control_code=before[0]["code"], candidate_code=after[0]["code"])
    if transfer_check:
        report.update(scope="Independent 55-demo #78 A vs G4 transfer check. Excluded from development totals.",
                      transfer_check=True, input_sha256=TRANSFER_INPUT_SHA, build_sha256=TRANSFER_BUILDS)
    for name in ("placed", "stacked"):
        a, b = "control_"+name, "candidate_"+name
        report[name] = dict(control=sum(r[a] for r in rows), candidate=sum(r[b] for r in rows),
                            gained=[r["case"] for r in rows if r[b] and not r[a]],
                            lost=[r["case"] for r in rows if r[a] and not r[b]])
        if transfer_check:
            report[name].update(both=[r["case"] for r in rows if r[a] and r[b]],
                                neither=[r["case"] for r in rows if not r[a] and not r[b]])
    report["prefix_mismatches"] = {k: [r["case"] for r in rows if not r[k]]
                                   for k in rows[0] if k.startswith("same_")}
    if transfer_check:
        report["execution_mismatches"] = {k:report["prefix_mismatches"].pop(k)
                                          for k in ("same_full_action", "same_saved_rgb")}
    for label in ("control", "candidate"):
        report[label] = {}
        if transfer_check:
            success = [r[label+"_steps"] for r in rows if r[label+"_stacked"]]
            report[label]["strict_timing"] = dict(n=len(success), median_steps=median(success) if success else None,
                                                  median_s=median(success)/60 if success else None)
            report[label]["table_cases"] = [r["case"] for r in rows if r[label+"_table_ticks"]]
            report[label]["pad_slide_cases"] = [r["case"] for r in rows
                                                 if r.get(label+"_early_lift_reason") == "pad_slide"]
        for key in ("gap_rejected", "gap_retry_executed", "extra_drop_applied_mm", "speed_only", *CONTACTS):
            field = label+"_"+key
            report[label][key] = dict(observed=sum(r[field] is not None for r in rows),
                                      cases=[r["case"] for r in rows if r[field]])
    return rows, report


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for arm in ("control", "candidate"):
        p.add_argument("--"+arm, type=Path, nargs="+", required=True)
        p.add_argument("--"+arm+"-code", type=Path, required=True, help="Trusted local source checkout")
    p.add_argument("--model-dir", type=Path, required=True)
    p.add_argument("--model-sha256", help="Required for a non-historical checkpoint")
    p.add_argument("--transfer-check", action="store_true", help="Separate A/G4 check on 9324 or 9325")
    p.add_argument("--pilot-seed", type=int, choices=SEEDS+TRANSFER_SEEDS, nargs="+", required=True,
                   help="Development: 9318 9321 9322 9323. Only --transfer-check allows 9324 9325.")
    p.add_argument("--indices", type=int, nargs="+", default=IDS)
    p.add_argument("--ridge-extra-drop-mm", type=float, choices=(0., 2., 4.), default=0.)
    p.add_argument("--retry-ridge", action="store_true", help="Candidate retries after a rejected lowered grasp.")
    p.add_argument("--control-retry-ridge", action="store_true", help="Use the same retry policy in the control.")
    p.add_argument("--pixel-margin", action="store_true", help="Candidate uses the front-contour margin.")
    p.add_argument("--tracked-push", action="store_true",
                   help="Candidate used all three push options: --early-lift --ridge-reseat --ridge-track.")
    p.add_argument("--control-drop-mm", type=float, choices=(0., 2., 4.), default=0.,
                   help="Set to the same height as the candidate to isolate the retry effect.")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    selection(args.pilot_seed, args.indices, args.transfer_check)
    if args.transfer_check:
        require(args.model_sha256 in (None, TRANSFER_MODEL) and not args.control_retry_ridge
                and args.control_drop_mm == args.ridge_extra_drop_mm == 0
                and args.retry_ridge and args.pixel_margin and args.tracked_push,
                "transfer requires frozen #78 A vs G4, no extra drop, retry, pixel margin and tracked push")
    if args.model_sha256 is not None:
        require(len(args.model_sha256) == 64 and set(args.model_sha256) <= set("0123456789abcdef"),
                "expected a lowercase 64-character checkpoint pin")
    out = args.out
    summary = out.with_name(out.stem+"-summary.json")
    require(out.suffix == ".csv" and not out.exists() and not summary.exists(), "need fresh CSV and JSON")
    require(len(args.control) == len(args.candidate) == len(args.pilot_seed), "one launch per arm per seed")
    inputs = args.pilot_seed, args.model_dir/"model.npz", args.model_sha256
    transfer = {"transfer_check": True} if args.transfer_check else {}
    a = audited(args.control_code, args.control, *inputs, args.control_drop_mm, args.control_retry_ridge, **transfer)
    b = audited(args.candidate_code, args.candidate, *inputs, args.ridge_extra_drop_mm, args.retry_ridge,
                args.pixel_margin, tracked=args.tracked_push, **transfer)
    if args.tracked_push:
        # Only the explicitly requested push modules may be candidate-only.
        # Keep every hash and reject mixed builds or other changed shared code.
        for run in b:
            for key in TRACK_SOURCES:
                require(key in run["common"], "missing push source")
                run["code"][key] = run["common"].pop(key)
    if args.pixel_margin:
        # Only this comparison can vary the reposition planner. Keep each arm's
        # authenticated canonical hash in the report and enforce one build per arm.
        for run in a+b:
            key = "side_reposition.py"
            require(key in run["common"], "missing reposition source")
            run["code"][key] = run["common"].pop(key)
    rows, report = compare(a, b, args.pilot_seed, args.indices, **transfer)
    report["candidate_requested_extra_drop_mm"] = args.ridge_extra_drop_mm
    if args.retry_ridge:
        report["candidate_retry_ridge"] = True
    if args.control_retry_ridge:
        report["control_retry_ridge"] = True
    if args.tracked_push:
        report["candidate_push_flags"] = list(TRACK_FLAGS)
        for key in TRACK_ACTIONS:
            report["candidate"][key] = [r["case"] for r in rows if r["candidate_"+key]]
    if args.pixel_margin:
        report["candidate_pixel_margin"] = True
        report["candidate"]["pixel_margin_selected"] = [
            r["case"] for r in rows if r["candidate_pixel_margin_selected"]]
    if args.control_drop_mm:
        report["control_requested_extra_drop_mm"] = args.control_drop_mm
    text = json.dumps(report, indent=2, allow_nan=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with summary.open("x", encoding="utf-8") as f:
        f.write(text+"\n")
    print("n", len(rows), report["placed"], report["stacked"])


if __name__ == "__main__":
    worker() if sys.argv[1:] == ["--worker"] else main()
