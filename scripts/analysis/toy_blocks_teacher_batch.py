"""Convert a reconciled T004 recording to T039 JSON without modifying the recorder.

python scripts/analysis/toy_blocks_teacher_batch.py DIR --planned 4 [--evidence measurements.json]
DIR contains batch.json, attempts.csv and scenes.jsonl. Pass the predeclared count of
new slots, including unstarted ones. Run T012 separately for dataset reconciliation.
Optional measurements are a JSON list keyed by run_id, round_id, env_id. Each entry
can supply AttemptClock.finish() fields, trace samples, case_id, repeat_id, physics_version,
control_version and reset.storage_box (local XYZ, wxyz, linear and angular velocity).
"""

import argparse
import csv
import json
import math
from pathlib import Path
import warnings

BLOCKS = ("green_block", "blue_block", "red_block")


def _index(value, field="index"):
    if isinstance(value, str) and value.isdecimal() and value == str(int(value)):
        value = int(value)
    if type(value) is not int or value < 0:
        raise ValueError(f"Expected a nonnegative integer for {field}, got {value!r}")
    return value


def _key(row):
    if "episode" in row:
        raise ValueError("A teacher attempt cannot use a Rollout episode key")
    return row["run_id"], _index(row["round_id"]), _index(row["env_id"])


def _by_key(rows):
    result = {}
    for row in rows:
        key = _key(row)
        if key in result:
            raise ValueError(f"Duplicate attempt {key}")
        result[key] = row
    return result


def _body(name, obj, extra):
    # Same pairing-only rounding rule as RolloutMeasurements. Never alter trace[0].
    state = []
    for field, size in (("pos", 3), ("rot", 4), ("linear_velocity_m_s", 3), ("angular_velocity_rad_s", 3)):
        values = obj.get(field)
        if not isinstance(values, list) or len(values) != size:
            break
        state.extend(values)
    if name != "storage_box" and len(state) < 13:
        return None  # Missing block state excludes pairing, not the outcome itself.
    if extra is not None:
        # The two sources refer to the same reset buffer. q and -q encode the same rotation.
        if (
            len(state) < 7
            or len(extra) != 13
            or extra[:3] != state[:3]
            or extra[7 : len(state)] != state[7:]
            or extra[3:7] not in (state[3:7], [-v for v in state[3:7]])
        ):
            raise ValueError(f"Conflicting {name} reset state")
        if name == "storage_box":
            state = extra
    if len(state) != 13:
        return None
    q = state[3:7]
    norm = math.hypot(*q)
    if abs(norm - 1.0) <= 0.001:
        return state[:3] + [x / norm for x in q] + state[7:]
    return state


