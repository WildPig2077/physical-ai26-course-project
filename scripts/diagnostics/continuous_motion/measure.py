"""Measure saved steps only. No simulator, teacher policy, or privileged policy inputs."""

import argparse
import csv
from pathlib import Path

import numpy as np
from numpy.linalg import norm

from signals import (
    HZ,
    REFERENCE,
    CLOSE,
    OPEN,
    OFFSETS,
    suites,
    scenario,
    physical_trials,
)


def rot(q):
    w, x, y, z = (q / norm(q, axis=1)[:, None]).T
    return np.stack(
        [
            1 - 2 * (y * y + z * z),
            2 * (x * y - z * w),
            2 * (x * z + y * w),
            2 * (x * y + z * w),
            1 - 2 * (x * x + z * z),
            2 * (y * z - x * w),
            2 * (x * z - y * w),
            2 * (y * z + x * w),
            1 - 2 * (x * x + y * y),
        ],
        1,
    ).reshape(-1, 3, 3)


def tcp(hand):
    return hand[:, :3] * 1000 + 103.4 * rot(hand[:, 3:])[:, :, 2]


def local(R, p):
    return np.einsum("nji,nj->ni", R, p)


def load(path):
    with np.load(path, allow_pickle=False) as f:
        data = dict(f)
    if not all(np.isfinite(v).all() for v in data.values()):
        raise ValueError(path)
    return data


def first(mask):
    idx = np.flatnonzero(mask)
    return int(idx[0]) if len(idx) else len(mask)


def score(d, idx, ref=None):
    """Score actual physical events relative to the applied (possibly delayed) action."""
    h = d["hand"].astype(float)
    obj = d["obj"][:, idx].astype(float)
    box = d["obj"][:, 3].astype(float)
    n = len(h)
    if d["cmd"].shape[1] == 8:
        jaw = d["cmd"][:, 7] < 0
        c = first(jaw)
        r = first((np.arange(n) > c) & ~jaw)
    else:
        c, r = CLOSE, n - 99
    if not (0 < c < r < n - 60):
        raise ValueError("Missing or inconsistent gripper transitions")
    tool = tcp(h)
    speed = norm(np.diff(tool, axis=0, prepend=tool[:1]), axis=1) * HZ
    H = rot(h[:, 3:])
    B = rot(obj[:, 3:])
    R = np.array(REFERENCE[idx]["T_R_O"])
    cent = (obj[:, :3] + B @ R[:3, 3]) * 1000
    rel = H.transpose(0, 2, 1) @ B @ R[:3, :3]
    rel_pos = local(H, cent - 1000 * h[:, :3])
    force = norm(d["pf"], axis=-1)
    fingers = force[:, 9:, idx] > 0.1
    dual = fingers.all(1)
    k = first(np.convolve(dual[c:r].astype(int), np.ones(6), "valid") == 6)
    confirmed = c + k + 5
    acquired = confirmed < r
    slip = angle = coverage = np.nan
    if acquired:
        slip = norm(rel_pos[confirmed:r] - rel_pos[confirmed], axis=1).max()
        rotations = rel[confirmed:r] @ rel[confirmed].T
        angle = np.rad2deg(
            np.arccos(np.clip((np.trace(rotations, axis1=1, axis2=2) - 1) / 2, -1, 1))
        ).max()
        coverage = dual[confirmed:r].mean()
    free = r + first(~fingers[r:].any(1))
    dz = cent[:, 2] - cent[c - 1, 2]
    rise = first(dz[c:r] >= 5)
    hold = (
        acquired
        and dual[r - 1]
        and coverage >= 0.95
        and slip <= 5
        and angle <= 10
        and dz[c + 102 : r].min() >= 90
    )
    inside = local(rot(box[:, 3:]), obj[:, :3] - box[:, :3])
    in_box = (
        (inside[-30:] > [-0.1425, -0.0959, 0]) & (inside[-30:] < [0.1332, 0.0932, 0.11])
    ).all()
    span = norm(np.ptp(cent[-30:], axis=0))
    clear = not fingers[-60:].any()
    interference = force[:, :, np.arange(4) != idx].max()
    ok = hold and in_box and clear and span <= 2 and interference <= 0.1
    row = dict(
        first6=int(acquired),
        stable=int(hold),
        in_box=int(in_box),
        released=int(clear),
        passed=int(ok),
        close_frame=c,
        open_frame=r,
        dual_ms=(k + 1) * 1000 / HZ if acquired else np.nan,
        lift5_ms=(rise + 1) * 1000 / HZ if rise < r - c else np.nan,
        loss_ms=(free - r + 1) * 1000 / HZ if dual[r - 1] and free < n else np.nan,
        loss_mm_s=speed[free] if dual[r - 1] and free < n else np.nan,
        min_mm_s=speed[c - 6 : free + 1].min() if dual[r - 1] and free < n else np.nan,
        slip_mm=slip,
        turn_deg=angle,
        contact_fraction=coverage,
        landing_span_mm=span,
        other_contact_N=interference,
        box_contact_N=force[:, :, 3].max(),
        other_block_contact_N=force[:, :, [i for i in range(3) if i != idx]].max(),
    )
    if ref is not None:
        # Fixed physical clock across variants, no temporal alignment of delayed paths.
        section = slice(CLOSE, OPEN + 1)
        err = norm(tool[section] - tcp(ref["hand"].astype(float))[section], axis=1)
        q_err = d["q"][section, :7].astype(float) - ref["q"][section, :7]
        j = np.diff(d["v"][CLOSE - 1 : OPEN + 2, :7].astype(float), n=2, axis=0) * HZ**2
        steps = np.diff(d["cmd"][section, :7].astype(float), axis=0)
        acc = np.diff(d["v"][section, :7].astype(float), axis=0) * HZ
        row.update(
            repeated_steps=int((norm(steps, axis=1) == 0).sum()),
            peak_cmd_step_deg=np.degrees(norm(steps, axis=1).max()),
            rms_accel=np.sqrt(np.mean(acc**2)),
            tcp_p95_mm=np.percentile(err, 95),
            tcp_max_mm=err.max(),
            joint_rmse_deg=np.degrees(np.sqrt(np.mean(q_err**2))),
            integral_jerk=np.sqrt(np.mean(j * j, axis=1)).sum() / HZ,
            initial_delta_mm=1000
            * norm(d["initial"][idx, :3] - ref["initial"][idx, :3]),
        )
    return row


