"""Explain failed +3 mm vision recovery launches without certifying a subset.

Run with python -m scripts.analysis.house_launch_diagnostics in the trusted
launch checkout. Keep the original trial, probe, summary and episodes.jsonl.
Expected indices describe the entire original ordered roster.
Exit nonzero if the original batch or any saved-evidence check fails. An
unexpected force is a separate diagnostic, not a change to the task score.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.diagnostics.house_righting import audit, push, rollout, strict_contacts, verify_saved
from scripts.diagnostics.house_righting.audit import require

DEFAULT = list(range(56, 80))
CLEARANCE = "measured hand clearance"
CONTACT = ("prefix collision", "early or non-active roof contact", "contact after second refusal")


def violations(row, trace):
    """Localize a rejected audit_reposition._physical check using its original gates and RGB boxes."""
    slide = row["reposition"]
    phases = [("slide", 0, 252, row["input"], slide["gate"])]
    if row["plan"]["ok"]:
        phases.append(("push", 253, 440, slide["estimate"], row["gate"]))
    failures = []
    for phase, start, stop, pose, gate in phases:
        _, hulls = push._hulls(trace["joint_pos"][start:stop+1])

        def record(target, limit, distances):
            mm = np.array(distances) * 1000
            bad = (mm < limit).any(axis=0)
            if bad.any():
                link, step = np.unravel_index(mm.argmin(), mm.shape)
                failures.append(dict(phase=phase, target=target, limit_mm=limit, minimum_mm=float(mm.min()),
                                     link=("leftfinger", "rightfinger", "hand")[link],
                                     step=start+int(step), ticks=int(bad.sum())))

        record("table", 24, [h[:, :, 2].min(axis=1)-push.p.TABLE for h in hulls])
        for name, colour, half, end in (
                ("roof", "red", [.035356, .017678, .017695], gate["step"]-start+1),
                ("bridge", "green", [.032129, .019278, .019277], None)):
            center = np.r_[pose[colour+"_xy"], push.p.TABLE+half[2]]
            axes = push._axes(pose[colour+"_yaw_deg"])
            record(name, 5, [[push._clearance(v, center, axes, half) for v in h[:end]] for h in hulls])
    return failures


def evidence(folder, row, weight):
    require(audit.load(folder/"summary.json") == row, "episode differs from batch")
    path = folder/"trace.npz"
    require(rollout.digest(path) == row["trace_sha256"], "digest trace.npz")
    with np.load(path, allow_pickle=False) as data:
        trace = dict(data)
    count = verify_saved.verify(folder, row, trace, audit.load_side_model(weight))
    contacts = strict_contacts.classify(row, trace)
    # Report unexpected normal force independently of the geometric lower bound.
    fields = {k: v for k, v in contacts.items() if k.startswith(("prefix_", "v4_"))
              and ("hazard" in k or "zero_force_table" in k or "bridge_N" in k or (k.endswith("_N") and v))}
    return trace, dict(verified_images=count, **fields)


def error(exc):
    cause = exc.__cause__ or exc
    if isinstance(cause, OSError):
        return type(cause).__name__ + (": "+Path(cause.filename).name if cause.filename else "")
    return str(exc) if isinstance(exc, (ValueError, KeyError)) else type(exc).__name__


def reject(result, exc):
    missing = isinstance(exc.__cause__ or exc, FileNotFoundError)
    result.update(status="missing" if missing else "unverified", error=error(exc))


def inspect(root, weight, options, original, result, checked):
    i = result["index"]
    require(type(original["stacked"]) is bool and type(original["trace_sha256"]) is str, "episode metadata")
    result.update(raw_stacked=original["stacked"], trace_sha256=original["trace_sha256"])
    reason = None
    if checked is None:
        try:
            checked, = audit.batch(root, "vision", weight, indices=[i], **options)
        except ValueError as exc:
            # Only these named, episode-local failures occur after sensor and motion replay.
            reason = str(exc.__cause__)
            if reason not in (CLEARANCE, *CONTACT) or str(exc) != f"vision ep{i:03d}: {reason}":
                raise
            result["audit_error"] = error(exc)
    trace, fields = evidence(root/f"ep{i:03d}", original, weight)
    result.update(fields)
    hazard = bool(fields["prefix_hazard_ticks"] or fields["v4_hazard_ticks"])
    if reason == CLEARANCE:
        gaps = violations(original, trace)
        require(gaps, "clearance failure not reproduced")
        result.update(status="clearance", violations=gaps)
    elif reason in CONTACT:
        require(fields["prefix_hazard_ticks"], "contact failure not reproduced")
        result.update(status="contact")
    else:
        require(checked["index"] == i and checked["stacked"] == original["stacked"], "wrong audited row")
        accepted = bool(checked["stacked"] and checked["supported_30"])
        result.update(status="passed", audit_pass=True, supported_30=bool(checked["supported_30"]),
                      accepted_success=accepted, no_hazard_success=accepted and not hazard)


def diagnose(root, weight, expected, **options):
    audit.select(expected, None, pilot_seed=options["pilot_seed"])
    rows = [dict(index=i, audit_pass=False, accepted_success=False,
                 no_hazard_success=False) for i in expected]
    report = dict(scope="Diagnostics only. Strict batch verdict retained.", pilot_seed=options["pilot_seed"],
                  indices=expected, denominator=len(expected), strict_batch_pass=False, rows=rows)
    try:
        for name in ("trial", "summary", "probe"):
            report[name+"_sha256"] = rollout.digest(root/(name+".json"))
        trial, summary = audit.load(root/"trial.json"), audit.load(root/"summary.json")
        originals = summary["episodes"]
        for ids in (trial["indices"], summary["indices"], [r["index"] for r in originals]):
            require(ids == expected and all(type(i) is int for i in ids), "wrong full roster or order")
        require(report["trial_sha256"] == summary["protocol_sha256"], "batch protocol digest")
        log = root/"episodes.jsonl"
        report["episodes_sha256"] = rollout.digest(log)
        require([json.loads(line) for line in log.read_bytes().splitlines()] == originals, "launch log mismatch")
    except Exception as exc:
        report["batch_error"] = error(exc)
        for row in rows:
            reject(row, exc)
    else:
        try:
            checked = audit.batch(root, "vision", weight, **options)
            require([r["index"] for r in checked] == expected and all(r["complete_launch"] for r in checked),
                    "incomplete original audit")
            report["strict_batch_pass"] = True
        except Exception as exc:
            report["batch_error"] = error(exc)
            checked = [None]*len(expected)
        for original, result, item in zip(originals, rows, checked, strict=True):
            try:
                inspect(root, weight, options, original, result, item)
            except Exception as exc:
                reject(result, exc)
    for key in ("audit_pass", "accepted_success", "no_hazard_success"):
        report[key+"_count"] = sum(row[key] for row in rows)
    report["verified_launch"] = report["strict_batch_pass"] and report["audit_pass_count"] == len(rows)
    for row in rows:
        row["complete_launch"] = int(report["verified_launch"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pilot-seed", type=int, required=True, choices=rollout.PILOT_SEEDS)
    parser.add_argument("--expected-indices", type=int, nargs="+", default=DEFAULT,
                        help="Complete ordered launch IDs, default 56 through 79. Never a subset.")
    rollout.add_checkpoint_argument(parser)
    rollout.add_grasp_height_argument(parser)
    for flag in ("pixel-margin", "early-lift", "ridge-reseat", "ridge-track"):
        parser.add_argument("--"+flag, action="store_true")
    args = vars(parser.parse_args())
    out = args.pop("out")
    require(not out.exists(), "fresh output required")
    report = diagnose(args.pop("root"), args.pop("model_dir")/"model.npz", args.pop("expected_indices"),
                      raise_mm=3, gate_trim=True, recovery=True, refined_handoff=True, **args)
    with out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    return int(not report["verified_launch"])


if __name__ == "__main__":
    raise SystemExit(main())
