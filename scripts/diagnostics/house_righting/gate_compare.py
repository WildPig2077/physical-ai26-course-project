"""Compare complete 60 Hz +3 mm vision pairs, never rank them.

Use --control and --adjusted in launch order. One --out path creates a paired
CSV, a sibling -events.csv and a -summary.json. An explicit --indices list is
a selected diagnostic. The same physical step is sampled on both sides at
174 and each gate decision. Touch windows are relative to each arm's first
active fingertip force. Speeds use the backward interval [step-1, step].
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from . import audit, gate_adjust, push, slide
from .audit import require
from .rollout import PILOT_SEEDS

START, END = gate_adjust.START, push.PREFIX
IDS = list(range(56, 80))
METRICS = ("completion_time_s", "cum_jerk_rad_s2", "rms_jerk_rad_s3")
CHANNELS = ("joint_pos", "joint_vel", "red_position", "green_position", "red_quat_wxyz",
            "green_quat_wxyz", "red_lin_m_s", "green_lin_m_s", "red_omega_rad_s",
            "green_omega_rad_s", "contacts", "pair_N")
FIELDS = ("plan_ok", "rejection", "gate_step", "pushed", "finger", "first_touch", "first_tip_mm",
          "clean_push_righted", "alarms", "phase1_unsafe", "wall_N", "arm_table_N", "arm_bridge_N",
          "self_N", "termination", "steps", "stacked", "supported_30", "final_peak_red_mm_s")


def launches(paths, weight, seed, adjusted):
    """Audit full launches and carry identities and step numbers into the comparison."""
    rows = {}
    for path in paths:
        results = audit.batch(path, "vision", weight, raise_mm=3, pilot_seed=seed, gate_trim=adjusted)
        manifest = audit.load(path/"trial.json")["source_sha256"]
        common = {k:v for k,v in manifest.items() if k not in audit.ARCHIVED and k!="gate_adjust.py"}
        common["archived"] = any(manifest.get(k)==v[0] for k,v in audit.ARCHIVED.items())
        for result in results:
            i = result["index"]
            require(i not in rows and result["complete_launch"], "duplicate case or incomplete launch")
            rows[i] = path/f"ep{i:03d}", result, common
    return rows


def read(folder, result):
    row = audit.load(folder/"summary.json")
    require(row["trace_sha256"]==audit.yaw.replay.digest(folder/"trace.npz"), "trace changed after audit")
    with np.load(folder/"trace.npz", allow_pickle=False) as f:
        t = dict(f)
    score = audit.yaw.evidence.score_trace(t, 1/60, result["stacked"])
    require(not score.get("missing_metrics"), "missing measured T039 metric")
    info = row.get("gate_trim", {})
    fields = {k:result[k] for k in FIELDS}
    fields.update({k:score[k] for k in METRICS})
    fields.update(trim_active=int(bool(info and any(info["delta_rad"]))),
                  j1_trim_mrad=1000*info["delta_rad"][0] if info else None,
                  j3_trim_mrad=1000*info["delta_rad"][1] if info else None)
    return row, t, fields


def palms(targets, q0):
    """Index 0 is the measured start. FK from positions alone does not use finger width."""
    arm = np.vstack((q0[:7], np.asarray(targets, float)[:,:7]))
    return 1000*push._hulls(np.column_stack((arm, np.full((len(arm),2), push.p.OPEN))))[0]


def events(row, t, fields, decisions):
    """Palm and roof centre motion. These traces do not identify either contact patch."""
    i, touch = fields["gate_step"], fields["first_touch"]
    q0 = t["joint_pos"][0]
    nominal, target = (palms(t[k],q0) for k in ("nominal_arm","commands"))
    measured = np.asarray(t["link_pos_m"][:END+1,8],float)*1000
    roof = np.asarray(t["red_center_m"][:END+1],float)*1000
    steps = [("gate",s) for s in decisions]
    fields["gate_xy_mm_s"] = None
    for name in ("advance_mm","peak_turn_deg","peak_yaw_deg"):
        fields[name] = None
    if i is not None:
        d = np.asarray(row["plan"]["push_dir_xy"], float)
        require(d.shape==(2,) and np.isclose(d@d,1,atol=1e-6,rtol=0), "invalid push direction")
        normal = np.array([-d[1],d[0]])
        force = t["contacts"][:END+1,3 if row["plan"]["active"]=="left" else 4]
        vertices, turn, yaw = slide.prism(t["red_quat_wxyz"][:END+1], roof)
        minimum = slide.advance(vertices,d)
        loaded = (force>0) & (t["contacts"][:END+1,2]>0) & np.logical_and.accumulate(turn<slide.BALANCE)
        if fields["pushed"]:
            m = slide.motion(t["contacts"][:END+1], t["red_center_m"][:END+1],
                             t["red_quat_wxyz"][:END+1], i, fields["finger"], d)
            for key in ("advance_mm","peak_turn_deg","peak_yaw_deg"):
                fields[key] = m[key]
    if touch is not None:
        require(fields["pushed"] and i<touch and touch+2<=END, "incomplete first touch window")
        steps.extend(("touch",s) for s in range(touch-2,touch+3))
    for event,s in steps:
        def velocity(points):
            return 60*(points[s]-points[s-1])
        observed = velocity(measured)
        xy = np.linalg.norm(observed[:2])
        if s==i:
            fields["gate_xy_mm_s"] = xy
        sample = dict(event=event, step=s, own_decision=int(s==i), passed_here=int(s==i and fields["pushed"]),
                      alarm_here=int(any(alarm[0]==s for alarm in row.get("alarms",[]))),
                      touch_offset=s-touch if event=="touch" else None,
                      nominal_xy_mm_s=np.linalg.norm(velocity(nominal)[:2]),
                      target_xy_mm_s=np.linalg.norm(velocity(target)[:2]),
                      measured_xy_mm_s=xy, measured_z_mm_s=observed[2],
                      measured_forward_mm_s=None, measured_cross_mm_s=None, roof_forward_mm_s=None,
                      roof_cross_mm_s=None, tip_z_mm=None, active_normal_N=None,
                      roof_table_N=t["contacts"][s,2], turn_deg=None, yaw_from_gate_deg=None,
                      loaded_advance_mm=None)
        if i is not None:
            sample.update(measured_forward_mm_s=observed[:2]@d, measured_cross_mm_s=observed[:2]@normal,
                          roof_forward_mm_s=velocity(roof)[:2]@d, roof_cross_mm_s=velocity(roof)[:2]@normal,
                          tip_z_mm=t["measured_finger_mm"][s,0], active_normal_N=force[s],
                          turn_deg=turn[s], yaw_from_gate_deg=(yaw[s]-yaw[i]+90)%180-90)
            if fields["pushed"] and s>i+1 and loaded[s-1] and loaded[s]:
                sample["loaded_advance_mm"] = max(0., minimum[s-1])
        yield sample


def pair(i, control, adjusted):
    require(control[2]==adjusted[2], "different scene, model or library sources")
    r,t,before = read(*control[:2])
    u,v,after = read(*adjusted[:2])
    require(r["seed"]==u["seed"], "different family seeds")
    seed = control[1]["pilot_seed"]
    require(seed==adjusted[1]["pilot_seed"], "different experiment seeds")
    identity = dict(pilot_seed=seed, index=i, family_seed=r["seed"])
    steps = sorted({START,before["gate_step"],after["gate_step"]}-{None})
    detail = []
    for arm, row, data, fields in (("control",r,t,before), ("adjusted",u,v,after)):
        detail.extend(dict(**identity,arm=arm,**event) for event in events(row,data,fields,steps))
    start = r["initial_state_sha256"]==u["initial_state_sha256"]
    commands = np.array_equal(t["commands"][:START],v["commands"][:START])
    physical = all(np.array_equal(t[k][:START+1],v[k][:START+1]) for k in CHANNELS)
    match = dict(**identity, same_start=int(start), same_command_174=int(commands),
                 same_physics_174=int(physical), strict=int(start and commands and physical),
                 same_front=int(r["frame_sha256"]["step0000-front"]==u["frame_sha256"]["step0000-front"]),
                 same_pose=int(all(r["input"].get(k)==u["input"].get(k) for k in audit.POSE)))
    for label, fields in (("before",before),("after",after)):
        match.update({label+"_"+k:x for k,x in fields.items()})
    match["delta_stacked"] = after["stacked"]-before["stacked"]
    for key in METRICS:
        match["delta_"+key] = after[key]-before[key] if before["stacked"] and after["stacked"] else None
    return match,detail


def summarize(rows):
    """All contrasts are adjusted minus control. Missing common successes stay missing."""
    def counts(field):
        return [sum(int(bool(r[arm+"_"+field])) for r in rows) for arm in ("before","after")]
    outcomes = {k:[] for k in ("neither","adjusted_only","control_only","both")}
    for r in rows:
        label = ("neither","adjusted_only","control_only","both")[2*r["before_stacked"]+r["after_stacked"]]
        outcomes[label].append(r["index"])
    medians = {}
    for metric in METRICS:
        values = [r["delta_"+metric] for r in rows if r["delta_"+metric] is not None]
        medians[metric] = float(np.median(values)) if values else None
    return dict(n=len(rows),outcomes=outcomes,
                delta_success_pp=100*sum(r["delta_stacked"] for r in rows)/len(rows) if rows else None,
                common_success_median_delta=medians,
                control_then_adjusted={field:counts(field) for field in
                    ("plan_ok","trim_active","pushed","clean_push_righted","stacked","supported_30",
                     "alarms","phase1_unsafe","wall_N","arm_table_N","arm_bridge_N","self_N")})


def compare(control,adjusted,indices=None):
    requested = IDS if indices is None else indices
    require(requested and set(requested)<=set(IDS) and list(control)==list(adjusted)==requested,
            "missing, unexpected or reordered pairs")
    results, samples = [], []
    for i in requested:
        result, detail = pair(i,control[i],adjusted[i])
        results.append(result)
        samples.extend(detail)
    report = dict(scope="selected development cases" if indices is not None else "complete development set",
                  all_pairs=summarize(results), strict_prefix=summarize([r for r in results if r["strict"]]))
    return results,samples,report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--control", type=Path, nargs="+", required=True)
    p.add_argument("--adjusted", type=Path, nargs="+", required=True)
    p.add_argument("--model-dir", type=Path, required=True)
    p.add_argument("--pilot-seed", type=int, choices=PILOT_SEEDS, default=9318)
    p.add_argument("--indices", type=int, nargs="+", help="Explicit selected-case diagnostic in launch order")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    out = args.out
    events_path = out.with_name(out.stem+"-events.csv")
    summary = out.with_name(out.stem+"-summary.json")
    require(out.suffix==".csv" and not any(p.exists() for p in (out,events_path,summary)), "need fresh outputs")
    weight = args.model_dir/"model.npz"
    control = launches(args.control,weight,args.pilot_seed,False)
    adjusted = launches(args.adjusted,weight,args.pilot_seed,True)
    rows,detail,report = compare(control,adjusted,args.indices)
    for path,records in ((out,rows),(events_path,detail)):
        with path.open("x",encoding="utf-8",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=list(records[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    report.update(pilot_seed=args.pilot_seed, raise_mm=3, kind="vision")
    with summary.open("x",encoding="utf-8") as f:
        json.dump(report,f,allow_nan=False,indent=2)
        f.write("\n")
    print(report["scope"],report["all_pairs"]["outcomes"])


if __name__=="__main__":
    main()
