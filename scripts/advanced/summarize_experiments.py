"""Aggregate Advanced Level House Assembly training curves and paired evaluation summaries."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter
from io import BytesIO
from itertools import combinations
from pathlib import Path
from statistics import median
from zipfile import BadZipFile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
from PIL import Image

from scripts.advanced import house_assembly_evidence as evidence
from scripts.advanced.eval_house_assembly_paired import SCALARS
from scripts.diagnostics.house_replay_data import stacked as _stacked


def _plotter():
    """Leave numerical auditing usable on lean simulation environments."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _load_train_csv(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    steps, loss, l1 = [], [], []
    with path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            steps.append(int(row["update"]))
            loss.append(float(row["loss"]))
            l1.append(float(row["l1_loss"]))
    return np.asarray(steps), np.asarray(loss), np.asarray(l1)


def _smooth(arr: np.ndarray, window: int = 25) -> np.ndarray:
    if len(arr) < window:
        return arr
    kernel = np.ones(window) / window
    return np.convolve(arr, kernel, mode="valid")


def plot_training_curves(train_runs: list[tuple[str, Path]], out_path: Path) -> None:
    plt = _plotter()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6))
    for label, run_dir in train_runs:
        csv_path = run_dir / "train.csv"
        if not csv_path.is_file():
            continue
        steps, loss, l1 = _load_train_csv(csv_path)
        sm_loss = _smooth(loss, 25)
        sm_l1 = _smooth(l1, 25)
        sm_steps = steps[len(steps) - len(sm_loss) :]
        ax1.plot(sm_steps, sm_loss, label=label, linewidth=2.0)
        ax2.plot(sm_steps, sm_l1, label=label, linewidth=2.0)
    ax1.set_title("Total Training Loss (25-step MA)")
    ax1.set_xlabel("Gradient Update")
    ax1.set_ylabel("Loss")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)
    ax2.set_title("Action L1 Loss (25-step MA)")
    ax2.set_xlabel("Gradient Update")
    ax2.set_ylabel("L1 Loss")
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=8)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


SPLITS = Path(__file__).resolve().parents[2] / "docs/advanced-level/splits"
CATEGORIES = ("in_dist_right", "gap_closure_left", "diagonal_combo", "out_of_bounds")
LABELS = ("Right", "Left", "Diagonal", "Out of bounds")
METRICS = ("completion_time_s", "cum_jerk_rad_s2", "rms_jerk_rad_s3")
MODEL_FILES = ("model/config.json", "model/model.safetensors", "stats.npz")
PROTOCOL_KEYS = (
    "task", "num_envs", "step_dt_s", "physics_dt_s", "decimation", "render_interval", "requested_aa", "actual_aa",
    "camera_period_s", "num_start_renders", "episode_length_s", "settle_steps", "device", "torch_version", "control",
    "solver_type", "scene_seed", "runtime",
)


def _digest(s):
    return isinstance(s, str) and bool(re.fullmatch(r"[0-9a-f]{64}", s))


def _verified_runtime(s):
    env = s.get("runtime")
    if not isinstance(env, dict) or not _digest(env.get("host_card_sha256")):
        return False
    cap = env.get("capability")
    versions = ("cuda", "isaaclab", "isaacsim", "lerobot", "gpu_name")
    return (
        isinstance(cap, list) and len(cap) == 2 and all(type(i) is int and i >= 0 for i in cap)
        and cap[0] > 0 and str(s.get("device")).startswith("cuda")
        and all(isinstance(env.get(k), str) and env[k].strip() for k in versions)
    )


def _fixed_split(summary):
    """Accept the two frozen project lists only. CRLF and LF have the same content."""
    for name in ("dev_cases.json", "heldout_cases.json"):
        path = SPLITS / name
        cases, info = evidence.read_cases(path)
        lf = path.read_bytes().replace(b"\r\n", b"\n")
        variants = {evidence.sha256(lf), evidence.sha256(lf.replace(b"\n", b"\r\n"))}
        if summary.get("cases_sha256") in variants:
            return name, {c["case_id"]: c for c in cases}, info
    return None, {}, {}


