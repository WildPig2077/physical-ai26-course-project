"""Read actual LeRobot commands and summarize physical House Assembly replays."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

BLOCKS = ("green_block", "red_block")
CONTACTS = ("roof_on_bridge_z_N", "bridge_on_table_z_N", "roof_on_table_z_N",
            "left_roof_N", "right_roof_N", "fingers_bridge_N", "rear_wall_N")
MEASURES = ("span_offset_m", "thick_offset_m", "up_offset_m", "planar_error_m", "support_gap_m",
            "lowest_gap_m", "green_tilt_deg", "red_tilt_deg", "yaw_align_deg", "green_speed_m_s",
            "red_speed_m_s", "finger_open_sum_m", "tcp_clearance_m", "measurement_valid")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, record):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def read_dataset(root: Path):
    """Fail on gaps, inconsistent widths, shifted timestamps or malformed actions."""
    import pyarrow.parquet as pq

    meta = json.loads((root / "meta/info.json").read_bytes())
    if meta.get("fps") != 60 or any(type(meta.get(key)) is not int or meta[key] < 1
                                   for key in ("total_episodes", "total_frames")):
        raise ValueError("Expected a nonempty 60 Hz LeRobot batch")
    text = {}
    for task in pq.read_table(root / "meta/tasks.parquet").to_pylist():
        key, instruction = task.get("task_index"), task.get("__index_level_0__")
        if (type(key) is not int or key < 0 or key in text
                or not isinstance(instruction, str) or not instruction.strip()):
            raise ValueError("Expected unique task indices and nonempty instructions")
        text[key] = instruction
    paths = sorted((root / "data").rglob("*.parquet"))
    if not paths:
        raise ValueError("Missing demonstration data shards")
    fields = {"state": ("observation.state", 9), "action": ("action", 8), "light": ("lighting.rect_light", 2),
              **{name: ("object_position." + name, 3) for name in BLOCKS}}
    table = pq.read_table(paths)
    ids = ("index", "episode_index", "frame_index", "task_index")
    required = {*ids, "timestamp", *(column for column, _ in fields.values())}
    if missing := required.difference(table.column_names):
        raise ValueError(f"Missing demonstration fields: {sorted(missing)}")
    if (len(table) != meta["total_frames"] or not np.array_equal(table["index"], np.arange(len(table)))
            or any(np.asarray(table[k]).dtype.kind not in "iu" for k in ids)):
        raise ValueError("Expected a complete ordered dataset with integer IDs")
    arrays = {}
    for name, (column, size) in fields.items():
        data = np.asarray(table[column].to_pylist(), dtype=np.float32)
        if data.shape != (len(table), size) or not np.isfinite(data).all():
            raise ValueError(f"Invalid {column} values")
        arrays[name] = data
    if not np.isin(arrays["action"][:, -1], [-1, 1]).all():
        raise ValueError("Expected -1/+1 gripper commands")
    eps = np.asarray(table["episode_index"])
    if np.any(eps[1:] < eps[:-1]):
        raise ValueError("Episodes are out of recording order")
    episodes = {}
    for ep in range(meta["total_episodes"]):
        indices = np.flatnonzero(eps == ep)
        frames = np.arange(len(indices))
        if (len(indices) == 0 or not (np.diff(indices) == 1).all()
                or not np.array_equal(np.asarray(table["frame_index"])[indices], frames)
                or not np.allclose(np.asarray(table["timestamp"])[indices], frames / 60, atol=1e-5, rtol=0)):
            raise ValueError(f"Corrupt frame sequence in episode {ep}")
        row = {k: v[indices] for k, v in arrays.items()}
        tasks = np.unique(np.asarray(table["task_index"])[indices])
        if len(tasks) != 1 or not (row["light"] == row["light"][0]).all():
            raise ValueError(f"Changing instruction or lighting in episode {ep}")
        if tasks[0] not in text:
            raise ValueError(f"Unknown task index in episode {ep}")
        row["id"] = ep
        row["case"] = dict(green_xy=row["green_block"][0, :2].tolist(), red_xy=row["red_block"][0, :2].tolist(),
                           lighting=row["light"][0].tolist(), instruction=text[tasks[0]])
        episodes[ep] = row
    if sum(len(v["action"]) for v in episodes.values()) != len(table):
        raise ValueError("Unexpected episode IDs in dataset")
    sources = {p.relative_to(root).as_posix(): digest(p) for p in [*paths, root / "meta/info.json", root / "meta/tasks.parquet"]}
    return episodes, sources


def first(mask):
    ids = np.flatnonzero(mask)
    return int(ids[0]) + 1 if len(ids) else None


def stacked(m):
    """NumPy equivalent of success.house_stacked_instant for valid, finite measurements.

    Keep both replay and paired audits usable without Isaac Lab or torch.
    Boundary tests compare these rules directly against the simulation.
    """
    dz = 0.019277 + 0.017678
    return (
        (np.abs(m["span_offset_m"]) <= .015) & (np.abs(m["thick_offset_m"]) <= .012)
        & (m["up_offset_m"] >= dz-.006) & (m["up_offset_m"] <= dz+.008)
        & (m["support_gap_m"] <= .001) & (m["lowest_gap_m"] >= -.001)
        & (m["green_tilt_deg"] <= 10) & (m["red_tilt_deg"] <= 10) & (m["yaw_align_deg"] <= 15)
        & (m["finger_open_sum_m"] >= .065) & (m["tcp_clearance_m"] >= .04)
        & (m["green_speed_m_s"] < .015) & (m["red_speed_m_s"] < .015)
    )


def _validate_trace(row, trace, warmup, settle_steps, step_dt):
    """Check evidence integrity before NumPy can broadcast a shortened channel."""
    n = len(row["action"])
    if not n or type(settle_steps) is not int or settle_steps < 1 or not np.isfinite(step_dt) or step_dt <= 0:
        raise ValueError("Expected a nonempty replay with a positive hold length and step duration")
    if warmup.ndim != 1 or not len(warmup):
        raise ValueError("Expected a one-dimensional warmup wall-force history")
    shapes = {"q": (n + 1, 9), "dq": (n + 1, 9), "action": (n, 8),
              "warmup_contacts": (len(warmup), len(CONTACTS)), **{k: (n, 13) for k in BLOCKS}}
    shapes.update({k: (n,) for k in ("step", "done", "success", "stable_steps", *CONTACTS, *MEASURES)})
    for name, shape in shapes.items():
        if name not in trace or trace[name].shape != shape:
            raise ValueError(f"Expected {name} with shape {shape}")
    if row["state"].shape != (n, 9) or any(row[k].shape != (n, 3) for k in BLOCKS):
        raise ValueError("Recorded states and block positions must match action count")
    if not np.array_equal(warmup, trace["warmup_contacts"][:, -1], equal_nan=True):
        raise ValueError("Warmup wall forces do not match the contact history")
    if trace["done"].any():
        raise ValueError("An automatic reset interrupted the replay")
    if not (np.array_equal(trace["action"], row["action"]) and np.array_equal(trace["step"], np.arange(1, n + 1))):
        raise ValueError("A recorded action was omitted, modified, reordered or duplicated")
    if not all(np.isfinite(v).all() for v in trace.values()) or not (trace["measurement_valid"] == 1).all():
        return False
    # Replay begins at step 1. The count is the distance from the last failed
    # step, or from zero if every sample passed. It continues past the threshold.
    step = trace["step"]
    count = step - np.maximum.accumulate(np.where(stacked(trace), 0, step))
    if not np.array_equal(trace["stable_steps"], count):
        raise ValueError("Consecutive stable-step count disagrees with measurements")
    if not np.array_equal(trace["success"], count >= settle_steps):
        raise ValueError("Disagreement between sustained status and time history")
    return True


def summarize(row, trace, warmup, settle_steps, step_dt):
    """The recorded joint state precedes an action. Object positions follow it."""
    valid = _validate_trace(row, trace, warmup, settle_steps, step_dt)
    n = len(row["action"])
    passed = trace["success"].astype(bool)
    counts_valid = np.isfinite(trace["stable_steps"]).all()
    qerr = np.abs(trace["q"][:-1, :7] - row["state"][:, :7])
    poserr = {name: np.linalg.norm(trace[name][:, :3] - row[name], axis=1) * 1000 for name in BLOCKS}
    touch = (trace["left_roof_N"] > 0) & (trace["right_roof_N"] > 0)
    supported = ((trace["roof_on_bridge_z_N"] > 0) & (trace["bridge_on_table_z_N"] > 0)
                 & (trace["roof_on_table_z_N"] == 0) & (trace["left_roof_N"] == 0)
                 & (trace["right_roof_N"] == 0) & (trace["fingers_bridge_N"] == 0))
    step = first(passed) if valid else None
    end = slice(-settle_steps, None)
    lift = trace["red_block"][:, 2] - row["red_block"][0, 2]
    output = dict(episode_index=row["id"], num_frames=n,
                  action_sha256=hashlib.sha256(trace["action"].astype("<f4").tobytes()).hexdigest(),
                  valid=bool(valid), first_sustained_step=step,
                  first_sustained_s=None if step is None else step*step_dt,
                  final_sustained_ok=bool(passed[-1]) if valid else None,
                  final_stable_steps=int(trace["stable_steps"][-1]) if counts_valid else None,
                  max_stable_steps=int(trace["stable_steps"].max()) if counts_valid else None,
                  first_bilateral_step=first(touch), first_lift_30mm_step=first(lift >= .03),
                  peak_lift_mm=float(lift.max()*1000), bilateral_steps=int(touch.sum()),
                  warmup_wall_peak_N=float(warmup.max(initial=0)), action_wall_steps=int((trace["rear_wall_N"] > 0).sum()),
                  peak_wall_N=float(trace["rear_wall_N"].max()), first_wall_step=first(trace["rear_wall_N"] > 0),
                  last_terminal_support_steps=int(supported[end].sum()), verified_physical_end=bool(
                      valid and passed[-1] and supported[end].all() and len(passed) >= settle_steps),
                  terminal_roof_load_N=float(np.median(trace["roof_on_bridge_z_N"][end])),
                  terminal_table_load_N=float(np.median(trace["bridge_on_table_z_N"][end])),
                  max_start_error_rad=float(qerr[0].max()), recorded_j3_rad=float(row["state"][0, 2]),
                  observed_j3_rad=float(trace["q"][0, 2]), initial_max_speed_rad_s=float(abs(trace["dq"][0, :7]).max()),
                  first_five_max_error_rad=float(qerr[:5].max()), q_mae_rad=float(qerr.mean()),
                  max_q_error_rad=float(qerr.max()),
                  end_measurements={k: float(trace[k][-1]) for k in MEASURES if np.isfinite(trace[k][-1])})
    for name in BLOCKS:
        output[name + "_error_mm"] = {k: float(v) for k, v in zip(
            ["start", "median", "max", "end"], [poserr[name][0], np.median(poserr[name]), poserr[name].max(), poserr[name][-1]])}
    # Undefined sensor values must not become a fictitious zero or an unencodable JSON NaN.
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        if isinstance(value, float) and not np.isfinite(value):
            return None
        return value
    return clean(output)
