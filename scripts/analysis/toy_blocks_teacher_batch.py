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

BLOCKS = ("green_block", "blue_block", "red_block")


def _index(value):
    if isinstance(value, str) and value.isdecimal() and value == str(int(value)):
        value = int(value)
    if type(value) is not int or value < 0:
        raise ValueError(f"Expected a nonnegative integer, got {value!r}")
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
    start = _index(row["start_step"])
    end = _index(row["end_step"]) if row["end_step"] else None
    if start != 0 or extra.get("start_step", start) != start or extra.get("end_step", end) != end:
        raise ValueError("Mismatched reset or end step")
    if extra.get("step_dt_s", dt) != dt:
        raise ValueError("Mismatched control step")
    status = row["attempt_status"] or "unknown"
    if status == "success":
        status = "succeeded"
    first = _index(row["first_success_step"]) if row["first_success_step"] else None
    source = json.loads(row.get("missing_reasons") or "{}")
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
            raise ValueError("Conflicting measured outcomes")
        if first is not None and first != extra.get("first_success_step"):
            raise ValueError("Conflicting first success steps")
        status, first = extra["attempt_status"], extra.get("first_success_step")
        reasons.update(extra.get("missing_reasons", {}))
    elif "first_success_step" in extra:
        raise ValueError("Clock evidence must include attempt_status")
    if status not in ("succeeded", "failed", "aborted", "unknown", "running"):
        raise ValueError(f"Invalid attempt status {status!r}")
    if first is not None:
        first = _index(first)
        elapsed = first * dt
        if (
            status != "succeeded"
            or end is None
            or first > end
            or (elapsed > 60 and not math.isclose(elapsed, 60, rel_tol=1e-12))
        ):
            raise ValueError("Invalid first success step or outside the 60 s limit")
    elif status == "succeeded":
        reasons.setdefault("first_success_step", "not_observed")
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
    if len(attempts) > _index(planned) or not side.keys() <= attempts.keys():
        raise ValueError("Too many attempts or unmatched external evidence")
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
        for name in BLOCKS:
            reset[name] = _body(name, obs["objects"].get(name, {}), measured.get(name))
        reset["storage_box"] = _body("storage_box", obs.get("storage_box", {}), measured.get("storage_box"))
        entry = dict(
            run_id=run,
            round_id=rnd,
            env_id=env,
            reset=reset,
            lighting=obs.get("lighting"),
            instruction=obs.get("instruction"),
            trace=extra.get("trace"),
            **_clock(row, extra, dt),
        )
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