def write(path, rows, *, digits=5):
    with path.open("w", encoding="utf8", newline="") as fp:
        writer = csv.DictWriter(fp, list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: ("" if not np.isfinite(v) else round(float(v), digits))
                    if isinstance(v, (np.floating, float))
                    else v
                    for k, v in row.items()
                }
            )


def evaluate(root, suite):
    if not (root / "complete.txt").exists():
        raise ValueError(f"Incomplete run: {root}")
    rows = []
    groups = suites(suite)
    for lane, cases in enumerate(groups):
        path = root / f"lane{lane}" if len(groups) > 1 else root
        for rep, offset in enumerate(OFFSETS):
            for i, entry in enumerate(REFERENCE):
                ref = load(path / f"{i}_A_{rep}.npz")
                for label in cases:
                    data = load(path / f"{i}_{label}_{rep}.npz")
                    expected = scenario(label, ref["cmd"])
                    if label == "C":
                        expected[:, :7] = ref["q"][:, :7]
                    if not np.array_equal(data["cmd"], expected):
                        raise ValueError(
                            f"{path} {label} {i} {rep}: incorrect action stream"
                        )
                    if label != "A" and np.any(data["vt"][:, :7] != 0):
                        raise ValueError("Unexpected velocity target")
                    finger = np.where(expected[:, 7:] > 0, 0.04, 0)
                    if not np.allclose(data["qt"][:, 7:], finger, rtol=0, atol=1e-7):
                        raise ValueError("Unexpected finger targets")
                    if not np.allclose(
                        data["cmd"][:, :7], data["qt"][:, :7], rtol=0, atol=1e-6
                    ):
                        raise ValueError("Unexpected target angle")
                    result = score(data, i, ref)
                    rows.append(
                        dict(
                            suite=suite,
                            lane=lane,
                            case=label,
                            block=entry["name"],
                            dx_mm=offset,
                            **result,
                        )
                    )
    return rows