def _clock(row, extra, dt):
    start = _index(row["start_step"], "start_step")
    end = _index(row["end_step"], "end_step") if row["end_step"] else None
    if start != 0 or extra.get("start_step", start) != start:
        raise ValueError(f"Mismatched start_step: recording={start}, evidence={extra.get('start_step')}")
    if extra.get("end_step", end) != end:
        raise ValueError(f"Mismatched end_step: recording={end}, evidence={extra['end_step']}")
    if extra.get("step_dt_s", dt) != dt:
        raise ValueError(f"Mismatched step_dt_s: recording={dt}, evidence={extra['step_dt_s']}")
    status = row["attempt_status"] or "unknown"
    if status == "success":
        status = "succeeded"
    first = _index(row["first_success_step"], "first_success_step") if row["first_success_step"] else None
    source = json.loads(row.get("missing_reasons") or "{}")
    if not isinstance(source, dict):
        raise ValueError("Expected an object in missing_reasons")
    valid = ("succeeded", "failed", "aborted", "unknown", "running")
    if status not in valid:
        raise ValueError(f"Invalid attempt_status {status!r}")
    # Legacy batches used "success"/"failed" for the final mask even when no
    # first-hit measurement existed. Those labels cannot establish timed outcomes.
    if (
        status in ("succeeded", "failed")
        and first is None
        and source.get("first_success_step") == "not_measured_by_attempt_tracking"
    ):
        status = "unknown"
    reasons = {}
    if "attempt_status" in extra:
        if not {"start_step", "end_step", "step_dt_s", "first_success_step"} <= extra.keys():
            raise ValueError("Incomplete clock evidence")
        if status in ("succeeded", "failed") and status != extra["attempt_status"]:
            raise ValueError(
                f"Conflicting measured outcomes: attempt_status {status} vs {extra['attempt_status']}"
            )
        if first is not None and first != extra.get("first_success_step"):
            raise ValueError(f"Conflicting first_success_step: {first} vs {extra['first_success_step']}")
        status, first = extra["attempt_status"], extra.get("first_success_step")
        reasons.update(extra.get("missing_reasons", {}))
    elif "first_success_step" in extra:
        raise ValueError("Clock evidence must include attempt_status")
    if status not in valid:
        raise ValueError(f"Invalid evidence attempt_status {status!r}")
    if first is not None:
        first = _index(first, "first_success_step")
        elapsed = first * dt
        if (
            status != "succeeded"
            or end is None
            or first > end
            or (elapsed > 60 and not math.isclose(elapsed, 60, rel_tol=1e-12))
        ):
            raise ValueError(f"Invalid first_success_step={first} for {status}, end_step={end}, limit=60 s")
    elif status == "succeeded":
        reasons.setdefault("first_success_step", source.get("first_success_step", "not_observed"))
    elif status == "unknown":
        reasons.setdefault("attempt_status", source.get("attempt_status", "task_outcome_not_measured"))
    return dict(
        start_step=start,
        end_step=end,
        step_dt_s=dt,
        first_success_step=first,
        attempt_status=status,
        missing_reasons=reasons,
    )


def _physics_clock(meta, extra, dt):
    """Only control-step boundaries are sampled, including when decimation exceeds one."""
    period = extra.get("physics_dt_s")
    if period is None:
        period = meta.get("physics_dt_s")
    if period is None and "physics_steps_per_control" not in extra:
        return {}
    if type(period) not in (int, float) or not math.isfinite(period) or period <= 0:
        raise ValueError("Invalid physics_dt_s")
    if meta.get("physics_dt_s") is not None and period != meta["physics_dt_s"]:
        raise ValueError("Conflicting physics_dt_s")
    ratio = dt / period
    if not math.isfinite(ratio) or ratio < 1 or not math.isclose(ratio, round(ratio)):
        raise ValueError("Incompatible step_dt_s and physics_dt_s")
    count = round(ratio)
    recorded = extra.get("physics_steps_per_control", count)
    if type(recorded) is not int or recorded != count:
        raise ValueError("Conflicting physics_steps_per_control")
    return {"physics_dt_s": period, "physics_steps_per_control": count}