def _check_header(s, info):
    source = s["source_sha256"]
    model = s["model_files_sha256"]
    if s["eval_sha256"] != source["eval_house_assembly_paired.py"] or s["model_sha256"] != model["model/model.safetensors"]:
        raise ValueError("source/model hash mismatch")
    if not all(_digest(source[k]) for k in (
            "eval_house_assembly_paired.py", "house_assembly_evidence.py", "toy_blocks_metrics.py",
            "success.py", "startup.py", "house_assembly_env_cfg.py", "single_arm_franka_cfg.py")):
        raise ValueError("missing source hashes")
    if not all(_digest(model[k]) for k in MODEL_FILES):
        raise ValueError("missing model hashes")
    if type(s["action_horizon"]) is not int or s["action_horizon"] <= 0:
        raise ValueError("invalid action horizon")
    # Preserve the old 0.5 s smoke traces as diagnostic evidence. Their
    # recorded protocol predates anonymous host/GPU identification.
    settings = {k: s[k] for k in PROTOCOL_KEYS if k != "runtime" or k in s}
    if s["protocol_sha256"] != evidence.fingerprint({"settings": settings, "source": source}):
        raise ValueError("protocol content mismatch")
    if any(s[k] != info[k] for k in ("cases_lf_sha256", "split_count", "seed", "split_task_id")):
        raise ValueError("wrong split metadata")
    if (s["task"] != "HCIS-HouseAssembly-SingleArm-v0" or s["num_envs"] != 1 or
            s["scene_seed"] != s["seed"] or s["control"] != "joint_position" or
            s["decimation"] != 1 or s["settle_steps"] != 30 or
            s["step_dt_s"] != s["physics_dt_s"] or not math.isclose(s["step_dt_s"], 1/60, abs_tol=1e-9)):
        raise ValueError("wrong task, seed or command clock")


def _first_success(trace, settle_steps):
    """Count one tick per executed command. Index 0 is the unscored start."""
    consecutive = 0
    for step, ok in enumerate(_stacked(trace)[1:], start=1):
        consecutive = consecutive + 1 if ok else 0
        if consecutive == settle_steps:
            return step
    return None


def _check_success(trace, row, settle_steps):
    for k in SCALARS:
        v = trace[k]
        if v.shape != (row["steps"]+1,) or v.dtype.kind != "f" or not np.isfinite(v).all():
            raise ValueError(f"missing or invalid {k}")
    for k in ("green_speed_m_s", "red_speed_m_s", "green_tilt_deg", "red_tilt_deg", "yaw_align_deg"):
        if (trace[k] < 0).any():
            raise ValueError(f"negative {k}")
    planar = np.hypot(trace["span_offset_m"], trace["thick_offset_m"])
    if not np.allclose(trace["planar_error_m"], planar, atol=1e-7, rtol=1e-6):
        raise ValueError("planar error inconsistent with measured offsets")
    if not np.allclose(trace["finger_open_sum_m"], trace["joint_pos"][:, 7:9].sum(axis=1), atol=1e-7, rtol=0):
        raise ValueError("finger opening inconsistent with measured joints")

    first = _first_success(trace, settle_steps)
    if row["first_success_step"] != first or row["succeeded"] != (first is not None):
        raise ValueError("reported outcome disagrees with first sustained stack")
    for k in ("span_offset_m", "thick_offset_m", "planar_error_m", "up_offset_m", "support_gap_m",
              "green_tilt_deg", "red_tilt_deg", "yaw_align_deg"):
        mm = k.endswith("_m")
        if not math.isclose(row[k+"m" if mm else k], float(trace[k][-1]) * (1000 if mm else 1),
                            rel_tol=1e-6, abs_tol=1e-6):
            raise ValueError(f"inconsistent terminal {k}")
    events, failure = evidence.events(trace, .065, first is not None)
    if row["termination_reason"] == "invalid_policy_action":
        failure = "invalid_policy_action"
    if row["failure_mode"] != failure:
        raise ValueError("inconsistent failure mode")
    for k, value in events.items():
        observed = row["events"][k]
        if observed != value and not (isinstance(value, float)
                                      and math.isclose(observed, value, rel_tol=1e-6, abs_tol=1e-6)):
            raise ValueError(f"inconsistent event {k}")


