"""Post-hoc E contact diagnostics. No changes to actions, alarms or task scores.

Use classify(summary, trace) after the normal episode audit. Only 1..440 and
the executed follow-up are covered. A positive measured normal force counts
even if tiny. Zero-force fingertip/table contact records are reported separately.
No force is *not* proof of geometric clearance. The trace lacks individual
contacts for most pairings, friction, unloaded contact points, and continuous
collision detection between samples. Check probe.json for enabled self-contact.
"""
from __future__ import annotations

import numpy as np

LINKS = [f"panda_link{i}" for i in range(8)] + ["panda_hand", "panda_leftfinger", "panda_rightfinger"]
TARGETS = ["table", "green_block", "red_block", "wall0", "wall1", "wall2", *LINKS]
CONTACTS = ["roof_on_bridge_z_N", "bridge_on_table_z_N", "roof_on_table_z_N",
            "left_roof_N", "right_roof_N", "fingers_bridge_N", "rear_wall_N"]
END = 440


def _require(valid, what):
    if not valid:
        raise ValueError(what)


def _windows(row):
    """Inclusive completed step ranges. The gate sample itself allows no touch."""
    slide = row.get("reposition")
    if "slide_gate" in row:  # Original standalone two-gate diagnostic.
        _require(slide is None, "ambiguous slide")
        slide = dict(gate=row["slide_gate"], started=row["slide_started"], first=row["slide_plan"])
    windows = []

    def append(gate, started, plan, start, duration):
        _require(bool(gate and gate["passed"]) is started, "gate disagrees with motion")
        if gate:
            i = gate["step"]
            _require(type(i) is int and start <= i <= start+18, "wrong gate clock")
        if started:
            _require(plan["ok"] and plan["active"] in ("left", "right"), "missing active finger")
            windows.append((i+1, min(i+duration, END), int(plan["active"] == "right")))

    if slide is not None:
        append(slide["gate"], slide["started"], slide["first"], 174, 36+24)
        _require(slide["started"] or not row["gate"], "second attempt without slide")
    append(row["gate"], row["push_started"], row["plan"], 322 if slide is not None else 174, 72+174)
    return windows


def classify(row, trace):
    """Flat, CSV-ready metrics. None means the phase was not observed.

    A passive finger is the *other* finger during a permitted motion. Outside
    these windows neither finger may touch the roof during the prefix. In v4
    both fingers may touch it, and the roof may rest on the bridge. All arm
    links except fingers remain excluded from roof contact throughout.
    """
    n = row["steps"]
    _require(type(n) is int and END <= n <= 1200 and (n > END) is row["executed_followup"],
             "invalid execution length")
    _require(np.array_equal(trace["step"], np.arange(n+1)) and trace["step_dt_s"].item() == 1/60,
             "invalid contact clock")
    for k, expected in (("sensor_names", LINKS), ("target_names", TARGETS), ("contact_order", CONTACTS)):
        _require(np.array_equal(trace[k], expected), "unexpected "+k)

    def read(name, shape):
        arr = np.asarray(trace[name])
        _require(arr.shape == (n+1, *shape) and np.isfinite(arr).all(), "incomplete "+name)
        return arr

    pair = np.linalg.norm(read("pair_N", (11, 17, 3)).astype(float), axis=-1)
    direct = read("contacts", (7,))
    between = read("roof_bridge_norm_N", ())
    count = read("table_count", (2,))
    patch = read("table_patch", (2, 32, 8))
    _require(count.dtype.kind in "iu" and ((count >= 0) & (count < 32)).all(), "table contact buffer")
    _require((between >= 0).all() and (direct[:, 3:] >= 0).all(), "negative force magnitude")
    roof = np.maximum(pair[:, 9:11, 2], direct[:, 3:5])
    table = np.maximum(pair[:, :, 0].max(1), abs(patch[:, :, :, 0]).max((1, 2)))
    channels = dict(palm_roof=pair[:, 8, 2], arm_roof=pair[:, :8, 2].max(1),
                    bridge=np.maximum(pair[:, :, 1].max(1), direct[:, 5]),
                    table=table, wall=np.maximum(pair[:, :, 3:6].max((1, 2)), direct[:, 6]),
                    self=pair[:, :, 6:].max((1, 2)))
    # Physical endpoints at t=0 are warm-up evidence, not scored actions.
    active = np.full(n+1, -1)
    windows = _windows(row)
    for lo, hi, finger in windows:
        active[lo:hi+1] = finger
    passive = np.where(active == 0, roof[:, 1], np.where(active == 1, roof[:, 0], 0.))
    outside = np.where(active == -1, roof.max(1), 0.)
    prefix = dict(channels, passive_roof=passive, outside_roof=outside,
                  roof_bridge=np.maximum(between, abs(direct[:, 0])))
    result = {}

    def record(key, values, start, stop):
        observed = start is not None and start <= stop
        samples = values[start:stop+1] if observed else np.empty(0)
        hits = np.flatnonzero(samples > 0)
        result[key+"_N"] = float(samples.max()) if observed else None
        result[key+"_ticks"] = len(hits) if observed else None
        result[key+"_first"] = start+int(hits[0]) if len(hits) else None

    for phase, start, stop, groups in (("prefix", 1, END, prefix), ("v4", END+1, n, channels)):
        for name, values in groups.items():
            available = name != "passive_roof" or windows
            record(phase+"_"+name, values, start if available else None, stop)
        zero = (count.max(1) > 0) & (table == 0)
        result[phase+"_zero_force_table_ticks"] = int(zero[start:stop+1].sum()) if start <= stop else None
        record(phase+"_hazard", np.maximum.reduce(list(groups.values())), start, stop)

    # Post-gate covers everything after the first *passed* gate up to 440,
    # including the inter-gate hover and subsequent approach on two-gate runs.
    start = windows[0][0] if windows else None
    hazard = np.maximum.reduce(list(prefix.values()))
    record("post_gate_hazard", hazard, start, END)
    alarms = {a[0] for a in row["alarms"]}
    _require(all(type(i) is int and 0 <= i <= END for i in alarms), "invalid alarm step")
    result["post_gate_alarm_ticks"] = sum(i >= start for i in alarms) if windows else None
    record("post_gate_unreported", np.where(np.isin(np.arange(n+1), list(alarms)), 0., hazard), start, END)
    result["strict_clean_push_righted"] = int(row["push_started"] and row["righting"]["passed"]
                                               and not alarms and not result["prefix_hazard_ticks"])
    return result
