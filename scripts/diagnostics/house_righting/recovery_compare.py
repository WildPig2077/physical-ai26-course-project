"""Descriptive comparison of two audited development runs.

By default require two complete 24-case runs. --reverse-eight and
--forward-eight require the original failures of seed 9321 in the specified
order, in separate reports.

Both use vision, +3 mm, gate trim, and frozen v4. The adjusted arm additionally
uses recovery. Rollouts can differ in rendered inputs, pre-gate motion and
machine state. Outcomes are not a causal estimate or an independent test.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from . import audit, completion, early_contacts, gate_compare as gate, recover_events, rollout, strict_contacts, verify_saved
from .audit import require

SEEDS = (9318, 9321, 9322, 9323)
REVERSE = [79, 76, 74, 72, 71, 69, 66, 57]
STAGES = ("prefix", "v4")
HAZARDS = ("arm_table", "arm_bridge", "wall", "self", "nonfinger_roof")


def shared_sources(before, after, weight, seed, *, refined_handoff=False):
    """Compare authenticated manifests, retaining the originals for reporting.

    Recheck the manifests read after both batch audits. audit.sources pins the
    runner by seed for #72 and the named historical pilots, including their
    archived wrapper. It also checks every file, allowing Python line endings.
    """
    require(seed in SEEDS, "unsupported comparison seed")
    options = dict(raise_mm=3, gate_trim=True)
    base = rollout.source_files(weight, **options)
    revised = rollout.source_files(weight, **options, recovery=True)
    common = {p.name:p for p in base}
    full = {p.name:p for p in revised}
    require(len(common)==len(base) and len(full)==len(revised) and common.items() < full.items(),
            "inconsistent shared source inventory")
    extras = full.keys() - common.keys()
    for manifest, active in ((before, False), (after, True)):
        audit.sources(manifest, weight, pilot_seed=seed, recovery=active,
                      refined_handoff=refined_handoff and active, **options)
    require(after.keys() - before.keys() - {"rollout.py"} == extras,
            "unexpected recovery sources")
    # gate.compare requires a common authenticated inventory. Use canonical
    # digests only for comparison. Keep actual launch digests in the report.
    return {k:audit.yaw.replay.digest(p) for k,p in common.items() if k!="rollout.py"}, sorted(extras)


def selection(seed, reverse_eight, forward_eight):
    require(not (reverse_eight and forward_eight), "select exactly one rerun order")
    if not (reverse_eight or forward_eight):
        return None
    require(seed == 9321, "reversed or forward reruns are defined only for seed 9321")
    return REVERSE if reverse_eight else REVERSE[::-1]


def launches(paths, weight, seed, recovery, *, reverse_eight=False, forward_eight=False, refined_handoff=False):
    """Allow shards in launch order. Do not backfill missing cases or mix builds."""
    records, source = {}, None
    release_options = {"refined_handoff":True} if refined_handoff else {}
    for root in paths:
        checked = audit.batch(root, "vision", weight, raise_mm=3, pilot_seed=seed,
                              gate_trim=True, recovery=recovery, **release_options)
        trial = audit.load(root/"trial.json")
        manifest = trial["source_sha256"]
        require(trial.get("refined_handoff", False) is refined_handoff, "mismatched release flags")
        require(trial.get("recovery", False) is recovery and (source is None or manifest == source),
                "mixed source versions or recovery flags")
        source = manifest
        for r in checked:
            i = r["index"]
            require(i not in records and r["complete_launch"] and r["pilot_seed"] == seed
                    and r["gate_trim"], "duplicate, incomplete or mismatched launch")
            records[i] = root/f"ep{i:03d}", r
    expected = selection(seed, reverse_eight, forward_eight)
    if expected:
        require(list(records) == expected, "expected the reversed or forward 9321 subset in the requested order")
    else:
        require(list(records) == gate.IDS, "need all cases 56 through 79 in order")
    return records, source


def contacts(force, first):
    """Peak norm in N per contact family. Table and bridge mean arm contact.

    The intended finger/roof and object/support pairs are excluded. A missing
    v4 phase has no observations, not an observed zero. Keep successes intact.
    """
    arrays = (force[:,:,0], force[:,:,1], force[:,:,3:6], force[:,:,6:], force[:,:9,2])
    peaks = {k+"_N": float(v.max()) if len(force) else None for k,v in zip(HAZARDS, arrays)}
    hit = np.argwhere(force[:,:,1] > 0)
    peaks.update(bridge_first_step=first+int(hit[0,0]) if len(hit) else None,
                 bridge_ticks=int(len(np.unique(hit[:,0]))) if len(force) else None,
                 contact=int(any(peaks.values())) if len(force) else None)
    return peaks


def interventions(row):
    """The slide gate precedes the main gate and may end the attempt."""
    slide = row.get("reposition", {})
    first = slide.get("gate", {})
    grasp = row.get("grasp_guard", {})
    delay = row.get("place_delay", {})
    trim = row.get("gate_trim", {})
    return dict(reposition_started=int(slide.get("started", False)),
                reposition_status=slide.get("status"), reposition_gate_step=first.get("step"),
                reposition_gate_passed=int(first["passed"]) if first else None,
                reposition_lead_mrad=1000*slide.get("trim", {}).get("lead_rad", 0.),
                gate_passed=int(row["gate"]["passed"]) if row.get("gate") else None,
                tilt_deg=row["plan"].get("tilt_deg"), outward_mm=trim.get("outward_mm"),
                lead_mrad=1000*trim.get("lead_rad", 0.),
                grasp_contour=grasp.get("contour"), grasp_narrow=grasp.get("narrow"),
                grasp_switches=grasp.get("switches"),
                place_applied=int(row.get("place_trim", {}).get("applied", False)),
                delay_applied=int(delay.get("applied", False)), delay_steps=delay.get("delay_steps"),
                delay_reason=delay.get("reason"), ridge_shift_mm=grasp.get("ridge_shift_mm"),
                pickup_step=delay.get("pickup_step"), estimated_open_gap_mm=delay.get("predicted_gap_mm"))


def v4_switches(action):
    """Count binary transitions within executed v4 commands, excluding handoff."""
    gripper = action[gate.END:,7]
    return int(np.count_nonzero(np.diff(gripper))) if len(gripper) else None


def details(record, model):
    folder, checked, _ = record
    row = audit.load(folder/"summary.json")
    path = folder/"trace.npz"
    require(audit.yaw.replay.digest(path) == row["trace_sha256"], "trace changed after audit")
    with np.load(path, allow_pickle=False) as data:
        force = np.linalg.norm(data["pair_N"], axis=-1)
        switches = v4_switches(data["action"])
        contact_audit = strict_contacts.classify(row, data)
        timing = early_contacts.audit(row, data)
        placed = completion.measure(data, stacked=row["stacked"])
        frame_count = verify_saved.verify(folder, row, data, model)
    require(len(force) == checked["steps"]+1 and bool(checked["executed"]) == (len(force)>gate.END+1),
            "phase boundary")
    extra = dict(verified_images=frame_count, trace_sha256=row["trace_sha256"], command_sha256=row["command_sha256"],
                 verified_end=int(row["support"]["verified_physical_end"]),
                 v4_action_switches=switches, **interventions(row), **timing, **placed)
    for k in ("first_righted_step", "righted_at_440", "phase1_roof_bridge_N", "executed",
              "first_stack_step", "final_support_steps", "final_peak_green_mm_s"):
        extra[k] = checked[k]
    for stage, first, last in (("prefix", 1, gate.END+1), ("v4", gate.END+1, None)):
        extra.update({stage+"_"+k:v for k,v in contacts(force[first:last], first).items()})
    extra.update({"check_"+k:v for k,v in contact_audit.items()})
    return extra, row["frame_sha256"]


def safety(rows, label):
    """Exposures and contacts are episode counts, regardless of task outcome."""
    result = {}
    for phase in STAGES:
        key = label+"_"+phase+"_"
        seen = [r for r in rows if r[key+"contact"] is not None]
        bridge = [r["index"] for r in seen if r[key+"arm_bridge_N"] > 0]
        result[phase] = dict(observed=len(seen), any_contact=sum(r[key+"contact"] for r in seen),
            bridge_cases=bridge, stacked_with_bridge_contact=[r["index"] for r in seen
            if r["index"] in bridge and r[label+"_stacked"]],
            by_type={k:sum(r[key+k+"_N"] > 0 for r in seen) for k in HAZARDS})
    return result


def checked_contacts(pairs, label):
    """Unexpected normal reactions are an independent diagnostic, never a new score."""
    prefix = label+"_check_"
    results = {}
    for stage in ("prefix", "post_gate", "v4"):
        k = prefix+stage+"_hazard_ticks"
        seen = [r for r in pairs if r[k] is not None]
        results[stage] = dict(observed=len(seen), flagged=[r["index"] for r in seen if r[k]])
    results["post_gate_unreported"] = [
        r["index"] for r in pairs if r[prefix+"post_gate_unreported_ticks"]]
    results["stacked_without_flag"] = [
        r["index"] for r in pairs if r[label+"_stacked"] and r[prefix+"strict_clean_push_righted"]
        and r[prefix+"v4_hazard_ticks"] == 0]
    return results


def early_forces(pairs, label):
    """Report extra contact windows separately, including otherwise successful cases."""
    counts = {}
    for name in ("preclose_roof", "before_sustained_roof", "lift_bridge", "turn_bridge"):
        key = label+"_v4_"+name+"_"
        seen = [r for r in pairs if r[key+"samples"] is not None]
        hits = [r for r in seen if r[key+"ticks"]]
        counts[name] = dict(observed=len(seen), cases=[r["index"] for r in hits],
                            stacked=[r["index"] for r in hits if r[label+"_stacked"]])
    return counts


def prefix_strata(pairs):
    """Partition all pairs without making shared commands an eligibility rule."""
    strata = {"strict":[], "same_commands_different_state":[], "different_commands":[]}
    for r in pairs:
        key = "strict" if r["strict"] else (
            "same_commands_different_state" if r["same_command_174"] else "different_commands")
        strata[key].append(r)
    return {k:gate.summarize(v) for k,v in strata.items()}


def compare(before, after, seed, weight, *, reverse_eight=False, forward_eight=False, refined_handoff=False):
    model = audit.yaw.student.VisualIL(weight, expected_version=4).model
    control, base_source = before
    recovery, recovery_source = after
    common, extras = shared_sources(base_source, recovery_source, weight, seed, refined_handoff=refined_handoff)
    old = {i:(*v, common) for i,v in control.items()}
    new = {i:(*v, common) for i,v in recovery.items()}
    expected = selection(seed, reverse_eight, forward_eight)
    pairs, events, report = recover_events.compare(old, new, indices=expected)
    for r in pairs:
        i = r["index"]
        require(r["pilot_seed"] == seed, "wrong paired seed")
        a, f = details(old[i], model)
        b, g = details(new[i], model)
        for label, extra in (("before",a), ("after",b)):
            r.update({label+"_"+k:v for k,v in extra.items()})
        for step in (0, gate.END):
            for camera in ("front","wrist"):
                key = f"step{step:04d}-{camera}"
                r[f"same_{camera}_{step}"] = int(f[key] == g[key])
    order = "reverse" if reverse_eight else "forward"
    description = f"8 previous failures in {order} order" if expected else "24 development pairs"
    report.update(scope=description+", descriptive only. Devices and rendered inputs may differ.",
                  reverse_eight=reverse_eight, forward_eight=forward_eight, refined_handoff=refined_handoff,
                  pilot_seed=seed, raise_mm=3, gate_trim=True, kind="vision",
                  source_sha256=dict(before=base_source, after=recovery_source),
                  recovery_extra_sources=extras, prefix_strata=prefix_strata(pairs),
                  supported_placement=completion.summarize(pairs),
                  contact_cases={k:safety(pairs,k) for k in ("before","after")},
                  checked_contact_cases={k:checked_contacts(pairs,k) for k in ("before","after")},
                  early_contact_cases={k:early_forces(pairs,k) for k in ("before","after")},
                  exact_match_counts={k:sum(r[k] for r in pairs)
                                      for k in pairs[0] if k.startswith("same_")},
                  intervention_cases={k:[r["index"] for r in pairs if r["after_"+k]]
                                      for k in ("tilt_deg","lead_mrad","reposition_started",
                                                "reposition_lead_mrad","grasp_contour",
                                                "grasp_narrow","place_applied","delay_applied")})
    return pairs, events, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control", type=Path, nargs="+", required=True, help="#72, gate trim only")
    parser.add_argument("--adjusted", type=Path, nargs="+", required=True, help="gate trim and recovery")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--pilot-seed", type=int, choices=SEEDS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    for order in ("reverse", "forward"):
        group.add_argument(f"--{order}-eight", action="store_true",
                           help=f"Only the specified {order}-order rerun of the eight 9321 failures")
    parser.add_argument("--refined-handoff", action="store_true",
                        help="Require refined grasp placement and bounded release timing on the adjusted arm")
    args = parser.parse_args()
    out = args.out
    events = out.with_name(out.stem+"-events.csv")
    summary = out.with_name(out.stem+"-summary.json")
    require(out.suffix == ".csv" and not any(p.exists() for p in (out, events, summary)), "need fresh outputs")
    weight = args.model_dir/"model.npz"
    options = dict(reverse_eight=args.reverse_eight, forward_eight=args.forward_eight)
    base = launches(args.control, weight, args.pilot_seed, False, **options)
    options["refined_handoff"] = args.refined_handoff
    recovery = launches(args.adjusted, weight, args.pilot_seed, True, **options)
    rows, detail, report = compare(base, recovery, args.pilot_seed, weight, **options)
    text = json.dumps(report, allow_nan=False, indent=2)
    out.parent.mkdir(parents=True, exist_ok=True)
    for path, records in ((out, rows), (events, detail)):
        with path.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    with summary.open("x", encoding="utf-8") as stream:
        stream.write(text+"\n")
    print(report["scope"], report["all_pairs"]["outcomes"])


if __name__ == "__main__":
    main()