def summarize(rows):
    results = []
    for key in dict.fromkeys((r["suite"], r["case"]) for r in rows):
        group = [r for r in rows if (r["suite"], r["case"]) == key]
        result = dict(suite=key[0], case=key[1], n=len(group))
        for field in ("first6", "stable", "in_box", "passed"):
            result[field] = sum(r[field] for r in group)
        for b in REFERENCE:
            result[b["name"]] = sum(
                r["passed"] for r in group if r["block"] == b["name"]
            )
        for k in (
            "lift5_ms",
            "tcp_p95_mm",
            "joint_rmse_deg",
            "integral_jerk",
            "repeated_steps",
            "peak_cmd_step_deg",
            "rms_accel",
        ):
            finite = [r[k] for r in group if np.isfinite(r[k])]
            result["median_" + k] = np.median(finite) if finite else np.nan
        results.append(result)
    return results


def compare_steps(a, b, label):
    """Compare matching physical ticks. The legacy logger saved no gripper action."""
    n = 297 if label == "flow" else 450
    clock = (np.arange(n) - CLOSE) / HZ
    jaw = np.where((clock >= 0) & (clock < (2.4 if label == "flow" else 4.95)), -1, 1)
    for name, d in (("original", a), ("rerun", b)):
        if not np.array_equal(d["t"], clock) or d["q"].shape != (n, 9):
            raise ValueError(f"{name}: inconsistent physical ticks or joint state")
        if d["cmd"].shape == (n, 7) and name == "original":
            continue
        if d["cmd"].shape != (n, 8) or not np.array_equal(d["cmd"][:, 7], jaw):
            raise ValueError(f"{name}: missing or incorrect gripper command")
    changed = np.argwhere(a["cmd"][:, :7] != b["cmd"][:, :7])
    if len(changed):
        step, joint = changed[0]
        raise ValueError(f"Position command differs at step {step}, J{joint + 1}")
    delta = np.abs(a["q"][:, :7].astype(float) - b["q"][:, :7])
    step, joint = np.unravel_index(delta.argmax(), delta.shape)
    return dict(
        steps=n,
        matching_arm_steps=n,
        original_jaw="schedule" if a["cmd"].shape[1] == 7 else "recorded",
        max_abs_q_rad=float(delta[step, joint]),
        peak_step=step,
        peak_joint=f"J{joint + 1}",
    )


def measure_physics(output, original, rerun=None):
    prior, repeated, pairs = [], [], []
    for sub, i, rep, dx, label in physical_trials():
        path = Path(sub) / f"{i}_{label}_{rep}.npz"
        key = dict(case=label, block=REFERENCE[i]["name"], dx_mm=dx)
        a = load(original / path)
        if rerun:
            b = load(rerun / path)
            try:
                comparison = compare_steps(a, b, label)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
        prior.append(dict(**key, **score(a, i)))
        if rerun:
            repeated.append(dict(**key, **score(b, i)))
            same = int(prior[-1]["passed"] == repeated[-1]["passed"])
            pairs.append(dict(**key, **comparison, same_pass=same))
    if len(prior) != 54:
        raise ValueError("Expected all 54 physical trials")
    write(output / "physics.csv", prior)
    if rerun:
        write(output / "physics-rerun.csv", repeated)
        write(output / "physics-comparison.csv", pairs, digits=15)
        peak = max(pairs, key=lambda r: r["max_abs_q_rad"])
        print(
            f"Matching arm steps: {sum(p['matching_arm_steps'] for p in pairs)}, "
            f"same verdict: {sum(p['same_pass'] for p in pairs)}/{len(pairs)}, "
            f"passed: {sum(r['passed'] for r in prior)} vs {sum(r['passed'] for r in repeated)}"
        )
        print("Peak joint difference:", peak)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("output", type=Path)
    for name in ("baseline", "timing", "errors", "physics"):
        p.add_argument("--" + name, type=Path)
    p.add_argument(
        "--physics-rerun", type=Path, help="Compare a second run with --physics"
    )
    args = p.parse_args()
    if args.physics_rerun and not args.physics:
        p.error("--physics-rerun requires --physics")
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for name in ("baseline", "timing", "errors"):
        if getattr(args, name):
            rows.extend(evaluate(getattr(args, name), name))
    if rows:
        write(args.output / "trials.csv", rows)
        write(args.output / "summary.csv", summarize(rows))
    if args.physics:
        measure_physics(args.output, args.physics, args.physics_rerun)
