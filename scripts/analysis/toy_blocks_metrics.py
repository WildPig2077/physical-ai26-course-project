"""T039 offline metrics for one evaluation batch or two matched batches (A minus B).

See docs/entry-level/toy-blocks-metrics.md for the normalized input. No simulator,
policy, recorder, or public rollout log is imported or modified here.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

import numpy as np

TIME = "completion_s"
RMS = "rms_jerk_rad_s3"
INTEGRAL = "integrated_jerk_rad_s2"
METRICS = (TIME, RMS, INTEGRAL)
RESULTS = {"succeeded": "S", "failed": "F", "aborted": "A"}
MISSING = {"unknown", "not_run", "running", None}
OBJECTS = ("green_block", "blue_block", "red_block", "storage_box")


def _index(x):
    return type(x) is int and x >= 0


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def _number(x):
    return type(x) in (float, int) and math.isfinite(x)


def _vector(x, length):
    return isinstance(x, list) and len(x) == length and all(map(_number, x))


def _attempt_key(row):
    run = row.get("run_id")
    if "episode" in row and "round_id" in row:
        raise ValueError("Do not supply both episode and round_id for one attempt")
    if _text(run):
        if _index(row.get("episode")):
            return run, row["episode"]
        if _index(row.get("round_id")) and _index(row.get("env_id")):
            return run, row["round_id"], row["env_id"]
    raise ValueError("Expected run_id and either episode or (round_id, env_id)")


def _pair_key(row):
    case, repeat = row.get("case_id"), row.get("repeat_id")
    if all(_text(x) or _index(x) for x in (case, repeat)):
        return case, repeat
    return None


def _window(row, count):
    """Refuse gaps and foreign samples before success. Ignore all later samples."""
    trace = row.get("trace")
    if not isinstance(trace, list) or len(trace) < count:
        raise ValueError("missing or truncated trace")
    samples = trace[:count]
    for i, sample in enumerate(samples):
        if not isinstance(sample, dict):
            raise ValueError("invalid trace sample")
        step = sample.get("step")
        if not _index(step) or step != row["start_step"] + i:
            raise ValueError("discontinuous steps")
        if sample.get("reset") and i:
            raise ValueError("reset inside trace")
        for field in ("run_id", "episode", "round_id", "env_id"):
            if field in sample and sample[field] != row.get(field):
                raise ValueError(f"trace {field} mismatch")
        t = sample.get("sim_time_s")
        if not _number(t) or not math.isclose(
            t - samples[0]["sim_time_s"], i * row["step_dt_s"], rel_tol=1e-9, abs_tol=1e-9
        ):
            raise ValueError("missing or discontinuous simulation time")
    return samples


def _jerk(samples, field, dt, order):
    if len(samples) <= order:
        raise ValueError(f"need at least {order + 1} {field} samples")
    values = [s.get(field) for s in samples]
    if not all(_vector(v, 7) for v in values):
        raise ValueError(f"missing or invalid seven-axis {field}")
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        jerk = np.diff(np.asarray(values, dtype=np.float64), n=order, axis=0) / dt**order
        if order == 2:  # measured velocity, RMS over axes and difference centers
            return float(np.sqrt(np.mean(jerk**2)))
        # Measured angle, integral of the seven-axis RMS at each center.
        return float(dt * np.sqrt(np.mean(jerk**2, axis=1)).sum())


def _measure(row):
    """Use the US1 outcome even when its supporting time series is incomplete."""
    status = row.get("attempt_status")
    if status not in RESULTS and status not in MISSING:
        raise ValueError(f"Unrecognized attempt_status: {status!r}")
    result = RESULTS.get(status, "missing")
    reasons = {}
    record = dict(
        attempt_key=_attempt_key(row),
        case_id=row.get("case_id"),
        repeat_id=row.get("repeat_id"),
        result=result,
        missing_reasons=reasons,
    )
    record.update(dict.fromkeys(METRICS))
    if row.get("missing_reasons"):
        record["source_missing_reasons"] = row["missing_reasons"]
    if result == "missing":
        reasons["result"] = status or "missing attempt_status"
    first = row.get("first_success_step")
    if result != "S":
        if first is not None:
            raise ValueError("Only a successful attempt can have first_success_step")
        return record

    start, end, dt = row.get("start_step"), row.get("end_step"), row.get("step_dt_s")
    if not (_index(start) and _index(first) and _number(dt) and dt > 0):
        reasons.update(dict.fromkeys(METRICS, "missing or invalid success clock"))
        return record
    if first < start or (end is not None and (not _index(end) or first > end)):
        raise ValueError("First success outside the attempt")
    elapsed = (first - start) * dt
    if elapsed > 60 and not math.isclose(elapsed, 60, rel_tol=1e-12):
        raise ValueError("Success exceeds the 60 s limit")
    record[TIME] = elapsed
    try:
        samples = _window(row, first - start + 1)
    except ValueError as exc:
        reasons[RMS] = reasons[INTEGRAL] = str(exc)
        return record
    for metric, field, order in ((RMS, "joint_vel", 2), (INTEGRAL, "joint_pos", 3)):
        try:
            record[metric] = _jerk(samples, field, dt, order)
        except (ValueError, ArithmeticError) as exc:
            reasons[metric] = str(exc)
    return record


def _summary(records):
    stats = {}
    for key in METRICS:
        values = [r[key] for r in records if r[key] is not None]
        stats[key] = {"n": len(values), "median": median(values) if values else None}
    return stats


def _batch(batch):
    if not isinstance(batch, dict):
        raise ValueError("Expected a batch object")
    planned, rows = batch["planned"], batch["attempts"]
    if not _index(planned) or not isinstance(rows, list) or len(rows) > planned:
        raise ValueError("Expected at most planned attempts")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Expected one object per attempt")
    records = [_measure(row) for row in rows]
    if len({r["attempt_key"] for r in records}) != len(records):
        raise ValueError("Duplicate attempt key")
    # A switch of key format could count the same attempt twice under different keys.
    recording_runs = {row["run_id"] for row in rows if "round_id" in row}
    rollout_runs = {row["run_id"] for row in rows if "episode" in row}
    if recording_runs & rollout_runs:
        raise ValueError("Cannot mix recording and rollout keys for the same run_id")
    counts = Counter(r["result"] for r in records)
    s, f, a = counts["S"], counts["F"], counts["A"]
    return {
        "R": planned,
        "S": s,
        "F": f,
        "A": a,
        "N": s + f,
        "missing": planned - s - f - a,
        "unlogged": planned - len(rows),
        "success_rate": s / (s + f) if s + f else None,
        "public_formula_rate": s / planned if planned else None,
        "metrics": _summary(records),
        "attempts": records,
    }


def _mismatch(a, b, position_atol_m):
    """Compare actual reset values in local frames, never the seed or final pose."""
    for key in ("instruction", "physics_version", "control_version"):
        if not _text(a.get(key)) or a[key] != b.get(key):
            return key
    if not _number(a.get("step_dt_s")) or not _number(b.get("step_dt_s")):
        return "step_dt_s"
    if a["step_dt_s"] <= 0 or a["step_dt_s"] != b["step_dt_s"]:
        return "step_dt_s"
    for row in (a, b):
        light = row.get("lighting")
        if not isinstance(light, dict) or not light or not all(_vector(v, 2) for v in light.values()):
            return "lighting"
        if not isinstance(row.get("reset"), dict):
            return "reset"
    if a["lighting"] != b["lighting"]:
        return "lighting"
    for key in ("joint_pos", "joint_vel"):
        x, y = a["reset"].get(key), b["reset"].get(key)
        if not _vector(x, 9) or not _vector(y, 9) or x != y:
            return key
    for obj in OBJECTS:
        x, y = a["reset"].get(obj), b["reset"].get(obj)
        # Local XYZ, quaternion wxyz, linear and angular velocities.
        if not _vector(x, 13) or not _vector(y, 13):
            return obj
        if math.dist(x[:3], y[:3]) > position_atol_m or x[7:] != y[7:]:
            return obj
        q, r = x[3:7], y[3:7]
        if not math.isclose(math.hypot(*q), 1.0, abs_tol=1e-5) or (q != r and q != [-v for v in r]):
            return obj
    return None


def _candidates(batch, report):
    rows = batch["attempts"]
    counts = Counter(_pair_key(r) for r in rows)
    unique = {}
    for row, record in zip(rows, report["attempts"]):
        key = _pair_key(row)
        if key is None:
            record["unpaired"] = "missing case_id or repeat_id"
        elif counts[key] > 1:
            record["unpaired"] = "ambiguous case_id + repeat_id"
        elif record["result"] not in ("S", "F"):
            record["unpaired"] = "no S/F result"
        else:
            unique[key] = row, record
    return unique


def evaluate(a: dict, b: dict | None = None, *, position_atol_m: float = 0.0) -> dict:
    """Report each batch independently. Pair only unique keys with comparable evidence."""
    if not _number(position_atol_m) or position_atol_m < 0:
        raise ValueError("Invalid position tolerance")
    report = {"a": _batch(a)}
    if b is None:
        return report
    report["b"] = _batch(b)
    left, right = _candidates(a, report["a"]), _candidates(b, report["b"])
    pairs = []
    for key, (row, first) in left.items():
        if key not in right:
            first["unpaired"] = "no unique valid counterpart"
            continue
        other, second = right.pop(key)
        mismatch = _mismatch(row, other, position_atol_m)
        if mismatch:
            first["unpaired"] = second["unpaired"] = f"missing or different {mismatch}"
            continue
        pair = dict(case_id=key[0], repeat_id=key[1], outcome=first["result"] + second["result"])
        for metric in METRICS:
            x, y = first[metric], second[metric]
            pair[metric] = None if x is None or y is None else x - y
        pairs.append(pair)
    for _, record in right.values():
        record["unpaired"] = "no unique valid counterpart"
    outcomes = Counter(p["outcome"] for p in pairs)
    n = len(pairs)
    report["paired"] = {
        "position_atol_m": position_atol_m,
        "P": n,
        **{key: outcomes[key] for key in ("SS", "SF", "FS", "FF")},
        "unpaired_a": len(a["attempts"]) - n,
        "unpaired_b": len(b["attempts"]) - n,
        "success_delta_pp": 100 * (outcomes["SF"] - outcomes["FS"]) / n if n else None,
        "deltas": _summary(pairs),
        "pairs": pairs,
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path, help="Candidate (e.g. student) JSON")
    parser.add_argument("b", type=Path, nargs="?", help="Optional baseline (e.g. teacher) JSON")
    parser.add_argument(
        "--position-atol-m", type=float, default=0.0, help="Maximum distance per object at reset"
    )
    args = parser.parse_args()
    try:
        a = json.loads(args.a.read_text(encoding="utf-8-sig"))
        b = json.loads(args.b.read_text(encoding="utf-8-sig")) if args.b else None
        if args.b and b is None:
            raise ValueError("Expected a baseline batch object")
        result = evaluate(a, b, position_atol_m=args.position_atol_m)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