def convert(batch_dir, *, planned, evidence=()):
    """Read a single recording. No matching by row order, episode index or seed."""
    root = Path(batch_dir)
    meta = json.loads((root / "batch.json").read_text(encoding="utf-8-sig"))
    dt = meta["step_dt_s"]
    if (
        meta["schema"] != "attempt-record/v1"
        or type(dt) not in (int, float)
        or not math.isfinite(dt)
        or dt <= 0
    ):
        raise ValueError("Invalid recording schema or control step")
    with (root / "attempts.csv").open(encoding="utf-8-sig", newline="") as f:
        attempts = _by_key(csv.DictReader(f))
    with (root / "scenes.jsonl").open(encoding="utf-8-sig") as f:
        scenes = _by_key(map(json.loads, f))
    if len({s["scene_ref"] for s in scenes.values()}) != len(scenes):
        raise ValueError("Duplicate scene reference")
    side = _by_key(evidence)
    if len(attempts) > _index(planned):
        raise ValueError("Too many attempts")
    if side.keys() - attempts.keys():
        raise ValueError(f"Unmatched external evidence: {side.keys() - attempts.keys()}")
    rows = []
    for key, row in attempts.items():
        run, rnd, env = key
        if run != meta["run_id"] or not run or env >= meta["num_envs"]:
            raise ValueError(f"Invalid attempt identity {key}")
        # Validate the recording before any independent observation can supersede its label.
        if row.get("first_success_step") and row["attempt_status"] not in ("success", "succeeded"):
            raise ValueError(f"Non-successful attempt {key} has first_success_step")
        if row["attempt_status"] == "not_run":
            if key in side:
                raise ValueError(f"Unstarted attempt has evidence {key}")
            continue
        scene = scenes.pop(key, None)
        if not scene or row["scene_ref"] != scene["scene_ref"] or scene["reset"]["step"] != 0:
            raise ValueError(f"Mismatched scene for {key}")
        extra = side.get(key, {})
        obs = scene["reset"]
        measured = extra.get("reset", {})
        reset = {k: obs["robot"].get(k) for k in ("joint_pos", "joint_vel")}
        for name, values in reset.items():
            if values is not None and name in measured and measured[name] != values:
                raise ValueError(f"Conflicting {name} reset state for {key}")
        try:
            clock = _clock(row, extra, dt)
            clock.update(_physics_clock(meta, extra, dt))
            for name in (*BLOCKS, "storage_box"):
                source = obs if name == "storage_box" else obs["objects"]
                reset[name] = _body(name, source.get(name, {}), measured.get(name))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Attempt {key}: {exc}") from exc
        # Surface unresolved recorder/observer conventions without changing T039's scoring rules.
        if clock["first_success_step"] == 0:
            warnings.warn(
                f"Attempt {key}: first_success_step=0 is a reset observation, "
                "not confirmed by the post-action clock",
                stacklevel=2,
            )
        if row["attempt_status"] == "aborted" and clock["attempt_status"] == "failed":
            warnings.warn(
                f"Attempt {key}: attempt_status recorded as aborted, measured as failed "
                f"at end_step={clock['end_step']}; check the interruption and deadline",
                stacklevel=2,
            )
        entry = dict(
            run_id=run,
            round_id=rnd,
            env_id=env,
            reset=reset,
            lighting=obs.get("lighting"),
            instruction=obs.get("instruction"),
            trace=extra.get("trace"),
            **clock,
        )
        if row.get("end_reason"):
            entry["end_reason"] = row["end_reason"]
        for field in ("case_id", "repeat_id", "physics_version", "control_version"):
            value = row.get(field) or meta.get(field)
            if value is not None and field in extra and str(value) != str(extra[field]):
                raise ValueError(f"Conflicting {field} for {key}")
            entry[field] = extra.get(field, value)
            if field == "repeat_id" and field not in extra and isinstance(value, str) and value.isdecimal():
                entry[field] = _index(value)
        for field, value in reset.items():
            if value is None:
                entry["missing_reasons"][field] = "incomplete_reset_state"
        for field in (
            "case_id",
            "repeat_id",
            "physics_version",
            "control_version",
            "lighting",
            "instruction",
            "trace",
        ):
            if entry[field] is None:
                entry["missing_reasons"].setdefault(field, "not_recorded")
        rows.append(entry)
    if scenes:
        raise ValueError("Scene without a matching started attempt")
    if "started_round_count" in meta:
        expected = {(r, e) for r in range(meta["started_round_count"]) for e in range(meta["num_envs"])}
        if {(a["round_id"], a["env_id"]) for a in rows} != expected:
            raise ValueError("Missing or unexpected attempts in started rounds")
    return {"planned": _index(planned), "attempts": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_dir", type=Path)
    parser.add_argument("--planned", type=int, required=True)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    try:
        evidence = json.loads(args.evidence.read_text(encoding="utf-8-sig")) if args.evidence else []
        print(json.dumps(convert(args.batch_dir, planned=args.planned, evidence=evidence), allow_nan=False))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