def _check_episode(directory, s, row, case):
    start = row["start"]
    seed = evidence.case_seed(s["seed"], case["case_id"])
    if row["case_seed"] != seed or row["category"] != case["category"]:
        raise ValueError("case seed/category")
    if row["start_sha256"] != evidence.validate_start(start, case, seed):
        raise ValueError("start hash mismatch")
    hold = start["warmup_action"]
    if (start["warmup_steps"] != 5 or len(hold) != 8 or hold[7] != 1.0
            or not math.dist(hold[:7], start["reset"]["joint_pos"][:7]) <= 1e-5):
        raise ValueError("warmup command")
    dt, n = s["step_dt_s"], row["steps"]
    if type(n) is not int or not 0 <= n <= round(s["episode_length_s"]/dt):
        raise ValueError("invalid number of commands")
    if row["status"] != ("succeeded" if row["succeeded"] else "failed"):
        raise ValueError("outcome mismatch")
    rejected = row["termination_reason"] == "invalid_policy_action"
    if row["inferences"] != math.ceil((n + int(rejected)) / s["action_horizon"]):
        raise ValueError("inference count inconsistent with action horizon")
    if row["succeeded"]:
        if n < s["settle_steps"] or row["first_success_step"] != n or row["termination_reason"] != "sustained_stack":
            raise ValueError("success clock")
    elif rejected:
        if (n >= round(s["episode_length_s"]/dt) or row["first_success_step"] is not None
                or row["failure_mode"] != "invalid_policy_action" or row["rejected_command_step"] != n+1):
            raise ValueError("inconsistent policy failure")
    elif row["termination_reason"] != "timeout" or row["first_success_step"] is not None or n != round(s["episode_length_s"]/dt):
        raise ValueError("incomplete timeout")
    if not math.isclose(row["total_sim_time_s"], (n+start["warmup_steps"])*dt, abs_tol=1e-9):
        raise ValueError("inconsistent total time")
    path = directory / f"ep{row['episode']:03d}.npz"
    raw = path.read_bytes()
    if path.name != row["trace_file"] or evidence.sha256(raw) != row["trace_sha256"]:
        raise ValueError("trace SHA-256")
    with np.load(BytesIO(raw), allow_pickle=False) as data:
        if data["case_id"].item() != row["case_id"] or data["case_seed"].item() != seed or data["step_dt_s"].item() != dt:
            raise ValueError("foreign trace")
        trace = {k: data[k] for k in ("step", "action", "joint_pos", "joint_vel")}
        if rejected:
            bad = data["rejected_nonfinite"]
            if (bad.shape != (8,) or bad.dtype != np.bool_ or not bad.any()
                    or np.flatnonzero(bad).tolist() != row["rejected_channels"]):
                raise ValueError("invalid policy failure evidence")
        elif "rejected_nonfinite" in data:
            raise ValueError("unreported policy failure")
        if trace["action"].shape != (n, 8) or not np.isfinite(trace["action"]).all():
            raise ValueError("incomplete command trace")
        if not np.array_equal(data["episode_step"], trace["step"]+start["warmup_steps"]):
            raise ValueError("reset or discontinuous clock")
        if data["camera_order"].tolist() != list(evidence.CAMERAS) or data["camera_frames"].shape != (n+1, 2):
            raise ValueError("missing camera clock")
        for i, name in enumerate(evidence.CAMERAS):
            cam = start["cameras"][name]
            period = s["camera_period_s"][name]
            if cam["update_period_s"] != period or period < 0 or not _digest(cam["rgb_sha256"]):
                raise ValueError(f"{name} initial image metadata")
            # The evaluator hashes RGB bytes before PNG compression.
            with Image.open(directory / f"ep{row['episode']:03d}_start_{name}.png") as image:
                if (image.format != "PNG" or image.mode != "RGB" or image.size != (640, 480)
                        or evidence.sha256(image.tobytes()) != cam["rgb_sha256"]):
                    raise ValueError(f"{name} missing or altered initial RGB")
            # The sensor samples on the first physics tick reaching its period.
            cadence = max(1, math.ceil((period - 1e-6) / dt))
            if not np.array_equal(data["camera_frames"][:, i], cam["frame"] + trace["step"] // cadence):
                raise ValueError(f"{name} missing or shifted camera frame")
        for k in ("joint_pos", "joint_vel"):
            if trace[k].shape != (n+1, 9) or not np.array_equal(trace[k][0], start[k]) or not np.isfinite(trace[k]).all():
                raise ValueError(f"missing or inconsistent {k}")
        for name in ("red", "green"):
            for kind, field in (("position", "object_position"), ("quat_wxyz", "object_quat_wxyz")):
                column = data[f"{name}_{kind}"]
                if (column.shape != (n+1, 3 if kind == "position" else 4) or not np.isfinite(column).all()
                        or not np.array_equal(column[0], start[field][name + "_block"])):
                    raise ValueError(f"{name} start {kind}")
                if kind == "quat_wxyz" and (np.abs(np.linalg.norm(column, axis=1) - 1) >= 1e-3).any():
                    raise ValueError(f"invalid {name} quaternion")
                trace[f"{name}_{kind}"] = column
        trace.update({k: data[k] for k in SCALARS})
    _check_success(trace, row, s["settle_steps"])
    recomputed = evidence.score_trace(trace, dt, row["succeeded"])
    for k in METRICS:
        expected = recomputed[k]
        if expected is None and row[k] is None and not row["succeeded"]:
            continue
        if not math.isclose(row[k], expected, rel_tol=1e-8, abs_tol=1e-9):
            raise ValueError(f"{k} mismatch")


def _rate(rows):
    n = len(rows)
    ok = sum(r["succeeded"] for r in rows)
    return dict(total=n, succeeded=ok, rate=ok/n if n else None)


def audit_run(label, directory):
    """Keep descriptive counts for diagnostics, require verified rows for pairing."""
    s = json.loads((directory / "summary.json").read_bytes())
    split, expected, info = _fixed_split(s)
    issues = []
    checked = {}
    rows = s["episodes"]
    ids = Counter(r.get("case_id") for r in rows)
    episodes = Counter(r.get("episode") for r in rows)
    if not split:
        issues.append("unrecognized split")
    if not _verified_runtime(s):
        issues.append("unverified host, GPU or software versions")
    if (s.get("requested_aa") != "FXAA" or s.get("actual_aa") != 2 or s.get("num_start_renders") != 1
            or s.get("render_interval") != 1 or s.get("camera_period_s") != {k: 1/30 for k in evidence.CAMERAS}):
        issues.append("different or unverified camera protocol")
    if s.get("episode_length_s") != 20:
        issues.append(f"diagnostic horizon {s.get('episode_length_s', 'unknown')} s (20 s required)")
    elif s.get("complete") is not True:
        issues.append("diagnostic or incomplete run")
    if (set(ids) != set(expected) or any(n != 1 for n in ids.values()) or set(episodes) != set(range(len(rows)))
            or Counter(s.get("planned_ids", [])) != Counter(expected.keys())):
        issues.append("missing, duplicate or unexpected IDs")
    # JSON records can be listed in any order. Execution order is identified
    # by the actual episode index. A reset can retain solver history, so two
    # permutations of the same cases are not a controlled comparison.
    order = list(expected)
    if s.get("planned_ids") != order or any(
        type(r.get("episode")) is not int or not 0 <= r["episode"] < len(order)
        or r.get("case_id") != order[r["episode"]] for r in rows
    ):
        issues.append("execution order differs from the frozen split")
    header_ok = False
    try:
        _check_header(s, info)
        header_ok = True
    except (KeyError, ValueError, TypeError) as exc:
        issues.append(f"header: {exc}")

    outcomes = []
    for row in rows:
        key = row.get("case_id")
        if ids[key] != 1 or episodes[row.get("episode")] != 1 or type(row.get("succeeded")) is not bool:
            continue
        if row.get("status") not in (None, "succeeded", "failed"):
            continue
        outcomes.append(row)
        if not header_ok or key not in expected:
            continue
        try:
            _check_episode(directory, s, row, expected[key])
            checked[key] = row
        except (OSError, ValueError, TypeError, KeyError, IndexError, BadZipFile) as exc:
            issues.append(f"{key}: {exc}")
    if (len(checked) != len(expected) or s.get("valid_cases") != len(checked)
            or s.get("invalid_cases") != 0 or s.get("missing_cases") != 0
            or s.get("planned_cases") != len(expected) or s.get("total_cases") != len(checked)
            or s.get("succeeded") != sum(r["succeeded"] for r in checked.values())
            or s.get("success_rate") != _rate(checked.values())["rate"]):
        issues.append("unverified, invalid or missing records")
    # For legacy reports without fixed-case metadata, retain the raw
    # descriptive counts only. A corrupt trace must never be a policy loss.
    if split:
        outcomes = list(checked.values())
    invalid = sum(r.get("status") == "invalid" for r in rows)
    bundle = evidence.fingerprint({k: s["model_files_sha256"][k] for k in MODEL_FILES}) if header_ok else None
    return dict(
        label=label, split=split, protocol_sha256=s.get("protocol_sha256"), model_sha256=s.get("model_sha256"),
        bundle_sha256=bundle, runtime_verified=_verified_runtime(s),
        action_horizon=s.get("action_horizon"), step_dt_s=s.get("step_dt_s"), episode_length_s=s.get("episode_length_s"),
        planned=len(expected) or s.get("planned_cases"), recorded=len(rows), verified=len(checked),
        invalid=invalid, unverified=len(rows)-invalid-len(checked), missing_ids=sorted(set(expected)-set(ids)),
        duplicate_ids=[key for key,n in ids.items() if n > 1], issues=issues, complete=not issues,
        overall=_rate(outcomes), by_category={k: _rate([r for r in outcomes if r.get("category") == k]) for k in CATEGORIES},
        failure_modes=dict(Counter(r.get("failure_mode") or "unknown" for r in outcomes if not r["succeeded"])),
        checked=checked,
    )


def _decision(a, b, outcomes, deltas):
    """Team choice rule. One physics step is the proposed time-equivalence margin."""
    diff = outcomes["SF"] - outcomes["FS"]
    if diff:
        return (a if diff > 0 else b)["label"], "more successes"
    if not outcomes["SS"]:
        return None, "no shared success"
    for k, threshold in ((METRICS[0], a["step_dt_s"]+1e-9), (METRICS[1], 0.0)):
        delta = deltas[k]["median"]
        if abs(delta) > threshold:
            return (a if delta < 0 else b)["label"], k
    return None, "tie"


def compare(a, b):
    """Pair only actual like-for-like starts. Delta = A minus B."""
    issues = []
    if not (a["complete"] and b["complete"]):
        issues.append("one or both runs incomplete")
    same = a["split"] and a["split"] == b["split"] and a["protocol_sha256"] == b["protocol_sha256"]
    if not same:
        issues.append("different or unverified split/protocol")
    same_model = a["bundle_sha256"] == b["bundle_sha256"]
    same_horizon = a["action_horizon"] == b["action_horizon"]
    if not (a["bundle_sha256"] and b["bundle_sha256"]):
        kind = "unknown"
        issues.append("unverified model")
    elif same_model and same_horizon:
        kind = "repeatability"
    elif same_horizon:
        kind = "model"
    elif same_model:
        kind = "horizon"
        if a["split"] != "dev_cases.json" or b["split"] != "dev_cases.json":
            issues.append("horizon comparisons require the development split")
    else:
        kind = "confounded"
        issues.append("changed both model and action horizon")
    pairs = []
    for key in sorted(a["checked"].keys() & b["checked"].keys()) if same else ():
        x, y = a["checked"][key], b["checked"][key]
        if x["start_sha256"] != y["start_sha256"] or any(
            x["start"][f] != y["start"][f] for f in ("reset", "warmup_action")
        ):
            issues.append(f"{key}: initial state mismatch")
            continue
        outcome = "".join("S" if r["succeeded"] else "F" for r in (x, y))
        different_rgb = [cam for cam in evidence.CAMERAS
                         if x["start"]["cameras"][cam]["rgb_sha256"] != y["start"]["cameras"][cam]["rgb_sha256"]]
        pairs.append(dict(case_id=key, outcome=outcome, different_rgb=different_rgb,
                          **{k: x[k]-y[k] if outcome == "SS" else None for k in METRICS}))
    counts = Counter(row["outcome"] for row in pairs)
    deltas = {}
    for metric in METRICS:
        values = [r[metric] for r in pairs if r[metric] is not None]
        deltas[metric] = dict(n=len(values), median=median(values) if values else None)
    if len(pairs) != a["planned"] or len(pairs) != b["planned"]:
        issues.append("incomplete matched set")
    if issues:
        winner, rule = None, "diagnostic only"
    elif kind == "repeatability":
        winner, rule = None, "repeatability only"
    else:
        winner, rule = _decision(a, b, counts, deltas)
    return dict(a=a["label"], b=b["label"], comparison=kind, complete=not issues, issues=issues, P=len(pairs),
                rankable=not issues and kind in ("model", "horizon"),
                **{name: counts[name] for name in ("SS", "SF", "FS", "FF")},
                success_delta_pp=100*(counts["SF"]-counts["FS"])/len(pairs) if pairs else None,
                deltas=deltas, pairs=pairs, winner=winner, rule=rule,
                first_frame_differences=sum(bool(r["different_rgb"]) for r in pairs))


def report(eval_runs):
    runs = [audit_run(label, directory) for label, directory in eval_runs]
    if len({r["label"] for r in runs}) != len(runs):
        raise ValueError("Duplicate evaluation labels")
    comparisons = [compare(a, b) for a,b in combinations(runs, 2)]
    for run in runs:
        del run["checked"]
    return {"runs": runs, "comparisons": comparisons}


def plot_category_rates(runs, out_path: Path) -> None:
    plt = _plotter()
    x = np.arange(len(CATEGORIES))
    width = 0.8 / len(runs)
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    for idx, run in enumerate(runs):
        offset = (idx - (len(runs)-1)/2)*width
        rates = [run["by_category"][c]["rate"] for c in CATEGORIES]
        bars = ax.bar(x + offset, [np.nan if r is None else 100*r for r in rates], width,
                      label=run["label"] + ("" if run["complete"] else " (diagnostic)"))
        for bar, rate in zip(bars, rates):
            value = 100*rate if rate is not None else 0
            ax.text(bar.get_x()+bar.get_width()/2, value+1.5, "N/A" if rate is None else f"{value:.0f}%",
                    ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels(LABELS)
    ax.set_ylim(0, 115)
    ax.set_ylabel("Success rate (%)")
    ax.set_title("House Assembly outcomes by sampling category")
    ax.grid(True, axis="y", alpha=.3)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(.5, -0.1), ncol=2)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def _fraction(v):
    return f"{v['succeeded']}/{v['total']} ({v['rate']:.1%})" if v["total"] else "N/A"


def _num(x):
    return f"{x:+.5g}" if x is not None else "N/A"


def write_markdown_summary(result, out_path: Path) -> None:
    lines = [
        "# Advanced Level House Assembly", "",
        "Rates for fixed splits use verified success and policy failure records. Legacy rates are descriptive only.",
        "Incomplete runs are for diagnosis only. No ranking is assigned to an incomplete pair.", "",
        "| Run | Split | Status | Time limit (s) | Action horizon | Verified / planned | Invalid | Unverified | Overall | Right | Left | Diagonal | Out of bounds |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in result["runs"]:
        status = "Complete" if r["complete"] else "Incomplete"
        row = [r["label"], r["split"] or "Unknown", status, str(r["episode_length_s"] or "N/A"),
               str(r["action_horizon"] or "N/A"), f"{r['verified']}/{r['planned'] or '?'}",
               str(r["invalid"]), str(r["unverified"]), _fraction(r["overall"]),
               *[_fraction(r["by_category"][k]) for k in CATEGORIES]]
        lines.append("| " + " | ".join(row) + " |")
    lines += ["", "## Matched cases", "",
              "Every difference is A minus B. The counts cover both successful (SS), A only (SF), B only (FS) and "
              "both failed (FF). Each continuous measure uses the median of per-case differences on joint successes. "
              "Completion time excludes five shared warmup steps. The velocity-based RMS jerk is diagnostic. "
              "Exact initial RGB differences are counted "
              "separately from physical start mismatches. Repeated settings only measure repeatability. "
              "Action horizon comparisons are limited to a single checkpoint on the development split.", "",
              "| A | B | Comparison | P | SS | SF | FS | FF | Δ success (pp) | Δ time (s) | Δ angle jerk integral (rad/s²) | Δ velocity RMS jerk (rad/s³) | RGB differences | Decision |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    for p in result["comparisons"]:
        choice = f"{p['winner']} ({p['rule']})" if p["winner"] else p["rule"]
        vals = [p["a"], p["b"], p["comparison"], *[str(p[k]) for k in ("P", "SS", "SF", "FS", "FF")],
                _num(p["success_delta_pp"]), *[_num(p["deltas"][k]["median"]) for k in METRICS],
                str(p["first_frame_differences"]) if p["P"] else "N/A", choice]
        lines.append("| " + " | ".join(vals) + " |")
    lines += ["", "## Checks and failure counts", ""]
    for r in result["runs"]:
        problems = ", ".join(r["issues"][:4]) or "complete"
        fail = ", ".join(f"{k} × {n}" for k,n in r["failure_modes"].items()) or "none recorded"
        lines.append(f"- **{r['label']}** — {problems}. Failure modes — {fail}.")
    for p in result["comparisons"]:
        if p["issues"]:
            lines.append(f"- **{p['a']} / {p['b']}** — {', '.join(p['issues'][:4])}.")
    lines += ["", "See [paired_results.json](paired_results.json) for case-level differences, exclusions and denominators."]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines)+"\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize House Assembly training and evaluation runs.")
    parser.add_argument("--train", action="append", default=[], help="Format: 'Label=path/to/train_dir'")
    parser.add_argument("--eval", action="append", default=[], help="Format: 'Label=path/to/eval_dir'")
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/advanced/summary"))
    args = parser.parse_args()

    train_runs = [(s.split("=", 1)[0], Path(s.split("=", 1)[1])) for s in args.train]
    eval_runs = [(s.split("=", 1)[0], Path(s.split("=", 1)[1])) for s in args.eval]
    if train_runs:
        plot_training_curves(train_runs, args.out_dir / "training_curves.png")
    if eval_runs:
        result = report(eval_runs)
        plot_category_rates(result["runs"], args.out_dir / "category_comparison.png")
        write_markdown_summary(result, args.out_dir / "evaluation_summary.md")
        (args.out_dir / "paired_results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote summaries to {args.out_dir}")


if __name__ == "__main__":
    main()
