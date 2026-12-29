"""CPU-only validation and scoring of House Assembly fixed-case evidence."""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.analysis import toy_blocks_metrics as t039

BLOCKS = ("green_block", "red_block")
CAMERAS = ("front", "wrist")


class InvalidCase(ValueError):
    """A measurement or scene mismatch, not a policy failure."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(obj: dict) -> str:
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def case_seed(seed: int, case_id: str) -> int:
    """Key by ID, not loop position, so a one-case retry uses the same reset."""
    return int(sha256(f"{seed}/{case_id}".encode())[:8], 16) & 0x7fff_ffff


def _array(x, shape, field):
    value = np.asarray(x)
    if value.shape != shape or value.dtype.kind not in "iuf" or not np.isfinite(value).all():
        raise InvalidCase(f"Missing or invalid {field}, expected finite shape {shape}")
    return value


def read_cases(path: Path) -> tuple[list[dict], dict]:
    raw = path.read_bytes()
    payload = json.loads(raw)
    normalized = raw.replace(b"\r\n", b"\n")
    manifest = path.with_name("sha256.json")
    digest = sha256(raw)
    expected = json.loads(manifest.read_bytes()).get(path.name) if manifest.is_file() else None
    if expected is not None and expected not in {digest, sha256(normalized), sha256(normalized.replace(b"\n", b"\r\n"))}:
        raise ValueError("Split does not match its SHA-256 manifest")
    if path.name in {"dev_cases.json", "heldout_cases.json"} and expected is None:
        raise ValueError("Missing SHA-256 manifest entry for frozen split")
    cases = payload["cases"]
    if not isinstance(cases, list) or not cases or type(payload["count"]) is not int or payload["count"] != len(cases):
        raise ValueError("Invalid split count")
    if type(payload["seed"]) is not int or not (0 <= payload["seed"] < 2**31):
        raise ValueError("Invalid split seed")
    seen = set()
    for case in cases:
        for key in ("case_id", "category", "instruction"):
            if not isinstance(case.get(key), str) or not case[key].strip():
                raise ValueError(f"Invalid {key}")
        if case["case_id"] in seen:
            raise ValueError(f"Duplicate case ID {case['case_id']}")
        seen.add(case["case_id"])
        for key in ("green_xy", "red_xy", "lighting"):
            _array(case.get(key), (2,), key)
        if "delta_xy" in case:
            delta = np.subtract(case["red_xy"], case["green_xy"])
            if not np.allclose(delta, _array(case["delta_xy"], (2,), "delta_xy"), rtol=0, atol=1e-6):
                raise ValueError("Inconsistent delta_xy")
    return cases, {
        "cases_file": str(path), "cases_sha256": digest, "cases_lf_sha256": sha256(normalized),
        "manifest_sha256": expected, "split_count": len(cases), "seed": payload["seed"],
        "split_task_id": payload.get("task_id"),
    }


def validate_start(start: dict, case: dict, seed: int) -> str:
    """Fingerprint measured geometry and initial state. Retain raw RGB digests separately."""
    if start["seed"] != seed or start["instruction"] != case["instruction"]:
        raise InvalidCase("Seed or instruction mismatch")
    if not np.allclose(_array(start["lighting"], (2,), "lighting"), case["lighting"], atol=1e-3, rtol=0):
        raise InvalidCase("Measured light does not match the requested case")
    for field in ("joint_pos", "joint_vel"):
        _array(start[field], (9,), field)
    for name, key in zip(BLOCKS, ("green_xy", "red_xy")):
        pos = _array(start["object_position"][name], (3,), name)
        # Compare the commanded reset to the case, not post-settling motion.
        reset_pos = _array(start["reset"]["object_position"][name], (3,), name)
        if np.linalg.norm(reset_pos[:2] - case[key]) > 5e-5:
            raise InvalidCase(f"{name} reset XY mismatch")
        start.setdefault("xy_drift_m", {})[name] = float(np.linalg.norm(pos[:2] - reset_pos[:2]))
        for field, size in (("object_quat_wxyz", 4), ("object_lin_vel", 3), ("object_ang_vel", 3)):
            _array(start[field][name], (size,), field)
    _array(start["robot_base"]["pos"], (3,), "robot base position")
    _array(start["robot_base"]["rot"], (4,), "robot base orientation")
    measured = {k: start[k] for k in (
        "joint_pos", "joint_vel", "instruction", "lighting", "light_color_rgb", "seed",
        "object_position", "object_quat_wxyz", "object_lin_vel", "object_ang_vel", "warmup_steps", "robot_base"
    )}
    measured["cameras"] = {}
    for name in CAMERAS:
        cam = start["cameras"][name]
        _array(cam["pos_m"], (3,), name)
        _array(cam["quat_wxyz"], (4,), name)
        _array(cam["intrinsics"], (3, 3), name)
        if cam["frame"] < 1 or cam["shape"] != [480, 640, 3] or not cam["rgb_sha256"]:
            raise InvalidCase(f"{name} missing initial RGB")
        measured["cameras"][name] = {k: cam[k] for k in ("pos_m", "quat_wxyz", "intrinsics", "shape", "update_period_s")}
    return fingerprint(measured)


def score_trace(trace: dict, step_dt: float, success: bool) -> dict:
    """T039 evaluates step zero through and including the first sustained success."""
    steps = len(trace["action"])
    if not np.array_equal(trace["step"], np.arange(steps + 1)):
        raise InvalidCase("Missing or duplicate physical step")
    if not math.isfinite(step_dt) or step_dt <= 0:
        raise InvalidCase("Invalid step length")
    if not success:
        return dict(completion_time_s=None, cum_jerk_rad_s2=None, rms_jerk_rad_s3=None)
    row = dict(run_id="house", episode=0, attempt_status="succeeded", start_step=0,
               end_step=steps, first_success_step=steps, step_dt_s=step_dt, trace=[])
    for i in range(steps + 1):
        sample = dict(step=i, sim_time_s=i*step_dt)
        for field in ("joint_pos", "joint_vel"):
            values = trace.get(field)
            if values is not None and len(values) > i:
                sample[field] = values[i, :7].tolist()
        row["trace"].append(sample)
    measured = t039.evaluate({"planned": 1, "attempts": [row]})["a"]["attempts"][0]
    return dict(completion_time_s=measured[t039.TIME], cum_jerk_rad_s2=measured[t039.INTEGRAL],
                rms_jerk_rad_s3=measured[t039.RMS], missing_metrics=measured["missing_reasons"])


def events(trace: dict, open_m: float, success: bool) -> tuple[dict, str | None]:
    """Event indices refer to post-command observations, start is step zero."""
    def first(mask):
        ids = np.flatnonzero(mask)
        return int(ids[0]) if ids.size else None

    idx = trace["step"]
    raised = trace["red_position"][:, 2] - trace["red_position"][0, 2] >= 0.030
    near = trace["planar_error_m"] <= 0.030
    closing = trace["action"][:, 7] < 0
    close_cmd = first(np.r_[False, closing])
    open_cmd = first(np.r_[False, ~closing & np.maximum.accumulate(closing)])
    opened = trace["finger_open_sum_m"] >= open_m
    # Finger opening is a measured proxy, not direct object contact evidence.
    released = None if open_cmd is None else first((idx >= open_cmd) & opened & np.maximum.accumulate(~opened))
    lift = first(raised)
    approach = first(near & raised)
    displacement = np.linalg.norm(trace["green_position"][:, :2] - trace["green_position"][0, :2], axis=1)
    record = dict(first_close_command=close_cmd, first_reopen_command=open_cmd,
                  first_lift=lift, first_approach=approach, first_open_after_close=released,
                  first_sustained=int(idx[-1]) if success else None, terminal=int(idx[-1]),
                  first_open_planar_mm=None if released is None else float(trace["planar_error_m"][released]*1000),
                  peak_bridge_drift_mm=float(displacement.max()*1000))
    if success:
        reason = None
    elif record["peak_bridge_drift_mm"] > 40 or trace["green_tilt_deg"].max() > 15:
        reason = "bridge_displaced"
    elif lift is None:
        reason = "no_lift"
    elif released is None:
        reason = "no_measured_reopening"
    elif not near[released]:
        reason = "off_target_at_reopening"
    elif not near[-1] or trace["red_tilt_deg"][-1] > 15:
        reason = "drift_or_tilt_after_reopening"
    else:
        reason = "timeout_unresolved"
    return record, reason


def aggregate(records: list[dict], planned: int, split_count: int) -> dict:
    if len(records) > planned or len({r["case_id"] for r in records}) != len(records):
        raise ValueError("Duplicate or excess episode records")
    valid = [r for r in records if r["status"] in ("succeeded", "failed")]
    successes = [r for r in valid if r["succeeded"]]
    by_category = {}
    for category in sorted({r["category"] for r in records}):
        subset = [r for r in records if r["category"] == category]
        total = sum(r["status"] in ("succeeded", "failed") for r in subset)
        n_ok = sum(r["status"] == "succeeded" for r in subset)
        by_category[category] = dict(total=total, succeeded=n_ok, invalid=len(subset)-total,
                                     rate=n_ok/total if total else None)

    def average(field):
        vals = [r[field] for r in successes if r[field] is not None]
        return mean(vals) if vals else None

    return dict(
        planned_cases=planned, valid_cases=len(valid), total_cases=len(valid),
        invalid_cases=len(records)-len(valid), missing_cases=planned-len(records),
        complete=len(valid) == planned == split_count, succeeded=len(successes),
        success_rate=len(successes)/len(valid) if valid else None,
        by_category=by_category, failure_modes=dict(Counter(r["failure_mode"] for r in valid if not r["succeeded"])),
        mean_completion_time_s=average("completion_time_s"), mean_planar_error_mm=average("planar_error_mm"),
        mean_rms_jerk_rad_s3=average("rms_jerk_rad_s3"), mean_cum_jerk_rad_s2=average("cum_jerk_rad_s2"),
    )
