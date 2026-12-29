"""Per-gate events from independently audited righting runs.

Use the same master clock for both arms. A slide and a return push need
different reference directions. Never take a contact sample from the next
stage or infer an unrecorded force. Task outcomes come from the audit.
"""
from __future__ import annotations

import numpy as np

from . import audit, gate_compare as gate
from .audit import require
from .side_reposition import RECHECK


def _parts(row):
    slide = row.get("reposition")
    if slide:
        yield "reposition", 1, RECHECK, slide["gate"], slide["first"]
    yield "main", RECHECK+1 if slide else 1, gate.END, row["gate"], row["plan"]


def events(row, trace, fields, decisions):
    """Report the two gate/first-touch windows, including cancelled gates.

    Each stage uses its own active finger. A missing post-gate hit has no
    window. A boundary-truncated hit has fewer than five real samples.
    """
    fields.update(reposition_first_touch=None, reposition_finger=None,
                  reposition_gate_xy_mm_s=None, reposition_touch_samples=None,
                  reposition_window_complete=None)
    for phase, lo, hi, record, plan in _parts(row):
        step = record.get("step")
        passed = bool(record.get("passed", False))
        require((step is None and not passed) or (type(step) is int and lo <= step <= hi),
                "gate outside its phase")
        finger, direction = None, (None, None)
        touch = None
        if step is not None:
            finger, direction = plan["active"], plan["push_dir_xy"]
            require(finger in ("left","right"), "unknown active finger")
            if passed:
                col = 3 if finger == "left" else 4
                hits = np.flatnonzero(trace["contacts"][step+1:hi+1,col] > 0)
                if len(hits):
                    touch = step+1+int(hits[0])
        window = [] if touch is None else list(range(max(lo,touch-2), min(hi,touch+2)+1))
        complete = int(len(window)==5) if window else None
        anchors = sorted({s for s in decisions if lo <= s <= hi})
        # Reuse the continuous per-step measurements. Supply the window as
        # explicit samples so gate.events never requests data past the phase.
        context = dict(gate_step=step, pushed=int(passed), finger=finger, first_touch=None)
        obs = gate.events(dict(plan=plan, alarms=row.get("alarms", [])), trace,
                          context, sorted(set(anchors).union(window)))
        samples = {a["step"]:a for a in obs}
        if phase == "main":
            require((fields["gate_step"], fields["pushed"], fields["first_touch"]) ==
                    (step, int(passed), touch), "main gate differs from audit")
            fields.update(main_touch_samples=len(window), main_window_complete=complete)
            for key in ("gate_xy_mm_s","advance_mm","peak_turn_deg","peak_yaw_deg"):
                fields[key] = context[key]
        else:
            fields.update(reposition_first_touch=touch, reposition_finger=finger,
                          reposition_gate_xy_mm_s=context["gate_xy_mm_s"],
                          reposition_touch_samples=len(window), reposition_window_complete=complete)
        for event, steps in (("gate",anchors), ("touch",window)):
            for s in steps:
                yield dict(samples[s], phase=phase, gate_step=step, active=finger,
                           push_dir_x=direction[0], push_dir_y=direction[1],
                           event=event, first_touch=touch, window_samples=len(window),
                           window_complete=complete, touch_offset=s-touch if event=="touch" else None)


def pair(i, control, adjusted):
    """Preserve #72 pairing and metrics while extending the shared event clock."""
    require(control[2]==adjusted[2], "different scene, model or library sources")
    r,t,before = gate.read(*control[:2])
    u,v,after = gate.read(*adjusted[:2])
    seed = control[1]["pilot_seed"]
    require(seed==adjusted[1]["pilot_seed"] and r["seed"]==u["seed"], "different seeds")
    identity = dict(pilot_seed=seed, index=i, family_seed=r["seed"])
    decisions = {gate.START}
    for row in (r,u):
        decisions.update(g["step"] for _,_,_,g,_ in _parts(row) if g)
    detail = []
    for arm, row, data, fields in (("control",r,t,before), ("adjusted",u,v,after)):
        detail.extend(dict(**identity,arm=arm,**e) for e in events(row,data,fields,decisions))
    start = r["initial_state_sha256"]==u["initial_state_sha256"]
    commands = np.array_equal(t["commands"][:gate.START],v["commands"][:gate.START])
    physical = all(np.array_equal(t[k][:gate.START+1],v[k][:gate.START+1]) for k in gate.CHANNELS)
    match = dict(**identity, same_start=int(start), same_command_174=int(commands),
                 same_physics_174=int(physical), strict=int(start and commands and physical),
                 same_front=int(r["frame_sha256"]["step0000-front"]==u["frame_sha256"]["step0000-front"]),
                 same_pose=int(all(r["input"].get(k)==u["input"].get(k) for k in audit.POSE)))
    for label, fields in (("before",before),("after",after)):
        match.update({label+"_"+k:x for k,x in fields.items()})
    match["delta_stacked"] = after["stacked"]-before["stacked"]
    for key in gate.METRICS:
        match["delta_"+key] = after[key]-before[key] if before["stacked"] and after["stacked"] else None
    return match,detail


def compare(control, adjusted, indices=None):
    requested = gate.IDS if indices is None else list(indices)
    require(requested and set(requested)<=set(gate.IDS) and list(control)==list(adjusted)==requested,
            "missing, unexpected or reordered pairs")
    pairs, samples = [], []
    for i in requested:
        result, detail = pair(i,control[i],adjusted[i])
        pairs.append(result)
        samples.extend(detail)
    scope = "selected development cases" if indices is not None else "complete development set"
    return pairs, samples, dict(scope=scope, all_pairs=gate.summarize(pairs),
                               strict_prefix=gate.summarize([r for r in pairs if r["strict"]]))
