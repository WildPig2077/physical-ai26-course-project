"""Offline detail for rejected attempts and nonzero contacts in the A/G4 transfer check.

Run from the repository root after house_grasp_pairs --transfer-check. This is a
companion to the full audit, never an alternate score or a partial batch reader.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from scripts.analysis import house_grasp_pairs as pairs
from scripts.analysis.house_grasp_pairs import require
from scripts.diagnostics.house_righting import audit, completion, early_contacts, strict_contacts


def inspect(row, trace, paired, tag):
    n, gate = row["steps"], row["gate"]
    score = completion.measure(trace, stacked=row["stacked"])
    contact = strict_contacts.classify(row, trace)
    events = early_contacts.audit(row, trace)
    tilt_low = int(np.argmin(trace["red_tilt_deg"][1:441]))+1
    for key, value in dict(complete_launch=1, steps=n, termination=row["termination"],
                           stacked=int(row["stacked"]), placed=score["placed"], speed_only=score["speed_only"],
                           righted_at_440=int(row["righting"]["passed"]), executed=int(row["executed_followup"]),
                           prefix_hazard_ticks=contact["prefix_hazard_ticks"],
                           v4_hazard_ticks=contact["v4_hazard_ticks"]).items():
        require(paired[tag+key] == ("" if value is None else str(value)), "changed paired "+key)
    base = dict(case=paired["case"], arm="A" if tag == "control_" else "G4",
                termination=row["termination"], stacked=int(row["stacked"]), placed=score["placed"],
                speed_only=score["speed_only"], pushed=int(row["push_started"]),
                righted_440=int(row["righting"]["passed"]), after_440=row["after"]["reason"],
                executed=int(row["executed_followup"]), gate_step=gate.get("step"),
                final_support_ticks=row["support"]["last_terminal_support_steps"],
                geometry_30=score["geometry_30"], arm_clear_30=score["arm_clear_30"],
                best_tilt_step=tilt_low, best_tilt_deg=round(float(trace["red_tilt_deg"][tilt_low]),6),
                event_236=row.get("early_lift", {}).get("reason"),
                pixel_margin=paired.get(tag+"pixel_margin_selected"), retry=paired[tag+"gap_retry_executed"],
                trace_sha256=row["trace_sha256"])
    rows = []

    def add(stage, metric, unit, expected, start, values, mask, link=""):
        values, mask = np.atleast_1d(values), np.atleast_1d(mask)
        hits = np.flatnonzero(mask)
        if len(hits):
            rows.append(dict(**base, stage=stage, metric=metric, link=link, unit=unit,
                             expected=expected, window_first=start, window_last=start+len(values)-1,
                             first_hit=start+int(hits[0]), last_hit=start+int(hits[-1]),
                             hit_count=len(hits), min_hit=round(float(values[mask].min()), 6),
                             max_hit=round(float(values[mask].max()), 6)))

    if row["termination"] == "plan_rejected":
        require(not row["push_started"] and not gate, "inspect later planning rejection")
        for key in row["plan"]["violations"]:
            require(key in ("tool_bridge", "roof_bridge"), "inspect planning violation "+key)
            gap = row["plan"][key+"_mm"]
            add("plan", key, "mm", "at least 5", 0, gap, gap < 5)
    elif row["termination"] == "no_visual_handoff" and gate and not gate["passed"]:
        require(not row["alarms"] and not row["push_started"], "inspect gate alarm")
        m = np.array(gate["last_four_mm"])
        require(m.shape == (4,6), "gate history")
        for field, value, limit in (("finger_height_abs_error", np.abs(m[:,0]-29.), 2.),
                                    ("palm_axis_max_abs", np.abs(m[:,2:4]).max(1), 2.),
                                    ("finger_face_abs", np.abs(m[:,5]), 2.5)):
            add("push_gate", field, "mm", f"at most {limit:g}", gate["step"]-3, value, value > limit)
        speed = np.abs(np.diff(m[:,0])) * 60
        add("push_gate", "finger_height_speed", "mm/s", "below 15", gate["step"]-2, speed, speed >= 15.)
    elif row["termination"] == "no_visual_handoff":
        require(row["push_started"] and row["after"]["reason"] == "side", "inspect visual handoff")
        tilt = trace["red_tilt_deg"][411:441]
        add("righting", "red_tilt", "deg", "at most 10", 411, tilt, tilt > 10.)
    elif row["termination"] == "stack_timeout":
        for key, limit in (("span_offset", .015), ("thick_offset", .012)):
            offsets = trace[key+"_m"][-30:]
            add("terminal_geometry", key, "mm", f"abs at most {limit*1000:g}", n-29,
                offsets.astype(float)*1000, np.abs(offsets) > limit)
        for key in ("red", "green"):
            speeds = trace[key+"_speed_m_s"][-30:]
            add("terminal_speed", key+"_speed", "mm/s", "below 15", n-29,
                speeds.astype(float)*1000, speeds >= .015)
    require(row["stacked"] or rows, "unclassified failure "+base["case"])
    # Report strict contact hits even when the original task succeeds.
    require(not contact["prefix_hazard_ticks"], "inspect prefix contact")
    require(not any(events["v4_"+k] for k in pairs.CONTACTS[:4]), "inspect early object contact")
    if contact["v4_hazard_ticks"]:
        force = np.linalg.norm(trace["pair_N"][441:,:,1].astype(float), axis=2)
        require(contact["v4_hazard_ticks"] == contact["v4_bridge_ticks"] == int((force > 0).any(1).sum())
                and not any(contact["v4_"+k+"_ticks"] for k in ("arm_roof","palm_roof","self","wall","table")),
                "inspect additional contact")
        for j, link in enumerate(strict_contacts.LINKS):
            add("v4_contact", "green_bridge_force", "N", "diagnostic only", 441,
                force[:,j], force[:,j] > 0, link)
    return rows


def collect(raw, table):
    manifest = audit.load(table.with_name(table.stem+"-summary.json"))
    seeds = manifest["seeds"]
    pairs.selection(seeds, manifest["indices"], True)
    require(manifest["transfer_check"] and manifest["model_sha256"] == pairs.TRANSFER_MODEL
            and manifest["input_sha256"] == pairs.TRANSFER_INPUT_SHA
            and manifest["build_sha256"] == pairs.TRANSFER_BUILDS, "wrong transfer audit")
    families = pairs.transfer_inputs()
    with table.open(encoding="utf-8-sig", newline="") as f:
        paired = list(csv.DictReader(f))
    require(len(paired) == manifest["n"] == len(seeds)*24 and
            [r["case"] for r in paired] == [f"{s}-{i}" for s in seeds for i in pairs.IDS],
            "expected all ordered transfer cases")
    output = []
    for seed, pin in zip(seeds, manifest["trial_sha256"], strict=True):
        for run, tag in (("a","control_"), ("t","candidate_")):
            root = raw/f"x{run}{seed%100:02d}"
            trial = audit.load(root/"trial.json")
            sources = trial["source_sha256"]
            require(sources["model.npz"] == pairs.TRANSFER_MODEL
                    and all(sources[k] == v for k,v in manifest[tag+"code"].items()), "source mismatch")
            report = audit.load(root/"summary.json")
            require(pin["seed"] == trial["seed"] == report["seed"] == seed and trial["indices"] == pairs.IDS and
                    pin[tag[:-1]] == report["protocol_sha256"] == audit.yaw.replay.digest(root/"trial.json"),
                    "trial mismatch")
            require([r["index"] for r in report["episodes"]] == pairs.IDS, "incomplete batch")
            for row in report["episodes"]:
                i = row["index"]
                pair = paired[seeds.index(seed)*24+i-pairs.IDS[0]]
                folder = root/f"ep{i:03d}"
                path = folder/"trace.npz"
                require(row == audit.load(folder/"summary.json")
                        and row["seed"] == families[seed,i] == int(pair["family_seed"])
                        and row["trace_sha256"] == pair[tag+"trace_sha256"] == audit.yaw.replay.digest(path),
                        "episode or trace mismatch")
                with np.load(path, allow_pickle=False) as trace:
                    output.extend(inspect(row, dict(trace), pair, tag))
    return sorted(output, key=lambda r:(r["case"], r["arm"], r["stage"], r["metric"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "pairs", "out"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    rows = collect(args.raw, args.pairs)
    require(rows, "no failures or contacts to describe")
    with args.out.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "diagnostic rows", len({(r["case"],r["arm"]) for r in rows}), "arm-cases")


if __name__ == "__main__":
    main()
